"""Contract of family stories (STORY-029, TC-STORY-029-01).

Data/Information/family-tree-story.schema.json describes the story document, the write request, the API view, the
account-to-card link and the export (familyTree/stories-export@1). The platform API checks write requests with its own
parseStoryWrite (api/src/familyTree/stories/model.ts), not with this schema; Ajv validates the schema only in the
platform tests (exports of what the API stored, the shared cases), and platform tests/family-stories.test.ts compares its
copies of the schema, tests/fixtures/stories/examples.json and story-cases.json with this repository. Fixtures are synthetic: names and person IDs of
tests/fixtures/firestore/expected-bundle.json, invented texts.

The optional local check compares the names and texts of the fixtures with the private Data/Information records
(outside Git; skipped when they are absent, e.g. in CI) and prints only the number of matches.
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from editor_validation import ValidationError, validate_schema  # noqa: E402

SCHEMA = json.loads((ROOT / 'Data/Information/family-tree-story.schema.json').read_text(encoding='utf-8'))
FIXTURES = ROOT / 'tests/fixtures/stories'
EXAMPLES = json.loads((FIXTURES / 'examples.json').read_text(encoding='utf-8'))
CASES = json.loads((FIXTURES / 'story-cases.json').read_text(encoding='utf-8'))
E2E = json.loads((FIXTURES / 'e2e.json').read_text(encoding='utf-8'))  # the stories of the browser tests (STORY-032)
BUNDLE = json.loads((ROOT / 'tests/fixtures/firestore/expected-bundle.json').read_text(encoding='utf-8'))
SERVER_OWNED = {'authorUid', 'updatedBy', 'createdAt', 'updatedAt', 'version', 'personIds', 'schema', 'treeId'}


def check(value, definition):
    validate_schema(value, SCHEMA, {'$ref': f'#/$defs/{definition}'}, definition)


def expand(value):
    if isinstance(value, dict):
        if set(value) == {'$repeat', 'count'}:
            return value['$repeat'] * value['count']
        return {key: expand(item) for key, item in value.items()}
    if isinstance(value, list):
        return [expand(item) for item in value]
    return value


class StorySchemaTest(unittest.TestCase):
    def test_schema_is_tracked_and_defines_every_contract(self):
        self.assertEqual(set(SCHEMA['$defs']) >= {'story', 'storyWrite', 'storyView', 'member', 'memberAudit', 'meView', 'selfLinkRequest', 'storiesExport'}, True)
        ignore = (ROOT / '.gitignore').read_text(encoding='utf-8')
        self.assertIn('!/Data/Information/family-tree-story.schema.json', ignore)

    def test_valid_examples_pass(self):
        for definition, values in EXAMPLES['valid'].items():
            for index, value in enumerate(values):
                with self.subTest(definition=definition, index=index):
                    check(value, definition)

    def test_invalid_examples_fail_naming_the_field(self):
        self.assertGreaterEqual(len(EXAMPLES['invalid']), 15)
        for case in EXAMPLES['invalid']:
            with self.subTest(case=case['name']):
                with self.assertRaises(ValidationError) as raised:
                    check(case['value'], case['def'])
                self.assertIn(case['field'], str(raised.exception))

    def test_lengths_are_code_points(self):
        story = json.loads(json.dumps(EXAMPLES['valid']['story'][0]))
        story['title'] = '\U0001D11E' * 200  # 200 code points, 400 UTF-16 units
        check(story, 'story')
        story['title'] += 'a'
        with self.assertRaises(ValidationError):
            check(story, 'story')

    def test_shared_write_cases_match_the_schema(self):
        names = [case['name'] for case in CASES['cases']]
        self.assertEqual(len(names), len(set(names)))
        for case in CASES['cases']:
            request = {key: value for key, value in expand(case['request']).items() if key not in SERVER_OWNED}
            request['id'] = 'synthStory0000000099'
            with self.subTest(case=case['name']):
                if case['schemaValid']:
                    check(request, 'storyWrite')
                else:
                    with self.assertRaises(ValidationError):
                        check(request, 'storyWrite')
                self.assertEqual(case['status'] in (200, 201), case['code'] is None)

    def test_photos_of_a_story_follow_the_contract(self):
        """STORY-034: the reference of a stored photo ($defs/photoRef) and the list of a write request ($defs/photoWrite)."""
        ref = {'fileId': 'AbCdEfGhIjKlMnOpQrSt', 'contentType': 'image/jpeg', 'size': 26214400, 'width': 4032, 'height': 3024,
               'sha256': 'a' * 64, 'convertedFrom': 'heic', 'thumb': {'size': 30000, 'width': 480, 'height': 360, 'sha256': 'b' * 64}}
        check(ref, 'photoRef')
        story = json.loads(json.dumps(EXAMPLES['valid']['story'][0]))
        story['photos'] = [ref, {**ref, 'fileId': 'BbCdEfGhIjKlMnOpQrSt', 'contentType': 'image/webp'}, {**ref, 'fileId': 'CbCdEfGhIjKlMnOpQrSt', 'contentType': 'image/png'}]
        check(story, 'story')
        bad = [({**ref, 'size': 26214401}, 'size'), ({**ref, 'size': 0}, 'size'), ({**ref, 'contentType': 'image/gif'}, 'contentType'),
               ({**ref, 'contentType': 'image/heic'}, 'contentType'), ({**ref, 'fileId': 'short'}, 'fileId'), ({**ref, 'sha256': 'A' * 64}, 'sha256'),
               ({**ref, 'convertedFrom': 'png'}, 'convertedFrom'), ({**ref, 'url': 'https://x.test/?token=1'}, 'url'),
               ({key: value for key, value in ref.items() if key != 'thumb'}, 'thumb'), ({**ref, 'thumb': {**ref['thumb'], 'url': 'x'}}, 'url')]
        for value, field in bad:
            with self.subTest(field=field, value=json.dumps(value)[:60]):
                with self.assertRaises(ValidationError) as raised:
                    check(value, 'photoRef')
                self.assertIn(field, str(raised.exception))
        story['photos'] = [{**ref, 'fileId': f'{letter}bCdEfGhIjKlMnOpQrSt'} for letter in 'ABCD']  # a fourth photo
        with self.assertRaises(ValidationError):
            check(story, 'story')
        write = {'id': 'synthStory0000000099', 'title': 'T', 'language': 'pl', 'body': [{'type': 'text', 'text': 'x'}],
                 'participants': [{'personId': 'person_0003', 'via': ['plus']}]}
        check(write, 'storyWrite')  # no photos: the stored ones stay
        check({**write, 'photos': []}, 'storyWrite')
        check({**write, 'photos': [{'fileId': 'AbCdEfGhIjKlMnOpQrSt'}, {'fileId': 'BbCdEfGhIjKlMnOpQrSt'}, {'fileId': 'CbCdEfGhIjKlMnOpQrSt'}]}, 'storyWrite')
        for photos in ([{'fileId': f'{letter}bCdEfGhIjKlMnOpQrSt'} for letter in 'ABCD'],  # a fourth
                       [{'fileId': 'AbCdEfGhIjKlMnOpQrSt'}, {'fileId': 'AbCdEfGhIjKlMnOpQrSt'}],  # a repeat
                       [{'fileId': 'AbCdEfGhIjKlMnOpQrSt', 'size': 5}], [{'fileId': 'nope'}], ['AbCdEfGhIjKlMnOpQrSt']):
            with self.subTest(photos=json.dumps(photos)[:50]):
                with self.assertRaises(ValidationError):
                    check({**write, 'photos': photos}, 'storyWrite')

    def test_fixture_people_exist_in_the_synthetic_tree_and_names_match(self):
        root = BUNDLE['root']
        order = set(BUNDLE['documents'][root]['personOrder'])
        cards = BUNDLE['documents'][root + '/cards/pl']['people']
        for story in EXAMPLES['valid']['story'] + [s for e in EXAMPLES['valid']['storiesExport'] for s in e['stories'].values()]:
            for item in story['participants'] + [s for s in story['body'] if s['type'] == 'mention']:
                self.assertIn(item['personId'], order)
                card = cards[item['personId']]
                self.assertEqual(item['savedName'], ' '.join(filter(None, [card.get('firstName'), card.get('lastName')])))

    def test_browser_test_stories_follow_the_contract(self):
        """tests/fixtures/stories/e2e.json (STORY-032): stored stories of the contract with the invariants of the server
        (personIds = participants, every mention is a participant with via 'mention'); people of the synthetic tree,
        except person_0099 — the removed person on purpose; saved names as on the cards."""
        root = BUNDLE['root']
        order = set(BUNDLE['documents'][root]['personOrder'])
        cards = BUNDLE['documents'][root + '/cards/pl']['people']
        ids = [story['id'] for story in E2E['stories']]
        self.assertEqual(len(ids), len(set(ids)))
        for story in E2E['stories']:
            with self.subTest(story=story['id']):
                check(story, 'story')
                self.assertEqual(story['personIds'], [p['personId'] for p in story['participants']])
                mentioned = {s['personId'] for s in story['body'] if s['type'] == 'mention'}
                for participant in story['participants']:
                    self.assertEqual('mention' in participant['via'], participant['personId'] in mentioned)
                self.assertLessEqual(mentioned, set(story['personIds']))
                for item in story['participants'] + [s for s in story['body'] if s['type'] == 'mention']:
                    if item['personId'] == 'person_0099':
                        self.assertNotIn('person_0099', order)
                        continue
                    self.assertIn(item['personId'], order)
                    card = cards[item['personId']]
                    self.assertEqual(item['savedName'], ' '.join(filter(None, [card.get('firstName'), card.get('lastName')])))

    def test_texts_are_stored_as_given(self):  # the contract has no sanitising pattern on texts
        story = json.loads(json.dumps(EXAMPLES['valid']['story'][0]))
        story['title'] = '<script>alert(1)</script>'
        story['body'][0]['text'] = '<img src=x onerror=alert(1)> javascript:alert(1) &lt;b&gt;\n'
        check(story, 'story')


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


@unittest.skipUnless((ROOT / 'Data/Information/family-tree.pl.json').exists(), 'private Data/Information is absent')
class NoRealPeopleInFixturesTest(unittest.TestCase):
    """TC-STORY-029-01, step 3: local only; reports the number of matches, never the matched values."""

    def test_no_real_names_in_story_schema_fixtures_and_tests(self):
        data = json.loads((ROOT / 'Data/Information/family-tree.pl.json').read_text(encoding='utf-8'))
        people = data.get('people', [])
        names = set()
        for person in people if isinstance(people, list) else people.values():
            first, last = (person.get('firstName') or '').strip(), (person.get('lastName') or '').strip()
            if first and last:
                names.add(f'{first} {last}'.lower())
        texts = [(ROOT / 'Data/Information/family-tree-story.schema.json').read_text(encoding='utf-8'),
                 Path(__file__).read_text(encoding='utf-8')]
        for path in FIXTURES.glob('*.json'):
            texts.extend(_strings(json.loads(path.read_text(encoding='utf-8'))))
        haystack = '\n'.join(texts).lower()
        matches = sum(1 for name in names if re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', haystack))
        print(f'TC-STORY-029-01 step 3: matches with real people: {matches}')
        self.assertEqual(matches, 0)


if __name__ == '__main__':
    unittest.main(verbosity=1)
