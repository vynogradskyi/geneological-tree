"""Browser tests of the photos of a family story (STORY-034): the field of the editor, the upload with progress, the limits, the
gallery, the thumbnails, the clean-up and the sign-out (synthetic images only, generated here; the one committed file is the tiny
synthetic HEIC of tests/fixtures/stories/photos/).

Run: python3 tests/test_story_photos_e2e.py [-k name]. The page, the mock API and Cloud Storage are those of tests/test_e2e.py and
tests/family_mock.py. The mock checks what the rules of platform check (the incoming prefix) and what the server checks (the
bytes, the size, the number, whose upload it is) and keeps the photos like the server does; that the server strips GPS from the
file without touching the pixels, converts HEIC and deletes the objects is verified by the platform tests (api/tests/images.test.ts,
photos.test.ts, tests/family-story-photos*.test.ts), not here.
"""
import io
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_mock
import test_e2e
from flaky_retry import retry_once
import test_story_editor_e2e as editor_tests
from test_story_editor_e2e import ADD, BODY, ME, TITLE, Editor
from playwright.sync_api import expect
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
HEIC = ROOT / 'tests/fixtures/stories/photos/synthetic-gps.heic'
LIMIT = 10485760
TMP = None


def setUpModule():
    global TMP
    test_e2e.setUpModule()
    TMP = Path(tempfile.mkdtemp(prefix='story-photos-'))
    make_files(TMP)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)
    test_e2e.tearDownModule()


def jpeg_bytes(size, orientation=None, gps=False, color=(200, 90, 60)):
    picture = Image.new('RGB', size, color)
    for x in range(size[0]):  # not a flat picture: a gradient along the long side
        for y in range(size[1]):
            picture.putpixel((x, y), (color[0], (x * 7) % 256, (y * 5) % 256))
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    if gps:
        gps_ifd = exif.get_ifd(0x8825)
        gps_ifd[1], gps_ifd[2], gps_ifd[3], gps_ifd[4] = 'N', (52.0, 13.0, 0.0), 'E', (21.0, 0.0, 0.0)
    out = io.BytesIO()
    options = {'exif': exif} if (orientation or gps) else {}
    picture.save(out, 'JPEG', quality=90, **options)
    return out.getvalue()


def padded(data, size):
    """A valid JPEG of exactly `size` bytes: the picture, then zero bytes after its end (a decoder stops at the end of the picture)."""
    assert len(data) <= size
    return data + b'\0' * (size - len(data))


def make_files(folder):
    out = io.BytesIO()
    Image.new('RGB', (64, 48), (30, 120, 200)).save(out, 'PNG')
    (folder / 'wide.png').write_bytes(out.getvalue())
    out = io.BytesIO()
    Image.new('RGB', (40, 80), (30, 200, 120)).save(out, 'WEBP')
    (folder / 'tall.webp').write_bytes(out.getvalue())
    (folder / 'square.jpg').write_bytes(jpeg_bytes((60, 60)))
    (folder / 'gps-rotated.jpg').write_bytes(jpeg_bytes((40, 20), orientation=6, gps=True))  # stored 40x20, shown 20x40
    (folder / 'wide.jpg').write_bytes(jpeg_bytes((80, 40)))
    (folder / 'tall.jpg').write_bytes(jpeg_bytes((30, 90)))
    (folder / 'exact-10MiB.jpg').write_bytes(padded(jpeg_bytes((50, 50)), LIMIT))
    (folder / 'over-10MiB.jpg').write_bytes(padded(jpeg_bytes((50, 50)), LIMIT + 1))
    (folder / 'not-a-photo.jpg').write_text('This is plain text renamed to .jpg.\n' * 20)
    (folder / 'IMG_0001.HEIC').write_bytes(HEIC.read_bytes())


def file_of(name):
    return str(TMP / name)


class Photos(Editor):
    """Helpers over the editor of STORY-033: the field of the photos."""

    def photo_requests(self, ui):
        """The requests of the photos of stories to the bucket (the portraits of the tree use the bucket too)."""
        return [item for item in ui.mock.requests('storage') if 'storyPhotos' in item['url'] or 'storyIncoming' in item['url']]

    def tiles(self, ui):
        return ui.page.locator('.story-editor .story-photo-tile')

    def choose(self, ui, *names):
        ui.page.locator('.story-editor .story-photo-input').set_input_files([file_of(name) for name in names])

    def settle(self, ui, count):
        expect(ui.page.locator('.story-editor .story-photo-tile[data-state="ready"]')).to_have_count(count)

    def errors(self, ui):
        return ui.page.eval_on_selector_all('.story-editor .story-photo-errors p', 'els => els.map(e => e.textContent)')

    def start(self, ui, *, title=TITLE, text=BODY, people=('Piotr',)):
        editor = self.new_story(ui)
        self.fill(ui, title=title, text=text, people=list(people))
        return editor

    def story_with(self, ui, *names, title=TITLE):
        self.start(ui, title=title)
        self.choose(ui, *names)
        self.settle(ui, len(names))
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()

    def objects(self, ui):
        return ui.mock.storage_objects()

    def stored(self, ui):
        """The stories with photos, oldest first (the synthetic stories of the fixtures have none)."""
        return [story for story in sorted(ui.mock.stories.values(), key=lambda story: (story['createdAt'], story['id'])) if story['photos']]

    def photo_count(self, ui):
        return sum(len(story['photos']) for story in ui.mock.stories.values())


class Field(Photos):
    # TC-STORY-034-01: the field, the hint, the formats, the limits, the server's checks
    def test_TC_STORY_034_01_two_choices_in_a_row_lose_no_file_and_the_limit_is_said(self):
        ui = self.reader()
        editor = self.start(ui)
        # two choices without waiting for the first: 2 + 2 files, room for 3
        ui.page.evaluate("""() => { const input = document.querySelector('.story-photo-input'); window.__changes = 0; input.addEventListener('change', () => window.__changes++); }""")
        self.choose(ui, 'wide.jpg', 'tall.jpg')
        self.choose(ui, 'square.jpg', 'tall.webp')
        expect(self.tiles(ui)).to_have_count(3)
        self.settle(ui, 3)
        expect(editor.locator('.story-photo-errors p')).to_have_text('Zdjęcie 4 nie zostało dodane (historia może mieć najwyżej 3 zdjęcia). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.')
        self.assertEqual(ui.page.evaluate('() => window.__changes'), 2)
        self.assertEqual(len(self.photo_requests(ui)), 3)  # three uploads, the fourth file was refused and named

    def test_TC_STORY_034_01_the_field_says_the_limits_and_adds_three_formats_and_heic(self):
        ui = self.reader()
        editor = self.start(ui)
        expect(editor.locator('.story-photos legend')).to_have_text('Zdjęcia (0 z 3)')
        hint = editor.locator('.story-photos .story-hint').first.text_content()
        for part in ('3 zdjęć', '10 MB', 'JPEG, PNG, WebP', 'HEIC', 'GPS', 'nie przycinamy', 'nie stają się portretem'):
            self.assertIn(part, hint)
        accept = editor.locator('.story-photo-input').get_attribute('accept')
        self.assertIn('image/*', accept)
        self.assertIn('.heic', accept)
        self.choose(ui, 'gps-rotated.jpg', 'wide.png', 'tall.webp')
        self.settle(ui, 3)
        expect(editor.locator('.story-photos legend')).to_have_text('Zdjęcia (3 z 3)')
        expect(editor.locator('.story-photo-add')).to_be_disabled()  # the fourth cannot be added
        expect(editor.locator('.story-photo-full')).to_be_visible()
        self.choose(ui, 'square.jpg')  # even past the disabled button
        expect(editor.locator('.story-photo-errors p')).to_have_text('Zdjęcie 4 nie zostało dodane (historia może mieć najwyżej 3 zdjęcia). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.')
        self.assertEqual(self.tiles(ui).count(), 3)
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        request = json.loads(ui.mock.writes()[0]['body'])
        self.assertEqual(len(request['photos']), 3)
        self.assertEqual(set(request['photos'][0]), {'fileId'})
        story = self.stored(ui)[0]
        self.assertEqual([photo['contentType'] for photo in story['photos']], ['image/jpeg', 'image/png', 'image/webp'])
        expect(ui.page.locator('.story-gallery .story-photo')).to_have_count(3)
        self.assertEqual(self.objects(ui)['incoming'], [])  # the uploads were consumed by the save

    def test_TC_STORY_034_01_heic_is_taken_without_any_action_and_shown_after_saving(self):
        ui = self.reader()
        editor = self.start(ui, title='Z telefonu')
        self.choose(ui, 'IMG_0001.HEIC')
        self.settle(ui, 1)
        expect(editor.locator('.story-photo-heic')).to_be_visible()  # the browser cannot preview HEIC: a plain label, not a broken image
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        photo = self.stored(ui)[0]['photos'][0]
        self.assertEqual(photo['contentType'], 'image/jpeg')  # converted by the server
        self.assertEqual(photo['convertedFrom'], 'heic')
        ui.page.wait_for_function('() => { const i = document.querySelector(".story-gallery .story-photo-image"); return i && i.complete && i.naturalWidth > 0; }')

    def test_TC_STORY_034_01_size_to_the_byte_type_by_content_and_the_story_is_saved_without_them(self):
        ui = self.reader()
        editor = self.start(ui)
        self.choose(ui, 'exact-10MiB.jpg')
        self.settle(ui, 1)  # 10 485 760 bytes pass
        self.choose(ui, 'over-10MiB.jpg')  # 10 485 761 do not
        expect(editor.locator('.story-photo-errors p')).to_have_text('Zdjęcie 2 nie zostało dodane (większe niż 10 MB). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.')
        self.choose(ui, 'not-a-photo.jpg')  # plain text renamed to .jpg
        expect(editor.locator('.story-photo-errors p')).to_have_text('Zdjęcie 2 nie zostało dodane (to nie jest zdjęcie JPEG, PNG, WebP ani HEIC). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.')
        self.assertEqual(self.tiles(ui).count(), 1)
        self.assertEqual(len(self.photo_requests(ui)), 1)  # nothing was sent for the refused files
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        stories = self.stored(ui)
        self.assertEqual(len(stories), 1)
        self.assertEqual(len(stories[0]['photos']), 1)
        self.assertEqual(stories[0]['photos'][0]['size'], LIMIT)

    def test_TC_STORY_034_01_the_server_refuses_what_the_client_would_not_send(self):
        ui = self.reader()
        ui.allowed = ['403', '400']
        uid = 'u-member'

        def upload(name, data, declared):
            return ui.page.evaluate("""async ([url, body, declared]) => {
                const bytes = Uint8Array.from(atob(body), c => c.charCodeAt(0));
                const r = await fetch(url, {method: 'POST', headers: {Authorization: 'Firebase token-u-member', 'Content-Type': declared}, body: bytes});
                return r.status; }""", [f'https://firebasestorage.googleapis.com/v0/b/{family_mock.BUCKET}/o?name={name}&uploadType=media',
                                        __import__('base64').b64encode(data).decode(), declared])
        ids = ['A' * 20, 'B' * 20, 'C' * 20, 'D' * 20, 'E' * 20, 'F' * 20]
        incoming = f'apps/familyTree/storyIncoming/{uid}/'
        self.assertEqual(upload(incoming + ids[0], b'x' * (LIMIT + 1), 'image/jpeg'), 403)  # the rules: 10 485 761 bytes
        self.assertEqual(upload(incoming + ids[1], b'plain text', 'text/plain'), 403)  # the rules: not an image type
        self.assertEqual(upload(incoming + ids[2], b'', 'image/jpeg'), 403)  # the rules: empty
        self.assertEqual(upload(f'apps/familyTree/storyIncoming/u-other/{ids[3]}', jpeg_bytes((20, 20)), 'image/jpeg'), 403)  # another account's folder
        self.assertEqual(upload(incoming + ids[4], b'This is text that says it is a JPEG.' * 5, 'image/jpeg'), 200)  # the rules allow it: only the server sees the bytes
        self.assertEqual(upload(incoming + ids[4], jpeg_bytes((20, 20)), 'image/jpeg'), 403)  # no overwrite
        self.assertEqual(upload(incoming + ids[5], jpeg_bytes((20, 20)), 'image/jpeg'), 200)
        base = {'title': 'T', 'language': 'pl', 'body': [{'type': 'text', 'text': 'x'}], 'participants': [{'personId': ME, 'via': ['plus']}]}

        def create(story_id, photos):
            return ui.page.evaluate("""async ([url, body]) => { const r = await fetch(url, {method: 'POST', headers: {Authorization: 'Bearer token-u-member', 'Content-Type': 'application/json'}, body: JSON.stringify(body)});
                return [r.status, await r.json()]; }""", [family_mock.API + family_mock.PREFIX + '/stories', {**base, 'id': story_id, 'photos': photos}])
        ui.mock.stories_enabled = True
        four = [{'fileId': item} for item in ids[:4]]
        self.assertEqual(create('Z' * 20, four), [400, {'error': 'validation', 'code': 'photos_invalid'}])  # a fourth photo
        self.assertEqual(create('Y' * 20, [{'fileId': ids[4]}]), [400, {'error': 'validation', 'code': 'photo_type', 'index': 0}])  # text declared as a JPEG
        self.assertEqual(create('X' * 20, [{'fileId': ids[5]}, {'fileId': 'G' * 20}]), [400, {'error': 'validation', 'code': 'photo_missing', 'index': 1}])
        self.assertEqual(create('W' * 20, [{'fileId': ids[5]}, {'fileId': ids[5]}]), [400, {'error': 'validation', 'code': 'photos_invalid'}])
        status, body = create('V' * 20, [{'fileId': ids[5]}])
        self.assertEqual(status, 201)
        self.assertEqual(len(body['story']['photos']), 1)


class Upload(Photos):
    # TC-STORY-034-02: the progress, the failure, the retry, the double click, ×, Cancel, the clean-up
    def test_TC_STORY_034_02_a_file_chosen_while_the_story_is_being_saved_is_said_not_dropped_and_other_errors_stay(self):
        ui = self.reader()
        editor = self.start(ui)
        ui.mock.upload_faults.append('abort')
        self.choose(ui, 'tall.jpg')  # a failed tile with a message of its own
        expect(self.tiles(ui).first).to_have_attribute('data-state', 'failed')
        expect(editor.locator('.story-photo-errors p')).to_have_count(1)
        self.choose(ui, 'wide.jpg')
        expect(self.tiles(ui).nth(1)).to_have_attribute('data-state', 'ready')
        expect(editor.locator('.story-photo-errors p')).to_have_count(1)  # the message of the failed tile stays when another file is chosen
        hold = ui.mock.hold('api', '/stories', method='POST')
        self.save(ui)
        ui.page.evaluate("""() => { const input = document.querySelector('.story-photo-input'); const data = new DataTransfer(); data.items.add(new File([new Uint8Array([255, 216, 255, 224])], 'late.jpg', {type: 'image/jpeg'})); input.files = data.files; input.dispatchEvent(new Event('change', {bubbles: true})); }""")
        expect(editor.locator('.story-photo-errors p')).to_have_text('Trwa zapisywanie historii — dodaj zdjęcia po zapisie albo po jego zakończeniu.')
        self.assertEqual(self.tiles(ui).count(), 2)
        ui.mock.release(hold)
        expect(ui.page.locator('.story-saved')).to_be_visible()

    def test_TC_STORY_034_02_deleting_the_draft_stops_the_upload_on_its_way_and_the_page_stays_quiet(self):
        ui = self.reader()
        editor = self.start(ui)
        hold = ui.mock.hold('storage', '/o?name=', method='POST')
        self.choose(ui, 'wide.png')
        expect(self.tiles(ui).first).to_have_attribute('data-state', 'uploading')
        ui.page.wait_for_function('() => document.querySelector(".story-draft-delete") && !document.querySelector(".story-draft-delete").hidden')
        editor.locator('.story-draft-delete').click()
        ui.page.locator('.story-confirm-danger').click()
        expect(self.tiles(ui)).to_have_count(0)
        ui.allowed.append('HTTP 404')  # the discard of a file that had not arrived yet
        ui.mock.release(hold, abort=True)  # the request was stopped by the page
        ui.page.wait_for_timeout(300)
        expect(self.tiles(ui)).to_have_count(0)  # the late answer did not bring the tile back
        self.assertEqual(self.errors(ui), [])
        self.assertEqual(self.objects(ui)['incoming'], [])

    def test_TC_STORY_034_02_progress_bar_and_percent_while_uploading_and_x_on_the_uploaded(self):
        ui = self.reader()
        editor = self.start(ui)
        hold = ui.mock.hold('storage', '/o?name=', method='POST')
        self.choose(ui, 'wide.png')
        tile = self.tiles(ui).first
        expect(tile).to_have_attribute('data-state', 'uploading')
        expect(tile.locator('[role="progressbar"]')).to_be_visible()
        expect(tile.locator('[role="progressbar"]')).to_have_attribute('aria-label', 'Wysyłanie zdjęcia 1')
        expect(tile.locator('.story-photo-percent')).to_have_text(__import__('re').compile(r'Wysyłanie \d+%'))
        self.assertTrue(0 <= int(tile.locator('[role="progressbar"]').get_attribute('aria-valuenow')) <= 100)
        self.save(ui)  # a photo on its way: no save, and it is said
        expect(editor.locator('.story-photos-wrap > .story-error')).to_have_text('Poczekaj, aż zdjęcia zostaną wysłane, albo usuń je.')
        self.assertEqual(ui.mock.writes(), [])
        ui.mock.release(hold)
        self.settle(ui, 1)
        remove = tile.locator('.story-photo-remove')
        expect(remove).to_have_attribute('aria-label', 'Usuń zdjęcie 1')
        box = remove.bounding_box()
        self.assertGreaterEqual(min(box['width'], box['height']), 43.9)
        remove.click()
        expect(self.tiles(ui)).to_have_count(0)
        expect(editor.locator('.story-photos legend')).to_have_text('Zdjęcia (0 z 3)')
        self.assertEqual(self.objects(ui)['incoming'], [])  # the uploaded file was deleted at once
        self.assertEqual([item['method'] for item in self.photo_requests(ui)], ['POST', 'DELETE'])

    def test_TC_STORY_034_02_a_cut_upload_is_retried_with_the_same_id_and_a_double_click_makes_no_duplicate(self):
        ui = self.reader()
        editor = self.start(ui)
        ui.mock.upload_faults.append('abort')
        self.choose(ui, 'wide.png')
        tile = self.tiles(ui).first
        expect(tile).to_have_attribute('data-state', 'failed')
        expect(editor.locator('.story-photo-errors p')).to_have_text('Zdjęcie 1 nie zostało wysłane (brak sieci). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.')
        hold = ui.mock.hold('storage', '/o?name=', method='POST')
        retry = tile.locator('.story-photo-retry')
        retry.dblclick()  # twice at once
        expect(tile).to_have_attribute('data-state', 'uploading')
        ui.mock.release(hold)
        self.settle(ui, 1)
        posts = ui.mock.requests('storage', '/o?name=')
        self.assertEqual(len(posts), 2)  # the cut one and one retry
        self.assertEqual(posts[0]['url'], posts[1]['url'])  # the same file id
        self.assertEqual(len(self.objects(ui)['incoming']), 1)
        expect(editor.locator('.story-photos legend')).to_have_text('Zdjęcia (1 z 3)')
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        self.assertEqual(self.photo_count(ui), 1)  # one photo, however many tries
        self.assertEqual(len(self.objects(ui)['final']), 2)

    def test_TC_STORY_034_02_an_answer_lost_after_the_file_arrived_is_not_a_second_photo(self):
        ui = self.reader()
        ui.allowed = ['403']
        editor = self.start(ui)
        ui.mock.upload_faults.append('store-abort')  # the file reached Cloud Storage, the answer did not reach the page
        self.choose(ui, 'wide.png')
        tile = self.tiles(ui).first
        expect(tile).to_have_attribute('data-state', 'failed')
        self.assertEqual(len(self.objects(ui)['incoming']), 1)
        tile.locator('.story-photo-retry').click()  # the rules refuse a second create of the name: the page goes on, the server decides
        self.settle(ui, 1)
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        self.assertEqual(self.photo_count(ui), 1)
        self.assertEqual(self.objects(ui)['incoming'], [])

    def test_TC_STORY_034_02_cancel_deletes_what_was_uploaded_and_a_closed_tab_is_left_to_the_lifecycle_rule(self):
        ui = self.reader()
        self.story_with(ui, 'wide.png', title='Zostaje')
        kept = self.objects(ui)
        self.assertEqual(len(kept['final']), 2)  # the original and the preview of the one saved photo
        self.open_person(ui, ME)
        ui.page.locator('#person-details .stories-head .story-add, #person-details .stories-empty .story-add').first.click()
        editor = ui.page.locator('.story-editor')
        self.choose(ui, 'tall.webp')
        self.settle(ui, 1)
        self.assertEqual(len(self.objects(ui)['incoming']), 1)
        editor.locator('.story-cancel').click()
        expect(ui.page.locator('.story-editor')).to_have_count(0)
        self.assertEqual(self.objects(ui)['incoming'], [])  # deleted at once, not left for the lifecycle rule
        self.open_person(ui, ME)
        ui.page.locator('#person-details .stories-head .story-add, #person-details .stories-empty .story-add').first.click()
        self.choose(ui, 'tall.webp')
        self.settle(ui, 1)
        ui.page.reload()  # the tab goes away with a file nobody will use
        self.assertEqual(len(self.objects(ui)['incoming']), 1)
        ui.mock.expire_incoming()  # what the bucket's lifecycle rule does within two days at most
        after = self.objects(ui)
        self.assertEqual(after['incoming'], [])
        self.assertEqual(after['final'], kept['final'])  # exactly the objects of the saved photos remain
        self.assertEqual(len(after['final']), 2 * self.photo_count(ui))


class Pixels(Photos):
    # TC-STORY-034-03: on the screen the orientation of the source (the GPS and the pixels of the file: platform tests)
    @retry_once
    def test_TC_STORY_034_03_a_photo_rotated_by_exif_is_shown_as_the_source_is_and_the_file_keeps_its_orientation(self):
        ui = self.reader()
        self.story_with(ui, 'gps-rotated.jpg')
        photo = self.stored(ui)[-1]['photos'][0]
        self.assertEqual((photo['width'], photo['height']), (20, 40))  # stored 40x20, EXIF Orientation 6: shown 20x40
        ui.page.wait_for_function('() => { const i = document.querySelector(".story-gallery .story-photo-image"); return i && i.complete && i.naturalWidth > 0; }')
        size = ui.page.evaluate('() => { const i = document.querySelector(".story-gallery .story-photo-image"); return [i.naturalWidth, i.naturalHeight]; }')
        self.assertEqual(size, [20, 40])  # the preview as the browser decodes it
        ui.page.locator('.story-gallery .story-photo').first.click()
        ui.page.wait_for_function('() => { const i = document.getElementById("full-photo"); return i.src.startsWith("blob:") && i.complete && i.naturalWidth > 0; }')
        ui.page.wait_for_function("""async () => { const r = await fetch(document.getElementById('full-photo').src); const b = new Uint8Array(await r.arrayBuffer()); return b[0] === 0xff && b[1] === 0xd8; }""")  # the original replaces the thumbnail
        data = ui.page.evaluate("""async () => { const r = await fetch(document.getElementById('full-photo').src); return Array.from(new Uint8Array(await r.arrayBuffer())); }""")
        shown = ui.page.evaluate('() => [document.getElementById("full-photo").naturalWidth, document.getElementById("full-photo").naturalHeight]')
        self.assertEqual(Image.open(io.BytesIO(bytes(data))).getexif().get(0x0112), 6)  # the stored original keeps the orientation
        self.assertEqual(shown, [20, 40])
        self.assertEqual(Image.open(io.BytesIO(bytes(data))).size, (40, 20))  # and its pixels as they were taken


class Gallery(Photos):
    # TC-STORY-034-05: thumbnails with «+N», the gallery after the text, contain, the viewer, no «make portrait»
    def test_TC_STORY_034_05_row_thumbnail_with_plus_two_and_the_gallery_after_the_text_in_the_viewer_of_the_page(self):
        ui = self.reader()
        before = ui.page.eval_on_selector_all('.person-node .node-photo', 'els => els.map(e => e.getAttribute("src") || e.className)')
        self.story_with(ui, 'wide.jpg', 'tall.jpg', 'square.jpg', title='Trzy zdjęcia')
        article = ui.page.locator('.story-full')
        order = ui.page.eval_on_selector('.story-full', 'a => [...a.children].map(c => c.className.split(" ")[0])')
        self.assertLess(order.index('story-text'), order.index('story-gallery'))
        gallery = article.locator('.story-gallery')
        expect(gallery).to_have_attribute('aria-label', 'Zdjęcia historii (3)')
        buttons = gallery.locator('.story-photo')
        expect(buttons).to_have_count(3)
        expect(buttons.first).to_have_attribute('aria-label', 'Powiększ zdjęcie 1 z 3')
        ui.page.wait_for_function('() => [...document.querySelectorAll(".story-gallery img")].every(i => i.complete && i.naturalWidth > 0)')
        for image in gallery.locator('img').all():
            self.assertEqual(image.evaluate('e => getComputedStyle(e).objectFit'), 'contain')
        self.assertIn(buttons.first.evaluate('e => getComputedStyle(e).backgroundColor'), ('rgb(239, 242, 235)',))  # the neutral ground
        sizes = gallery.locator('img').evaluate_all('els => els.map(e => [e.naturalWidth, e.naturalHeight])')
        self.assertGreater(sizes[0][0], sizes[0][1])   # wide
        self.assertLess(sizes[1][0], sizes[1][1])      # tall
        self.assertEqual(sizes[2][0], sizes[2][1])     # square
        buttons.nth(1).click()
        expect(ui.page.locator('#photo-dialog')).to_be_visible()
        ui.page.wait_for_function('() => document.getElementById("full-photo").src.startsWith("blob:")')
        expect(ui.page.locator('#full-photo')).to_have_attribute('alt', 'Zdjęcie 2 z 3: Trzy zdjęcia')
        ui.page.click('#close-photo')
        expect(ui.page.locator('#photo-dialog')).to_be_hidden()
        # no way to make a photo of a story the portrait: no such button anywhere in the story or the editor
        names = ui.page.eval_on_selector_all('#person-details button, #person-details [role="button"]', 'els => els.map(e => (e.textContent + " " + (e.getAttribute("aria-label") || "")).toLowerCase())')
        self.assertFalse([name for name in names if 'portret' in name or 'portrait' in name])
        ui.page.locator('#story-back').click()
        thumb = ui.page.locator('#person-details .story-row', has_text='Trzy zdjęcia').locator('.story-row-thumb')
        expect(thumb).to_be_visible()
        expect(thumb.locator('.story-thumb-more')).to_have_text('+2')
        ui.page.wait_for_function('() => { const i = document.querySelector(".story-row-thumb img"); return i && i.complete && i.naturalWidth > 0; }')
        self.assertEqual(thumb.locator('img').evaluate('e => getComputedStyle(e).objectFit'), 'contain')
        self.assertEqual(ui.page.eval_on_selector_all('.person-node .node-photo', 'els => els.map(e => e.getAttribute("src") || e.className)'), before)  # the tree is as it was
        row_without = ui.page.locator('#person-details .story-row').filter(has_not=ui.page.locator('.story-thumb-image'))
        for row in row_without.all():
            expect(row.locator('.story-row-thumb')).to_be_hidden()  # a story without photos has no thumbnail
        self.assertEqual(len(self.stored(ui)[-1]['photos']), 3)

    def test_TC_STORY_034_05_editing_removes_one_photo_and_the_others_keep_their_order(self):
        ui = self.reader()
        self.story_with(ui, 'wide.jpg', 'tall.jpg', title='Do zmiany')
        ids = [photo['fileId'] for photo in self.stored(ui)[-1]['photos']]
        ui.page.locator('.story-edit').click()
        editor = ui.page.locator('.story-editor')
        expect(editor.locator('.story-photos legend')).to_have_text('Zdjęcia (2 z 3)')
        expect(self.tiles(ui)).to_have_count(2)
        ui.page.wait_for_function('() => [...document.querySelectorAll(".story-photo-preview")].every(i => i.complete && i.naturalWidth > 0)')
        editor.locator('.story-photo-remove').first.click()
        self.assertEqual([item for item in self.photo_requests(ui) if item['method'] == 'DELETE'], [])  # a saved photo is not deleted by a client; the server does it at the save
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        story = self.stored(ui)[-1]
        self.assertEqual([photo['fileId'] for photo in story['photos']], ids[1:])
        names = self.objects(ui)['final']
        self.assertFalse([name for name in names if ids[0] in name])  # the removed photo is gone from Cloud Storage
        self.assertEqual(len([name for name in names if ids[1] in name]), 2)
        request = json.loads(ui.mock.writes()[-1]['body'])
        self.assertEqual(request['photos'], [{'fileId': ids[1]}])
        self.assertEqual(request['baseVersion'], 1)


class Cascade(Photos):
    # TC-STORY-034-06: removing a photo and deleting a story remove their objects (the backup and the restore: platform emulator tests)
    def test_TC_STORY_034_06_objects_of_a_removed_photo_and_of_a_deleted_story_are_gone(self):
        ui = self.reader()
        self.story_with(ui, 'wide.jpg', 'tall.jpg', title='S1')
        s1 = self.stored(ui)[-1]
        self.story_with(ui, 'square.jpg', title='S2')
        s2 = self.stored(ui)[-1]
        self.assertEqual(len(self.objects(ui)['final']), 6)
        ui.page.locator('.story-delete').click()  # S2, whose full story is open
        ui.page.locator('.story-confirm-danger').click()
        expect(ui.page.locator('.story-full')).to_have_count(0)
        names = self.objects(ui)['final']
        self.assertFalse([name for name in names if s2['id'] in name])
        self.assertEqual(len(names), 4)
        ui.page.locator('#person-details .story-row', has_text='S1').click()
        ui.page.locator('.story-edit').click()
        ui.page.locator('.story-editor .story-photo-remove').nth(1).click()
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        names = self.objects(ui)['final']
        self.assertEqual(len(names), 2)
        self.assertTrue(all(s1['photos'][0]['fileId'] in name for name in names))
        self.assertEqual(self.photo_count(ui), 1)
        self.assertEqual(self.objects(ui)['incoming'], [])


class Privacy(Photos):
    # TC-STORY-034-04 / 07: reading under the token only; the draft, the sign-out
    def test_TC_STORY_034_04_a_photo_is_read_only_with_a_members_token_and_no_address_carries_a_download_token(self):
        ui = self.reader()
        ui.allowed = ['401', '403']
        self.story_with(ui, 'wide.jpg', title='Tajne')
        story = self.stored(ui)[-1]
        path = f"apps/familyTree/storyPhotos/{story['id']}/{story['photos'][0]['fileId']}/original.jpg"
        url = f"https://firebasestorage.googleapis.com/v0/b/{family_mock.BUCKET}/o/{path.replace('/', '%2F')}?alt=media"

        for item in self.photo_requests(ui):  # what the site itself sent (before the probes below)
            self.assertTrue(item['headers'].get('authorization', '').startswith('Firebase '), item['url'])
        def get(headers, address=url):
            return ui.page.evaluate("""async ([url, headers]) => (await fetch(url, {headers, credentials: 'omit'})).status""", [address, headers])
        self.assertEqual(get({}), 401)  # no token
        self.assertEqual(get({'Authorization': 'Firebase token-u-none'}), 403)  # an account without the right
        self.assertEqual(get({'Authorization': 'Firebase token-u-member'}), 200)
        self.assertEqual(get({'Authorization': 'Bearer token-u-member'}), 401)  # the wrong scheme
        self.assertEqual(get({'Authorization': 'Firebase token-u-member'}, url + '&token=abc'), 403)
        incoming = f"apps/familyTree/storyIncoming/u-member/{'Q' * 20}"
        self.assertEqual(get({'Authorization': 'Firebase token-u-member'}, f"https://firebasestorage.googleapis.com/v0/b/{family_mock.BUCKET}/o/{incoming.replace('/', '%2F')}?alt=media"), 403)  # nobody reads an upload
        urls = [item['url'] for item in self.photo_requests(ui)]
        self.assertTrue(urls)
        self.assertFalse([address for address in urls if 'token=' in address.replace('&token=abc', '')])
        self.assertNotIn('token=', ui.page.content())  # nothing in the DOM carries a download token or a permanent public link
        self.assertNotIn('googleapis.com/download', ui.page.content())

    def test_TC_STORY_034_07_the_draft_keeps_no_photo_and_says_so_after_a_reload(self):
        ui = self.reader()
        editor = self.start(ui, title='Szkic ze zdjęciami')
        self.choose(ui, 'wide.jpg', 'tall.jpg')
        self.settle(ui, 2)
        ui.page.wait_for_function('([key]) => { try { return JSON.parse(localStorage.getItem(key)).photos === 2; } catch { return false; } }', arg=['familyTree.storyDraft.u-member'])
        draft = self.draft(ui)
        self.assertEqual(draft['photos'], 2)
        self.assertEqual(sorted(draft), ['body', 'participants', 'photos', 'plus', 'savedAt', 'title', 'v'])
        raw = json.dumps(draft)
        self.assertNotIn('blob:', raw)
        self.assertNotIn('data:', raw)
        ui.page.reload()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.open_person(ui, ME)
        ui.page.locator('#person-details .stories-head .story-add, #person-details .stories-empty .story-add').first.click()
        editor = ui.page.locator('.story-editor')
        expect(editor.locator('input[id$="-title"]')).to_have_value('Szkic ze zdjęciami')
        self.assertEqual(self.tiles(ui).count(), 0)  # the photos are not in the draft
        expect(editor.locator('.story-photo-note')).to_have_text('Zdjęcia nie są zapisywane w szkicu. Wybierz je ponownie (było ich: 2).')
        expect(editor.locator('.story-photos legend')).to_have_text('Zdjęcia (0 z 3)')

    def test_TC_STORY_034_07_sign_out_frees_the_photo_addresses_and_leaves_nothing_in_the_page_or_the_storages(self):
        ui = self.reader()
        self.story_with(ui, 'wide.jpg', 'tall.jpg', title='Wylogowanie')
        ui.page.locator('.story-gallery .story-photo').first.click()
        ui.page.wait_for_function('() => document.getElementById("full-photo").src.startsWith("blob:")')
        urls = ui.page.evaluate('() => [...document.querySelectorAll("img")].map(i => i.src).filter(s => s.startsWith("blob:"))')
        self.assertTrue(urls)
        self.assertTrue(ui.page.evaluate("async url => { try { return (await fetch(url)).ok; } catch { return false; } }", urls[0]))  # alive before
        ui.page.evaluate('() => document.getElementById("family-sign-out").click()')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        ui.page.wait_for_timeout(200)
        for url in urls:
            self.assertFalse(ui.page.evaluate("async url => { try { return (await fetch(url)).ok; } catch { return false; } }", url), url)  # released
        self.assertEqual(ui.page.evaluate('() => document.querySelectorAll("#person-details img[src^=\\"blob:\\"], .story-photo, .story-gallery, .story-row-thumb, .story-photos").length'), 0)
        self.assertEqual(ui.page.evaluate('() => document.getElementById("full-photo").getAttribute("src")'), None)
        state = ui.storage_state()
        self.assertEqual([key for key in state['local'] if 'story' in key.lower()], [])
        self.assertEqual((state['session'], state['indexed'], state['caches']), ([], 0, []))
        html = ui.page.content()
        self.assertNotIn('storyPhotos', html)
        self.assertNotIn('Wylogowanie', html)
        self.assertTrue(ui.mock.requests('storage', 'storyPhotos'))  # it was read while signed in

    def test_TC_STORY_034_07_a_guest_makes_no_request_for_photos_and_sees_none(self):
        ui = self.family(base=test_e2e.URL_FAMILY_V3).seed(None, flagged=False)  # the older guest page opens Details from the site (snapshot v3 of before STORY-040)
        ui.mock.stories_enabled = True
        ui.open()
        ui.page.wait_for_selector('.person-node')
        ui.open_details(ME)
        expect(ui.page.locator('#person-details')).to_be_visible()
        self.assertEqual(ui.page.locator('.stories-section, .story-photos, .story-gallery, .story-row-thumb').count(), 0)
        self.assertEqual(ui.mock.requests('storage') + ui.mock.requests('api') + ui.mock.requests('sdk') + ui.mock.requests('firestore'), [])
        self.assertEqual(ui.foreign(), [])


class Languages(Photos):
    # TC-STORY-034-08: four languages, no horizontal scroll; (the camera and the gallery of a real phone: not performed here)
    TEXT = {'pl': ('Zdjęcia (0 z 3)', '+ Dodaj zdjęcie', 'GPS'), 'ru': ('Фото (0 из 3)', '+ Добавить фото', 'GPS'),
            'en': ('Photos (0 of 3)', '+ Add a photo', 'GPS'), 'uk': ('Фото (0 з 3)', '+ Додати фото', 'GPS')}

    def test_TC_STORY_034_08_captions_and_messages_in_four_languages(self):
        ui = self.reader()
        editor = self.start(ui)
        for lang, (legend, add, gps) in self.TEXT.items():
            ui.page.select_option('#language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
            expect(editor.locator('.story-photos legend')).to_have_text(legend)
            expect(editor.locator('.story-photo-add')).to_have_text(add)
            self.assertIn(gps, editor.locator('.story-photos .story-hint').first.text_content())
        ui.page.select_option('#language-select', 'uk')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "uk"')
        self.choose(ui, 'over-10MiB.jpg')
        expect(editor.locator('.story-photo-errors p')).to_have_text('Фото 1 не додано (більше 10 МБ). Історія збережеться без нього — або виберіть інше фото.')
        ui.page.select_option('#language-select', 'en')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
        self.choose(ui, 'wide.jpg')
        self.settle(ui, 1)
        expect(editor.locator('.story-photo-remove')).to_have_attribute('aria-label', 'Remove photo 1')
        ui.page.select_option('#language-select', 'ru')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        expect(editor.locator('.story-photo-remove')).to_have_attribute('aria-label', 'Убрать фото 1')

    def check(self, viewport, mobile):
        ui = self.reader(viewport=viewport, mobile=mobile)
        editor = self.start(ui)
        self.choose(ui, 'wide.jpg', 'tall.jpg', 'square.jpg')
        self.settle(ui, 3)
        self.choose(ui, 'over-10MiB.jpg')
        expect(editor.locator('.story-photo-errors p')).to_be_visible()
        ui.page.evaluate('() => document.querySelector(".story-photos").scrollIntoView()')
        scroll = ui.page.evaluate('() => ({w: document.documentElement.scrollWidth, c: document.documentElement.clientWidth})')
        self.assertLessEqual(scroll['w'], scroll['c'])
        box = ui.page.locator('#person-dialog').bounding_box()
        for locator in (editor.locator('.story-photos'), editor.locator('.story-photo-grid')):
            inside = locator.bounding_box()
            self.assertLessEqual(inside['x'] + inside['width'], box['x'] + box['width'] + 1)
            self.assertGreaterEqual(inside['x'], box['x'] - 1)
        for tile in self.tiles(ui).all():
            self.assertGreater(tile.bounding_box()['width'], 40)
        for button in editor.locator('.story-photo-remove, .story-photo-add').all():
            size = button.bounding_box()
            self.assertGreaterEqual(min(size['width'], size['height']), 43.9)
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        ui.page.wait_for_function('() => [...document.querySelectorAll(".story-gallery img")].every(i => i.complete && i.naturalWidth > 0)')
        gallery = ui.page.locator('.story-gallery').bounding_box()
        self.assertLessEqual(gallery['x'] + gallery['width'], ui.page.locator('#person-dialog').bounding_box()['x'] + ui.page.locator('#person-dialog').bounding_box()['width'] + 1)
        scroll = ui.page.evaluate('() => ({w: document.documentElement.scrollWidth, c: document.documentElement.clientWidth})')
        self.assertLessEqual(scroll['w'], scroll['c'])
        return ui

    def test_TC_STORY_034_08_desktop_1280x800(self):
        self.check(test_e2e.DESKTOP, False)

    def test_TC_STORY_034_08_phone_320(self):
        self.check({'width': 320, 'height': 640}, True)

    def test_TC_STORY_034_08_phone_390(self):
        self.check({'width': 390, 'height': 844}, True)

    def test_TC_STORY_034_08_phone_430(self):
        self.check({'width': 430, 'height': 932}, True)

    def test_TC_STORY_034_08_phone_landscape_844x390(self):
        self.check({'width': 844, 'height': 390}, True)


if __name__ == '__main__':
    unittest.main()
