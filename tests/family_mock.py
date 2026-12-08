"""Synthetic stand-ins for everything the family mode talks to (STORY-027), for the browser tests.

One FamilyMock is installed on a Playwright context and answers, with no network at all:
  - the family API (https://api.family.test/v1/family-tree/...): the views of the synthetic site (data/view) with a
    deliberate difference from the guest snapshot (the first name of FATHER), ETag/304, 401/403/429/503, a per-account
    right table, the same order of checks as platform/api/src/familyTree/routes.ts;
  - Firestore REST: the documents apps/familyTree/photos/{personId} (familyTree/photo@1) of the portraits of the site;
  - Cloud Storage REST: the thumbnails and originals, only with `Authorization: Firebase <token>` of a member;
  - the Firebase Web SDK copy (web/vendor/firebase-auth.js) is replaced by a stub with the same interface
    (window.GenealogyFirebase.connect), whose accounts and session live in localStorage key `fake-auth-session`.
Every other address outside the site is aborted. The log records every request that reached a mocked address.
Tokens are `token-<uid>` (`-fresh` after a forced refresh); access: uid -> 'viewer' | 'editor' | 'admin' | None (403) | 'disabled'.
GET /me (STORY-030) answers familyTree/me@1 from LINKS (uid -> personId of the synthetic tree).
POST /me/link (STORY-031) self-links the account of the token as platform-api does: only with stories_enabled (else
404), body exactly {personId}, 404 person_not_found, 409 already_linked / card_taken, the same card again 200.
GET /stories?people=&limit=&cursor= and GET /stories/{id} (STORY-032) read the stories of `stories` (stored form of
tests/fixtures/stories/e2e.json) as platform-api does: only with stories_enabled (else 404), newest first by createdAt
(then id), every listed person in personIds, limit 1..100 (default 50), the cursor of the last story of a page;
authorPersonId from the current links (None when the author has no card in the tree), no authorUid/updatedBy.
"""
import hashlib
import json
from pathlib import Path
import re
import threading
from urllib.parse import parse_qs, unquote, urlsplit

API = 'https://api.family.test'
PROJECT = 'demo-project'
BUCKET = f'{PROJECT}.firebasestorage.app'
PREFIX = '/v1/family-tree'
SESSION_KEY = 'fake-auth-session'
DIFFERENT_PERSON, DIFFERENT_NAME = 'person_0002', 'ApiOjciec'  # the API and the snapshot disagree on this first name
CONFIG = {'schema': 'familyTree/web-config@1',
          'firebase': {'apiKey': 'demo-key', 'authDomain': 'demo-project.firebaseapp.com', 'projectId': PROJECT,
                       'appId': '1:123:web:abc', 'storageBucket': BUCKET},
          'api': {'baseUrl': API}}
ACCOUNTS = {
    'member': {'uid': 'u-member', 'email': 'member@example.test', 'name': 'Member'},
    'member2': {'uid': 'u-member2', 'email': 'member2@example.test', 'name': 'Second'},
    'nomember': {'uid': 'u-none', 'email': 'none@example.test', 'name': 'None'},
    'disabled': {'uid': 'u-disabled', 'email': 'off@example.test', 'name': 'Off'},
    'otherapp': {'uid': 'u-other', 'email': 'other@example.test', 'name': 'Other'},
    'admin': {'uid': 'u-admin', 'email': 'admin@example.test', 'name': 'Admin'},
}
ACCESS = {'u-member': 'viewer', 'u-member2': 'viewer', 'u-none': None, 'u-disabled': None, 'u-other': None, 'u-admin': 'admin'}
# Links of the accounts to cards (STORY-030, GET /me): member is the mother of the synthetic tree, member2 is not linked.
LINKS = {'u-member': 'person_0003', 'u-admin': 'person_0001', 'u-gone': 'person_0099'}  # u-gone: an author whose card left the tree
STORIES = json.loads((Path(__file__).resolve().parent / 'fixtures/stories/e2e.json').read_text(encoding='utf-8'))['stories']

SDK_STUB = """
(function () {
  const KEY = %(key)r, state = window.__fakeAuth = window.__fakeAuth || {};
  state.loads = (state.loads || 0) + 1;
  const read = () => { try { return JSON.parse(localStorage.getItem(KEY)); } catch { return null; } };
  window.GenealogyFirebase = {connect(config) {
    state.config = config;
    const listeners = []; let current = read();
    const emit = () => listeners.forEach(callback => callback(current));
    window.addEventListener('storage', event => { if (event.key === KEY) { current = read(); emit(); } });
    return {
      onChange(callback) { listeners.push(callback); setTimeout(() => callback(current), state.restoreDelay || 0); return () => {}; },
      async signIn() {
        state.signIns = (state.signIns || 0) + 1;
        const choice = state.next || 'member';
        if (choice === 'cancel') throw Object.assign(new Error('closed'), {code: 'auth/popup-closed-by-user'});
        if (choice === 'blocked') throw Object.assign(new Error('blocked'), {code: 'auth/popup-blocked'});
        current = state.accounts[choice]; state.fresh = false; localStorage.setItem(KEY, JSON.stringify(current)); emit(); return current;
      },
      async signOut() {  // like the SDK: the session ends a moment later, the token still works in that window
        state.signOuts = (state.signOuts || 0) + 1;
        await new Promise(resolve => setTimeout(resolve, state.signOutDelay === undefined ? 40 : state.signOutDelay));
        current = null; localStorage.removeItem(KEY); emit();
      },
      async token(force) {  // like the SDK: after a refresh the fresh token is the current one
        if (state.tokenError) throw Object.assign(new Error('token'), {code: state.tokenError});
        if (force) { state.refreshes = (state.refreshes || 0) + 1; state.fresh = true; }
        return current ? 'token-' + current.uid + (state.fresh ? '-fresh' : '') : null;
      }
    };
  }};
})();
""" % {'key': SESSION_KEY}


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


class FamilyMock:
    def __init__(self, site, site_url):
        self.site, self.site_url = Path(site), site_url.rstrip('/')
        self.origin = urlsplit(site_url).scheme + '://' + urlsplit(site_url).netloc
        self.views = {}
        view_dir = self.site / 'data/view'
        for path in view_dir.rglob('*.json'):
            if path.name not in ('meta.json', 'config.json'):
                self.views[path.relative_to(view_dir).as_posix()] = path.read_bytes()
        for lang in ('pl', 'ru', 'en', 'uk'):  # the difference between the API and the guest snapshot
            name = f'people.{lang}.json'
            view = json.loads(self.views[name])
            view['people'][DIFFERENT_PERSON]['firstName'] = DIFFERENT_NAME
            self.views[name] = json.dumps(view, ensure_ascii=False, separators=(',', ':')).encode()
        self.meta = json.loads((view_dir / 'meta.json').read_text())
        self.objects, self.documents = {}, {}
        for pid, portrait in self.meta['portraits'].items():
            thumb, original = (self.site / portrait['thumb']).read_bytes(), (self.site / portrait['original']).read_bytes()
            base = f'apps/familyTree/photos/{sha256(original)}'
            thumb_object, original_object = f'{base}/thumb-fit360x480-q87.jpg', f'{base}/original.png'
            self.objects[thumb_object], self.objects[original_object] = thumb, original
            self.documents[pid] = {'schema': 'familyTree/photo@1', 'personId': pid,
                'original': {'object': original_object, 'sha256': sha256(original), 'size': len(original), 'contentType': 'image/png'},
                'thumb': {'object': thumb_object, 'sha256': sha256(thumb), 'size': len(thumb), 'width': portrait['width'],
                          'height': portrait['height'], 'spec': 'fit360x480-q87'}}
        self.access = dict(ACCESS)
        self.links = dict(LINKS)
        self.link_sources = {}       # uid -> 'self' after a self-link (otherwise 'admin')
        self.stories_enabled = False
        self.stories = {story['id']: json.loads(json.dumps(story)) for story in STORIES}  # STORY-032: id -> stored story
        self.me_missing = False     # an API without GET /me (an older platform-api): 404
        self.log = []
        self.api_fault = None        # callable(path) -> (status, body) or None
        self.photo_fault = {}        # personId -> 404 | 403 | 'broken' | 'no-document'
        self.expired = set()         # uids whose tokens the API refuses (401), even fresh ones
        self.expired_once = set()    # uids whose first token is refused, a fresh one works
        self.offline = False
        self.held, self.holds = [], []
        self.lock = threading.Lock()

    # -- helpers for the tests -------------------------------------------------------------------------------
    def requests(self, kind=None, contains=''):
        return [item for item in self.log if (kind is None or item['kind'] == kind) and contains in item['url']]

    def api_paths(self):
        return [item['url'][len(API):] for item in self.log if item['kind'] == 'api' and item['method'] == 'GET']

    def hold(self, kind, contains='', token=None):
        """Requests of this kind (and url part, and with the token of this uid) wait until release(); returns the hold."""
        hold = {'kind': kind, 'contains': contains, 'token': token, 'routes': []}
        self.holds.append(hold)
        return hold

    def release(self, hold, fail=None, abort=False):
        self.holds.remove(hold)
        for route in hold['routes']:
            if abort:
                route.abort('internetdisconnected')
            elif fail:
                route.fulfill(status=fail, body='{}', headers=self.cors())
            else:
                self.answer(route)
        hold['routes'].clear()

    # -- installation ----------------------------------------------------------------------------------------
    def install(self, context):
        context.add_init_script('window.__fakeAuth = Object.assign(window.__fakeAuth || {}, {accounts: %s});' % json.dumps(ACCOUNTS))
        # STORY-030: the page shows its in-memory account state to the tests only through this object (web/app.js).
        context.add_init_script('window.GENEALOGY_TEST_HOOKS = {};')
        context.route(re.compile(r'.*'), self.handle)
        return self

    def cors(self):
        return {'access-control-allow-origin': self.origin, 'access-control-allow-headers': 'Authorization, If-None-Match',
                'access-control-expose-headers': 'ETag, Retry-After', 'vary': 'Origin'}

    def handle(self, route):
        url = route.request.url
        if url.startswith(self.origin + '/'):
            if url.endswith('/web/vendor/firebase-auth.js') and getattr(self, 'stub_sdk', True):
                self.log.append({'kind': 'sdk', 'method': 'GET', 'url': url, 'headers': {}})
                return route.fulfill(status=200, content_type='application/javascript', body=SDK_STUB)
            return route.continue_()
        host = urlsplit(url).netloc
        kind = {'api.family.test': 'api', 'firestore.googleapis.com': 'firestore', 'firebasestorage.googleapis.com': 'storage'}.get(host)
        if kind is None:
            self.log.append({'kind': 'other', 'method': route.request.method, 'url': url, 'headers': {}})
            return route.abort()
        if self.offline:
            return route.abort('internetdisconnected')
        if route.request.method == 'OPTIONS':
            if urlsplit(url).path == PREFIX + '/me/link':  # STORY-031: the only write of the page, as app.ts of platform-api
                return route.fulfill(status=204, headers={**self.cors(), 'access-control-allow-methods': 'POST, OPTIONS',
                                                          'access-control-allow-headers': 'Authorization, Content-Type'})
            return route.fulfill(status=204, headers={**self.cors(), 'access-control-allow-methods': 'GET, OPTIONS'})
        self.log.append({'kind': kind, 'method': route.request.method, 'url': url, 'headers': dict(route.request.headers)})
        for hold in self.holds:
            if hold['kind'] == kind and hold['contains'] in url and (
                    not hold['token'] or route.request.headers.get('authorization', '').startswith(f"Bearer token-{hold['token']}")):
                hold['routes'].append(route)
                return
        self.answer(route)

    def answer(self, route):
        request = route.request
        kind = {'api.family.test': 'api', 'firestore.googleapis.com': 'firestore', 'firebasestorage.googleapis.com': 'storage'}[urlsplit(request.url).netloc]
        getattr(self, f'answer_{kind}')(route, request)

    def reply(self, route, status, body=b'{}', headers=None, content_type='application/json; charset=utf-8'):
        route.fulfill(status=status, body=body if isinstance(body, bytes) else json.dumps(body).encode(), content_type=content_type,
                      headers={**self.cors(), **(headers or {})})

    def identity(self, request, scheme):
        """uid of the token or None."""
        match = re.fullmatch(scheme + r' token-(.+?)(-fresh)?', request.headers.get('authorization', ''))
        if not match:
            return None
        uid, fresh = match.group(1), bool(match.group(2))
        if uid in self.expired or (uid in self.expired_once and not fresh):
            return None
        return uid

    # -- the family API --------------------------------------------------------------------------------------
    def answer_api(self, route, request):
        parts = urlsplit(request.url)
        path = parts.path + ('?' + parts.query if parts.query else '')
        uid = self.identity(request, 'Bearer')
        if uid is None:
            return self.reply(route, 401, {'error': 'unauthorized'}, {'cache-control': 'no-store'})
        if self.api_fault and (fault := self.api_fault(path)):
            return self.reply(route, fault[0], fault[1], {'retry-after': '1', 'cache-control': 'no-store'})
        if self.access.get(uid) not in ('viewer', 'editor', 'admin'):
            return self.reply(route, 403, {'error': 'forbidden'}, {'cache-control': 'no-store'})
        relative = parts.path[len(PREFIX):].lstrip('/')
        query = parse_qs(parts.query)
        lang = (query.get('lang') or [''])[0]
        if relative == 'me':  # STORY-030: personal, never cached, no UID or email
            if self.me_missing or request.method != 'GET':
                return self.reply(route, 404 if request.method == 'GET' else 405, {'error': 'not_found'}, {'cache-control': 'no-store'})
            return self.reply(route, 200, self.me_view(uid), {'cache-control': 'no-store', 'vary': 'Authorization'})
        if relative == 'me/link':  # STORY-031
            return self.self_link(route, request, uid)
        if relative == 'stories' or relative.startswith('stories/'):  # STORY-032
            return self.answer_stories(route, request, uid, relative, query)
        if request.method != 'GET':
            return self.reply(route, 405, {'error': 'method_not_allowed'})
        if relative == 'tree':
            name = 'tree.json'
        elif relative == 'people' and lang in ('pl', 'ru', 'en', 'uk'):
            name = f'people.{lang}.json'
        elif re.fullmatch(r'people/[^/]+/details', relative) and lang in ('pl', 'ru', 'en', 'uk'):
            name = f'details/{lang}/{relative.split("/")[1]}.json'
        else:
            return self.reply(route, 404, {'error': 'not_found'})
        raw = self.views.get(name)
        if raw is None:
            return self.reply(route, 404, {'error': 'person_not_found'})
        etag = f'W/"{sha256(raw)[:32]}"'
        headers = {'etag': etag, 'cache-control': 'private, no-cache'}
        if request.headers.get('if-none-match', '').replace('W/', '') == etag.replace('W/', ''):
            return route.fulfill(status=304, headers={**self.cors(), **headers})
        self.reply(route, 200, raw, headers)

    def linked(self, uid):
        person, order = self.links.get(uid), json.loads(self.views['tree.json'])['personOrder']
        return person if person in order else None

    def me_view(self, uid):
        role, person = self.access[uid], self.linked(uid)
        return {'schema': 'familyTree/me@1', 'personId': person, 'linkSource': self.link_sources.get(uid, 'admin') if person else None,
                'isAdmin': role == 'admin', 'canEditTree': role in ('editor', 'admin'), 'stories': self.stories_enabled}

    def self_link(self, route, request, uid):
        no_store = {'cache-control': 'no-store', 'vary': 'Authorization'}
        if request.method != 'POST':
            return self.reply(route, 405, {'error': 'method_not_allowed'}, no_store)
        if not self.stories_enabled:
            return self.reply(route, 404, {'error': 'not_found'}, no_store)
        try:
            body = json.loads(request.post_data or 'null')
        except ValueError:
            body = None
        if not isinstance(body, dict) or set(body) != {'personId'} or not re.fullmatch(r'person_[0-9]{4,}', str(body['personId'])):
            return self.reply(route, 400, {'error': 'validation', 'code': 'request_invalid'}, no_store)
        person = body['personId']
        if person not in json.loads(self.views['tree.json'])['personOrder']:
            return self.reply(route, 404, {'error': 'person_not_found'}, no_store)
        current = self.linked(uid)
        if current and current != person:
            return self.reply(route, 409, {'error': 'already_linked'}, no_store)
        if not current:
            if any(other != uid and linked == person for other, linked in self.links.items()):
                return self.reply(route, 409, {'error': 'card_taken'}, no_store)
            self.links[uid], self.link_sources[uid] = person, 'self'
        return self.reply(route, 200, self.me_view(uid), no_store)

    # -- the stories (STORY-032) -------------------------------------------------------------------------------
    def story_view(self, uid, story):
        view = {key: value for key, value in story.items() if key not in ('authorUid', 'updatedBy')}
        view['authorPersonId'] = self.linked(story['authorUid'])
        view['canEdit'] = self.access.get(uid) == 'admin' or (self.linked(uid) is not None and story['authorUid'] == uid)
        return view

    def answer_stories(self, route, request, uid, relative, query):
        no_store = {'cache-control': 'no-store'}
        if not self.stories_enabled:
            return self.reply(route, 404, {'error': 'not_found'}, no_store)
        if request.method != 'GET':
            return self.reply(route, 405, {'error': 'method_not_allowed'}, no_store)
        if relative != 'stories':
            story = self.stories.get(relative.split('/', 1)[1])
            if story is None:
                return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
            return self.reply(route, 200, {'story': self.story_view(uid, story)}, no_store)
        people = [item for item in (query.get('people') or [''])[0].split(',') if item]
        limit_text = (query.get('limit') or [None])[0]
        limit = 50 if limit_text is None else int(limit_text) if re.fullmatch(r'[0-9]{1,3}', limit_text) else 0
        if not 1 <= limit <= 100 or len(people) > 10 or any(not re.fullmatch(r'person_[0-9]{4,}', item) for item in people):
            return self.reply(route, 400, {'error': 'validation', 'code': 'request_invalid'}, no_store)
        found = sorted((story for story in self.stories.values() if all(item in story['personIds'] for item in people)),
                       key=lambda story: (story['createdAt'], story['id']), reverse=True)
        cursor = (query.get('cursor') or [None])[0]
        start = next((index + 1 for index, story in enumerate(found) if story['id'] == cursor), 0) if cursor else 0
        page = found[start:start + limit]
        more = start + limit < len(found)
        return self.reply(route, 200, {'stories': [self.story_view(uid, story) for story in page],
                                       'nextCursor': page[-1]['id'] if more else None}, no_store)

    def set_name(self, person, first, last):
        """Gives `person` this first and last name in every language (a long name for the layout tests, STORY-032)."""
        for lang in ('pl', 'ru', 'en', 'uk'):
            name = f'people.{lang}.json'
            view = json.loads(self.views[name])
            view['people'][person].update({'firstName': first, 'lastName': last})
            self.views[name] = json.dumps(view, ensure_ascii=False, separators=(',', ':')).encode()

    def same_name(self, source, target):
        """Gives `target` the first and last name of `source` in every language (people with one name, STORY-031)."""
        for lang in ('pl', 'ru', 'en', 'uk'):
            name = f'people.{lang}.json'
            view = json.loads(self.views[name])
            for key in ('firstName', 'lastName'):
                view['people'][target][key] = view['people'][source][key]
            self.views[name] = json.dumps(view, ensure_ascii=False, separators=(',', ':')).encode()

    # -- Firestore REST: apps/familyTree/photos -------------------------------------------------------------
    def answer_firestore(self, route, request):
        uid = self.identity(request, 'Bearer')
        parts = urlsplit(request.url)
        if uid is None:
            return self.reply(route, 401, {'error': {'code': 401}})
        if self.access.get(uid) not in ('viewer', 'editor', 'admin'):
            return self.reply(route, 403, {'error': {'code': 403, 'status': 'PERMISSION_DENIED'}})
        if not parts.path.endswith('/documents/apps/familyTree/photos'):
            return self.reply(route, 404, {'error': {'code': 404}})
        def value(item):
            if isinstance(item, dict):
                return {'mapValue': {'fields': {key: value(sub) for key, sub in item.items()}}}
            return {'integerValue': str(item)} if isinstance(item, int) else {'stringValue': item}
        documents = [{'name': f'projects/{PROJECT}/databases/(default)/documents/apps/familyTree/photos/{pid}',
                      'fields': value({**document, 'photoId': pid + '.png', 'sourcePath': f'photos/{pid}.png', 'accessClass': 'public-portrait',
                                       'uploadedAt': '2026-12-05T10:00:00Z', 'sourceVersion': 'a' * 64})['mapValue']['fields']}
                     for pid, document in self.documents.items() if self.photo_fault.get(pid) != 'no-document']
        self.reply(route, 200, {'documents': documents})

    # -- Cloud Storage REST --------------------------------------------------------------------------------------
    def answer_storage(self, route, request):
        parts = urlsplit(request.url)
        match = re.fullmatch(r'/v0/b/([^/]+)/o/(.+)', parts.path)
        uid = self.identity(request, 'Firebase')
        if not match or match.group(1) != BUCKET or parse_qs(parts.query).get('alt') != ['media']:
            return self.reply(route, 404, {})
        if uid is None:
            return self.reply(route, 401, {'error': {'code': 401}})
        if 'token' in parse_qs(parts.query) or self.access.get(uid) not in ('viewer', 'editor', 'admin'):
            return self.reply(route, 403, {'error': {'code': 403}})
        name = unquote(match.group(2))
        owner = next((pid for pid, doc in self.documents.items() if name in (doc['thumb']['object'], doc['original']['object'])), None)
        fault = self.photo_fault.get(owner)
        if name not in self.objects or fault in (404, 403):
            return self.reply(route, fault or 404, {'error': {'code': fault or 404}})
        if fault == 'broken':
            return self.reply(route, 200, b'not an image', content_type='image/jpeg')
        content_type = 'image/png' if name.endswith('.png') else 'image/jpeg'
        self.reply(route, 200, self.objects[name], content_type=content_type)
