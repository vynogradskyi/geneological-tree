"""STORY-024 stage C: the local editor saves through the platform API after the switch to Firestore.

A synthetic project (tests/fixtures/e2e) with the source-of-truth flag and Data/Project/platform-web.json talks to
tests/platform_mock.py (the reference write model behind the API routes). Checks: sign-in config, proxy with the
user's token, Data/ and review.json untouched, conflicts, validation messages, photos refused, translations, and the
unchanged Data/ mode without the flag or without the config.
"""
import copy
from functools import partial
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import family_store
from family_store import FIELDS
import firestore_model as model
import platform_proxy
from build_html import build_payload
from editor_server import EditorHandler, editor_payload
from platform_mock import EDITOR, VIEWER, MockPlatform, project_documents

PERSON = 'person_0003'
EDIT_TOKEN = 'synthetic-edit-token'
FLAG = {'source': 'firestore', 'project': 'demo-platform', 'path': 'apps/familyTree/trees/main',
        'switchedAt': '2026-12-01T00:00:00+00:00', 'report': 'synthetic-verify.json'}


def make_project(target):
    shutil.copytree(ROOT / 'tests/fixtures/e2e/Data', target / 'Data')
    shutil.copyfile(family_store.schema_path(ROOT), family_store.schema_path(target))
    (target / family_store.PHOTOS).mkdir()
    from PIL import Image
    for person in family_store.load_data(target)['people']:
        if person['photo']:
            Image.new('RGB', (30, 40), '#6e8a74').save(family_store.photo_file(target, person['photo']))
    (target / 'web').mkdir()


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in (root / 'Data').rglob('*') if p.is_file()}


class Quiet(EditorHandler):
    def log_message(self, *args):
        pass


class EditorPlatformTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='editor-platform-')
        self.root = Path(self.temp.name)
        make_project(self.root)
        self.schema = family_store.read_json(family_store.schema_path(self.root))
        self.platform = MockPlatform(project_documents(self.root), self.schema)
        family_store.source_of_truth_path(self.root).write_text(json.dumps(FLAG))
        self.write_config()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Quiet, directory=str(self.root)))
        self.server.edit_lock = threading.Lock()
        self.server.edit_token = EDIT_TOKEN
        self.server.payload = build_payload(self.root)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_port
        self.before = snapshot(self.root)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.platform.close()
        self.temp.cleanup()

    def write_config(self, **changes):
        config = {'apiKey': 'synthetic-api-key', 'authDomain': 'demo-platform.firebaseapp.com',
                  'projectId': 'demo-platform', 'appId': 'synthetic-app', 'apiBase': self.platform.url, **changes}
        platform_proxy.config_path(self.root).write_text(json.dumps(config))

    def call(self, path, body=None, auth=EDITOR, host='localhost', token=EDIT_TOKEN):
        headers = {'Host': f'{host}:{self.port}', 'X-Editor-Token': token}
        if auth:
            headers['Authorization'] = auth
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}{path}', data=data, headers=headers,
                                         method='POST' if body is not None else 'GET')
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def request(self, pid=PERSON, source=None):
        status, answer = self.call('/api/platform/source') if source is None else (200, {'state': source})
        self.assertEqual(status, 200, answer)
        data = answer['state']['data']
        person = copy.deepcopy(next(p for p in data['people'] if p['id'] == pid))
        marriages = [copy.deepcopy(r) for r in data['relationships'] if pid in r['personIds']]
        return {'person': person, 'basePerson': copy.deepcopy(person), 'baseMarriages': marriages,
                'marriages': copy.deepcopy(marriages), 'photo': None, 'removePhoto': False,
                'translation': None, 'baseTranslation': None}

    def puts(self):
        return [r for r in self.platform.requests if r[0] == 'PUT']

    def assert_data_unchanged(self):
        self.assertEqual(snapshot(self.root), self.before, 'Data/ (review.json included) is unchanged byte for byte')
        self.assertFalse((self.root / family_store.BACKUPS).exists(), 'No editor backup in the Firestore mode')

    def test_state_offers_sign_in_without_api_address(self):
        status, answer = self.call('/api/state', auth=None)
        self.assertEqual(status, 200)
        platform = answer['platform']
        self.assertEqual(platform['firebase'], {'apiKey': 'synthetic-api-key', 'authDomain': 'demo-platform.firebaseapp.com',
                                                'projectId': 'demo-platform', 'appId': 'synthetic-app'})
        self.assertEqual(platform['loginUrl'], f'http://localhost:{self.port}/')
        self.assertNotIn('apiBase', json.dumps(platform), 'The browser never calls the API directly')
        self.assertEqual(answer['editLocked']['message'], platform_proxy.SIGN_IN)
        self.assertEqual(self.platform.requests, [], 'Nothing reaches the API before the sign-in')

    def test_source_requires_localhost_editor_token_and_rights(self):  # TC-STORY-024-02 (no sign-in, viewer)
        self.assertEqual(self.call('/api/platform/source', token='wrong')[0], 403)
        status, answer = self.call('/api/platform/source', host='127.0.0.1')
        self.assertEqual((status, answer['code']), (403, 'localhost_only'))
        status, answer = self.call('/api/platform/source', auth=None)
        self.assertEqual((status, answer['error']), (401, platform_proxy.LOAD_UNAUTHORIZED))
        for message in (platform_proxy.LOAD_UNAUTHORIZED, platform_proxy.LOAD_FORBIDDEN, platform_proxy.LOAD_DISABLED,
                        platform_proxy.LOAD_NETWORK, platform_proxy.LOAD_UNAVAILABLE):
            self.assertNotIn('Nic nie zapisano', message)
        self.assertEqual(platform_proxy.for_reading(platform_proxy.PlatformError(502, platform_proxy.NETWORK, 'network')).message,
                         platform_proxy.LOAD_NETWORK)
        status, answer = self.call('/api/platform/source', auth=VIEWER)
        self.assertEqual((status, answer['error']), (403, platform_proxy.LOAD_FORBIDDEN), 'Loading is not «Nic nie zapisano»')
        status, answer = self.call('/api/platform/source')
        self.assertEqual(status, 200)
        state = answer['state']
        self.assertEqual(state['source']['kind'], 'firestore')
        self.assertEqual(state['source']['documentsVersion'], model.documents_version(self.platform.documents))
        self.assertEqual(len(state['data']['people']), len(family_store.load_data(self.root)['people']))
        self.assertTrue(state['thumbnails'], 'Portraits come from the local Data/Photos')
        forwarded = [r for r in self.platform.requests if r[2].get('Authorization') == EDITOR]
        self.assertTrue(forwarded and all('Origin' not in r[2] for r in self.platform.requests),
                        'The token is forwarded as is, without a browser Origin')
        status, answer = self.call('/api/person', self.request(), auth=None)
        self.assertEqual(status, 401)
        status, answer = self.call('/api/person', self.request(), auth=VIEWER)
        self.assertEqual((status, answer['error']), (403, platform_proxy.FORBIDDEN))
        self.assertEqual(self.platform.requests[-1][2]['Authorization'], VIEWER, 'The API itself refuses the viewer')
        self.assertEqual(self.puts(), [])
        self.assert_data_unchanged()

    def test_source_state_skips_the_server_layout(self):
        from unittest.mock import patch
        import build_html
        with patch.object(build_html, 'create_layout', side_effect=AssertionError('layout in the Firestore state')) as layout:
            status, answer = self.call('/api/platform/source')
        self.assertEqual(status, 200, answer)
        self.assertEqual(layout.call_count, 0, 'The browser computes the layout; the server does not (≈8 s for 133 people)')
        self.assertNotIn('nodes', answer['state'])

    def test_save_goes_to_firestore_and_not_to_data(self):  # TC-STORY-024-01
        request = self.request()
        request['person']['notes'] = 'Syntetyczna notatka zapisana przez API.'
        request['person']['birthDate'], request['person']['birthYear'] = '1982-03-02', 1982
        status, answer = self.call('/api/person', request)
        self.assertEqual(status, 200, answer)
        saved = next(p for p in answer['state']['data']['people'] if p['id'] == PERSON)
        self.assertEqual((saved['notes'], saved['birthDate']), ('Syntetyczna notatka zapisana przez API.', '1982-03-02'))
        stored = next(p for p in model.polish_data(self.platform.documents)['people'] if p['id'] == PERSON)
        self.assertEqual(stored['birthDate'], '1982-03-02')
        self.assertEqual(len(self.puts()), 1)
        body = json.loads(self.puts()[0][3])
        self.assertEqual(set(body), {'person', 'basePerson', 'baseMarriages', 'marriages'}, 'No photo fields go to the API')
        self.assert_data_unchanged()

    def test_stale_form_gets_conflict_and_keeps_newer_save(self):  # TC-STORY-024-02 (two tabs)
        first, second = self.request(), self.request()
        first['person']['notes'] = 'Pierwsza karta.'
        self.assertEqual(self.call('/api/person', first)[0], 200)
        version = model.documents_version(self.platform.documents)
        second['person']['notes'] = 'Druga karta.'
        status, answer = self.call('/api/person', second)
        self.assertEqual((status, answer['error'], answer['code']), (409, platform_proxy.CONFLICT, 'version_conflict'))
        self.assertEqual(model.documents_version(self.platform.documents), version, 'The newer save stays')
        self.assertEqual(len(self.puts()), 1, 'The stale form is refused before it is sent')
        self.assert_data_unchanged()

    def test_conflict_detected_by_the_api_is_shown_the_same_way(self):
        self.assertEqual(platform_proxy.refusal(409, {'error': 'version_conflict', 'code': 'version_conflict'}).message,
                         platform_proxy.CONFLICT)
        error = platform_proxy.refusal(400, {'error': 'validation', 'code': 'cycle'})
        self.assertEqual((error.status, error.code, error.message), (400, 'cycle', platform_proxy.REJECTED.replace('{value}', 'cycle')))
        self.assertEqual(platform_proxy.refusal(400, {'code': '<b>'}).code, 'request_invalid')
        self.assertEqual(platform_proxy.refusal(503, {'error': 'unavailable'}).message, platform_proxy.UNAVAILABLE)

    def test_validation_messages_as_before(self):  # TC-STORY-024-03
        cases = []
        bad = self.request(); bad['person']['birthDate'], bad['person']['birthYear'] = '1980-02-30', 1980
        cases.append((bad, 'date_invalid', 'Nieprawidłowa data w kalendarzu.'))
        bad = self.request('person_0005'); bad['person']['Mommy'] = 'person_0001'
        cases.append((bad, 'cycle', 'Ta zmiana tworzy cykl: osoba nie może być własnym przodkiem.'))
        bad = self.request(); bad['person']['siblings'] = ['person_9999']
        cases.append((bad, 'unknown_reference', None))
        for request, code, message in cases:
            status, answer = self.call('/api/person', request)
            self.assertEqual((status, answer['code']), (400, code), answer)
            if message:
                self.assertEqual(answer['error'], message)
        status, answer = self.call('/api/person', dict(self.request(), removePhoto=True))
        self.assertEqual((status, answer['code']), (400, 'photo_unsupported'))
        self.assertEqual(self.puts(), [], 'Refused changes never reach the API')
        self.assertEqual(self.platform.documents, MockPlatform(project_documents(self.root), self.schema).documents)
        self.assert_data_unchanged()

    def test_translation_changes_only_the_overlay(self):  # TC-STORY-024-06
        state = self.call('/api/platform/source')[1]['state']
        request = self.request(source=state)
        request['baseTranslation'] = state['translations']['ru']['people'].get(PERSON)
        source = {key: request['basePerson'].get(key) for key in FIELDS}
        request['translation'] = {'language': 'ru', 'source': source, 'values': {'notes': 'Синтетический перевод.'}}
        before = copy.deepcopy(self.platform.documents)
        status, answer = self.call('/api/person', request)
        self.assertEqual(status, 200, answer)
        changed = {path for path in before if before[path] != self.platform.documents[path]}
        self.assertTrue(changed)
        self.assertLessEqual(changed, {model.cards_path('ru'), model.details_path(PERSON, 'ru')}, 'Only the RU overlay changes')
        self.assertEqual(answer['state']['translations']['ru']['people'][PERSON]['values']['notes'], 'Синтетический перевод.')
        self.assert_data_unchanged()

    def test_save_reported_as_saved_when_the_refresh_fails(self):
        self.platform.fail_source_after_put = True
        request = self.request()
        request['person']['notes'] = 'Zapisane mimo braku odświeżenia.'
        status, answer = self.call('/api/person', request)
        self.assertEqual((status, answer.get('saved'), answer['code'], answer['error']),
                         (200, True, 'saved_refresh_failed', platform_proxy.SAVED_REFRESH))
        stored = next(p for p in model.polish_data(self.platform.documents)['people'] if p['id'] == PERSON)
        self.assertEqual(stored['notes'], 'Zapisane mimo braku odświeżenia.')
        self.assert_data_unchanged()

    def test_broken_answer_after_the_put_is_an_unknown_outcome(self):
        for fault in ('drop_put', 'bad_put_body', 'short_put_body'):
            setattr(self.platform, fault, True)
            request = self.request()
            request['person']['notes'] = f'Syntetyczna zmiana {fault}.'
            status, answer = self.call('/api/person', request)
            self.assertEqual((status, answer['code'], answer['error']), (502, 'outcome_unknown', platform_proxy.OUTCOME_UNKNOWN), fault)
            setattr(self.platform, fault, False)
            stored = next(p for p in model.polish_data(self.platform.documents)['people'] if p['id'] == PERSON)
            self.assertEqual(stored['notes'], f'Syntetyczna zmiana {fault}.', 'The save did reach the database')
        self.assert_data_unchanged()

    def test_redirect_never_carries_the_token_away(self):
        other = MockPlatform({}, self.schema)
        try:
            self.platform.redirect_to = other.url
            status, answer = self.call('/api/platform/source')
            self.assertEqual((status, answer['code']), (503, 'redirect'))
            self.assertEqual(other.requests, [], 'The redirect target receives nothing')
        finally:
            other.close()

    def test_request_shape_and_source_faults(self):
        request = self.request()
        del request['baseMarriages']
        status, answer = self.call('/api/person', request)
        self.assertEqual((status, answer['code']), (400, 'request_invalid'))
        self.assertEqual(self.puts(), [])
        self.assertEqual(platform_proxy.refusal(403, {'error': '<script>'}).code, 'forbidden')
        family_store.review_path(self.root).write_text('{broken')
        self.before = snapshot(self.root)
        status, answer = self.call('/api/platform/source')
        self.assertEqual(status, 503)
        self.assertIn(answer['code'], ('source_invalid', 'source_failed'))
        self.assert_data_unchanged()

    def test_api_disabled_or_unreachable(self):
        self.platform.enabled = False
        status, answer = self.call('/api/platform/source')
        self.assertEqual((status, answer['error']), (503, platform_proxy.LOAD_DISABLED))
        status, answer = self.call('/api/person', self.request(source=build_payload(self.root)))
        self.assertEqual((status, answer['error']), (503, platform_proxy.DISABLED))
        self.write_config(apiBase='http://127.0.0.1:9')  # nothing listens there
        self.before = snapshot(self.root)
        status, answer = self.call('/api/person', self.request(source=build_payload(self.root)))
        self.assertEqual((status, answer['error']), (502, platform_proxy.NETWORK))
        self.assert_data_unchanged()

    def test_missing_or_wrong_config_keeps_the_previous_lock(self):
        platform_proxy.config_path(self.root).unlink()
        self.before = snapshot(self.root)
        status, answer = self.call('/api/state', auth=None)
        self.assertEqual(answer['platform'], {'project': 'demo-platform', 'error': platform_proxy.CONFIG_MISSING})
        self.assertEqual(answer['editLocked']['message'], family_store.LOCK_MESSAGE)
        status, answer = self.call('/api/person', self.request(source=build_payload(self.root)))
        self.assertEqual((status, answer['error']), (423, family_store.LOCK_MESSAGE))
        self.assertEqual(self.call('/api/platform/source')[0], 503)
        for change in ({'projectId': 'other-project'}, {'apiBase': 'http://example.com'}, {'apiKey': ''},
                       {'authEmulator': 'http://example.com:9099'}):
            self.write_config(**change)
            self.assertEqual(self.call('/api/state', auth=None)[1]['platform']['error'], platform_proxy.CONFIG_INVALID, change)
        self.assertEqual(self.platform.requests, [])

    def test_data_mode_is_unchanged_without_the_flag(self):
        family_store.source_of_truth_path(self.root).unlink()
        self.assertNotIn('renderStatus', family_store.load_review(self.root), 'The e2e fixture has no render log')
        status, answer = self.call('/api/state', auth=None)
        self.assertNotIn('platform', answer)
        self.assertIsNone(answer['editLocked'])
        self.assertEqual(self.call('/api/platform/source')[0], 404)
        request = self.request(source=build_payload(self.root))
        request['person']['notes'] = 'Zapis lokalny jak dotąd.'
        status, answer = self.call('/api/person', request)
        self.assertEqual(status, 200, answer)
        self.assertEqual(next(p for p in family_store.load_data(self.root)['people'] if p['id'] == PERSON)['notes'],
                         'Zapis lokalny jak dotąd.')
        self.assertEqual(self.platform.requests, [], 'The Data/ mode never calls the platform')



class LayoutCodeTest(unittest.TestCase):
    """The browser reuses the server layout only for the layout code it loads (web/app.js serverLayout)."""

    def setUp(self):
        from readonly_assets import prepare_viewer
        self.temp = tempfile.TemporaryDirectory(prefix='editor-layout-code-')
        self.root = Path(self.temp.name)
        make_project(self.root)
        prepare_viewer(ROOT, self.root)
        self.handler = object.__new__(EditorHandler)
        self.handler.root = self.root
        self.handler.server = types.SimpleNamespace(payload=editor_payload(self.root))

    def tearDown(self):
        self.temp.cleanup()

    def test_payload_names_the_layout_code(self):
        import genealogy_layout
        payload = self.handler.server.payload
        self.assertEqual(payload['layoutCode'], genealogy_layout.code_digest(genealogy_layout.RUNNER_WEB))
        self.assertIs(self.handler.current_payload(), payload, 'Nothing changed: no rebuild')

    def test_changed_served_layout_code_rebuilds_without_reuse(self):
        before = self.handler.server.payload
        path = self.root / 'web/family-layout.js'
        path.write_text(path.read_text() + '\n// synthetic change\n')
        after = self.handler.current_payload()
        self.assertIsNot(after, before, 'The cached payload is rebuilt')
        self.assertIsNone(after['layoutCode'], 'Served code differs from the code that laid out: the browser recomputes')

    def test_changed_runner_code_rebuilds(self):
        from unittest import mock
        import genealogy_layout
        with tempfile.TemporaryDirectory() as temp:
            web = Path(temp)
            for name in genealogy_layout.LAYOUT_FILES:
                shutil.copyfile(ROOT / 'web' / name, web / name)
            (web / 'line-routing.js').write_text((web / 'line-routing.js').read_text() + '\n// synthetic change\n')
            before = self.handler.server.payload
            with mock.patch.object(genealogy_layout, 'RUNNER_WEB', web):
                after = self.handler.current_payload()
            self.assertIsNot(after, before)
            self.assertIsNone(after['layoutCode'])

    def test_site_payload_has_no_layout_code(self):
        self.assertNotIn('layoutCode', build_payload(self.root), 'The published site always computes the layout')


if __name__ == '__main__':
    unittest.main(verbosity=2)
