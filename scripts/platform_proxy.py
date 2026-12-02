"""Local editor and the platform write API after the switch to Firestore (STORY-024, stage C).

Owner decisions Q4/Q5 (01.12.2026): the browser signs in with Google only on http://localhost through the Firebase
Web app of the platform project; the API does not list localhost in CORS, so the local editor server forwards
the requests itself, with the user's Firebase ID token in Authorization. This repository keeps no roles or ACL:
whether the account may edit is decided only by the API (access/{uid} in platform).

The configuration is Data/Project/platform-web.json (outside Git; example: examples/platform-web.example.json):
    {"apiKey": ..., "authDomain": ..., "projectId": ..., "appId": ..., "apiBase": "https://<platform-api>"}
Optional "authEmulator": "http://127.0.0.1:9099" (Firebase Auth emulator; only with a local apiBase).
projectId must be the project of the source-of-truth flag. The token is never stored or logged here.
"""
import http.client
import json
from pathlib import Path
import re
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import family_store

CONFIG_NAME = 'platform-web.json'
PREFIX = '/v1/family-tree'
TIMEOUT = 30
FIREBASE_KEYS = ('apiKey', 'authDomain', 'projectId', 'appId')
TOKEN = re.compile(r'^Bearer [A-Za-z0-9._-]+$')
LOCAL_HOSTS = {'127.0.0.1', 'localhost', '[::1]', '::1'}

# Polish texts as the editor shows them (translated by locales/*.json like every other editor message).
SIGN_IN = 'Źródłem danych jest baza Firestore. Aby edytować, zaloguj się kontem Google: Menu → „Zaloguj się przez Google”.'
CONFIG_MISSING = ('Brak pliku Data/Project/platform-web.json z konfiguracją logowania do bazy. '
                  'Edytor działa tylko do odczytu.')
CONFIG_INVALID = ('Plik Data/Project/platform-web.json jest niepełny lub dotyczy innego projektu niż baza. '
                  'Edytor działa tylko do odczytu.')
LOCALHOST_ONLY = 'Logowanie działa tylko pod adresem localhost. Otwórz edytor przez przycisk „Otwórz na localhost”.'
CONFLICT = ('Dane tej osoby zmieniły się w bazie po otwarciu formularza. Nic nie zapisano, Twoje pola pozostają '
            'w formularzu: skopiuj je, odśwież stronę i wprowadź zmiany ponownie.')
UNAUTHORIZED = 'Sesja logowania wygasła lub jest nieważna. Zaloguj się ponownie; Twoje pola pozostają w formularzu.'
FORBIDDEN = 'To konto Google nie ma prawa edycji drzewa. Nic nie zapisano.'
DISABLED = 'Zapis przez API jest wyłączony na serwerze platformy. Nic nie zapisano.'
UNAVAILABLE = 'Baza jest chwilowo niedostępna. Nic nie zapisano; spróbuj ponownie.'
NETWORK = 'Brak połączenia z API platformy. Nic nie zapisano; spróbuj ponownie.'
RATE_LIMITED = 'Zbyt wiele żądań. Odczekaj chwilę i spróbuj ponownie.'
TOO_LARGE = 'Żądanie jest zbyt duże. Nic nie zapisano.'
REJECTED = 'Serwer odrzucił zmianę (kod: {value}). Nic nie zapisano.'
OUTCOME_UNKNOWN = ('Połączenie z API przerwało się po wysłaniu zmiany: nie wiadomo, czy została zapisana. '
                   'Odśwież stronę i sprawdź dane przed ponownym zapisem; Twoje pola pozostają w formularzu.')
SAVED_REFRESH = ('Zapisano w bazie Firestore, ale nie udało się wczytać aktualnych danych. '
                 'Odśwież stronę przed dalszą edycją.')
SOURCE_FAILED = 'Nie udało się wczytać danych z bazy.'
# Loading the records after the sign-in (nothing is being saved there).
LOAD_UNAUTHORIZED = 'Sesja logowania wygasła lub jest nieważna. Zaloguj się ponownie.'
LOAD_FORBIDDEN = 'To konto Google nie ma prawa edycji drzewa. Nie wczytano danych z bazy.'
LOAD_DISABLED = 'Zapis przez API jest wyłączony na serwerze platformy. Nie wczytano danych z bazy.'
LOAD_NETWORK = 'Brak połączenia z API platformy. Nie wczytano danych z bazy; spróbuj ponownie.'
LOAD_UNAVAILABLE = 'Baza jest chwilowo niedostępna. Nie wczytano danych; spróbuj ponownie.'
CODE = re.compile(r'[a-z_]{1,40}')


class _NoRedirect(HTTPRedirectHandler):
    """A redirect would copy the token to another address (maybe over http): refuse every one."""
    def redirect_request(self, *args, **kwargs):
        return None


_OPEN = build_opener(_NoRedirect).open


def urlopen(request, timeout):
    return _OPEN(request, timeout=timeout)


class PlatformError(Exception):
    """A refusal to show in the editor: HTTP status for the browser, Polish message, optional API error code."""
    def __init__(self, status, message, code=None):
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


def config_path(root):
    return Path(root) / family_store.PROJECT / CONFIG_NAME


def _local(url):
    return urlsplit(url).hostname in LOCAL_HOSTS


def firestore_mode(root):
    """None while the editor writes Data/ (no flag, or a checkout is open: behaviour unchanged).
    Otherwise {'lock', 'config'} when the platform config is usable, or {'lock', 'error'} with a message."""
    lock = family_store.local_writes_lock(root)
    if not lock or lock.get('source') != 'firestore':
        return None
    path = config_path(root)
    if not path.is_file():
        return {'lock': lock, 'error': CONFIG_MISSING}
    try:
        config = family_store.read_json(path)
    except (OSError, ValueError):
        return {'lock': lock, 'error': CONFIG_INVALID}
    if not isinstance(config, dict) or any(not isinstance(config.get(key), str) or not config[key]
                                           for key in (*FIREBASE_KEYS, 'apiBase')):
        return {'lock': lock, 'error': CONFIG_INVALID}
    base = urlsplit(config['apiBase'])
    emulator = config.get('authEmulator')
    if (config['projectId'] != lock.get('project') or base.query or base.fragment
            or not (base.scheme == 'https' and base.hostname or base.scheme == 'http' and _local(config['apiBase']))
            or emulator is not None and not (isinstance(emulator, str) and _local(emulator) and _local(config['apiBase']))):
        return {'lock': lock, 'error': CONFIG_INVALID}
    return {'lock': lock, 'config': config}


def public_config(mode, port):
    """What /api/state tells the browser: the Firebase Web config (public by design) and the localhost address."""
    if 'error' in mode:
        return {'project': mode['lock'].get('project'), 'error': mode['error']}
    config = mode['config']
    return {'project': config['projectId'], 'firebase': {key: config[key] for key in FIREBASE_KEYS},
            'authEmulator': config.get('authEmulator'), 'loginUrl': f'http://localhost:{port}/',
            'signIn': SIGN_IN, 'localhostOnly': LOCALHOST_ONLY, 'loadNetwork': LOAD_NETWORK}


def call(config, method, path, authorization, body=None, opener=urlopen):
    """One API request with the user's token. Returns the JSON body of a 2xx answer, raises PlatformError otherwise."""
    if not authorization or not TOKEN.match(authorization):
        raise PlatformError(401, UNAUTHORIZED, 'unauthorized')
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    headers = {'Authorization': authorization, 'Accept': 'application/json'}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    request = Request(config['apiBase'].rstrip('/') + PREFIX + path, data=data, method=method, headers=headers)
    writes = method != 'GET'
    try:
        with opener(request, timeout=TIMEOUT) as response:
            raw = response.read()
    except HTTPError as error:
        try:
            answer = json.loads(error.read())
        except (ValueError, OSError):
            answer = {}
        raise refusal(error.code, answer if isinstance(answer, dict) else {}) from None
    except (URLError, OSError, ValueError, http.client.HTTPException) as error:  # IncompleteRead is not an OSError
        reason = getattr(error, 'reason', error)
        if writes and not isinstance(reason, (ConnectionRefusedError, socket.gaierror)):
            # The request may have reached the API (timeout, reset): the save may have happened.
            raise PlatformError(502, OUTCOME_UNKNOWN, 'outcome_unknown') from None
        raise PlatformError(502, NETWORK, 'network') from None
    try:
        return json.loads(raw)
    except ValueError:
        if writes:
            raise PlatformError(502, OUTCOME_UNKNOWN, 'outcome_unknown') from None
        raise PlatformError(503, UNAVAILABLE, 'source_invalid') from None


def refusal(status, answer):
    """API status and error body (routes.ts of platform) -> PlatformError with the editor's message."""
    error, code = answer.get('error'), answer.get('code')
    if status == 409 or code == 'version_conflict':
        return PlatformError(409, CONFLICT, 'version_conflict')
    if status == 401:
        return PlatformError(401, UNAUTHORIZED, 'unauthorized')
    if status == 403:
        return PlatformError(403, FORBIDDEN, error if isinstance(error, str) and CODE.fullmatch(error) else 'forbidden')
    if status == 404:
        return PlatformError(503, DISABLED, 'not_found')
    if status == 413:
        return PlatformError(413, TOO_LARGE, 'request_too_large')
    if 300 <= status < 400:  # redirects are refused (_NoRedirect): the token stays with the configured address
        return PlatformError(503, UNAVAILABLE, 'redirect')
    if status == 429:
        return PlatformError(429, RATE_LIMITED, 'rate_limited')
    if status == 400:
        code = code if isinstance(code, str) and CODE.fullmatch(code) else 'request_invalid'
        return PlatformError(400, REJECTED.replace('{value}', code), code)
    return PlatformError(503, UNAVAILABLE, error if isinstance(error, str) and CODE.fullmatch(error) else 'unavailable')


def for_reading(error):
    """The same refusal worded for loading the records (GET /source after the sign-in) instead of saving."""
    if error.code in ('config', 'localhost_only', 'rate_limited'):
        return error
    message = {'unauthorized': LOAD_UNAUTHORIZED, 'not_found': LOAD_DISABLED, 'network': LOAD_NETWORK}.get(error.code)
    if error.status == 403:
        message = LOAD_FORBIDDEN
    return PlatformError(error.status, message or LOAD_UNAVAILABLE, error.code)


def source(config, authorization, opener=urlopen):
    """GET /source -> (data, translations, documentsVersion) as family_store keeps them in memory."""
    answer = call(config, 'GET', '/source', authorization, opener=opener)
    if (not isinstance(answer, dict) or answer.get('schema') != 'familyTree/source@1'
            or not isinstance(answer.get('data'), dict) or not isinstance(answer.get('translations'), dict)):
        raise PlatformError(503, UNAVAILABLE, 'source_invalid')
    translations = {}
    for lang in family_store.TRANSLATED:
        overlay = answer['translations'].get(lang) or {}
        translations[lang] = {'language': lang, 'people': overlay.get('people') or {}, 'issues': overlay.get('issues') or {}}
    return answer['data'], translations, answer.get('documentsVersion')


def api_request(request):
    """The editor's save request -> the PUT body (familyTree/person-change@1). Photos are handled before."""
    body = {key: request[key] for key in ('person', 'basePerson', 'baseMarriages', 'marriages') if key in request}
    if request.get('translation') is not None:
        body['translation'] = request['translation']
        body['baseTranslation'] = request.get('baseTranslation')
    return body


def save(config, authorization, person_id, body, opener=urlopen):
    return call(config, 'PUT', '/people/' + quote(person_id, safe=''), authorization, body, opener=opener)
