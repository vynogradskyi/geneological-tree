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
GET/POST /stories/{id}/comments and DELETE /stories/{id}/comments/{commentId} (STORY-037) keep the comments of `comments`
(tests/fixtures/stories/e2e.json) as platform-api does (contract in the platform worktree of STORY-037): every account of the
family reads, a create needs the link (403 not_linked, admin too), the author is the account of the token, the body is exactly
{id, language, body}, the text is normalized (CRLF -> LF, trim) and 1..2000 code points (400 text_invalid), a repeat of the same
comment is 200 and another content under the same id 409 comment_exists, the 201st comment is 409 comments_limit, the story
must exist (404 story_not_found, also after a delete); a delete is for the author (linked) or an admin, a repeat is 404
comment_not_found; PUT/PATCH are 404; the story views carry `commentCount`; deleting a story removes its comments.
GET /stories/{id}/likes and PUT/DELETE /stories/{id}/like (STORY-038) keep the likes of `likes` as platform-api does (contract in the
platform worktree of STORY-038): ONE like per PERSON of the tree (the card of the link of the token's account: two accounts linked to one card are one
liker), every account of the family reads (likedByMe is false without a link), PUT and DELETE (no body, repeatable) need the link (403 not_linked, admin
too) and answer {likeCount, likedByMe}, the story must exist (404 story_not_found, also after a delete); the likers are old first, personId is null
when the person is not in the tree or no account is linked to the card; the story views carry likeCount and likedByMe; deleting a story removes its likes.
GET /stories?people=&limit=&cursor= and GET /stories/{id} (STORY-032) read the stories of `stories` (stored form of
tests/fixtures/stories/e2e.json) as platform-api does: only with stories_enabled (else 404), newest first by createdAt
(then id), every listed person in personIds, limit 1..100 (default 50), the cursor of the last story of a page;
authorPersonId from the current links (None when the author has no card in the tree), no authorUid/updatedBy.
POST /stories, PUT /stories/{id} (baseVersion), DELETE /stories/{id}?baseVersion= (STORY-033) write them in memory with the
rules and the answers of platform-api (api/src/familyTree/stories/{model,store,routes}.ts): the write needs the account
linked to a card (creating: everybody, admin too; changing and deleting: the author, an admin any story without a link),
a client-made id (a repeat of the same story is 200, another content 409 story_exists), versions (409 version_conflict),
limits (title 200, text 20 000, participants 50), a person in the tree (400 unknown_person), deleting leaves a tombstone.
GET /people/{id}/details/edit?lang= and PUT /people/{id}/details (STORY-045) follow the shared contract familyTree/details-contract@1
(tests/fixtures/details-edit/contract.json, a copy of platform's): editors and admins only (403 for a viewer), per-field `state`/`version` and one
whole-person `version` (the Polish and the edited-language Details), the same limits and error codes (400 request_invalid, 404 person_not_found,
409 version_conflict with the current state, 413, 422 text_too_long | text_invalid | cyrillic_in_polish | death_place_living | not_stale, 429
rate_limited, 503 editing_off while `details_write_enabled` is False), `confirm` marks a stale translation current, an unchanged write is 200 with
`unchanged` and no audit. A write changes the Details views the page reads next (a reload shows the new value); `details_audit` holds one record
per successful write (names and counts only, never the text). `details_flag` (None or False: off, True: on, fixed by the mock whatever the production file says; with the
host of the test among `hosts`) replaces web/details-edit-flag.js. `seed_details()` and `set_polish()` build the cases (stale, empty, a change by
another editor).
`write_faults` (a FIFO list) makes the next writes fail: 'abort' (no network) or (status, body); `hold('api', '/stories',
method='POST')` keeps a write until release(). Another FamilyMock can share the server state (share_state), so two
contexts are two devices of one family.
"""
import datetime
import hashlib
import io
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
    'editor': {'uid': 'u-editor', 'email': 'editor@example.test', 'name': 'Editor'},      # STORY-045: editors of the tree
    'editor2': {'uid': 'u-editor2', 'email': 'editor2@example.test', 'name': 'Editor Two'},
}
# STORY-042: synthetic e-mail/password accounts of the SDK stub (address -> password, account key); generated passwords are never real ones.
PASSWORD_ACCOUNTS = {
    'member@example.test': {'password': 'synthetic-member-pw-1', 'account': 'member'},
    'none@example.test': {'password': 'synthetic-none-pw-1', 'account': 'nomember'},
    'off@example.test': {'password': 'synthetic-off-pw-1', 'account': 'disabled', 'disabled': True},
}
ACCESS = {'u-member': 'viewer', 'u-member2': 'viewer', 'u-none': None, 'u-disabled': None, 'u-other': None, 'u-admin': 'admin', 'u-editor': 'editor', 'u-editor2': 'editor'}
# Links of the accounts to cards (STORY-030, GET /me): member is the mother of the synthetic tree, member2 is not linked.
LINKS = {'u-member': 'person_0003', 'u-admin': 'person_0001', 'u-gone': 'person_0099'}  # u-gone: an author whose card left the tree
STORIES = json.loads((Path(__file__).resolve().parent / 'fixtures/stories/e2e.json').read_text(encoding='utf-8'))['stories']
TAB_STORIES = json.loads((Path(__file__).resolve().parent / 'fixtures/stories/tab.json').read_text(encoding='utf-8'))['stories']  # STORY-036: 32 stories, P1..P5 = person_0001..0005
COMMENTS = json.loads((Path(__file__).resolve().parent / 'fixtures/stories/e2e.json').read_text(encoding='utf-8')).get('comments', [])  # STORY-037: stored form with authorUid
STORY_ID = re.compile(r'[A-Za-z0-9]{20}')
DETAILS_CONTRACT = json.loads((Path(__file__).resolve().parent / 'fixtures/details-edit/contract.json').read_text(encoding='utf-8'))
DETAILS_LIMITS = DETAILS_CONTRACT['limits']  # STORY-045: patronymic 80, deathPlacePart 120, notes 5000, bodyBytes 32768, writesPerMinute 20
DETAIL_FIELDS = ('patronymic', 'notes', 'deathPlace')
PLACE_PARTS = ('city', 'region', 'country')
DETAIL_CONTROL = re.compile('[\u0000-\u0008\u000B-\u001F\u007F-\u009F\u2028\u2029]')
DETAIL_SURROGATE = re.compile('[\ud800-\udfff]')
CYRILLIC = re.compile('[\u0400-\u04ff]')
COMMENT_LIMITS = {'text': 2000, 'per_story': 200}
PERSON_ID = re.compile(r'person_[0-9]{4,}')
LIMITS = {'title': 200, 'text': 20000, 'mention': 100, 'segments': 2000, 'mentions': 200, 'participants': 50}
STORY_LANGUAGES = ('pl', 'ru', 'en', 'uk')
# Story photos (STORY-034): the rules of the incoming prefix and the checks of the server of platform-api (stories/photos.ts)
PHOTO_BYTES = 10485760
UPLOAD_TYPES = ('image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif')
FILE_ID = re.compile(r'[A-Za-z0-9]{20}')
HEIF_BRANDS = (b'heic', b'heix', b'hevc', b'hevx', b'heim', b'heis', b'mif1', b'msf1', b'heif')
EXTENSIONS = {'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp'}
INCOMING, FINAL = 'apps/familyTree/storyIncoming', 'apps/familyTree/storyPhotos'


def sniff(data):
    """The type of an image by its first bytes (never by a name or a declared type), or None."""
    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    if data[4:8] == b'ftyp' and data[8:12] in HEIF_BRANDS:
        return 'image/heif' if data[8:12] in (b'mif1', b'heif', b'msf1') else 'image/heic'
    return None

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
        state.signInEvent = window.event && window.event.type;  // BUG-009: set only while a click listener is running; after an await or a timer it is undefined
        const choice = state.next || 'member';
        if (choice === 'cancel') throw Object.assign(new Error('closed'), {code: 'auth/popup-closed-by-user'});
        if (choice === 'blocked') throw Object.assign(new Error('blocked'), {code: 'auth/popup-blocked'});
        current = state.accounts[choice]; state.fresh = false; localStorage.setItem(KEY, JSON.stringify(current)); emit(); return current;
      },
      /* STORY-042: e-mail/password. state.passwordAccounts: address -> {password, account (a key of state.accounts), disabled}; state.passwordError (a code)
         makes the next calls fail; state.passwordDelay holds the call; state.passwordCalls keeps only {email, passwordLength, event}. */
      async signInWithPassword(email, password) {
        state.passwordCalls = (state.passwordCalls || []).concat([{email, passwordLength: String(password).length, event: window.event && window.event.type || null}]);
        if (state.passwordDelay) await new Promise(resolve => setTimeout(resolve, state.passwordDelay));
        if (state.passwordError) { const code = state.passwordError; if (!state.passwordErrorSticky) state.passwordError = null; throw Object.assign(new Error(code), {code}); }
        const rule = (state.passwordAccounts || {})[email];
        if (!rule || rule.password !== password || rule.disabled) throw Object.assign(new Error('auth/invalid-credential'), {code: rule && rule.disabled ? 'auth/user-disabled' : 'auth/invalid-credential'});
        current = state.accounts[rule.account]; state.fresh = false; localStorage.setItem(KEY, JSON.stringify(current)); emit(); return current;
      },
      async sendPasswordReset(email) {
        state.resets = (state.resets || []).concat([email]);
        if (state.resetError) { const code = state.resetError; if (!state.resetErrorSticky) state.resetError = null; throw Object.assign(new Error(code), {code}); }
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
    def __init__(self, site, site_url, fixture=None):
        """site: the folder the site is served from; fixture: a folder of the snapshot v3 (tests/legacy_v3.py) of the same synthetic tree,
        the API of the family: its views carry Details, the full dates and the originals that the reduced guest snapshot of the
        site (STORY-040) does not have. Without a fixture the site itself is taken (a site of the older format)."""
        self.site, self.site_url = Path(site), site_url.rstrip('/')
        self.fixture = Path(fixture or site)
        self.origin = urlsplit(site_url).scheme + '://' + urlsplit(site_url).netloc
        self.views = {}
        view_dir = self.fixture / 'data/view'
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
            thumb, original = (self.fixture / portrait['thumb']).read_bytes(), (self.fixture / portrait['original']).read_bytes()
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
        self.comments = {}           # STORY-037: storyId -> {commentId: stored comment with authorUid}
        self.load_comments(COMMENTS)
        self.likes = {}              # STORY-038: storyId -> {personId: {personId, createdAt}} (one like per person)
        self.tombstones = {}         # STORY-033: id -> uid of the author of a deleted story
        self.clock = {'last': ''}    # createdAt never goes back, however many contexts write
        self.write_faults = []       # the next writes that fail: 'abort' | (status, body)
        self.incoming = {}           # STORY-034: (uid, fileId) -> (bytes, contentType) of the incoming prefix of Cloud Storage
        self.upload_faults = []      # the next uploads that fail: 'abort' | a status
        self.me_missing = False     # an API without GET /me (an older platform-api): 404
        self.details = {}            # STORY-045: personId -> {'pl': {field: value}, lang: {'values': {...}, 'source': {...}}} (built from the views on first use)
        self.details_audit = []      # one record per successful write: names and counts only
        self.details_write_enabled = True   # False: PUT answers 503 editing_off (the platform flag), GET edit still works
        self.details_flag = None     # the switch file of the site as the test sees it: None / False = off, True = on, 'other-host' = on for another host
        self.details_rate = {}       # uid -> PUTs that reached the write (the limit of the contract: writesPerMinute)
        self.log = []
        self.api_fault = None        # callable(path) -> (status, body) or None
        self.photo_fault = {}        # personId -> 404 | 403 | 'broken' | 'no-document'
        self.expired = set()         # uids whose tokens the API refuses (401), even fresh ones
        self.expired_once = set()    # uids whose first token is refused, a fresh one works
        self.offline = False
        self.held, self.holds = [], []
        self.lock = threading.Lock()

    # -- helpers for the tests -------------------------------------------------------------------------------
    def load_stories(self, stories):
        """The server holds exactly these stories (STORY-036: the sets of the tab, 0, 1 or 32 of them)."""
        self.stories = {story['id']: json.loads(json.dumps(story)) for story in stories}
        return self

    def load_comments(self, comments):
        """The server holds exactly these comments (stored form: id, storyId, authorUid, language, body, createdAt)."""
        self.comments = {}
        for item in comments:
            self.comments.setdefault(item['storyId'], {})[item['id']] = {'schema': 'familyTree/story-comment@1', 'version': 1, **json.loads(json.dumps(item))}
        return self

    def load_likes(self, likes):
        """The server holds exactly these likes (storyId, personId, createdAt)."""
        self.likes = {}
        for item in likes:
            self.likes.setdefault(item['storyId'], {})[item['personId']] = {'personId': item['personId'], 'createdAt': item['createdAt']}
        return self

    def like_writes(self):
        """The writes of likes that reached the API: PUT and DELETE of /stories/{id}/like."""
        return [item for item in self.log if item['kind'] == 'api' and item['method'] in ('PUT', 'DELETE') and item['url'].split('?')[0].endswith('/like')]

    def comment_writes(self):
        """The writes of comments that reached the API: POST and DELETE of /stories/{id}/comments."""
        return [item for item in self.log if item['kind'] == 'api' and item['method'] in ('POST', 'PUT', 'PATCH', 'DELETE') and '/comments' in item['url']]

    def requests(self, kind=None, contains=''):
        return [item for item in self.log if (kind is None or item['kind'] == kind) and contains in item['url']]

    def writes(self):
        """The writes of stories that reached the API: POST, PUT, DELETE of /stories."""
        return [item for item in self.log if item['kind'] == 'api' and item['method'] in ('POST', 'PUT', 'DELETE') and PREFIX + '/stories' in item['url']
                and not item['url'].split('?')[0].endswith('/like')]

    def share_state(self, other):
        """This mock is another device of the same server: the accounts, the links and the stories are the same."""
        for name in ('access', 'links', 'link_sources', 'stories', 'comments', 'likes', 'tombstones', 'clock', 'views', 'incoming', 'objects', 'details', 'details_audit', 'details_rate'):
            setattr(self, name, getattr(other, name))
        self.stories_enabled = other.stories_enabled
        self.details_write_enabled, self.details_flag = other.details_write_enabled, other.details_flag
        return self

    def details_writes(self):
        """The writes of Details that reached the API: PUT of /people/{id}/details."""
        return [item for item in self.log if item['kind'] == 'api' and item['method'] == 'PUT' and item['url'].split('?')[0].endswith('/details')]

    def details_reads(self):
        """The reads of the edit state that reached the API: GET of /people/{id}/details/edit."""
        return [item for item in self.log if item['kind'] == 'api' and item['method'] == 'GET' and item['url'].split('?')[0].endswith('/details/edit')]

    def api_paths(self):
        return [item['url'][len(API):] for item in self.log if item['kind'] == 'api' and item['method'] == 'GET']

    def hold(self, kind, contains='', token=None, method=None):
        """Requests of this kind (and url part, method, and with the token of this uid) wait until release(); returns the hold."""
        hold = {'kind': kind, 'contains': contains, 'token': token, 'method': method, 'routes': []}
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
        context.add_init_script('window.__fakeAuth = Object.assign(window.__fakeAuth || {}, {accounts: %s, passwordAccounts: %s});' % (json.dumps(ACCOUNTS), json.dumps(PASSWORD_ACCOUNTS)))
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
            if url.endswith('/web/sign-in-flag.js'):  # STORY-042: the switch of the e-mail/password sign-in; fixed per test so the tests do not depend on the production value of the file
                flag = 'true' if getattr(self, 'password_flag', False) else 'false'
                return route.fulfill(status=200, content_type='application/javascript', body='window.GenealogySignInFlag = {emailPassword: %s};' % flag)
            if url.endswith('/web/details-edit-flag.js'):  # STORY-045: fixed per test (None = off), so the tests do not depend on the production value of the file
                hosts = json.dumps(['other.example'] if self.details_flag == 'other-host' else [urlsplit(url).hostname, 'family-tree.vynogradskyi.com', 'familytree-9505c.web.app'])
                return route.fulfill(status=200, content_type='application/javascript', body='window.GenealogyDetailsEditFlag = {enabled: %s, hosts: %s};' % ('true' if self.details_flag else 'false', hosts))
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
            path = urlsplit(url).path
            if path == PREFIX + '/me/link':  # STORY-031: a write of the page, as app.ts of platform-api
                return route.fulfill(status=204, headers={**self.cors(), 'access-control-allow-methods': 'POST, OPTIONS',
                                                          'access-control-allow-headers': 'Authorization, Content-Type'})
            if re.fullmatch(re.escape(PREFIX) + r'/people/[^/]+/details(/edit)?', path):  # STORY-045: GET and PUT of the Details editing, only these two paths
                return route.fulfill(status=204, headers={**self.cors(), 'access-control-allow-methods': 'GET, PUT, OPTIONS',
                                                          'access-control-allow-headers': 'Authorization, Content-Type'})
            if path == PREFIX + '/stories' or path.startswith(PREFIX + '/stories/'):  # STORY-033: the writes of the stories (STORY-037: PATCH only to show it is refused)
                return route.fulfill(status=204, headers={**self.cors(), 'access-control-allow-methods': 'GET, POST, PUT, PATCH, DELETE, OPTIONS',
                                                          'access-control-allow-headers': 'Authorization, If-None-Match, Content-Type'})
            if kind == 'storage':  # STORY-034: the upload and the clean-up of a photo (the bucket's CORS entry of family:storage)
                return route.fulfill(status=204, headers={**self.cors(), 'access-control-allow-methods': 'GET, HEAD, POST, DELETE, OPTIONS',
                                                          'access-control-allow-headers': 'Authorization, Content-Type'})
            return route.fulfill(status=204, headers={**self.cors(), 'access-control-allow-methods': 'GET, OPTIONS'})
        self.log.append({'kind': kind, 'method': route.request.method, 'url': url, 'headers': dict(route.request.headers),
                         'body': route.request.post_data if route.request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and kind != 'storage' else None,
                         'bytes': len(route.request.post_data_buffer or b'') if kind == 'storage' and route.request.method == 'POST' else None})
        for hold in self.holds:
            if hold['kind'] == kind and hold['contains'] in url and hold.get('method') in (None, route.request.method) and (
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
        if re.fullmatch(r'people/[^/]+/details(/edit)?', relative) and (relative.endswith('/edit') or request.method == 'PUT'):  # STORY-045
            return self.answer_details(route, request, uid, relative, query)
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

    # -- editing the Details of a person (STORY-045) ---------------------------------------------------------------
    @staticmethod
    def blank_place():
        return {part: None for part in PLACE_PARTS}

    @staticmethod
    def detail_value(name, raw):
        """The value as the server keeps it: None for an empty text or a place with no part, a place always with its three parts."""
        if name == 'deathPlace':
            if not isinstance(raw, dict) or all(not (raw.get(part) or '').strip() for part in PLACE_PARTS):
                return None
            return {part: ((raw.get(part) or '').strip() or None) for part in PLACE_PARTS}
        return raw if isinstance(raw, str) and raw.strip() else None

    def detail_documents(self, person):
        """The stored Details of a person, built from the views of the site the first time they are needed."""
        if person not in self.details:
            polish = json.loads(self.views[f'details/pl/{person}.json'])['fields']
            store = {'pl': {name: self.detail_value(name, polish.get(name)) for name in DETAIL_FIELDS}}
            for lang in ('ru', 'en', 'uk'):
                view = json.loads(self.views[f'details/{lang}/{person}.json'])
                values, source = {}, {}
                for name, was in (view.get('translation') or {}).get('pl', {}).items():
                    values[name], source[name] = self.detail_value(name, view['fields'][name]), self.detail_value(name, was)
                store[lang] = {'values': values, 'source': source}
            self.details[person] = store
        return self.details[person]

    @staticmethod
    def canon(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)

    def detail_state(self, person, lang, name):
        store = self.detail_documents(person)
        polish = store['pl'][name]
        if lang == 'pl':
            return {'state': 'empty' if polish is None else 'current', 'value': polish, 'polish': polish}
        overlay = store[lang]
        value = overlay['values'].get(name)
        if value is None:
            return {'state': 'empty', 'value': None, 'polish': polish}
        same = name in overlay['source'] and self.canon(overlay['source'][name]) == self.canon(polish)
        return {'state': 'current' if same else 'stale', 'value': value, 'polish': polish}

    def details_edit_view(self, person, lang):
        store = self.detail_documents(person)
        fields = {}
        for name in DETAIL_FIELDS:
            state = self.detail_state(person, lang, name)
            fields[name] = {**state, 'version': sha256(self.canon(state).encode())}
        document = store['pl'] if lang == 'pl' else {'pl': store['pl'], lang: store[lang]}
        living = json.loads(self.views['people.pl.json'])['people'][person].get('isLiving') is True
        return {'schema': 'familyTree/details-edit@1', 'personId': person, 'language': lang, 'version': sha256(self.canon(document).encode()),
                'isLiving': living, 'fields': fields}

    def stale_languages(self, person):
        store = self.detail_documents(person)
        return [lang for lang in ('ru', 'en', 'uk') if any(self.detail_state(person, lang, name)['state'] == 'stale' for name in DETAIL_FIELDS)]

    def rebuild_detail_views(self, person):
        """The Details views the page reads next: a write shows after a reload (the views of the site are what the API serves)."""
        store = self.detail_documents(person)
        for lang in ('pl', 'ru', 'en', 'uk'):
            name = f'details/{lang}/{person}.json'
            view = json.loads(self.views[name])
            shown, translation = {}, {'pl': {}, 'stale': [], 'missing': []}
            for field in DETAIL_FIELDS:
                state = self.detail_state(person, lang, field)
                use = state['value'] if state['state'] == 'current' else state['polish']
                shown[field] = use if use is not None or field != 'deathPlace' else self.blank_place()
                if lang != 'pl':
                    if state['state'] == 'current':
                        translation['pl'][field] = state['polish'] if state['polish'] is not None or field != 'deathPlace' else self.blank_place()
                    elif state['state'] == 'stale':
                        translation['stale'].append(field)
                    elif state['polish'] is not None:
                        translation['missing'].append(field)
            view['fields'] = {**view['fields'], **shown}
            if lang != 'pl':
                view['translation'] = translation
            view['version'] = sha256(self.canon([store['pl'], store.get(lang)]).encode())
            self.views[name] = json.dumps(view, ensure_ascii=False, separators=(',', ':')).encode()

    def seed_details(self, person, lang, name, value, polish=None, stale=False):
        """The server holds this value of a field in a language: current (the translation matches the Polish text) or stale. `polish` sets the Polish value too."""
        store = self.detail_documents(person)
        if polish is not None:
            store['pl'][name] = self.detail_value(name, polish)
        if lang == 'pl':
            store['pl'][name] = self.detail_value(name, value)
        else:
            store[lang]['values'][name] = self.detail_value(name, value)
            store[lang]['source'][name] = {'city': 'Old', 'region': None, 'country': 'Old'} if stale and name == 'deathPlace' else ('old synthetic source' if stale else store['pl'][name])
        self.rebuild_detail_views(person)
        return self

    def set_polish(self, person, name, value):
        """Another editor changed the Polish text (the versions move; a translation made from the old text is stale)."""
        self.detail_documents(person)['pl'][name] = self.detail_value(name, value)
        self.rebuild_detail_views(person)
        return self

    def details_text(self, raw, limit, multiline):
        """One text of a write: ('ok', None | text) or ('error', status, code); the same checks as detailsWrite.ts of platform."""
        if raw is None:
            return 'ok', None
        if not isinstance(raw, str):
            return 'error', 400, 'request_invalid'
        if DETAIL_SURROGATE.search(raw) or (not multiline and re.search(r'[\r\n\t]', raw)):
            return 'error', 422, 'text_invalid'
        text = raw.replace('\r\n', '\n').strip()
        if text == '':
            return 'ok', None
        if DETAIL_CONTROL.search(text):
            return 'error', 422, 'text_invalid'
        if len(text) > limit:
            return 'error', 422, 'text_too_long'
        return 'ok', text

    def answer_details(self, route, request, uid, relative, query):
        no_store = {'cache-control': 'no-store', 'vary': 'Authorization'}
        match = re.fullmatch(r'people/([^/]+)/details(/edit)?', relative)
        person, reading = match.group(1), bool(match.group(2))
        if self.access.get(uid) not in ('editor', 'admin'):
            return self.reply(route, 403, {'error': 'forbidden'}, no_store)
        if request.method != ('GET' if reading else 'PUT'):
            return self.reply(route, 405, {'error': 'method_not_allowed'}, no_store)
        tree = json.loads(self.views['tree.json'])
        if reading:
            lang = (query.get('lang') or [''])[0]
            if lang not in STORY_LANGUAGES:
                return self.reply(route, 400, {'error': 'request_invalid'}, no_store)
            if person not in tree['personOrder']:
                return self.reply(route, 404, {'error': 'person_not_found'}, no_store)
            return self.reply(route, 200, self.details_edit_view(person, lang), no_store)
        if self.write_faults:
            fault = self.write_faults.pop(0)
            if fault == 'abort':
                return route.abort('internetdisconnected')
            return self.reply(route, fault[0], fault[1], {**no_store, **({'retry-after': '1'} if fault[0] == 429 else {})})
        if not self.details_write_enabled:
            return self.reply(route, 503, {'error': 'editing_off'}, no_store)
        self.details_rate[uid] = self.details_rate.get(uid, 0) + 1
        if self.details_rate[uid] > DETAILS_LIMITS['writesPerMinute']:
            return self.reply(route, 429, {'error': 'rate_limited'}, {**no_store, 'retry-after': '1'})
        raw_body = request.post_data_buffer or b''
        if len(raw_body) > DETAILS_LIMITS['bodyBytes']:
            return self.reply(route, 413, {'error': 'request_too_large'}, no_store)
        invalid = lambda: self.reply(route, 400, {'error': 'request_invalid'}, no_store)
        try:
            body = json.loads(raw_body.decode('utf-8') or 'null')
        except ValueError:
            return invalid()
        if not isinstance(body, dict) or not set(body) <= {'schema', 'language', 'baseVersion', 'fields', 'confirm'} or body.get('schema') != 'familyTree/details-write@1':
            return invalid()
        lang, fields, confirm = body.get('language'), body.get('fields'), body.get('confirm', [])
        if lang not in STORY_LANGUAGES or not re.fullmatch(r'[0-9a-f]{64}', str(body.get('baseVersion'))) or not isinstance(fields, dict) or not set(fields) <= set(DETAIL_FIELDS):
            return invalid()
        if not isinstance(confirm, list) or any(name not in DETAIL_FIELDS for name in confirm) or len(set(confirm)) != len(confirm) or (not fields and not confirm) or set(fields) & set(confirm):
            return invalid()
        if person not in tree['personOrder']:
            return self.reply(route, 404, {'error': 'person_not_found'}, no_store)
        clean = {}
        for name in DETAIL_FIELDS:
            if name not in fields:
                continue
            value = fields[name]
            if name == 'deathPlace':
                if value is None:
                    clean[name] = None
                elif not isinstance(value, dict) or set(value) != set(PLACE_PARTS):
                    return invalid()
                else:
                    parts = {}
                    for part in PLACE_PARTS:
                        result = self.details_text(value[part], DETAILS_LIMITS['deathPlacePart'], False)
                        if result[0] == 'error':
                            return self.reply(route, result[1], {'error': result[2]}, no_store) if result[1] != 400 else invalid()
                        parts[part] = result[1]
                    clean[name] = None if all(v is None for v in parts.values()) else parts
            else:
                result = self.details_text(value, DETAILS_LIMITS['notes'] if name == 'notes' else DETAILS_LIMITS['patronymic'], name == 'notes')
                if result[0] == 'error':
                    return self.reply(route, result[1], {'error': result[2]}, no_store) if result[1] != 400 else invalid()
                clean[name] = result[1]
            if lang == 'pl' and CYRILLIC.search(json.dumps(clean[name], ensure_ascii=False)):
                return self.reply(route, 422, {'error': 'cyrillic_in_polish'}, no_store)
        current = self.details_edit_view(person, lang)
        if body['baseVersion'] != current['version']:
            return self.reply(route, 409, {'error': 'version_conflict', 'edit': current}, no_store)
        if current['isLiving'] and clean.get('deathPlace') is not None:
            return self.reply(route, 422, {'error': 'death_place_living'}, no_store)
        if any(lang == 'pl' or current['fields'][name]['state'] != 'stale' for name in confirm):
            return self.reply(route, 422, {'error': 'not_stale'}, no_store)
        store = self.detail_documents(person)
        changed, confirmed = [], []
        for name, value in clean.items():
            if value == current['fields'][name]['value']:
                continue
            if lang == 'pl':
                store['pl'][name] = value
            elif value is None:
                store[lang]['values'].pop(name, None)
                store[lang]['source'].pop(name, None)
            else:
                store[lang]['values'][name], store[lang]['source'][name] = value, store['pl'][name]
            changed.append(name)
        for name in confirm:
            store[lang]['source'][name] = store['pl'][name]
            confirmed.append(name)
        if changed or confirmed:
            self.rebuild_detail_views(person)
            self.details_audit.append({'uid': uid, 'personId': person, 'language': lang, 'changedFields': changed, 'confirmedFields': confirmed,
                                       'staleLanguages': self.stale_languages(person), 'via': 'site-details'})
        return self.reply(route, 200, {'schema': 'familyTree/details-write-result@1', 'personId': person, 'language': lang, 'changedFields': changed,
                                       'confirmedFields': confirmed, 'unchanged': not (changed or confirmed), 'staleLanguages': self.stale_languages(person),
                                       'edit': self.details_edit_view(person, lang)}, no_store)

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
    def now_iso(self):
        """A moment after every story there is (the clock of the machine, but never before a story that exists)."""
        newest = max([self.clock['last'], *(story['createdAt'] for story in self.stories.values())])
        value = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
        if value <= newest:
            moment = datetime.datetime.fromisoformat(newest.replace('Z', '+00:00')) + datetime.timedelta(seconds=1)
            value = moment.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
        self.clock['last'] = value
        return value

    def card_name(self, person, lang):
        card = json.loads(self.views[f'people.{lang}.json'])['people'][person]
        return ' '.join(part for part in (card.get('firstName'), card.get('lastName')) if part and part.strip())[:200] or person

    def story_view(self, uid, story):
        view = {key: value for key, value in story.items() if key not in ('authorUid', 'updatedBy')}
        view['authorPersonId'] = self.linked(story['authorUid'])
        view['canEdit'] = self.access.get(uid) == 'admin' or (self.linked(uid) is not None and story['authorUid'] == uid)
        view['commentCount'] = len(self.comments.get(story['id'], {}))
        view['likeCount'] = len(self.likes.get(story['id'], {}))
        view['likedByMe'] = self.linked(uid) in self.likes.get(story['id'], {})
        return view

    def comment_view(self, uid, comment):
        view = {key: comment[key] for key in ('schema', 'id', 'storyId', 'language', 'body', 'createdAt')}
        view['authorPersonId'] = self.linked(comment['authorUid'])
        view['mine'] = comment['authorUid'] == uid
        view['canDelete'] = self.access.get(uid) == 'admin' or (view['mine'] and self.linked(uid) is not None)
        return view

    def like_view(self, item):
        person = item['personId']
        known = person in json.loads(self.views['tree.json'])['personOrder'] and person in self.links.values()
        return {'personId': person if known else None, 'createdAt': item['createdAt']}

    def answer_likes(self, route, request, uid, story_id, tail):
        """STORY-038: the likes of a story, as platform-api (api/src/familyTree/stories/likes) answers them."""
        no_store = {'cache-control': 'no-store'}
        method = request.method
        if method in ('PUT', 'DELETE') and self.write_faults:
            fault = self.write_faults.pop(0)
            if fault == 'abort':
                return route.abort('internetdisconnected')
            return self.reply(route, fault[0], fault[1], {**no_store, **({'retry-after': '1'} if fault[0] == 429 else {})})
        if not ((tail == 'likes' and method == 'GET') or (tail == 'like' and method in ('PUT', 'DELETE'))):
            return self.reply(route, 404, {'error': 'not_found'}, no_store)
        story = self.stories.get(story_id) if STORY_ID.fullmatch(story_id) and story_id not in self.tombstones else None
        person = self.linked(uid)
        if method != 'GET' and person is None:
            return self.reply(route, 403, {'error': 'not_linked'}, no_store)
        if story is None:
            return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
        stored = self.likes.setdefault(story_id, {})
        if method == 'PUT':
            stored.setdefault(person, {'personId': person, 'createdAt': self.now_iso()})
        elif method == 'DELETE':
            stored.pop(person, None)
        state = {'likeCount': len(stored), 'likedByMe': person in stored}
        if method != 'GET':
            return self.reply(route, 200, state, no_store)
        found = sorted(stored.values(), key=lambda item: (item['createdAt'], item['personId']))
        return self.reply(route, 200, {**state, 'likes': [self.like_view(item) for item in found]}, no_store)

    def answer_comments(self, route, request, uid, story_id, comment_id):
        """STORY-037: the comments of a story, as platform-api (api/src/familyTree/stories/comments) answers them."""
        no_store = {'cache-control': 'no-store'}
        method = request.method
        if method in ('POST', 'DELETE') and self.write_faults:
            fault = self.write_faults.pop(0)
            if fault == 'abort':
                return route.abort('internetdisconnected')
            return self.reply(route, fault[0], fault[1], {**no_store, **({'retry-after': '1'} if fault[0] == 429 else {})})
        if (method == 'GET' and comment_id is None) or (method == 'POST' and comment_id is None) or (method == 'DELETE' and comment_id is not None):
            pass
        else:  # no edit, no replies: anything else is not a route
            return self.reply(route, 404, {'error': 'not_found'}, no_store)
        story = self.stories.get(story_id) if STORY_ID.fullmatch(story_id) and story_id not in self.tombstones else None
        admin, linked = self.access.get(uid) == 'admin', self.linked(uid) is not None
        stored = self.comments.setdefault(story_id, {}) if story else {}
        if method == 'GET':
            if story is None:
                return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
            found = sorted(stored.values(), key=lambda item: (item['createdAt'], item['id']))[:COMMENT_LIMITS['per_story']]
            return self.reply(route, 200, {'comments': [self.comment_view(uid, item) for item in found]}, no_store)
        if method == 'POST':
            if not linked:
                return self.reply(route, 403, {'error': 'not_linked'}, no_store)
            try:
                raw = json.loads(request.post_data or 'null')
            except ValueError:
                raw = None
            if len(request.post_data_buffer or b'') > 16384:
                return self.reply(route, 413, {'error': 'request_too_large'}, no_store)
            if (not isinstance(raw, dict) or set(raw) != {'id', 'language', 'body'} or not isinstance(raw['id'], str) or not STORY_ID.fullmatch(raw['id'])
                    or raw['language'] not in STORY_LANGUAGES or not isinstance(raw['body'], str)):
                return self.reply(route, 400, {'error': 'validation', 'code': 'request_invalid'}, no_store)
            body = raw['body'].replace('\r\n', '\n').replace('\r', '\n').strip()
            if not body or '\u0000' in body or len(body) > COMMENT_LIMITS['text'] or re.search('[\ud800-\udfff]', body):
                return self.reply(route, 400, {'error': 'validation', 'code': 'text_invalid'}, no_store)
            if story is None:
                return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
            existing = stored.get(raw['id'])
            if existing:
                if existing['authorUid'] == uid and existing['body'] == body and existing['language'] == raw['language']:
                    return self.reply(route, 200, {'comment': self.comment_view(uid, existing), 'commentCount': len(stored)}, no_store)
                return self.reply(route, 409, {'error': 'comment_exists'}, no_store)
            if len(stored) >= COMMENT_LIMITS['per_story']:
                return self.reply(route, 409, {'error': 'comments_limit'}, no_store)
            created = self.now_iso()
            stored[raw['id']] = {'schema': 'familyTree/story-comment@1', 'id': raw['id'], 'storyId': story_id, 'authorUid': uid,
                                 'language': raw['language'], 'body': body, 'createdAt': created, 'version': 1}
            return self.reply(route, 201, {'comment': self.comment_view(uid, stored[raw['id']]), 'commentCount': len(stored)}, no_store)
        # DELETE
        if story is None:
            return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
        existing = stored.get(comment_id)
        if existing is None:
            return self.reply(route, 404, {'error': 'comment_not_found'}, no_store)
        if not admin:
            if not linked:
                return self.reply(route, 403, {'error': 'not_linked'}, no_store)
            if existing['authorUid'] != uid:
                return self.reply(route, 403, {'error': 'forbidden'}, no_store)
        del stored[comment_id]
        return self.reply(route, 200, {'commentCount': len(stored)}, no_store)

    def answer_stories(self, route, request, uid, relative, query):
        no_store = {'cache-control': 'no-store'}
        if not self.stories_enabled:
            return self.reply(route, 404, {'error': 'not_found'}, no_store)
        liking = re.fullmatch(r'stories/([^/]+)/(likes|like)', relative)
        if liking:  # STORY-038
            return self.answer_likes(route, request, uid, liking.group(1), liking.group(2))
        sub = re.fullmatch(r'stories/([^/]+)/comments(?:/([^/]+))?', relative)
        if sub:  # STORY-037
            return self.answer_comments(route, request, uid, sub.group(1), sub.group(2))
        if request.method in ('POST', 'PUT', 'DELETE'):
            return self.write_story(route, request, uid, relative, query)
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

    # -- writing the stories (STORY-033) ---------------------------------------------------------------------------
    def parse_write(self, raw, mode):
        """platform-api parseStoryWrite: (input, None) or (None, code of a 400)."""
        if not isinstance(raw, dict):
            return None, 'request_invalid'
        raw = {key: value for key, value in raw.items() if key not in ('authorUid', 'updatedBy', 'createdAt', 'updatedAt', 'version', 'personIds', 'schema', 'treeId')}
        if set(raw) - {'title', 'language', 'body', 'participants', 'photos', 'id' if mode == 'create' else 'baseVersion'}:
            return None, 'request_invalid'
        if mode == 'create' and not (isinstance(raw.get('id'), str) and STORY_ID.fullmatch(raw['id'])):
            return None, 'request_invalid'
        if mode == 'update' and not (type(raw.get('baseVersion')) is int and raw['baseVersion'] >= 1):
            return None, 'request_invalid'
        if raw.get('language') not in STORY_LANGUAGES:
            return None, 'request_invalid'
        title, body, participants = raw.get('title'), raw.get('body'), raw.get('participants')
        if not isinstance(title, str) or len(title) < 1:
            return None, 'request_invalid'
        if len(title) > LIMITS['title'] or not title.strip() or '\u0000' in title:
            return None, 'title_invalid'
        if not isinstance(body, list) or not 1 <= len(body) <= LIMITS['segments']:
            return None, 'request_invalid'
        segments = []
        for segment in body:
            if not isinstance(segment, dict):
                return None, 'request_invalid'
            if segment.get('type') == 'text':
                if set(segment) != {'type', 'text'} or not isinstance(segment['text'], str) or segment['text'] == '':
                    return None, 'request_invalid'
                if len(segment['text']) > LIMITS['text'] or '\u0000' in segment['text']:
                    return None, 'text_invalid'
                segments.append({'type': 'text', 'text': segment['text']})
            elif segment.get('type') == 'mention':
                if set(segment) != {'type', 'personId', 'text'} or not (isinstance(segment['personId'], str) and PERSON_ID.fullmatch(segment['personId'])):
                    return None, 'request_invalid'
                text = segment['text']
                if text is not None and (not isinstance(text, str) or not 1 <= len(text) <= LIMITS['mention'] or not text.strip()):
                    return None, 'request_invalid'
                segments.append({'type': 'mention', 'personId': segment['personId'], 'text': text})
            else:
                return None, 'request_invalid'
        total = sum(len(segment['text']) for segment in segments if segment['type'] == 'text')
        mentions = [segment for segment in segments if segment['type'] == 'mention']
        if total > LIMITS['text'] or len(mentions) > LIMITS['mentions']:
            return None, 'text_invalid'
        if not mentions and all(not segment['text'].strip() for segment in segments):
            return None, 'text_invalid'
        if not isinstance(participants, list):
            return None, 'request_invalid'
        people = []
        for item in participants:
            if not isinstance(item, dict) or set(item) != {'personId', 'via'} or not (isinstance(item['personId'], str) and PERSON_ID.fullmatch(item['personId'])):
                return None, 'request_invalid'
            via = item['via']
            if not isinstance(via, list) or not 1 <= len(via) <= 2 or len(set(via)) != len(via) or any(value not in ('mention', 'plus') for value in via):
                return None, 'request_invalid'
            people.append({'personId': item['personId'], 'via': sorted(via)})
        if not 1 <= len(people) <= LIMITS['participants'] or len({item['personId'] for item in people}) != len(people):
            return None, 'participants_invalid'
        photos = raw.get('photos')
        if photos is not None and not (isinstance(photos, list) and len(photos) <= 3 and all(
                isinstance(item, dict) and set(item) == {'fileId'} and isinstance(item['fileId'], str) and FILE_ID.fullmatch(item['fileId']) for item in photos)
                and len({item['fileId'] for item in photos}) == len(photos)):
            return None, 'photos_invalid'
        return {'id': raw.get('id'), 'baseVersion': raw.get('baseVersion'), 'title': title, 'language': raw['language'], 'body': segments,
                'participants': people, 'photos': [item['fileId'] for item in photos] if photos is not None else None}, None

    def build_story(self, parsed, uid, story_id, previous=None, photos=None):
        """platform-api buildStory: the people must be in the tree (or already in the story), the marks must agree with the people."""
        order = set(json.loads(self.views['tree.json'])['personOrder'])
        kept = {}
        for item in (previous or {}).get('participants', []):
            if item.get('savedName'):
                kept[item['personId']] = item['savedName']
        for segment in (previous or {}).get('body', []):
            if segment['type'] == 'mention' and segment.get('savedName'):
                kept[segment['personId']] = segment['savedName']

        def name(person):
            if person in order:
                return self.card_name(person, parsed['language'])
            if person in kept:
                return kept[person]
            raise ValueError('unknown_person')
        mentioned = {segment['personId'] for segment in parsed['body'] if segment['type'] == 'mention'}
        try:
            for item in parsed['participants']:
                name(item['personId'])
            for person in mentioned:
                name(person)
        except ValueError:
            return None, 'unknown_person'
        ids = {item['personId'] for item in parsed['participants']}
        if mentioned - ids:
            return None, 'mention_not_participant'
        if any(('mention' in item['via']) != (item['personId'] in mentioned) for item in parsed['participants']):
            return None, 'participant_via_mismatch'
        now = self.now_iso()
        return {'schema': 'familyTree/story@1', 'id': story_id, 'treeId': 'main', 'title': parsed['title'], 'language': parsed['language'],
                'body': [segment if segment['type'] == 'text' else {**segment, 'savedName': name(segment['personId'])} for segment in parsed['body']],
                'participants': [{'personId': item['personId'], 'via': item['via'], 'savedName': name(item['personId'])} for item in parsed['participants']],
                'personIds': [item['personId'] for item in parsed['participants']], 'photos': photos if photos is not None else previous['photos'] if previous else [],
                'authorUid': previous['authorUid'] if previous else uid, 'createdAt': previous['createdAt'] if previous else now,
                'updatedAt': now, 'updatedBy': uid, 'version': previous['version'] + 1 if previous else 1}, None

    def write_story(self, route, request, uid, relative, query):
        no_store = {'cache-control': 'no-store'}
        if self.write_faults:
            fault = self.write_faults.pop(0)
            if fault == 'abort':
                return route.abort('internetdisconnected')
            return self.reply(route, fault[0], fault[1], {**no_store, **({'retry-after': '1'} if fault[0] == 429 else {})})
        method, story_id = request.method, relative.split('/', 1)[1] if '/' in relative else None
        if (method == 'POST') != (story_id is None):
            return self.reply(route, 405, {'error': 'method_not_allowed'}, no_store)
        admin = self.access.get(uid) == 'admin'
        linked = self.linked(uid)
        if not (method != 'POST' and admin) and not linked:  # writer(): the link, for everybody except an admin who changes or deletes
            return self.reply(route, 403, {'error': 'not_linked'}, no_store)
        if method == 'DELETE':
            return self.delete_story(route, uid, story_id, query, admin)
        try:
            raw = json.loads(request.post_data or 'null')
        except ValueError:
            return self.reply(route, 400, {'error': 'validation', 'code': 'request_invalid'}, no_store)
        if method == 'PUT' and not STORY_ID.fullmatch(story_id or ''):
            return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
        parsed, code = self.parse_write(raw, 'create' if method == 'POST' else 'update')
        if code:
            return self.reply(route, 400, {'error': 'validation', 'code': code}, no_store)
        if method == 'POST':
            existing = self.stories.get(parsed['id'])
            if parsed['id'] in self.tombstones:
                return self.reply(route, 409, {'error': 'story_exists'}, no_store)
            if existing:
                same = (existing['authorUid'] == uid and existing['title'] == parsed['title'] and existing['language'] == parsed['language']
                        and [item['fileId'] for item in existing['photos']] == (parsed['photos'] or [])
                        and [(item['personId'], item['via']) for item in existing['participants']] == [(item['personId'], item['via']) for item in parsed['participants']]
                        and [(segment['type'], segment.get('text'), segment.get('personId')) for segment in existing['body']] == [(segment['type'], segment.get('text'), segment.get('personId')) for segment in parsed['body']])
                if same:
                    return self.reply(route, 200, {'story': self.story_view(uid, existing)}, no_store)
                return self.reply(route, 409, {'error': 'story_exists'}, no_store)
            refs, failure, made, consumed = self.finalize_photos(uid, parsed['id'], parsed['photos'], None)
            if failure:
                return self.reply(route, 400, {'error': 'validation', 'code': failure[0], **({'index': failure[1]} if failure[1] is not None else {})}, no_store)
            story, code = self.build_story(parsed, uid, parsed['id'], photos=refs)
            if code:
                return self.reply(route, 400, {'error': 'validation', 'code': code}, no_store)
            self.commit_photos(made, consumed, [])
            self.stories[story['id']] = story
            return self.reply(route, 201, {'story': self.story_view(uid, story)}, no_store)
        previous = self.stories.get(story_id)
        if previous is None:
            return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
        if not admin and previous['authorUid'] != uid:
            return self.reply(route, 403, {'error': 'forbidden'}, no_store)
        if previous['version'] != parsed['baseVersion']:
            return self.reply(route, 409, {'error': 'version_conflict'}, no_store)
        refs, failure, made, consumed = self.finalize_photos(uid, story_id, parsed['photos'], previous)
        if failure:
            return self.reply(route, 400, {'error': 'validation', 'code': failure[0], **({'index': failure[1]} if failure[1] is not None else {})}, no_store)
        story, code = self.build_story(parsed, uid, story_id, previous, photos=refs if parsed['photos'] is not None else None)
        if code:
            return self.reply(route, 400, {'error': 'validation', 'code': code}, no_store)
        self.commit_photos(made, consumed, [item['fileId'] for item in previous['photos'] if item['fileId'] not in {ref['fileId'] for ref in story['photos']}], story_id)
        self.stories[story_id] = story
        return self.reply(route, 200, {'story': self.story_view(uid, story)}, no_store)

    # -- the photos of the stories (STORY-034): what platform-api does in stories/photos.ts -------------------------------------
    def finalize_photos(self, uid, story_id, requested, previous):
        """The photos of a write: (refs, failure (code, index) | None, objects to create, incoming to consume). A photo the story has is kept;
        a new one is taken from the incoming file of the writer and checked by its bytes. Nothing is written here."""
        if requested is None:
            return None, None, {}, []
        kept = {item['fileId']: item for item in (previous or {}).get('photos', [])}
        refs, made, consumed = [], {}, []
        for index, file_id in enumerate(requested):
            if file_id in kept:
                refs.append(kept[file_id])
                continue
            entry = self.incoming.get((uid, file_id))
            if entry is None:
                return None, ('photo_missing', index), {}, []
            data, _declared = entry
            if len(data) > PHOTO_BYTES:
                return None, ('photo_too_large', index), {}, []
            kind = sniff(data)
            if kind is None:
                return None, ('photo_type', index), {}, []
            from PIL import Image, ImageOps
            converted = kind in ('image/heic', 'image/heif')
            try:
                if converted:  # the server converts HEIC; here a stand-in picture of the size of the synthetic fixture
                    picture = Image.new('RGB', (96, 64), (120, 160, 120))
                    buffer = io.BytesIO()
                    picture.save(buffer, 'JPEG', quality=95)
                    stored, kind = buffer.getvalue(), 'image/jpeg'
                else:
                    picture = Image.open(io.BytesIO(data))
                    picture.load()
                    stored = data
                shown = ImageOps.exif_transpose(picture)
                preview = shown.copy()
                preview.thumbnail((480, 480))
                buffer = io.BytesIO()
                preview.convert('RGB').save(buffer, 'WEBP', quality=80)
                thumb = buffer.getvalue()
            except Exception:
                return None, ('photo_unreadable', index), {}, []
            base = f'{FINAL}/{story_id}/{file_id}'
            made[f'{base}/original.{EXTENSIONS[kind]}'] = stored
            made[f'{base}/thumb.webp'] = thumb
            refs.append({'fileId': file_id, 'contentType': kind, 'size': len(stored), 'width': shown.size[0], 'height': shown.size[1],
                         'sha256': sha256(stored), **({'convertedFrom': 'heic'} if converted else {}),
                         'thumb': {'size': len(thumb), 'width': preview.size[0], 'height': preview.size[1], 'sha256': sha256(thumb)}})
            consumed.append((uid, file_id))
        return refs, None, made, consumed

    def commit_photos(self, made, consumed, removed, story_id=None):
        self.objects.update(made)
        for key in consumed:
            self.incoming.pop(key, None)
        for file_id in removed:
            self.drop_objects(f'{FINAL}/{story_id}/{file_id}/')

    def drop_objects(self, prefix):
        for name in [name for name in self.objects if name.startswith(prefix)]:
            del self.objects[name]

    def storage_objects(self):
        """Objects of the story photos in Cloud Storage: the final ones and the uploads nobody has used yet."""
        return {'final': sorted(name for name in self.objects if name.startswith(FINAL + '/')),
                'incoming': sorted(f'{INCOMING}/{uid}/{file_id}' for uid, file_id in self.incoming)}

    def expire_incoming(self):
        """The lifecycle rule of the bucket (family:storage): what nobody used is gone after a day or two."""
        self.incoming.clear()

    def upload_photo(self, route, request, uid, query):
        """Create in the incoming prefix: storage.rules of platform (Google account, access, a link, own folder, no overwrite, 1 byte to 10 MiB,
        an image type, no custom metadata)."""
        if self.upload_faults:
            fault = self.upload_faults.pop(0)
            if fault == 'store-abort':  # the file arrived, the answer did not
                match = re.fullmatch(INCOMING + r'/([^/]+)/([A-Za-z0-9]{20})', (query.get('name') or [''])[0])
                if match and match.group(1) == uid:
                    self.incoming[(uid, match.group(2))] = (request.post_data_buffer or b'', request.headers.get('content-type', '').split(';')[0].strip())
                return route.abort('internetdisconnected')
            return route.abort('internetdisconnected') if fault == 'abort' else self.reply(route, fault, {'error': {'code': fault}})
        name = (query.get('name') or [''])[0]
        match = re.fullmatch(INCOMING + r'/([^/]+)/([A-Za-z0-9]{20})', name)
        data = request.post_data_buffer or b''
        declared = request.headers.get('content-type', '').split(';')[0].strip()
        if (not match or match.group(1) != uid or self.access.get(uid) not in ('viewer', 'editor', 'admin') or not self.linked(uid)
                or (uid, match.group(2)) in self.incoming or not 0 < len(data) <= PHOTO_BYTES or declared not in UPLOAD_TYPES
                or 'token' in query or any(key.startswith('firebaseStorage') for key in query)):
            return self.reply(route, 403, {'error': {'code': 403}})
        self.incoming[(uid, match.group(2))] = (data, declared)
        self.reply(route, 200, {'name': name, 'bucket': BUCKET, 'size': str(len(data)), 'contentType': declared})

    def delete_upload(self, route, uid, name):
        match = re.fullmatch(INCOMING + r'/([^/]+)/([A-Za-z0-9]{20})', name)
        if not match or match.group(1) != uid:  # only the owner deletes in the incoming prefix; a final object is never deleted by a client
            return self.reply(route, 403, {'error': {'code': 403}})
        if (uid, match.group(2)) not in self.incoming:
            return self.reply(route, 404, {'error': {'code': 404}})
        del self.incoming[(uid, match.group(2))]
        self.reply(route, 204, b'')

    def delete_story(self, route, uid, story_id, query, admin):
        no_store = {'cache-control': 'no-store'}
        version = (query.get('baseVersion') or [''])[0]
        if not re.fullmatch(r'[1-9][0-9]{0,8}', version):
            return self.reply(route, 400, {'error': 'validation', 'code': 'request_invalid'}, no_store)
        if not STORY_ID.fullmatch(story_id or ''):
            return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
        if story_id in self.tombstones:  # a repeated DELETE finishes a cleanup: only for the author or an admin
            if not admin and self.tombstones[story_id] != uid:
                return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
            return self.reply(route, 204, b'', no_store)
        previous = self.stories.get(story_id)
        if previous is None:
            return self.reply(route, 404, {'error': 'story_not_found'}, no_store)
        if not admin and previous['authorUid'] != uid:
            return self.reply(route, 403, {'error': 'forbidden'}, no_store)
        if previous['version'] != int(version):
            return self.reply(route, 409, {'error': 'version_conflict'}, no_store)
        del self.stories[story_id]
        self.comments.pop(story_id, None)  # the comments go with the story (STORY-037)
        self.likes.pop(story_id, None)  # and the likes (STORY-038)
        self.drop_objects(f'{FINAL}/{story_id}/')  # the objects of the photos go with the story
        self.tombstones[story_id] = previous['authorUid']
        return self.reply(route, 204, b'', no_store)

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
        match = re.fullmatch(r'/v0/b/([^/]+)/o(?:/(.+))?', parts.path)
        uid = self.identity(request, 'Firebase')
        if not match or match.group(1) != BUCKET:
            return self.reply(route, 404, {})
        if uid is None:
            return self.reply(route, 401, {'error': {'code': 401}})
        query = parse_qs(parts.query)
        if request.method == 'POST':
            return self.upload_photo(route, request, uid, query)
        if request.method == 'DELETE' and match.group(2):
            return self.delete_upload(route, uid, unquote(match.group(2)))
        if not match.group(2) or query.get('alt') != ['media']:
            return self.reply(route, 404, {})
        if 'token' in query or self.access.get(uid) not in ('viewer', 'editor', 'admin'):
            return self.reply(route, 403, {'error': {'code': 403}})
        name = unquote(match.group(2))
        if name.startswith(INCOMING + '/'):  # nobody reads an upload back
            return self.reply(route, 403, {'error': {'code': 403}})
        owner = next((pid for pid, doc in self.documents.items() if name in (doc['thumb']['object'], doc['original']['object'])), None)
        fault = self.photo_fault.get(owner)
        if name not in self.objects or fault in (404, 403):
            return self.reply(route, fault or 404, {'error': {'code': fault or 404}})
        if fault == 'broken':
            return self.reply(route, 200, b'not an image', content_type='image/jpeg')
        content_type = {'png': 'image/png', 'webp': 'image/webp'}.get(name.rsplit('.', 1)[-1], 'image/jpeg')
        self.reply(route, 200, self.objects[name], content_type=content_type)
