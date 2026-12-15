"""Apply a reviewed change package (familyTree/changes@1) to Data/Information and the review log (STORY-025).

A data task after the switch to Firestore (sdlc/deploy.md, "Data tasks after the switch", step 5): new people in
bulk, links and review questions that the editor does not make. Data/ is written only while a Firestore export is
checked out (import_firestore_bundle.py --checkout) or while Data/ is the source of truth; --dry-run never writes.

    python3 scripts/apply_family_changes.py Data/Project/changes/STORY-025.json --dry-run
    python3 scripts/apply_family_changes.py Data/Project/changes/STORY-025.json [--root <copy of the project>]

Package (all IDs explicit; nothing is matched by name):
    {"format": "familyTree/changes@1", "id": "STORY-025", "date": "YYYY-MM-DD", "source": "...", "description": "...",
     "operations": [{"op": ..., "enabled": true|false, "decision": "...", ...}]}

Operations (an operation with "enabled": false is skipped and reported):
    addPerson     {"id", "useReservedId"?, "fields": {field: value}, "kinds": {field: kind}, "translations": {lang: {field: value}}}
                  Missing fields get null / [] / an empty place; siblings come only from "siblings".
    updatePerson  {"id", "fields": {field: {"before", "after"}}, "kinds", "translations",
                   "translationChanges"?: {lang: {field: {"before", "after"}}}: a translation corrected on its own}
    removePerson  {"id", "before": <the whole Polish record>}: removes the record, its translations and its sibling links
                  (journalled on the other side); any other reference left after the package is a refusal. The removed
                  person takes part in no other operation of the package, and its ID (updates[].removedPersonIds) is
                  never added again or reused by a later package. In Firestore a removal deletes details/{id}_{lang} ×4.
    siblings      {"personIds": [...]}: every pair becomes siblings both ways (a set: existing pairs are kept).
    addMarriage   {"id", "personIds", "status"?, "startYear"?, "endYear"?, "previousRelationshipId"?}
    addIssue      {"issue": {"id", "status", "personIds", "topic", "question", "effect", ...}, "translations": {lang: text}}
    addReview     {"list", "match": {key: value}, "item": {...}}: appended to a review list when no item matches.
    updateReview  {"list", "match", "fields": {key: {"before", "after"}}, "translations"?: {lang: text} (issues only)}

Kinds of facts: exact, calculated, approximate, variant, tradition, burial. A date (birthDate/deathDate) is exact or
calculated (calculated needs the matching *DateNote); an approximate or variant date stays in *DateNote; a place is
only exact, burial and tradition never become a place or a date (they belong to notes). isLiving is never set to true.
Years are derived from dates. Every changed text field needs ru and uk translations, and en too except names (EN keeps
the Polish spelling of names).

Idempotent: a value equal to "after" (or an equal added record) is already applied; a value equal to neither "before" nor
"after" is a conflict and nothing is written. Fields that later operations of the same package change are not compared on a repeat;
translations applied by an earlier run must still match the package (a later correction is never overwritten).
The form of every operation is checked before anything is applied ("enabled" must be a boolean). When nothing is left to apply the run is a NO-OP and writes no file.
Otherwise: validation (schema, editor_validation, generations via the layout), a backup in Data/Backups/changes/, then
all four language files and the review log together; the review gets updates[] {before/after, source, IDs} and
renderStatus/htmlStatus.pendingPersonIds. Output names only IDs and counts.
"""
import argparse
import copy
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_store
from family_store import FIELDS, LANGUAGES, TRANSLATED
from editor_validation import ValidationError, validate_document

ROOT = Path(__file__).resolve().parents[1]
FORMAT = 'familyTree/changes@1'
KINDS = ('exact', 'calculated', 'approximate', 'variant', 'tradition', 'burial')
DATE_FIELDS = {'birthDate': 'birthYear', 'deathDate': 'deathYear'}
NOTE_FOR_DATE = {'birthDate': 'birthDateNote', 'deathDate': 'deathDateNote'}
PLACE_FIELDS = ('birthPlace', 'deathPlace')
EMPTY_PLACE = {'city': None, 'country': None, 'region': None}
LINK_FIELDS = ('Mommy', 'Daddy')
OPTIONAL_FIELDS = ('title', 'occupation', 'deathCircumstances', 'birthDateNote', 'deathDateNote')
NAME_FIELDS = ('firstName', 'lastName', 'maidenName', 'patronymic', 'formerLastNames')
PERSON_FIELDS = ('id', 'firstName', 'lastName', 'patronymic', 'maidenName', 'formerLastNames', 'birthYear', 'deathYear',
                 'birthDate', 'deathDate', 'isLiving', 'birthPlace', 'deathPlace', 'Mommy', 'Daddy', 'siblings', 'photo',
                 'notes', *OPTIONAL_FIELDS)
# Letters that do not belong to the language: Ukrainian і ї є ґ in Russian, Russian ы э ъ ё in Ukrainian.
FOREIGN_LETTERS = {'ru': re.compile('[іїєґІЇЄҐ]'), 'uk': re.compile('[ыэъёЫЭЪЁ]')}


class ChangeError(ValueError):
    """The package cannot be applied; nothing was written."""


def default_person(pid):
    return {'id': pid, 'firstName': None, 'lastName': None, 'patronymic': None, 'maidenName': None, 'formerLastNames': [],
            'birthYear': None, 'deathYear': None, 'birthDate': None, 'deathDate': None, 'isLiving': None,
            'birthPlace': dict(EMPTY_PLACE), 'deathPlace': dict(EMPTY_PLACE), 'Mommy': None, 'Daddy': None,
            'siblings': [], 'photo': None, 'notes': None}


def year_of(value):
    return int(value[:4]) if value else None


def is_empty(value):
    return value is None or value == [] or (isinstance(value, dict) and not any(value.values()))


def check_kinds(pid, record, kinds, changed):
    """Every set date/place/date-note declares its kind; the kind decides where a fact may be stored."""
    for field, kind in kinds.items():
        if kind not in KINDS:
            raise ChangeError(f'{pid}.{field}: unknown kind of fact "{kind}".')
        if kind == 'burial' and field != 'notes':
            raise ChangeError(f'{pid}.{field}: a burial is not a place or date of death; keep it in notes.')
        if kind == 'tradition' and field not in ('notes', 'birthDateNote', 'deathDateNote'):
            raise ChangeError(f'{pid}.{field}: a family tradition is kept in notes, not as a fact.')
    for field in changed:
        value, kind = record.get(field), kinds.get(field)
        if field in DATE_FIELDS and value is not None:
            if kind not in ('exact', 'calculated'):
                raise ChangeError(f'{pid}.{field}: only an exact or calculated date goes into {field} (kind: {kind}); '
                                  f'approximate dates and variants stay in {NOTE_FOR_DATE[field]}.')
            if kind == 'calculated' and not record.get(NOTE_FOR_DATE[field]):
                raise ChangeError(f'{pid}.{field}: a calculated date needs {NOTE_FOR_DATE[field]} saying how it was calculated.')
        if field in NOTE_FOR_DATE.values() and value is not None and kind not in ('approximate', 'variant', 'calculated', 'tradition'):
            raise ChangeError(f'{pid}.{field}: declare the kind of the date note (approximate, variant, calculated, tradition).')
        if field in PLACE_FIELDS and not is_empty(value) and kind != 'exact':
            raise ChangeError(f'{pid}.{field}: only an exact place is stored (kind: {kind}).')
    if 'isLiving' in changed and record.get('isLiving') is True:
        raise ChangeError(f'{pid}.isLiving: a change package never sets isLiving to true (confirm it in the editor).')


class Applier:
    def __init__(self, data, translations, review, package):
        self.data = copy.deepcopy(data)
        self.translations = copy.deepcopy(translations)
        for lang in TRANSLATED:
            self.translations.setdefault(lang, {'language': lang, 'people': {}, 'issues': {}})
        self.review = copy.deepcopy(review)
        self.package = package
        self.people = {p['id']: p for p in self.data['people']}
        self.reserved = set(self.review.get('reservedPersonIds', []))
        self.changes = {}            # pid -> field -> {before, after}
        self.removed = []            # [{'record', 'translations'}] of removed people
        self.added = []
        self.updated = set()
        self.counts = {'operations': 0, 'skipped': 0, 'disabled': 0, 'addedPeople': 0, 'updatedPeople': 0,
                       'changedFields': 0, 'parentLinks': 0, 'siblingPairs': 0, 'marriages': 0, 'issues': 0,
                       'reviewItems': 0, 'translations': 0, 'removedPeople': 0, 'siblingPairsRemoved': 0}
        self.applied = []            # [(index, op)] that changed something
        self.issue_ids = []
        self.relationship_ids = []

    # ---- people -------------------------------------------------------------------------------------------------
    def record_change(self, pid, field, before, after):
        if pid in self.added:
            return
        self.updated.add(pid)
        entry = self.changes.setdefault(pid, {}).setdefault(field, {'before': copy.deepcopy(before)})
        entry['after'] = copy.deepcopy(after)

    def set_field(self, pid, field, value):
        person = self.people[pid]
        before = person.get(field)
        if before == value and (field in person or field not in OPTIONAL_FIELDS):
            return False
        if field in OPTIONAL_FIELDS and value is None and field not in person:
            return False
        person[field] = copy.deepcopy(value)
        self.record_change(pid, field, before, value)
        if field in LINK_FIELDS and value:
            self.counts['parentLinks'] += 1
        if field in DATE_FIELDS:
            year_field = DATE_FIELDS[field]
            if person[year_field] != year_of(value):
                self.record_change(pid, year_field, person[year_field], year_of(value))
                person[year_field] = year_of(value)
        return True

    def translate(self, pid, values_by_lang, changed_text, strict=()):
        """Translations of the changed Polish text fields; a stale translation of a changed field is dropped.
        strict: fields applied by an earlier run; their stored translation must equal the package (it is never
        silently overwritten, e.g. after a correction in the editor)."""
        changed = False
        for lang, values in (values_by_lang or {}).items():
            if lang not in TRANSLATED:
                raise ChangeError(f'{pid}: unknown translation language "{lang}".')
            for field in values:
                if field not in FIELDS:
                    raise ChangeError(f'{pid}: "{field}" is not a translated field.')
        person = self.people[pid]
        for lang in TRANSLATED:
            given = (values_by_lang or {}).get(lang, {})
            bucket = self.translations[lang]['people']
            for field in sorted(set(given) | set(changed_text)):
                source = person.get(field)
                if field in given:
                    value = given[field]
                    if lang in FOREIGN_LETTERS and FOREIGN_LETTERS[lang].search(json.dumps(value, ensure_ascii=False)):
                        raise ChangeError(f'{pid}.{field}: the {lang} translation contains letters of another alphabet.')
                    if is_empty(source):
                        raise ChangeError(f'{pid}.{field}: a translation of an empty Polish field.')
                    entry = bucket.setdefault(pid, {'source': {}, 'values': {}})
                    if entry['source'].get(field, object()) == source and entry['values'].get(field, object()) == value:
                        continue
                    if field in strict:
                        if not entry['values']:
                            del bucket[pid]
                        raise ChangeError(f'{pid}.{field}: the stored {lang} translation differs from the package '
                                          '(changed after the package was applied?).')
                    entry['source'][field] = copy.deepcopy(source)
                    entry['values'][field] = copy.deepcopy(value)
                    self.counts['translations'] += 1
                    changed = True
                elif field in bucket.get(pid, {}).get('values', {}) and bucket[pid]['source'].get(field) != source:
                    del bucket[pid]['source'][field], bucket[pid]['values'][field]
                    if not bucket[pid]['values']:
                        del bucket[pid]
                    changed = True
        for lang in TRANSLATED:  # EN may omit names only: it keeps their Polish spelling
            required = [f for f in changed_text if lang != 'en' or f not in NAME_FIELDS]
            missing = [f for f in required if not is_empty(person.get(f)) and f not in (values_by_lang or {}).get(lang, {})]
            if missing:
                raise ChangeError(f'{pid}: missing {lang} translation of {", ".join(sorted(missing))}.')
        return changed

    def check_new_person(self, pid, op):
        if not re.fullmatch(r'person_[0-9]{4,}', pid):
            raise ChangeError(f'{pid}: not a person ID.')
        if pid in self.reserved and not op.get('useReservedId'):
            raise ChangeError(f'{pid} is reserved in the review; set "useReservedId": true to use it.')
        if op.get('useReservedId') and pid not in self.reserved:
            raise ChangeError(f'{pid} is not a reserved ID.')
        removed = [u.get('id') for u in self.review.get('updates', []) if isinstance(u, dict) and pid in u.get('removedPersonIds', [])]
        if removed:
            raise ChangeError(f'{pid} was removed by {removed[0]}; a removed ID is never added again or reused.')

    def add_person(self, op):
        pid = op['id']
        fields = op.get('fields', {})
        unknown = set(fields) - set(PERSON_FIELDS) | ({'id', 'siblings', 'birthYear', 'deathYear'} & set(fields))
        if unknown:
            raise ChangeError(f'{pid}: fields not allowed in addPerson: {", ".join(sorted(unknown))}.')
        record = default_person(pid)
        record.update(copy.deepcopy(fields))
        for date_field, year_field in DATE_FIELDS.items():
            record[year_field] = year_of(record[date_field])
        check_kinds(pid, record, op.get('kinds', {}), [f for f in fields if not is_empty(fields[f])])
        if pid in self.people:  # applied before: fields that later operations update may differ
            later = set(self.later_updates.get(pid, ()))
            later |= {DATE_FIELDS[f] for f in later & set(DATE_FIELDS)}
            existing = {k: v for k, v in self.people[pid].items() if k != 'siblings' and k not in later}
            expected = {k: v for k, v in record.items() if k != 'siblings' and k not in later}
            if existing != expected:
                raise ChangeError(f'{pid} already exists with different data; nothing written.')
            given = {lang: {f: v for f, v in values.items() if f not in later}
                     for lang, values in (op.get('translations') or {}).items()}
            return self.translate(pid, given, [], strict=set(FIELDS))
        self.check_new_person(pid, op)
        same = [p['id'] for p in self.data['people'] if record['firstName'] and record['birthDate']
                and all(p.get(k) == record[k] for k in ('firstName', 'lastName', 'patronymic', 'birthDate'))]
        if same:
            raise ChangeError(f'{pid} duplicates {same[0]} (same name, patronymic and birth date).')
        self.data['people'].append(record)
        self.people[pid] = record
        self.added.append(pid)
        if op.get('useReservedId'):
            self.review['reservedPersonIds'] = [r for r in self.review.get('reservedPersonIds', []) if r != pid]
            self.reserved.discard(pid)
        self.counts['addedPeople'] += 1
        self.counts['parentLinks'] += sum(1 for f in LINK_FIELDS if record[f])
        self.translate(pid, op.get('translations'), [f for f in FIELDS if f in fields])
        return True

    def update_person(self, op):
        pid = op['id']
        if pid not in self.people:
            raise ChangeError(f'{pid}: no such person.')
        fields = op.get('fields', {})
        bad = set(fields) - set(PERSON_FIELDS) | ({'id', 'siblings', 'birthYear', 'deathYear', 'photo'} & set(fields))
        if bad:
            raise ChangeError(f'{pid}: fields not allowed in updatePerson: {", ".join(sorted(bad))}.')
        person = self.people[pid]
        todo = {}
        for field, change in fields.items():
            if set(change) != {'before', 'after'}:
                raise ChangeError(f'{pid}.{field}: give both "before" and "after".')
            current = person.get(field)
            if current == change['after']:
                continue
            if current != change['before']:
                raise ChangeError(f'{pid}.{field}: the current value is neither "before" nor "after" (changed meanwhile?).')
            todo[field] = change['after']
        final = {**person, **todo}
        check_kinds(pid, final, op.get('kinds', {}), list(todo))
        for field in LINK_FIELDS:
            if todo.get(field) and todo[field] not in self.people:
                raise ChangeError(f'{pid}.{field}: unknown person {todo[field]}.')
        changed = False
        for field, value in todo.items():
            changed |= self.set_field(pid, field, value)
        done = set(fields) - set(todo)  # applied by an earlier run
        changed |= self.translate(pid, op.get('translations'), [f for f in FIELDS if f in todo], strict=done)
        changed |= self.change_translations(pid, op.get('translationChanges', {}))
        return changed

    def change_translations(self, pid, changes):
        """A correction of a translation alone: {lang: {field: {before, after}}}; "before" is what the language file shows
        (the translation, or the Polish text when there is no current translation)."""
        person, changed = self.people[pid], False
        for lang, fields in changes.items():
            if lang not in TRANSLATED:
                raise ChangeError(f'{pid}: unknown translation language "{lang}".')
            for field, change in fields.items():
                if field not in FIELDS:
                    raise ChangeError(f'{pid}: "{field}" is not a translated field.')
                if is_empty(person.get(field)):
                    raise ChangeError(f'{pid}.{field}: a translation of an empty Polish field.')
                if lang in FOREIGN_LETTERS and FOREIGN_LETTERS[lang].search(json.dumps(change['after'], ensure_ascii=False)):
                    raise ChangeError(f'{pid}.{field}: the {lang} translation contains letters of another alphabet.')
                entry = self.translations[lang]['people'].get(pid, {'source': {}, 'values': {}})
                current = (entry['values'][field] if field in entry['values'] and entry['source'].get(field) == person.get(field)
                           else person.get(field))
                if current == change['after']:
                    continue
                if current != change['before']:
                    raise ChangeError(f'{pid}.{field} ({lang}): the current translation is neither "before" nor "after".')
                entry = self.translations[lang]['people'].setdefault(pid, {'source': {}, 'values': {}})
                entry['source'][field] = copy.deepcopy(person.get(field))
                entry['values'][field] = copy.deepcopy(change['after'])
                self.record_change(pid, f'translation.{lang}.{field}', current, change['after'])
                self.counts['translations'] += 1
                changed = True
        return changed

    def remove_person(self, op):
        """Remove a record (e.g. a duplicate). "before" is the whole Polish record as it is now; the person's sibling links
        are removed on both sides and journalled; every other reference must be gone by the end of the package
        (checked in check_removed)."""
        pid = op['id']
        if pid not in self.people:
            return False  # removed by an earlier run
        person = self.people[pid]
        if person != op['before']:
            raise ChangeError(f'{pid}: the record differs from "before" (changed meanwhile?); nothing removed.')
        for other in list(person['siblings']):
            if other in self.people and pid in self.people[other]['siblings']:
                before = list(self.people[other]['siblings'])
                self.people[other]['siblings'].remove(pid)
                self.record_change(other, 'siblings', before, self.people[other]['siblings'])
                self.counts['siblingPairsRemoved'] += 1
        self.data['people'] = [p for p in self.data['people'] if p['id'] != pid]
        del self.people[pid]
        removed_translations = {}
        for lang in TRANSLATED:
            entry = self.translations[lang]['people'].pop(pid, None)
            if entry:
                removed_translations[lang] = entry
        self.removed.append({'record': copy.deepcopy(person), 'translations': removed_translations})
        self.updated.discard(pid)
        self.changes.pop(pid, None)
        self.counts['removedPeople'] += 1
        return True

    def siblings(self, op):
        ids = op['personIds']
        if len(set(ids)) != len(ids) or len(ids) < 2:
            raise ChangeError('siblings: give at least two different IDs.')
        for pid in ids:
            if pid not in self.people:
                raise ChangeError(f'siblings: unknown person {pid}.')
        changed = False
        for a in ids:
            for b in ids:
                if a < b and not (b in self.people[a]['siblings'] and a in self.people[b]['siblings']):
                    self.counts['siblingPairs'] += 1
                    changed = True
                    for x, y in ((a, b), (b, a)):
                        if y not in self.people[x]['siblings']:
                            before = list(self.people[x]['siblings'])
                            self.people[x]['siblings'].append(y)
                            self.record_change(x, 'siblings', before, self.people[x]['siblings'])
        return changed

    def add_marriage(self, op):
        record = {'id': op['id'], 'type': 'małżeństwo', 'personIds': list(op['personIds']), 'status': op.get('status'),
                  'startYear': op.get('startYear'), 'endYear': op.get('endYear'),
                  'previousRelationshipId': op.get('previousRelationshipId')}
        same_id = [r for r in self.data['relationships'] if r['id'] == record['id']]
        if same_id:
            if same_id[0] != record:
                raise ChangeError(f"{record['id']} already exists with different data.")
            return False
        if any(set(r['personIds']) == set(record['personIds']) for r in self.data['relationships']):
            raise ChangeError(f"{record['id']}: these two people already have a marriage record.")
        self.data['relationships'].append(record)
        self.relationship_ids.append(record['id'])
        self.counts['marriages'] += 1
        for pid in record['personIds']:
            if pid in self.people and pid not in self.added:
                self.updated.add(pid)
        return True

    # ---- review -------------------------------------------------------------------------------------------------
    def issue_translations(self, issue, texts, strict=False):
        """strict: the issue text was applied by an earlier run; a stored translation is never silently replaced.
        A translation made for an earlier question is dropped when no new one is given."""
        source = issue.get('question') or issue.get('topic')
        changed = False
        for lang in TRANSLATED:
            stored = self.translations[lang]['issues'].get(issue['id'])
            if lang not in (texts or {}) and stored and stored.get('source') != source:
                del self.translations[lang]['issues'][issue['id']]
                changed = True
        for lang, value in (texts or {}).items():
            if lang not in TRANSLATED:
                raise ChangeError(f"{issue['id']}: unknown translation language \"{lang}\".")
            if lang in FOREIGN_LETTERS and FOREIGN_LETTERS[lang].search(value):
                raise ChangeError(f"{issue['id']}: the {lang} translation contains letters of another alphabet.")
            entry = {'source': source, 'value': value}
            if self.translations[lang]['issues'].get(issue['id']) != entry:
                if strict:
                    raise ChangeError(f"{issue['id']}: the stored {lang} translation differs from the package "
                                      '(changed after the package was applied?).')
                self.translations[lang]['issues'][issue['id']] = entry
                self.counts['translations'] += 1
                changed = True
        return changed

    def add_issue(self, op):
        issue = op['issue']
        for pid in issue.get('personIds', []):
            if pid not in self.people:
                raise ChangeError(f"{issue['id']}: unknown person {pid}.")
        existing = [q for q in self.review.setdefault('issues', []) if q['id'] == issue['id']]
        later = self.later_review_fields('issues', issue)
        if existing and strip(existing[0], later) != strip(issue, later):
            raise ChangeError(f"{issue['id']} already exists with different text.")
        changed = not existing
        if changed:
            self.review['issues'].append(copy.deepcopy(issue))
            self.issue_ids.append(issue['id'])
            self.counts['issues'] += 1
        for lang in ('ru', 'uk', 'en'):
            if lang not in op.get('translations', {}):
                raise ChangeError(f"{issue['id']}: missing {lang} translation.")
        if existing and 'question' in later or existing and 'topic' in later and not issue.get('question'):
            return False  # a later updateReview owns the text and its translations
        return self.issue_translations(issue, op.get('translations'), strict=bool(existing)) or changed

    def find_item(self, op):
        items = self.review.get(op['list'])
        if not isinstance(items, list):
            raise ChangeError(f"review.{op['list']} is not a list.")
        found = [i for i in items if isinstance(i, dict) and all(i.get(k) == v for k, v in op['match'].items())]
        if len(found) > 1:
            raise ChangeError(f"review.{op['list']}: {op['match']} matches {len(found)} items.")
        return items, (found[0] if found else None)

    def add_review(self, op):
        items, item = self.find_item(op)
        if item is not None:
            later = self.later_review_fields(op['list'], op['item'])
            if strip(item, later) != strip(op['item'], later):
                raise ChangeError(f"review.{op['list']}: {op['match']} exists with different content.")
            return False
        items.append(copy.deepcopy(op['item']))
        self.counts['reviewItems'] += 1
        return True

    def update_review(self, op):
        _, item = self.find_item(op)
        if item is None:
            raise ChangeError(f"review.{op['list']}: nothing matches {op['match']}.")
        todo = {}
        for key, change in op['fields'].items():
            current = item.get(key)
            if current == change['after']:
                continue
            if current != change['before']:
                raise ChangeError(f"review.{op['list']}.{key}: the current value is neither \"before\" nor \"after\".")
            todo[key] = change['after']
        for key, value in todo.items():
            if value is None:
                item.pop(key, None)
            else:
                item[key] = copy.deepcopy(value)
        if todo:
            self.counts['reviewItems'] += 1
        changed = bool(todo)
        if op['list'] == 'issues':
            if any(pid not in self.people for pid in item.get('personIds', [])):
                raise ChangeError(f"{item.get('id')}: unknown person in personIds.")
            text = 'question' if item.get('question') else 'topic'
            changed |= self.issue_translations(item, op.get('translations'), strict=text in op['fields'] and text not in todo)
        elif op.get('translations'):
            raise ChangeError('updateReview: translations are only for issues.')
        return changed

    def later_review_fields(self, name, item):
        """Keys of a review item that updateReview operations of this package change (they may differ on a repeat)."""
        keys = set()
        for op in self.enabled_ops:
            if op['op'] == 'updateReview' and op['list'] == name and all(item.get(k) == v for k, v in op['match'].items()):
                keys |= set(op['fields'])
        return keys

    # ---- run ----------------------------------------------------------------------------------------------------
    HANDLERS = {'addPerson': 'add_person', 'updatePerson': 'update_person', 'removePerson': 'remove_person', 'siblings': 'siblings',
                'addMarriage': 'add_marriage', 'addIssue': 'add_issue', 'addReview': 'add_review',
                'updateReview': 'update_review'}

    def run(self):
        if self.package.get('format') != FORMAT:
            raise ChangeError(f'Expected "format": "{FORMAT}".')
        if not isinstance(self.package.get('operations'), list) or not all(isinstance(o, dict) for o in self.package['operations']):
            raise ChangeError('The package needs "operations": a list of objects.')
        if not re.fullmatch(r'((STORY|BUG)-[0-9]{3,}(-[a-z0-9]+)?|DATA-[a-z0-9]+(-[a-z0-9]+)*)', str(self.package.get('id'))):
            raise ChangeError('The package "id" must be a task ID (STORY-NNN or BUG-NNN, optionally with a suffix such as -fix, or DATA-<short-name> for a data task).')
        for index, op in enumerate(self.package['operations']):
            check_shape(index, op)
        self.enabled_ops = [op for op in self.package['operations'] if op.get('enabled', True)]
        removing = {op['id'] for op in self.enabled_ops if op['op'] == 'removePerson'}
        for op in self.enabled_ops:  # a removed person is touched by no other operation (a repeat could not find it)
            ids = {op.get('id')} if op['op'] in ('addPerson', 'updatePerson') else set(op.get('personIds', [])) if op['op'] == 'siblings' else set()
            ids |= {v for f in LINK_FIELDS for v in [op.get('fields', {}).get(f)] if isinstance(v, str)}
            ids |= {v.get('after') for f in LINK_FIELDS for v in [op.get('fields', {}).get(f)] if isinstance(v, dict)}
            if op['op'] != 'removePerson' and ids & removing:
                raise ChangeError(f"{op['op']} uses {sorted(ids & removing)[0]}, which this package removes; "
                                  'a removed person takes part in no other operation.')
        self.later_updates = {}
        for op in self.enabled_ops:
            if op['op'] == 'updatePerson':
                self.later_updates.setdefault(op['id'], set()).update(op['fields'])
        for index, op in enumerate(self.package['operations']):
            if not op.get('enabled', True):
                self.counts['disabled'] += 1
                continue
            handler = self.HANDLERS[op['op']]
            try:
                changed = getattr(self, handler)(op)
            except (KeyError, TypeError, AttributeError) as error:
                raise ChangeError(f"Operation {index} ({op.get('op')}): malformed ({error}).") from None
            self.counts['operations'] += 1
            if changed:
                self.applied.append(index)
            else:
                self.counts['skipped'] += 1
        self.counts['updatedPeople'] = len(self.updated - set(self.added))
        self.counts['changedFields'] = sum(len(f) for f in self.changes.values())
        return bool(self.applied)


def strip(item, keys):
    return {k: v for k, v in item.items() if k not in keys}


def _is(value, kind):
    return {'str': isinstance(value, str) and bool(value), 'dict': isinstance(value, dict), 'bool': type(value) is bool,
            'list': isinstance(value, list), 'strs': isinstance(value, list) and all(isinstance(v, str) for v in value)}[kind]


def check_shape(index, op):
    """The form of one operation, before anything is applied (a malformed package is refused, never half-read)."""
    def need(value, kind, what):
        if not _is(value, kind):
            raise ChangeError(f'Operation {index}: "{what}" must be {kind}.')
    if not isinstance(op, dict):
        raise ChangeError(f'Operation {index}: must be an object.')
    if 'enabled' in op:
        need(op['enabled'], 'bool', 'enabled')
    if op.get('op') not in Applier.HANDLERS:
        raise ChangeError(f"Operation {index}: unknown op {op.get('op')!r}.")
    kind = op['op']
    if kind in ('addPerson', 'updatePerson'):
        need(op.get('id'), 'str', 'id')
        need(op.get('fields'), 'dict', 'fields')
        need(op.get('kinds', {}), 'dict', 'kinds')
        if not all(isinstance(v, str) for v in op.get('kinds', {}).values()):
            raise ChangeError(f'Operation {index}: kinds must be strings.')
        need(op.get('translations', {}), 'dict', 'translations')
        for lang, values in op.get('translations', {}).items():
            need(values, 'dict', f'translations.{lang}')
        if kind == 'updatePerson':
            for field, change in op['fields'].items():
                if not isinstance(change, dict) or set(change) != {'before', 'after'}:
                    raise ChangeError(f'Operation {index}: fields.{field} needs exactly "before" and "after".')
        if 'useReservedId' in op:
            need(op['useReservedId'], 'bool', 'useReservedId')
        need(op.get('translationChanges', {}), 'dict', 'translationChanges')
        for lang, fields in op.get('translationChanges', {}).items():
            need(fields, 'dict', f'translationChanges.{lang}')
            for field, change in fields.items():
                if kind != 'updatePerson' or not isinstance(change, dict) or set(change) != {'before', 'after'}:
                    raise ChangeError(f'Operation {index}: translationChanges.{lang}.{field} needs "before" and "after" (updatePerson only).')
                if field in op.get('translations', {}).get(lang, {}):
                    raise ChangeError(f'Operation {index}: {lang}.{field} is both in translations and translationChanges.')
        values = op['fields'].values() if kind == 'addPerson' else [c['after'] for c in op['fields'].values()]
        for field, value in zip(op['fields'], values):
            if field in DATE_FIELDS and value is not None and not (isinstance(value, str) and re.fullmatch(r'[0-9]{4}(-[0-9]{2}){0,2}', value)):
                raise ChangeError(f'Operation {index}: {field} must be RRRR, RRRR-MM or RRRR-MM-DD.')
    elif kind == 'removePerson':
        need(op.get('id'), 'str', 'id')
        need(op.get('before'), 'dict', 'before')
        if op['before'].get('id') != op['id']:
            raise ChangeError(f'Operation {index}: "before" must be the whole record of {op["id"]}.')
    elif kind == 'siblings':
        need(op.get('personIds'), 'strs', 'personIds')
    elif kind == 'addMarriage':
        need(op.get('id'), 'str', 'id')
        need(op.get('personIds'), 'strs', 'personIds')
        if len(op['personIds']) != 2:
            raise ChangeError(f'Operation {index}: a marriage has two personIds.')
    elif kind == 'addIssue':
        need(op.get('issue'), 'dict', 'issue')
        need(op['issue'].get('id'), 'str', 'issue.id')
        need(op['issue'].get('personIds', []), 'strs', 'issue.personIds')
        need(op.get('translations'), 'dict', 'translations')
    else:
        need(op.get('list'), 'str', 'list')
        need(op.get('match'), 'dict', 'match')
        if kind == 'addReview':
            need(op.get('item'), 'dict', 'item')
        else:
            need(op.get('fields'), 'dict', 'fields')
            for key, change in op['fields'].items():
                if not isinstance(change, dict) or set(change) != {'before', 'after'}:
                    raise ChangeError(f'Operation {index}: fields.{key} needs exactly "before" and "after".')
            need(op.get('translations', {}), 'dict', 'translations')
    for name in ('translations',) if kind in ('addIssue', 'updateReview') else ():
        if not all(isinstance(v, str) for v in op.get(name, {}).values()):
            raise ChangeError(f'Operation {index}: issue translations must be strings.')


JOURNAL_KEYS = ('updates', 'renderStatus', 'htmlStatus', 'missingParents', 'disconnectedPeople', 'summary')


def check_removed(root, applier):
    """No reference to a removed person may remain after the package: links, marriages, the root, a portrait,
    display preferences, the review (outside the history and the lists recomputed on save). The package removes
    them explicitly (updatePerson, updateReview, ...); only sibling links are removed automatically."""
    data, review = applier.data, applier.review
    for item in applier.removed:
        pid, record = item['record']['id'], item['record']
        found = [p['id'] for p in data['people'] if pid in (p['Mommy'], p['Daddy']) or pid in p['siblings']]
        found += [r['id'] for r in data['relationships'] if pid in r['personIds']]
        found += ['rootPersonId'] if data['rootPersonId'] == pid else []
        found += ['photo'] if record.get('photo') else []
        presentation = family_store.presentation_path(root)
        mentions = re.compile(re.escape(pid) + r'(?![0-9])').search
        if presentation.exists() and mentions(presentation.read_text()):
            found.append('family-presentation.json')
        for key, value in review.items():
            if key not in JOURNAL_KEYS and mentions(json.dumps(value, ensure_ascii=False)):
                found.append(f'review.{key}')
        for lang in TRANSLATED:
            if mentions(json.dumps(applier.translations[lang].get('issues', {}), ensure_ascii=False)):
                found.append(f'{lang} issue translations')
        if found:
            raise ChangeError(f'{pid} cannot be removed: still referenced by {", ".join(found)}.')


def check_generations(data):
    """No one is a sibling or spouse of their own ancestor (contradicting generations)."""
    people = {p['id']: p for p in data['people']}
    memo = {}

    def ancestors(pid):
        if pid not in memo:
            memo[pid] = set()
            result = set()
            for field in LINK_FIELDS:
                parent = people[pid][field]
                if parent:
                    result |= {parent} | ancestors(parent)
            memo[pid] = result
        return memo[pid]

    pairs = [(p['id'], s) for p in data['people'] for s in p['siblings']]
    pairs += [tuple(r['personIds']) for r in data['relationships']]
    for a, b in pairs:
        if a in ancestors(b) or b in ancestors(a):
            raise ChangeError(f'{a} and {b}: a sibling or spouse cannot be an ancestor (contradicting generations).')


def validate(root, data, translations, layout=True):
    schema = family_store.read_json(family_store.schema_path(root))
    documents = family_store.information_documents(data, translations)
    try:
        for lang, document in documents.items():
            validate_document(document, schema)
    except ValidationError as error:
        raise ChangeError(f'family-tree.{lang}.json: {error} ({error.code})') from None
    for lang in TRANSLATED:  # facts, IDs and links are identical in every language
        strip = lambda d: [{k: v for k, v in p.items() if k not in FIELDS} for p in d['people']]
        if strip(documents[lang]) != strip(data) or documents[lang]['relationships'] != data['relationships']:
            raise ChangeError(f'family-tree.{lang}.json: facts differ from the Polish file.')
    check_generations(data)
    if layout:
        from genealogy_layout import create_layout
        from presentation import load_presentation
        try:
            result = create_layout(data, presentation=load_presentation(root, data))
        except ValueError as error:
            raise ChangeError(f'Layout failed: {error}') from None
        if len(result['nodes']) != len(data['people']):
            raise ChangeError('Links put people into contradicting generations (layout could not place everyone).')
    return documents


def update_review_log(applier, root, backup, now):
    from build_html import disconnected_people
    review, data, package = applier.review, applier.data, applier.package
    removed = {r['record']['id'] for r in applier.removed}
    touched = sorted((set(applier.added) | applier.updated) - removed)
    entries = review.setdefault('updates', [])
    entry = next((u for u in entries if u.get('id') == package['id']), None)
    if entry is None:
        entry = {'id': package['id'], 'date': package.get('date'), 'status': None, 'description': package.get('description'),
                 'source': package.get('source'), 'package': package.get('packagePath'), 'addedPersonIds': [],
                 'updatedPersonIds': [], 'addedRelationshipIds': [], 'addedIssueIds': [], 'changes': {},
                 'addedRecords': [], 'backupDirectories': [], 'appliedOn': [], 'pdfGenerated': False,
                 'productionPublished': False}
        entries.append(entry)
    entry['status'] = 'applied locally to Data/ (checkout); not synced to Firestore; not published'
    for key in ('addedPersonIds', 'updatedPersonIds', 'addedRelationshipIds', 'addedIssueIds', 'addedRecords'):
        entry.setdefault(key, [])
    entry.setdefault('changes', {})
    if applier.removed:
        entry['removedPersonIds'] = sorted(set(entry.get('removedPersonIds', [])) | removed)
        entry.setdefault('removedRecords', []).extend(copy.deepcopy(applier.removed))
    entry['addedPersonIds'] = sorted(set(entry['addedPersonIds']) | set(applier.added))
    entry['updatedPersonIds'] = sorted((set(entry['updatedPersonIds']) | applier.updated) - set(entry['addedPersonIds']))
    entry['addedRelationshipIds'] = sorted(set(entry['addedRelationshipIds']) | set(applier.relationship_ids))
    entry['addedIssueIds'] = sorted(set(entry['addedIssueIds']) | set(applier.issue_ids))
    for pid, fields in applier.changes.items():
        target = entry['changes'].setdefault(pid, {})
        for field, change in fields.items():
            target.setdefault(field, {'before': change['before']})['after'] = change['after']
    people = {p['id']: p for p in data['people']}
    records = {r['id']: r for r in entry['addedRecords']}
    for pid in entry['addedPersonIds']:  # the final record of every added person (links included)
        if pid in people:  # a person removed later keeps the record stored when it was added
            records[pid] = copy.deepcopy(people[pid])
    entry['addedRecords'] = [records[pid] for pid in sorted(records)]
    entry.setdefault('backupDirectories', []).append(str(backup.relative_to(root)) if backup.is_relative_to(root) else str(backup))
    entry.setdefault('appliedOn', []).append(now.isoformat(timespec='seconds'))
    for key in ('renderStatus', 'htmlStatus', 'summary'):
        if not isinstance(review.get(key), dict):
            review[key] = {}
    review['renderStatus']['dataChangedSinceRender'] = True
    review['renderStatus']['status'] = 'PDF wymaga odświeżenia po zmianach danych.'
    review['renderStatus']['pendingPersonIds'] = sorted((set(review['renderStatus'].get('pendingPersonIds', [])) | set(touched)) - removed)
    review['htmlStatus']['dataChangedSinceSnapshot'] = True
    review['htmlStatus']['pendingPersonIds'] = sorted((set(review['htmlStatus'].get('pendingPersonIds', [])) | set(touched)) - removed)
    review['hasLocalChangesSincePublication'] = True
    review['missingParents'] = [{'personId': p['id'], 'MommyMissing': p['Mommy'] is None, 'DaddyMissing': p['Daddy'] is None}
                                for p in data['people'] if p['Mommy'] is None or p['Daddy'] is None]
    review['disconnectedPeople'] = disconnected_people(data)
    review['summary']['totalPeople'] = len(data['people'])
    review['summary']['allPeopleConnectedToRoot'] = not review['disconnectedPeople']


def backup_target(root, package_id, now):
    return Path(root) / family_store.BACKUPS / 'changes' / f"{now.strftime('%Y%m%d-%H%M%S-%f')}-before-{package_id}"


def backup_files(root, target):
    target.mkdir(parents=True)
    for source in [*(family_store.information_path(root, lang) for lang in LANGUAGES), family_store.review_path(root)]:
        if source.exists():
            shutil.copy2(source, target / source.name)
    return target


def apply_package(root, package, dry_run=False, layout=True, now=None):
    """Return {'changed', 'counts', 'addedPersonIds', 'updatedPersonIds', 'backup'}; raise ChangeError on refusal."""
    root = Path(root)
    if not dry_run:
        family_store.assert_local_writes_allowed(root)
    data = family_store.load_data(root)
    translations = family_store.load_translations(root, data)
    review = family_store.load_review(root)
    applier = Applier(data, translations, review, package)
    changed = applier.run()
    check_removed(root, applier)
    result = {'changed': changed, 'counts': applier.counts, 'addedPersonIds': list(applier.added),
              'updatedPersonIds': sorted(applier.updated - set(applier.added)), 'backup': None,
              'relationshipIds': applier.relationship_ids, 'issueIds': applier.issue_ids,
              'removedPersonIds': [r['record']['id'] for r in applier.removed]}
    if not changed:
        return result
    documents = validate(root, applier.data, applier.translations, layout)
    if dry_run:
        return result
    now = now or datetime.now(ZoneInfo('Europe/Warsaw'))
    backup = backup_target(root, package['id'], now)
    update_review_log(applier, root, backup, now)  # everything is prepared before the first byte is written
    files = {family_store.information_path(root, lang): family_store.dumps(document) for lang, document in documents.items()}
    files[family_store.review_path(root)] = family_store.dumps(applier.review)
    backup_files(root, backup)
    try:
        family_store.atomic_write(files)
    except Exception:
        shutil.rmtree(backup, ignore_errors=True)
        raise
    result['backup'] = str(backup)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description='Apply a change package (familyTree/changes@1) to Data/ (STORY-025).')
    parser.add_argument('package', type=Path)
    parser.add_argument('--root', type=Path, default=ROOT, help='project root with Data/ (default: this repository)')
    parser.add_argument('--dry-run', action='store_true', help='check and count, write nothing')
    parser.add_argument('--no-layout', action='store_true', help='skip the layout check of generations (needs node)')
    args = parser.parse_args(argv)
    try:
        package = json.loads(args.package.read_text())
        if not isinstance(package, dict):
            raise ChangeError('The package must be a JSON object.')
        package.setdefault('packagePath', str(args.package))
        result = apply_package(args.root, package, args.dry_run, not args.no_layout)
    except (ChangeError, family_store.LocalWritesLocked, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f'REFUSED: {error}', file=sys.stderr)
        return 1
    counts = ', '.join(f'{k}={v}' for k, v in result['counts'].items())
    if not result['changed']:
        print(f'NO-OP: the package is already applied; no file was written. ({counts})')
        return 0
    mode = 'DRY-RUN (nothing written)' if args.dry_run else f"APPLIED; backup: {result['backup']}"
    print(f'{mode}\n{counts}\nadded: {" ".join(result["addedPersonIds"]) or "-"}\n'
          f'removed: {" ".join(result["removedPersonIds"]) or "-"}\n'
          f'updated: {" ".join(result["updatedPersonIds"]) or "-"}\nmarriages: {" ".join(result["relationshipIds"]) or "-"}\n'
          f'issues: {" ".join(result["issueIds"]) or "-"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
