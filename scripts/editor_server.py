"""Local-only editor (127.0.0.1); records and portraits are saved in Data/.

After the switch of the source of truth to Firestore (STORY-011) the editor saves through the platform API instead
(STORY-024, stage C, scripts/platform_proxy.py): the browser signs in with Google on http://localhost, this server
forwards GET /source and PUT /people/{id} with the user's ID token. Data/ and review.json are not written then;
portraits cannot be changed until STORY-023. Without a flag (or with an open checkout) nothing changes: Data/.
"""
import argparse
import base64
from datetime import datetime
from functools import partial
import hashlib
import hmac
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import posixpath
import secrets
import shutil
import threading
from urllib.parse import unquote, urlparse
import webbrowser
from zoneinfo import ZoneInfo
from PIL import Image
import family_store
from family_store import FIELDS
from build_html import build_payload, compact, payload_files, write_payload
from genealogy_layout import served_layout_code
from tree_json import JSON_FILES, language_payloads, translation_digest
import person_change
from person_change import Conflict, PHOTO_UNSUPPORTED
from editor_validation import ValidationError, validate_document
import write_model
import platform_proxy
from platform_proxy import PlatformError

MAX_BODY = 38 * 1024 * 1024


def editor_payload(root, *args, **kwargs):
    """build_payload + layoutCode: the digest of the layout code that computed nodes/edges (scripts/genealogy_layout).
    web/app.js reuses that layout instead of recomputing it (1.7 s Chrome, 4+ s WebKit for 133 people) only when
    layoutCode is set; the published site never receives it and always computes the layout itself."""
    code = served_layout_code(root)  # before the layout runs: a change meanwhile makes the next request rebuild
    payload = build_payload(root, *args, **kwargs)
    payload['layoutCode'] = code
    return payload


class EditorHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, directory=None, **kwargs):
        self.root = Path(directory)
        super().__init__(*args, directory=directory, **kwargs)

    def json_response(self, code, value):
        raw = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass  # The browser may close after a successfully committed save.

    def allowed_origin(self):
        host = self.headers.get('Host', '')
        if host not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}:
            return False
        origin = self.headers.get('Origin')
        return origin is None or origin in {f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'}

    def current_payload(self):
        """Rebuild when Data/Information or the layout code (web/family-layout.js, line-routing, card-metrics) was
        changed while the server runs: the browser reuses the server layout only for the code it loads."""
        data = family_store.load_data(self.root)
        translations = family_store.load_translations(self.root, data)
        payload = self.server.payload
        if (hashlib.sha256(family_store.dumps(data).encode()).hexdigest() != payload['sourceSha256']
                or translation_digest(translations) != payload['translationSha256']
                or payload.get('layoutCode') != served_layout_code(self.root)):
            payload = self.server.payload = editor_payload(self.root, data, translations=translations)
            write_payload(self.root, payload, snapshots=False)
        return payload

    def send_bytes(self, raw, content_type):
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.allowed_origin():
            return self.json_response(403, {'error': 'Niedozwolone źródło żądania.'})
        path = posixpath.normpath(unquote(urlparse(self.path).path))
        if path == '/api/state':
            with self.server.edit_lock:
                result = {'state': self.current_payload(), 'token': self.server.edit_token,
                          'editLocked': family_store.local_writes_lock(self.root)}
            mode = platform_proxy.firestore_mode(self.root)
            if mode:  # Firestore is the source of truth: the copy in Data/ is shown read-only until the user signs in
                result['platform'] = platform_proxy.public_config(mode, self.server.server_port)
                if 'config' in mode and result['editLocked']:
                    result['editLocked'] = {**result['editLocked'], 'message': platform_proxy.SIGN_IN}
            return self.json_response(200, result)
        if path == '/api/platform/source':
            if not hmac.compare_digest(self.headers.get('X-Editor-Token', ''), self.server.edit_token):
                return self.json_response(403, {'error': 'Odśwież stronę, aby ponownie połączyć edytor.'})
            try:
                config = self.platform_config()
                return self.json_response(200, {'state': self.platform_state(config)})
            except PlatformError as error:  # loading, not saving: messages without «Nic nie zapisano»
                error = platform_proxy.for_reading(error)
                return self.json_response(error.status, {'error': error.message, 'code': error.code})
            except Exception:  # e.g. a damaged review.json: an answer, not a broken connection
                return self.json_response(503, {'error': platform_proxy.SOURCE_FAILED, 'code': 'source_failed'})
        if path.lstrip('/') in JSON_FILES:
            # The same snapshot files the site serves, generated from memory: Data/ is the only store.
            with self.server.edit_lock:
                payload = self.current_payload()
            name = path.lstrip('/')
            value = ({k: v for k, v in payload.items() if k != 'translations'} if name == 'data/tree.json'
                     else language_payloads(payload)[name.removeprefix('data/tree.').removesuffix('.json')])
            return self.send_bytes((compact(value) + '\n').encode(), 'application/json; charset=utf-8')
        if path.startswith('/photos/'):
            self.path = '/' + (family_store.PHOTOS / path.removeprefix('/photos/')).as_posix()
        elif path.lower().startswith('/data/') or '/.' in path:
            # Records, backups and source documents are not browsed; photos go through /photos/.
            return self.json_response(404, {'error': 'Nie znaleziono.'})
        super().do_GET()

    def do_POST(self):
        if urlparse(self.path).path != '/api/person':
            return self.json_response(404, {'error': 'Nie znaleziono.'})
        if not self.allowed_origin() or not hmac.compare_digest(self.headers.get('X-Editor-Token', ''), self.server.edit_token):
            return self.json_response(403, {'error': 'Odśwież stronę, aby ponownie połączyć edytor.'})
        mode = platform_proxy.firestore_mode(self.root)
        if mode and 'config' in mode:
            return self.platform_save()
        lock = family_store.local_writes_lock(self.root)
        if lock:  # before parsing the request or reading any file: nothing in Data/ may change (STORY-011)
            try:  # drain the body so the browser receives the 423 instead of a connection reset
                length = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                length = -1
            if 0 < length <= MAX_BODY:
                self.rfile.read(length)
            elif length:
                self.close_connection = True
            return self.json_response(423, {'error': lock['message'], 'editLocked': lock})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY:
                raise ValueError('Za duży plik. Maksymalny rozmiar zdjęcia: 25 MB.')
            request = json.loads(self.rfile.read(length))
            with self.server.edit_lock:
                payload = self.save_person(request)
            return self.json_response(200, {'state': payload})
        except family_store.LocalWritesLocked as error:
            return self.json_response(423, {'error': str(error), 'editLocked': family_store.local_writes_lock(self.root)})
        except Conflict as error:
            return self.json_response(409, {'error': str(error)})
        except (ValueError, KeyError, TypeError) as error:
            return self.json_response(400, {'error': str(error)})
        except Exception:
            return self.json_response(500, {'error': 'Nie udało się zapisać zmian. Oryginalne dane zachowano; spróbuj ponownie.'})

    def platform_config(self):
        """The platform config while Firestore is the source of truth; the token never leaves localhost otherwise."""
        mode = platform_proxy.firestore_mode(self.root)
        if not mode:
            raise PlatformError(404, 'Nie znaleziono.')
        if 'error' in mode:
            raise PlatformError(503, mode['error'], 'config')
        if self.headers.get('Host') != f'localhost:{self.server.server_port}':
            raise PlatformError(403, platform_proxy.LOCALHOST_ONLY, 'localhost_only')
        return mode['config']

    def platform_state(self, config):
        """The viewer payload from the records in Firestore; open questions and portraits stay local (Q1, Q8)."""
        data, translations, version = platform_proxy.source(config, self.headers.get('Authorization'))
        try:
            local = family_store.load_translations(self.root, family_store.load_data(self.root))
        except (OSError, ValueError, KeyError):
            local = {}
        for lang, overlay in translations.items():  # translated questions live with review.json, not in the API answer
            if not overlay['issues']:
                overlay['issues'] = local.get(lang, {}).get('issues', {})
        try:
            payload = build_payload(self.root, data, translations=translations, missing_photos=True, layout=False)
        except (AssertionError, KeyError, TypeError, ValueError, OSError):
            raise PlatformError(503, platform_proxy.UNAVAILABLE, 'source_invalid') from None
        payload['source'] = {'kind': 'firestore', 'project': config['projectId'], 'documentsVersion': version}
        return payload

    def platform_save(self):
        """POST /api/person while Firestore is the source of truth: checked like the API does, then PUT /people/{id}."""
        try:
            try:
                length = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                length = -1
            if not 0 < length <= MAX_BODY:
                self.close_connection = True
                raise PlatformError(400, 'Nieprawidłowe żądanie zapisu.', 'request_invalid')
            try:
                request = json.loads(self.rfile.read(length))
                pid = request['person']['id']
                if not isinstance(pid, str):
                    raise TypeError
            except (ValueError, KeyError, TypeError):
                raise PlatformError(400, 'Nieprawidłowe żądanie zapisu.', 'request_invalid') from None
            config = self.platform_config()  # after the body was read, so the browser receives the answer
            if request.get('photo') or request.get('removePhoto'):  # Q1: portraits wait for Cloud Storage (STORY-023)
                raise PlatformError(400, PHOTO_UNSUPPORTED, 'photo_unsupported')
            authorization = self.headers.get('Authorization')
            body = platform_proxy.api_request(request)
            try:  # the shape the API requires (every base present), checked as the API does
                write_model.check_request(body)
            except ValidationError as error:
                raise PlatformError(400, str(error), error.code) from None
            data, translations, _ = platform_proxy.source(config, authorization)
            schema = family_store.read_json(family_store.schema_path(self.root))
            try:  # records that break the schema are a fault of the source, not of the request
                validate_document(data, schema)
            except (ValidationError, KeyError, TypeError, AttributeError):
                raise PlatformError(503, platform_proxy.UNAVAILABLE, 'source_invalid') from None
            try:  # the same reference model as the API (shared fixture write-cases): Polish messages, nothing sent
                person_change.apply_change(data, translations, body, schema, photos=False)
            except Conflict:
                raise PlatformError(409, platform_proxy.CONFLICT, 'version_conflict') from None
            except ValidationError as error:
                raise PlatformError(400, str(error), error.code) from None
            except (KeyError, TypeError, AttributeError):
                raise PlatformError(400, 'Nieprawidłowe żądanie zapisu.', 'request_invalid') from None
            platform_proxy.save(config, authorization, pid, body)
            try:
                state = self.platform_state(config)
            except Exception:  # the save is in the database: never report it as refused
                return self.json_response(200, {'saved': True, 'error': platform_proxy.SAVED_REFRESH,
                                                'code': 'saved_refresh_failed'})
            return self.json_response(200, {'state': state})
        except PlatformError as error:
            return self.json_response(error.status, {'error': error.message, 'code': error.code})
        except Exception:
            return self.json_response(500, {'error': platform_proxy.UNAVAILABLE})

    def save_person(self, request):
        family_store.assert_local_writes_allowed(self.root)
        data = family_store.load_data(self.root)
        translations = family_store.load_translations(self.root, data)
        review = family_store.load_review(self.root)
        upload = {}

        def store_photo(photo):  # decoded and checked here; written only after every other check passed
            raw = photo['dataUrl'].split(',', 1)[1]
            photo_bytes = base64.b64decode(raw, validate=True)
            if len(photo_bytes) > 25*1024*1024:
                raise ValueError('Maksymalny rozmiar zdjęcia: 25 MB.')
            try:
                with Image.open(BytesIO(photo_bytes)) as image:
                    if image.width*image.height > 65_000_000:
                        raise ValueError('Zdjęcie jest zbyt duże; wybierz wersję do 65 megapikseli.')
                    ext = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp', 'GIF': 'gif'}.get(image.format)
                    image.verify()
            except (OSError, SyntaxError):
                raise ValueError('Nieprawidłowy plik zdjęcia.')
            if not ext:
                raise ValueError('Wybierz zdjęcie JPG, PNG, WebP lub GIF.')
            upload['bytes'] = photo_bytes
            upload['path'] = f'photos/{pid}_{hashlib.sha256(photo_bytes).hexdigest()[:12]}.{ext}'
            return upload['path']

        pid = request['person']['id']
        schema = family_store.read_json(family_store.schema_path(self.root))
        data, translations, person, original = person_change.apply_change(data, translations, request, schema, store_photo)
        photo_bytes, new_photo = upload.get('bytes'), upload.get('path')
        if person['photo'] and not photo_bytes and not family_store.photo_file(self.root, person['photo']).is_file():
            raise ValueError('Nie znaleziono pliku zdjęcia.')
        now = datetime.now(ZoneInfo('Europe/Warsaw'))
        review.setdefault('editorHistory', []).append({'personId': pid, 'savedAt': now.isoformat(),
            'changedFields': person_change.changed_fields(person, original),
            'photo': person.get('photo'), 'source': 'Ręczna edycja zatwierdzona przyciskiem Zapisz.'})
        for key in ('renderStatus', 'summary', 'htmlStatus'):  # a minimal review.json may lack the render log
            if not isinstance(review.get(key), dict):
                review[key] = {}
        review['renderStatus']['dataChangedSinceRender'] = True
        review['renderStatus']['status'] = 'PDF wymaga odświeżenia po ręcznej edycji danych.'
        review['renderStatus']['pendingPersonIds'] = sorted(set(review['renderStatus'].get('pendingPersonIds', [])) | {pid})
        review['missingParents'] = [{'personId': p['id'], 'MommyMissing': p['Mommy'] is None, 'DaddyMissing': p['Daddy'] is None}
                                   for p in data['people'] if p['Mommy'] is None or p['Daddy'] is None]
        photo_target = family_store.photo_file(self.root, new_photo) if new_photo else None
        photo_existed = photo_target and photo_target.exists()
        try:
            if photo_target:
                photo_target.parent.mkdir(parents=True, exist_ok=True)
                photo_target.write_bytes(photo_bytes)
            try:
                payload = editor_payload(self.root, data, review, translations)
            except AssertionError:
                raise ValueError('Powiązania wskazują sprzeczne pokolenia. Sprawdź rodziców, rodzeństwo i małżeństwa.')
            review['disconnectedPeople'] = payload['disconnectedPeople']
            review['summary']['allPeopleConnectedToRoot'] = not payload['disconnectedPeople']
            review['htmlStatus'].update(status='aktualny', sourceSha256=payload['sourceSha256'],
                portraitCount=len(payload['thumbnails']), updatedOn=now.date().isoformat())
            self.backup(now)
            files = {family_store.information_path(self.root, lang): family_store.dumps(document)
                     for lang, document in family_store.information_documents(data, translations).items()}
            files[family_store.review_path(self.root)] = family_store.dumps(review)
            files.update(payload_files(self.root, payload, snapshots=False))
            family_store.atomic_write(files)  # all files or none
            self.server.payload = payload
            return payload
        except Exception:
            if photo_target and not photo_existed:
                photo_target.unlink(missing_ok=True)
            raise

    def backup(self, now):
        target = self.root/family_store.BACKUPS/'editor'/now.strftime('%Y%m%d-%H%M%S-%f')
        target.mkdir(parents=True)
        for source in [*(family_store.information_path(self.root, lang) for lang in family_store.LANGUAGES),
                       family_store.review_path(self.root)]:
            if source.exists():
                shutil.copy2(source, target/source.name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    from init_example import initialize_example
    if initialize_example(args.root):
        print('Utworzono syntetyczne dane demonstracyjne w lokalnych plikach.', flush=True)
    handler = partial(EditorHandler, directory=str(args.root.resolve()))
    server = ThreadingHTTPServer(('127.0.0.1', args.port), handler)
    server.edit_lock = threading.Lock()
    server.edit_token = secrets.token_urlsafe(32)
    server.payload = editor_payload(args.root)
    write_payload(args.root, server.payload, snapshots=False)
    url = f'http://127.0.0.1:{server.server_port}/'
    lock = family_store.local_writes_lock(args.root)
    mode = platform_proxy.firestore_mode(args.root)
    if mode and 'config' in mode:  # Google sign-in works only on localhost (authorized domain of Firebase Auth)
        url = f'http://localhost:{server.server_port}/'
    print(f'Edytor drzewa: {url}', flush=True)
    if mode and 'config' in mode:
        print(f"Źródło danych: Firestore ({mode['config']['projectId']}). Zaloguj się kontem Google w przeglądarce; "
              'zmiany zapisują się przez API platformy, Data/ i review.json nie są zmieniane. Zdjęcia — po STORY-023.', flush=True)
    elif mode:
        print('UWAGA: ' + mode['error'] + ' (scripts/source_of_truth.py --status)', flush=True)
    elif lock:
        print('UWAGA: ' + lock['message'] + ' Edytor działa tylko do odczytu (scripts/source_of_truth.py --status).', flush=True)
    else:
        print('Zmiany zapisują się w Data/Information, zdjęcia w Data/Photos. Zatrzymanie: Ctrl+C.', flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
