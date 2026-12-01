"""Synthetic stand-in for the platform family-tree write API (STORY-024 stage B) for editor tests.

GET /v1/family-tree/source and PUT /v1/family-tree/people/{id} follow api/src/familyTree/routes.ts and writeStore.ts
of platform: the same reference write model (scripts/write_model.py, shared fixture write-cases.json), 401 without a
Bearer token, 403 for a token without editor rights, 409 version_conflict, 400 {error: 'validation', code}.
Only synthetic data; nothing leaves 127.0.0.1.
"""
import copy
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import family_store
import firestore_model as model
import write_model
from editor_validation import ValidationError

EDITOR = 'Bearer synthetic-editor-token'
VIEWER = 'Bearer synthetic-viewer-token'
PREFIX = '/v1/family-tree'


class MockPlatform:
    def __init__(self, documents, schema, enabled=True):
        self.documents = copy.deepcopy(documents)
        self.schema = schema
        self.enabled = enabled
        self.requests = []  # (method, path, headers, body) of every request
        # Faults for the editor tests: after a saved PUT GET /source answers 503 / the PUT is applied but the
        # connection drops or the body is not JSON / every request is redirected to another address.
        self.fail_source_after_put = self.drop_put = self.bad_put_body = self.short_put_body = False
        self.redirect_to = None
        self.saved = False
        self.lock = threading.Lock()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def answer(self, code, value):
                raw = json.dumps(value, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def route(self, method):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0)) if method == 'PUT' else b''
                owner.requests.append((method, self.path, dict(self.headers), body))
                if owner.redirect_to:
                    self.send_response(302)
                    self.send_header('Location', owner.redirect_to + self.path)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                if not owner.enabled or not self.path.startswith(PREFIX):
                    return self.answer(404, {'error': 'not_found'})
                if self.headers.get('Origin'):
                    return self.answer(403, {'error': 'origin_not_allowed'})
                auth = self.headers.get('Authorization')
                if auth not in (EDITOR, VIEWER):
                    return self.answer(401, {'error': 'unauthorized'})
                if auth != EDITOR:
                    return self.answer(403, {'error': 'forbidden'})
                path = self.path[len(PREFIX):]
                with owner.lock:
                    if method == 'GET' and path == '/source':
                        if owner.fail_source_after_put and owner.saved:
                            return self.answer(503, {'error': 'unavailable'})
                        return self.answer(200, owner.source())
                    if method == 'PUT' and path.startswith('/people/'):
                        try:
                            request = json.loads(body)
                        except ValueError:
                            return self.answer(400, {'error': 'validation', 'code': 'request_invalid'})
                        if not isinstance(request, dict) or (request.get('person') or {}).get('id') != path[len('/people/'):]:
                            return self.answer(400, {'error': 'validation', 'code': 'request_invalid'})
                        try:
                            result = write_model.apply(owner.documents, request, owner.schema)
                        except ValidationError as error:
                            if error.code == 'version_conflict':
                                return self.answer(409, {'error': 'version_conflict', 'code': error.code})
                            return self.answer(400, {'error': 'validation', 'code': error.code})
                        owner.documents.update(result.pop('documents'))
                        owner.saved = True
                        if owner.drop_put:
                            self.close_connection = True
                            return
                        if owner.short_put_body:  # Content-Length promises more than is sent: IncompleteRead
                            self.send_response(200)
                            self.send_header('Content-Length', '100')
                            self.end_headers()
                            self.wfile.write(b'{"personId"')
                            self.close_connection = True
                            return
                        if owner.bad_put_body:
                            self.send_response(200)
                            self.send_header('Content-Length', '3')
                            self.end_headers()
                            self.wfile.write(b'ok!')
                            return
                        return self.answer(200, {**result, 'documentsVersion': model.documents_version(owner.documents)})
                return self.answer(404, {'error': 'not_found'})

            def do_GET(self):
                self.route('GET')

            def do_PUT(self):
                self.route('PUT')

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def source(self):
        data = model.polish_data(self.documents)
        translations = {}
        for lang in family_store.TRANSLATED:
            people = {}
            for person in data['people']:
                entry = model.translation_entry(self.documents, person['id'], lang)
                if entry:
                    people[person['id']] = entry
            translations[lang] = {'language': lang, 'people': people, 'issues': {}}
        return {'schema': 'familyTree/source@1', 'data': data, 'translations': translations,
                'documentsVersion': model.documents_version(self.documents)}

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def project_documents(root):
    """The Firestore documents of a synthetic project, as family:sync would write them."""
    data = family_store.load_data(root)
    return model.to_documents(data, family_store.load_translations(root, data), family_store.load_review(root))
