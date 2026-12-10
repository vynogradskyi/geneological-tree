"""Guest snapshot v4 (STORY-040): the public, reduced read views of the family tree as static files of the site.

The guest sees portrait, first name, last name, years and the birth city, so these files carry nothing else. The views
of scripts/view_model.py (contract familyTree/view@1, what the family API sends to a signed-in member) are reduced by an
ALLOW-LIST (not a block-list): a field that is not listed below is never written, and verify_files() fails the build
(and the CI of the hosted site) on any key that is not listed, in any file. Files under data/view/ (compact JSON, no
trailing newline) and the portraits (a separate file per portrait, named by the hash of its content):

    data/view/meta.json              {schema, treeVersion, documentsVersion, updatedOn, isExample, family, presentation,
                                      credits, portraits}; portraits maps a person ID to {thumb, width, height}
    data/view/tree.json              {schema, kind, treeId, version, sourceVersion, languages, rootPersonId, personOrder,
                                      people {id: {Mommy, Daddy, siblings, hasPortrait}}, relationships [{id, type,
                                      personIds, status, previousRelationshipId}]}
    data/view/people.{lang}.json     {schema, kind, treeId, language, version, people {id: card}}; a card has only
                                      id, firstName, lastName, birthYear, deathYear, isLiving, birthDateNote,
                                      deathDateNote, birthPlace {city}; empty values are not written (id always); a
                                      language other than pl adds `translation` with the same field names only
    data/view/config.json            optional public web configuration of the family mode (STORY-027)
    photos/thumb/<sha12>.jpg         portrait thumbnail (scripts/photo_thumbs.py), sha12 = first 12 hex digits of its sha256
    web/family-data.js               the same views in one file for the offline `file://` package (guest_data_js)

Not published (owner decisions of 10.12.2026, D1-D5): Details files, full birth and death dates, patronymic, notes, death
place, maiden and previous names, title, occupation, circumstances of death, region and country of the birth place,
marriage years, open questions, the original portraits and data/tree*.json. A year note (`birthDateNote`,
`deathDateNote`) that holds a day, a month or a full date is trimmed to its year in the public copy, or replaced by the
"circa" word of the language when it cannot be reduced safely; the build never stops on a note and logs person IDs and counts
only (the database and the family mode keep the full note). The contract of the guest files is familyTree/guest-snapshot@2 (manifest version 4); their views carry
their own schema name familyTree/guest-view@2, so no client mistakes them for the API views.
"""
import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re

import family_store
import firestore_model
import view_model
from family_store import LANGUAGES

SNAPSHOT_SCHEMA = 'familyTree/guest-snapshot@2'
GUEST_VIEW_SCHEMA = 'familyTree/guest-view@2'
MANIFEST_VERSION = 4
DATA_FILE = 'web/family-data.js'  # the offline package reads the guest views from here (readonly_assets.DATA_FILE)
CONFIG_SCHEMA = 'familyTree/web-config@1'
VIEW_DIR = 'data/view'
THUMB_DIR = 'photos/thumb'
META = f'{VIEW_DIR}/meta.json'
CONFIG = f'{VIEW_DIR}/config.json'  # optional, written by the family publication (outside Git)
MAX_FILES = 5000
REPOSITORY = Path(__file__).resolve().parents[1]


def dumps(value):
    """The bytes of the family API: JSON.stringify of the view (no spaces, no escaping of non-ASCII text)."""
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


def thumb_name(content):
    return f'{THUMB_DIR}/{hashlib.sha256(content).hexdigest()[:12]}.jpg'


def thumbnails(payload):
    """{person id: thumbnail bytes} of the offline payload: the same bytes as the portraits of the offline snapshot."""
    result = {}
    for pid, uri in payload['thumbnails'].items():
        prefix = 'data:image/jpeg;base64,'
        if not uri.startswith(prefix):
            raise ValueError('Miniatura portretu nie jest obrazem JPEG.')
        result[pid] = base64.b64decode(uri[len(prefix):])
    return result


# ---- The allow-lists of the guest snapshot (STORY-040). Everything else is dropped by reduce_* and refused by verify_files.
TREE_KEEP = ('Mommy', 'Daddy', 'siblings', 'hasPortrait')
MARRIAGE_KEEP = ('id', 'type', 'personIds', 'status', 'previousRelationshipId')
CARD_KEEP = ('id', 'firstName', 'lastName', 'birthYear', 'deathYear', 'isLiving', 'birthDateNote', 'deathDateNote',
             'birthPlace')
HINT_KEEP = ('firstName', 'lastName', 'birthDateNote', 'deathDateNote', 'birthPlace')  # the fields `translation` may name
TREE_VIEW_KEYS = ('schema', 'kind', 'treeId', 'version', 'sourceVersion', 'languages', 'rootPersonId', 'personOrder',
                  'people', 'relationships')
PEOPLE_VIEW_KEYS = ('schema', 'kind', 'treeId', 'language', 'version', 'people')
META_KEYS = ('schema', 'treeVersion', 'documentsVersion', 'updatedOn', 'isExample', 'family', 'presentation', 'credits',
             'portraits')
FAMILY_KEYS = ('treeId', 'rootPersonId', 'languages', 'people', 'signIn')
PORTRAIT_KEYS = ('thumb', 'width', 'height')
CREDIT_KEYS = ('personId', 'sourcePage', 'author', 'license', 'licenseUrl')
PRESENTATION_KEYS = ('version', 'layout', 'colors')
TRANSLATION_KEYS = ('pl', 'stale', 'missing')
NOTE_FIELDS = ('birthDateNote', 'deathDateNote')


class GuestSnapshotError(ValueError):
    """A guest file would carry something that is not on the allow-list (nothing is written then)."""


def _empty(value):
    return value is None or value == '' or value == [] or value == {}


def _reduced(fields):
    """The kept fields of a card (or of the Polish values of a translation hint), empty values left out."""
    result = {}
    for key in CARD_KEEP:
        if key == 'id' or key not in fields:
            continue
        value = fields[key]
        if key == 'birthPlace':
            value = {'city': value['city']} if isinstance(value, dict) and not _empty(value.get('city')) else None
        if not _empty(value):
            result[key] = value
    return result


def reduce_tree(view):
    return {'schema': GUEST_VIEW_SCHEMA, **{k: view[k] for k in TREE_VIEW_KEYS if k not in ('schema', 'people', 'relationships')},
            'people': {pid: {k: p[k] for k in TREE_KEEP if k in p} for pid, p in view['people'].items()},
            'relationships': [{k: r[k] for k in MARRIAGE_KEEP if k in r} for r in view['relationships']]}


def reduce_people(view):
    people = {}
    for pid, card in view['people'].items():
        person = {'id': pid, **_reduced(card)}
        hint = card.get('translation')
        if hint is not None:  # a language other than Polish: the hint of a field that is not on the card is not kept either
            person['translation'] = {
                'pl': {k: v for k, v in _reduced(hint.get('pl', {})).items() if k != 'id'},
                'stale': [k for k in hint.get('stale', []) if k in HINT_KEEP],
                'missing': [k for k in hint.get('missing', []) if k in HINT_KEEP]}
        people[pid] = person
    return {'schema': GUEST_VIEW_SCHEMA, **{k: view[k] for k in PEOPLE_VIEW_KEYS if k not in ('schema', 'people')}, 'people': people}


# The rule for the notes of a year (`birthDateNote`, `deathDateNote`), which the guest sees next to the year. It fails closed: a note
# is kept as it is only when it holds no day, no month and no full date, whatever the language or the way of writing; otherwise
# sanitize_note below trims it. The text of a note is never put into a message.
#   1. Explicit forms: numbers written like a date (12.03.1920, 1920-03-12, 1920.03, 3/1920, 1 3 1920, 15.VI.1920), the names of the
#      months in PL / RU / UK / EN, their abbreviations next to a number (12 lip 1920, lip. 1920, 12 янв.), a day (dnia 12, 12-go,
#      12 числа, 12th).
#   2. Whatever number is left once the harmless uses are taken away (a year of four digits, a decade "lat 50.", an age or a span "10 lat
#      młodsza", "3 years") is a day or a month: the note is trimmed (sanitize_note).
# "circa", "około", "przed 1917", "1936 lub 1937", "ok. 1909, 10 lat młodsza od siostry", "koniec lat 90. XX w.", "XIX wiek", "zima" pass;
# "3-4" or "akt nr 12" are trimmed away (the public copy gets a "circa" word).
_WORD = r'(?<![^\W\d_])'          # a letter does not come before ...
_END = r'(?![^\W\d_])'            # ... and does not follow
_MONTH_WORDS = (  # whole words only: "czerwony" or "grudge" are not months
    r'stycz(?:nia|nie|niu|eń|en)|lut(?:ego|ym|y)|marc(?:a|u)|marzec|kwie(?:tnia|tniu|cień|cien)|maj(?:a|u)?|czerw(?:ca|cu|iec)|lip(?:ca|cu|iec)|'
    r'sierp(?:nia|niu|ień|ien)|wrze(?:śnia|snia|śniu|sniu|sień|sien)|pa[zź]dziernik(?:a|u)?|listopad(?:a|zie)?|grud(?:nia|niu|zień|zien)|'
    r'январ[яьюе]|феврал[яьюе]|март(?:а|е|у)?|апрел[яьюе]|ма[яйе]|июн[яьюе]|июл[яьюе]|август(?:а|е|у)?|сентябр[яьюе]|октябр[яьюе]|ноябр[яьюе]|декабр[яьюе]|'
    r'січн[яюі]|січень|лют(?:ий|ого|ому|ім)|берез(?:ень|ня|ні)|квіт(?:ень|ня|ні)|трав(?:ень|ня|ні)|червн[яюі]|червень|липн[яюі]|липень|'
    r'серп(?:ень|ня|ні)|верес(?:ень|ня|ні)|жовт(?:ень|ня|ні)|листопад(?:а|і)?|груд(?:ень|ня|ні)|'
    r'styczniem|kwietniem|czerwcem|lipcem|sierpniem|wrześniem|wrzesniem|październikiem|pazdziernikiem|listopadem|grudniem|majem|marcem|'   # instrumental
    r'январ[её]м|феврал[её]м|мартом|апрел[её]м|маем|июн[её]м|июл[её]м|августом|сентябр[её]м|октябр[её]м|ноябр[её]м|декабр[её]м|'
    r'january|february|march|april|june|july|august|september|october|november|december')
# abbreviations count only next to a number (a day or a year): "Jan" or "lis" alone are names and words
_MONTH_ABBREVIATIONS = (r'sty|lut|mar|kwi|maj|cze|lip|sie|wrz|pa[zź]|lis|gru|янв|февр|мар|апр|июн|июл|авг|сент?|окт|нояб|дек|січ|лют|бер|квіт|'
                        r'трав|черв|лип|серп|вер|жовт|лист|груд|jan|feb|apr|jun|jul|aug|sept?|oct|nov|dec|may')
_ROMAN_MONTH = r'(?:XII|XI|IX|VIII|VII|VI|IV|V|III|II|X|I)'
_DATE_NOTE = re.compile(
    r'(?<!\d)\d{1,2}\s*[./-]\s*\d{1,2}(?!\d)(?:\s*[./-]\s*\d{2,4})?'                     # 12.03, 12/03/1920
    r'|(?<!\d)\d{4}\s*[./-]\s*(?:0?[1-9]|1[0-2])(?!\d)'                                    # 1920-03, 1920.03, 1920/3
    r'|(?<!\d)\d{1,2}\s*[./-]\s*\d{4}(?!\d)|(?<!\d)\d{1,2}\s+\d{1,2}\s+\d{4}(?!\d)'         # 03.1920, 12-1920, 1 3 1920
    r'|(?<!\d)\d{1,2}\s*[./ -]\s*' + _ROMAN_MONTH + _END + r'|' + _WORD + _ROMAN_MONTH + r'\s*[./-]?\s*\d{4}(?!\d)'   # 15.VI.1920, 3 III, VI 1920
    r'|(?<!\d)\d{4}(?:\s*r\.?)?\s*[(,/-]\s*' + _ROMAN_MONTH + r'\)?' + _END +                            # 1920 (VI), 1920 r., VI
    r'|(?<!\d)\d{1,2}\s*-?\s*(?:go|го|ого|е|st|nd|rd|th)' + _END + r'|(?<!\d)\d{1,2}\s+(?:числа|числа|dnia)' + _END + r'|' + _WORD + r'dnia\s+\d{1,2}(?!\d)'
    r'|' + _WORD + r'(?:' + _MONTH_WORDS + r')' + _END +
    r'|(?<!\d)\d{1,2}\s*(?:' + _MONTH_ABBREVIATIONS + r')\.?' + _END + r'|' + _WORD + r'(?:' + _MONTH_ABBREVIATIONS + r')\.?\s*\d{1,4}(?!\d)', re.I)
_HARMLESS = re.compile(
    r'(?<!\d)\d{4}(?:\s*[–/-]\s*(?:\d{4}|\d{2}))?(?!\d)'                                    # a year, a range of years, 1920/21
    r'|' + _WORD + r'(?:lat\w*|лет|годы|годов|годах|роки|років|роках|years|decade\w*)\s*\d0(?:\.|' + _END + r')'  # lat 50., годы 90
    r'|(?<!\d)\d0\s*-?\s*(?:х|ых|их|ті|тих|s|ych|ties)' + _END +                            # 90-х, 1950s is a year, 50s
    r'|(?<!\d)\d{1,3}\s+(?:lat\w*|rok\w*|miesi\w+|year\w*|month\w*|год\w*|лет|месяц\w*|рок\w*|років|місяц\w*|dni|dzie\w+|days?|дн\w+)' + _END,
    re.I)


# "19th century", "XIX" with the English ordinal: a century, not a day.
_CENTURY = re.compile(r'(?<!\d)\d{1,2}(?:st|nd|rd|th)\s+century' + _END, re.I)


def note_has_date(text):
    """True when the text of a year note holds, or may hold, a day, a month or a full date (see the rule above)."""
    if not isinstance(text, str):
        return False
    text = _CENTURY.sub(' ', text)
    if _DATE_NOTE.search(text):
        return True
    return bool(re.search(r'(?<!\d)\d{1,3}(?!\d)', _HARMLESS.sub(' ', text)))


# The public guest build never fails on a note: a note that holds a day, a month or a full date is trimmed to the year it names
# (the database and the family mode keep the full note). A note that cannot be reduced safely is replaced by a neutral "circa" word of
# the language, so the card keeps its approximate mark "~". The text of a note is never put into a message: only IDs and counts.
_SUFFIX = r'(?:st|nd|rd|th|-?go|-?го|-?ого|-?е)?'
_MON = r'(?:' + _MONTH_WORDS + r'|(?:' + _MONTH_ABBREVIATIONS + r')\.?|' + _ROMAN_MONTH + r')'
_TO_YEAR = tuple(re.compile(pattern, re.I) for pattern in (
    r'(?<!\d)(?:\d{1,2}\s*[./-]\s*){1,2}(\d{4})(?!\d)',                                       # 12.03.1920, 03.1920, 12-1920
    r'(?<!\d)(\d{4})\s*[./-]\s*(?:0?[1-9]|1[0-2])(?:\s*[./-]\s*(?:0?[1-9]|[12]\d|3[01]))?(?!\d)',  # 1920-03-12, 1920.03
    r'(?<!\d)\d{1,2}\s+\d{1,2}\s+(\d{4})(?!\d)',  # 1 3 1920
    r'(?<!\d)(?:dnia\s+)?\d{1,2}' + _SUFFIX + r'\s*[./ -]?\s*' + _MON + _END + r'\s*[./-]?\s*,?\s*(\d{4})(?!\d)',   # 12 marca 1920, 15.VI.1920
    _WORD + _MON + r'\s*[./-]?\s*\d{1,2}' + _SUFFIX + r'\s*,\s*(\d{4})(?!\d)',                    # March 12, 1920
    _WORD + _MON + r'\s*[./-]?\s*(\d{4})(?!\d)',                                                # marzec 1920, VI 1920, lip. 1920
))
_TO_NOTHING = tuple(re.compile(pattern, re.I) for pattern in (
    r'(?<!\d)(?:dnia\s+)?\d{1,2}' + _SUFFIX + r'\s*[./ -]?\s*' + _MON + _END,                  # 12 marca, 3 III
    _WORD + r'(?:' + _MONTH_WORDS + r')' + _END,                                                  # a month alone
    _WORD + r'dnia\s+\d{1,2}(?!\d)|(?<!\d)\d{1,2}\s+числа' + _END + r'|(?<!\d)\d{1,2}\s*-?\s*(?:go|го|ого|th|st|nd|rd)' + _END,  # a bare day
    r'(?<!\d)\d{1,2}\s*[./-]\s*\d{1,2}(?!\d)',                                                 # 12.03
))
CIRCA = {'pl': 'około', 'ru': 'около', 'en': 'circa', 'uk': 'близько'}


def sanitize_note(text, lang):
    """(note, outcome) for the guest: outcome is None (kept as it is), 'trimmed' (dates cut to the year) or 'dropped' (replaced
    by the "circa" word of the language because the note could not be reduced safely)."""
    if not isinstance(text, str) or not note_has_date(text):
        return text, None
    out = _CENTURY.sub(lambda m: m.group(0).replace(' ', '\u00a0'), text)  # keep "19th century" away from the day rules
    for pattern in _TO_YEAR:
        out = pattern.sub(r'\1', out)
    for pattern in _TO_NOTHING:
        out = pattern.sub(' ', out)
    out = re.sub(r'\(\s*\)', ' ', out)                                                   # brackets that held only a day or a month
    out = re.sub(r'^(?:(?:of|in|w|we|в|во|у)\s+)+(?=\d{4}(?!\d))', '', out.strip(), flags=re.I)        # a preposition left in front of the year alone
    out = re.sub(r'(?<!\d)(\d{4})\s*[–-]\s*\1(?!\d)', r'\1', out)                          # 12.03.1920-15.03.1920
    out = re.sub(r'\s+', ' ', out.replace('\u00a0', ' ')).strip(' ,;:-')
    out = re.sub(r'\s+([,;:])', r'\1', out)
    out = re.sub(r'(?<!\d)(\d{4})(\s*(?:,|;|/|lub|albo|or|i|и|или|та|або)\s*\1)+(?!\d)', r'\1', out, flags=re.I)  # 12.03.1920 or 13.03.1920
    if re.search(r'(?<!\d)\d{4}(?!\d)', out) and not note_has_date(out):  # a note that names no year after the cut is of no use
        return out, 'trimmed'
    return CIRCA[lang], 'dropped'


def sanitize_notes(view, lang, report=None):
    """The guest view with every year note free of a day, a month or a full date (never raises on a note). report, when given, gets
    (person ID, field, outcome) for each change: the IDs and the counts are what the build prints, never the text."""
    for pid, person in view['people'].items():
        hints = person.get('translation', {}).get('pl')
        for holder, hint_lang in ((person, lang), (hints, 'pl')):
            if holder is None:
                continue
            for field in NOTE_FIELDS:
                if holder.get(field) is None:
                    continue
                holder[field], outcome = sanitize_note(holder[field], hint_lang)
                if outcome and report is not None and (pid, field, outcome) not in report:
                    report.append((pid, field, outcome))
    return view


def notes_summary(report):
    """One line for the build log: counts and person IDs only."""
    if not report:
        return 'Year notes: none had to be trimmed.'
    kinds = {kind: sorted({f'{pid} {field}' for pid, field, k in report if k == kind}) for kind in ('trimmed', 'dropped')}
    return 'Year notes in the public snapshot: ' + '; '.join(f'{len(v)} {kind} ({", ".join(v)})' for kind, v in kinds.items() if v) + '.'


def reduced_views(documents, report=None):
    """{lang: people view} and the tree view of the guest snapshot, from the Firestore documents (no Details at all)."""
    tree_doc = view_model.tree_view(documents)
    people = {lang: sanitize_notes(reduce_people(view_model.people_view(documents, lang)), lang, report) for lang in LANGUAGES}
    return reduce_tree(tree_doc), people


def build(documents, payload, config=None, report=None):
    """The files {name: bytes} of the guest snapshot v4 (see the module doc).

    documents: Firestore documents of the tree (to_documents or a checked export); payload: build_html.build_payload
    of the same records (portrait thumbnails, presentation, credits); config: the public web configuration (web_config) or
    None. Raises GuestSnapshotError before anything is written when a file would carry a field that is not allowed."""
    tree, people = reduced_views(documents, report)
    files = {f'{VIEW_DIR}/tree.json': dumps(tree), **{f'{VIEW_DIR}/people.{lang}.json': dumps(view) for lang, view in people.items()}}
    portraits = {}
    from PIL import Image
    for pid, content in thumbnails(payload).items():
        name = thumb_name(content)
        with Image.open(BytesIO(content)) as image:
            width, height = image.size
        files[name] = content
        portraits[pid] = {'thumb': name, 'width': width, 'height': height}
    portraits = {pid: portraits[pid] for pid in tree['personOrder'] if pid in portraits}
    if set(portraits) != {pid for pid, person in tree['people'].items() if person['hasPortrait']}:
        raise ValueError('Portrety w miniaturach nie zgadzają się z drzewem.')
    credits = [{k: c[k] for k in CREDIT_KEYS if k in c} for c in payload['credits']]
    meta = {'schema': SNAPSHOT_SCHEMA, 'treeVersion': tree['version'],
            'documentsVersion': firestore_model.documents_version(documents),
            'updatedOn': payload['updatedOn'], 'isExample': bool(payload['isExample']),
            'family': {'treeId': tree['treeId'], 'rootPersonId': tree['rootPersonId'],
                       'languages': list(tree['languages']), 'people': len(tree['personOrder']),
                       **({'signIn': True} if config else {})},
            'presentation': payload['presentation'], 'credits': credits, 'portraits': portraits}
    files[META] = dumps(meta)
    if config:
        files[CONFIG] = dumps(config)
    files[DATA_FILE] = guest_data_js(files).encode()
    if len(files) > MAX_FILES:
        raise ValueError('Za dużo plików migawki.')
    verify_files(files)
    return files


def guest_data_js(files):
    """web/family-data.js of the offline package: the guest views of `files` in one script (`file://` has no fetch).

    window.GENEALOGY_GUEST = {meta, tree, people {lang}, thumbs {thumb name: data URI}}; the meta has no `signIn` (a package
    opened from a disk has no sign-in), and the file has no config."""
    meta = json.loads(files[META])
    meta['family'] = {k: v for k, v in meta['family'].items() if k != 'signIn'}
    value = {'meta': meta, 'tree': json.loads(files[f'{VIEW_DIR}/tree.json']),
             'people': {lang: json.loads(files[f'{VIEW_DIR}/people.{lang}.json']) for lang in LANGUAGES},
             'thumbs': {p['thumb']: 'data:image/jpeg;base64,' + base64.b64encode(files[p['thumb']]).decode()
                        for p in meta['portraits'].values()}}
    return 'window.GENEALOGY_GUEST = ' + json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c') + ';\n'


def read_guest_data_js(content):
    """The object of web/family-data.js made by guest_data_js (ValueError when the file is of another shape)."""
    text = content.decode() if isinstance(content, bytes) else content
    prefix, suffix = 'window.GENEALOGY_GUEST = ', ';\n'
    if not text.startswith(prefix) or not text.endswith(suffix):
        raise ValueError('Invalid hosted snapshot format')
    return json.loads(text[len(prefix):-len(suffix)])


def _only(value, allowed, where, required=()):
    if not isinstance(value, dict):
        raise GuestSnapshotError(f'{where}: an object is expected')
    extra = sorted(set(value) - set(allowed))
    if extra:
        raise GuestSnapshotError(f'{where}: not allowed in the guest snapshot: {", ".join(extra)}')
    missing = sorted(set(required) - set(value))
    if missing:
        raise GuestSnapshotError(f'{where}: missing {", ".join(missing)}')


def _types(value, kinds, where):
    """The value is of one of `kinds` (a bool is never taken for an int)."""
    kinds = kinds if isinstance(kinds, tuple) else (kinds,)
    if not isinstance(value, kinds) or isinstance(value, bool) and bool not in kinds:
        raise GuestSnapshotError(f'{where}: a value of another type than allowed')


def _strings(value, where):
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise GuestSnapshotError(f'{where}: a list of texts is expected')


def verify_tree(view, where=f'{VIEW_DIR}/tree.json'):
    _only(view, TREE_VIEW_KEYS, where, TREE_VIEW_KEYS)
    if view['schema'] != GUEST_VIEW_SCHEMA or view['kind'] != 'tree':
        raise GuestSnapshotError(f'{where}: not a guest tree view')
    for key in ('treeId', 'version', 'sourceVersion', 'rootPersonId'):
        _types(view[key], str, f'{where} {key}')
    _strings(view['languages'], f'{where} languages')
    _strings(view['personOrder'], f'{where} personOrder')
    for pid, person in view['people'].items():
        spot = f'{where} people.{pid}'
        _only(person, TREE_KEEP, spot, TREE_KEEP)
        _types(person['hasPortrait'], bool, spot)
        _types(person['siblings'], list, spot)
        for key in ('Mommy', 'Daddy'):
            _types(person[key], (str, type(None)), spot)
        if not all(isinstance(item, str) for item in person['siblings']):
            raise GuestSnapshotError(f'{spot}: siblings are IDs')
    for number, marriage in enumerate(view['relationships']):
        spot = f'{where} relationships[{number}]'
        _only(marriage, MARRIAGE_KEEP, spot, ('id', 'type', 'personIds', 'status'))
        for key in MARRIAGE_KEEP:
            if key == 'personIds':
                if not (isinstance(marriage[key], list) and len(marriage[key]) == 2 and all(isinstance(i, str) for i in marriage[key])):
                    raise GuestSnapshotError(f'{spot}: personIds are two IDs')
            elif key in marriage:
                _types(marriage[key], (str, type(None)), spot)


def verify_people(view, where):
    _only(view, PEOPLE_VIEW_KEYS, where, PEOPLE_VIEW_KEYS)
    if view['schema'] != GUEST_VIEW_SCHEMA or view['kind'] != 'people' or view['language'] not in LANGUAGES:
        raise GuestSnapshotError(f'{where}: not a guest people view')
    for key in ('treeId', 'version'):
        _types(view[key], str, f'{where} {key}')
    for pid, person in view['people'].items():
        spot = f'{where} people.{pid}'
        _only(person, (*CARD_KEEP, 'translation'), spot, ('id',))
        if person['id'] != pid:
            raise GuestSnapshotError(f'{spot}: the key and the id differ')
        for key in ('firstName', 'lastName', 'birthDateNote', 'deathDateNote'):
            if key in person:
                _types(person[key], str, f'{spot} {key}')
        for key in ('birthYear', 'deathYear'):
            if key in person:
                _types(person[key], int, f'{spot} {key}')
        if 'isLiving' in person:
            _types(person['isLiving'], bool, f'{spot} isLiving')
        if 'birthPlace' in person:
            _only(person['birthPlace'], ('city',), f'{spot} birthPlace', ('city',))
            _types(person['birthPlace']['city'], str, f'{spot} birthPlace.city')
        if any(key in person and _empty(person[key]) for key in CARD_KEEP):
            raise GuestSnapshotError(f'{spot}: an empty value is written')
        if 'translation' in person:
            hint = person['translation']
            _only(hint, TRANSLATION_KEYS, f'{spot} translation', TRANSLATION_KEYS)
            _only(hint['pl'], HINT_KEEP, f'{spot} translation.pl')
            if 'birthPlace' in hint['pl']:
                _only(hint['pl']['birthPlace'], ('city',), f'{spot} translation.pl.birthPlace')
                _types(hint['pl']['birthPlace']['city'], str, f'{spot} translation.pl.birthPlace.city')
            for key in ('firstName', 'lastName', 'birthDateNote', 'deathDateNote'):
                if key in hint['pl']:
                    _types(hint['pl'][key], str, f'{spot} translation.pl.{key}')
            for key in ('stale', 'missing'):
                extra = sorted(set(hint[key]) - set(HINT_KEEP))
                if extra:
                    raise GuestSnapshotError(f'{spot} translation.{key}: not allowed in the guest snapshot: {", ".join(extra)}')


def verify_presentation(presentation, where):
    """The display preferences (scripts/presentation.py): layout hints and branch colours, nothing else."""
    _only(presentation, PRESENTATION_KEYS, where)
    if 'version' in presentation:
        _types(presentation['version'], int, f'{where} version')
    layout = presentation.get('layout', {})
    _only(layout, ('adjacentParents', 'before', 'rightBranches'), f'{where} layout')
    for key in ('adjacentParents', 'before'):
        for pair in layout.get(key, []):
            _strings(pair, f'{where} layout.{key}')
    for branch in layout.get('rightBranches', []):
        _only(branch, ('person', 'after'), f'{where} layout.rightBranches', ('person', 'after'))
        _types(branch['person'], str, f'{where} layout.rightBranches')
        _strings(branch['after'], f'{where} layout.rightBranches')
    colors = presentation.get('colors', {})
    if not isinstance(colors, dict) or not all(isinstance(pid, str) and isinstance(color, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', color)
                                               for pid, color in colors.items()):
        raise GuestSnapshotError(f'{where} colors: a colour per person is expected')


def verify_meta(meta, where=META):
    _only(meta, META_KEYS, where, META_KEYS)
    if meta['schema'] != SNAPSHOT_SCHEMA:
        raise GuestSnapshotError(f'{where}: not the guest snapshot v4')
    for key in ('treeVersion', 'documentsVersion', 'updatedOn'):
        _types(meta[key], str, f'{where} {key}')
    _types(meta['isExample'], bool, f'{where} isExample')
    family = meta['family']
    _only(family, FAMILY_KEYS, f'{where} family', FAMILY_KEYS[:-1])
    _types(family['treeId'], str, f'{where} family.treeId')
    _types(family['rootPersonId'], str, f'{where} family.rootPersonId')
    _types(family['people'], int, f'{where} family.people')
    _strings(family['languages'], f'{where} family.languages')
    if 'signIn' in family and family['signIn'] is not True:
        raise GuestSnapshotError(f'{where} family.signIn: only true is written')
    verify_presentation(meta['presentation'], f'{where} presentation')
    if not isinstance(meta['credits'], list):
        raise GuestSnapshotError(f'{where} credits: a list is expected')
    for number, credit in enumerate(meta['credits']):
        _only(credit, CREDIT_KEYS, f'{where} credits[{number}]')
        if not all(isinstance(value, (str, type(None))) for value in credit.values()):
            raise GuestSnapshotError(f'{where} credits[{number}]: texts are expected')
    for pid, portrait in meta['portraits'].items():
        _only(portrait, PORTRAIT_KEYS, f'{where} portraits.{pid}', PORTRAIT_KEYS)
        _types(portrait['width'], int, f'{where} portraits.{pid}')
        _types(portrait['height'], int, f'{where} portraits.{pid}')
        _types(portrait['thumb'], str, f'{where} portraits.{pid}')
        if not THUMB_NAME.fullmatch(portrait['thumb']):
            raise GuestSnapshotError(f'{where} portraits.{pid}: not a thumbnail name')


THUMB_NAME = re.compile(r'photos/thumb/[0-9a-f]{12}\.jpg')


def expected_names(meta):
    """The exact set of the data files of a guest snapshot with this meta (the code assets are not in it)."""
    names = {META, DATA_FILE, f'{VIEW_DIR}/tree.json', *(f'{VIEW_DIR}/people.{lang}.json' for lang in LANGUAGES),
             *(p['thumb'] for p in meta['portraits'].values())}
    if meta['family'].get('signIn'):
        names.add(CONFIG)
    return names


def verify_files(files):
    """The allow-list check of every guest file ({name: bytes}); raises GuestSnapshotError, names the file and the key.

    Also the exact file set (nothing else, nothing missing), the offline file equal to the views, and no thumbnail under two names."""
    meta = json.loads(files[META])
    verify_meta(meta)
    if set(files) != expected_names(meta):
        extra, missing = sorted(set(files) - expected_names(meta)), sorted(expected_names(meta) - set(files))
        raise GuestSnapshotError(f'The guest snapshot does not have the exact file set (extra: {extra}; missing: {missing})')
    tree = json.loads(files[f'{VIEW_DIR}/tree.json'])
    verify_tree(tree)
    for lang in LANGUAGES:
        verify_people(json.loads(files[f'{VIEW_DIR}/people.{lang}.json']), f'{VIEW_DIR}/people.{lang}.json')
    if len({p['thumb'] for p in meta['portraits'].values()}) != len({files[p['thumb']] for p in meta['portraits'].values()}):
        raise GuestSnapshotError('A thumbnail is listed under two names')
    if read_guest_data_js(files[DATA_FILE]) != read_guest_data_js(guest_data_js(files)):
        raise GuestSnapshotError(f'{DATA_FILE} does not equal the views')
    if CONFIG in files:
        verify_config(json.loads(files[CONFIG]), len(files[CONFIG]))
    return meta


def verify_config(config, size):
    if not isinstance(config, dict) or size > 20_000:
        raise GuestSnapshotError('config.json must be a small JSON object')
    firebase, api = config.get('firebase'), config.get('api')
    if (config.get('schema') != CONFIG_SCHEMA or set(config) != {'schema', 'firebase', 'api'}
            or not isinstance(firebase, dict) or set(firebase) != {'apiKey', 'authDomain', 'projectId', 'appId', 'storageBucket'}
            or not all(isinstance(value, str) and value for value in firebase.values())
            or not isinstance(api, dict) or set(api) != {'baseUrl'}
            or not isinstance(api['baseUrl'], str) or not api['baseUrl'].startswith('https://') or api['baseUrl'].count('/') != 2):
        raise GuestSnapshotError('Guest snapshot config.json is not the public web configuration (familyTree/web-config@1)')


def write(site, files):
    """Write the files under `site` (a new release folder, nothing exists there yet)."""
    site = Path(site)
    for name, content in files.items():
        path = site / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


WEB_CONFIG = 'Data/Project/platform-web.json'
WEB_CONFIG_KEYS = ('apiKey', 'authDomain', 'projectId', 'appId')


def web_config(root):
    """Public web configuration of the family mode from Data/Project/platform-web.json, or None without the file.

    Only public identifiers are taken over (never an emulator address or anything else of the file): the config is
    published with the site. {schema, firebase: {...}, api: {baseUrl}}."""
    path = Path(root) / WEB_CONFIG
    if not path.is_file():
        return None
    source = json.loads(path.read_text())
    values = {key: source.get(key) for key in WEB_CONFIG_KEYS}
    if not all(isinstance(value, str) and value for value in values.values()):
        raise ValueError('Plik Data/Project/platform-web.json jest niepełny (apiKey, authDomain, projectId, appId).')
    base = source.get('apiBase')
    if not isinstance(base, str) or not base.startswith('https://') or base.count('/') != 2:
        raise ValueError('apiBase w Data/Project/platform-web.json musi być adresem https://<host> bez ścieżki.')
    bucket = source.get('storageBucket') or f"{values['projectId']}.firebasestorage.app"
    return {'schema': CONFIG_SCHEMA, 'firebase': {**values, 'storageBucket': bucket}, 'api': {'baseUrl': base}}


def schema(root):
    """The view schema is a code asset: a build root without its own copy (tests) uses the repository's."""
    path = view_model.schema_path(root)
    return family_store.read_json(path if path.is_file() else view_model.schema_path(REPOSITORY))
