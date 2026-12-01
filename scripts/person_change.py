"""One person edit of the local editor applied to the records (STORY-024). Pure: no files, no photo bytes.

The request is what web/editor.js sends (contract familyTree/person-change@1):
    {person, basePerson, baseMarriages, marriages, translation?, baseTranslation?, photo?, removePhoto?}
`person` is the whole Polish record of the edited person; `translation` ({language, source, values}) carries the
texts typed in RU/EN/UK; the Polish texts of `person` must then stay as they were. `base*` is what the form was
opened with: when the stored person, their marriages or their translation differ, the save is a conflict
(optimistic locking per person, so edits of other people never conflict). The comparison is canonical: objects
regardless of key order, arrays in order (Python ==; the TypeScript port compares canonical JSON).

Used by the local editor (scripts/editor_server.py, Data/ is the source of truth) and by the reference write model
(scripts/write_model.py, Firestore is the source of truth). Checks run in this order and the first failure names
the error code: unknown_person, version_conflict (person, marriages), translation_invalid (language),
version_conflict (translation), translation_invalid,
photo_unsupported / photo_change, marriage_invalid, marriage_id_taken, then editor_validation.validate_document.
"""
import copy

from editor_validation import ValidationError, validate_document
from family_store import FIELDS, TRANSLATED
from tree_json import merge_translation


class Conflict(ValidationError):
    """The stored record changed after the form was opened; nothing is saved."""
    def __init__(self, message):
        super().__init__('version_conflict', message)


PHOTO_UNSUPPORTED = ('Zmiana zdjęć jest na razie wyłączona: zdjęcia trafią do Cloud Storage w osobnym etapie. '
                     'Pozostałe pola można zapisać.')


def changed_fields(person, original):
    """Keys of the edited person whose value differs; an absent key equals null (the API audit does the same)."""
    return [key for key in person if person.get(key) != original.get(key)]


def apply_change(data, translations, request, schema, store_photo=None, photos=True):
    """Return (data, translations, person, original) after the edit; the inputs are not modified.

    store_photo(request_photo) -> 'photos/<file>' is called for a new upload (the caller keeps the bytes).
    photos=False (Firestore is the source of truth, portraits wait for STORY-023): any portrait change is refused.
    Raises ValidationError (with .code) or Conflict; KeyError/TypeError for a malformed request.
    """
    data = copy.deepcopy(data)
    translations = copy.deepcopy(translations)
    by_id = {p['id']: p for p in data['people']}
    person = copy.deepcopy(request['person'])
    pid = person['id']
    if pid not in by_id:
        raise ValidationError('unknown_person', 'Nie znaleziono osoby.')
    original = by_id[pid]
    if original != request.get('basePerson'):
        raise Conflict('Ta osoba została zmieniona w innym oknie. Odśwież stronę przed ponowną edycją; Twoje pola pozostają w formularzu.')
    old_marriages = [r for r in data['relationships'] if pid in r['personIds']]
    if old_marriages != request.get('baseMarriages', old_marriages):
        raise Conflict('Powiązania tej osoby zmieniły się. Odśwież stronę przed ponowną edycją.')
    entry = request.get('translation')
    if entry and entry.get('language') not in TRANSLATED:
        raise ValidationError('translation_invalid', 'Nieprawidłowe tłumaczenie.')
    if entry:
        lang = entry.get('language')
        if translations.get(lang, {}).get('people', {}).get(pid) != request.get('baseTranslation'):
            raise Conflict('Dane zmieniły się w innym oknie. Odśwież stronę przed zapisaniem.')
        source = {key: original.get(key) for key in FIELDS}
        if (entry.get('source') != source or not isinstance(entry.get('values'), dict)
                or not set(entry['values']) <= set(FIELDS) or any(person.get(key) != original.get(key) for key in FIELDS)):
            raise ValidationError('translation_invalid', 'Nieprawidłowe tłumaczenie.')
        merge_translation(translations, pid, entry)
    if request.get('photo'):
        if not photos:
            raise ValidationError('photo_unsupported', PHOTO_UNSUPPORTED)
        person['photo'] = store_photo(request['photo'])
    elif request.get('removePhoto'):
        if not photos:
            raise ValidationError('photo_unsupported', PHOTO_UNSUPPORTED)
        person['photo'] = None
    elif person.get('photo') != original['photo']:
        if not photos:
            raise ValidationError('photo_unsupported', PHOTO_UNSUPPORTED)
        raise ValidationError('photo_change', 'Aby zmienić zdjęcie, wybierz plik lub usuń obecne przypisanie.')
    for sibling in data['people']:
        if sibling['id'] == pid:
            continue
        if sibling['id'] in person['siblings'] and pid not in sibling['siblings']:
            sibling['siblings'].append(pid)
        if sibling['id'] not in person['siblings'] and pid in sibling['siblings']:
            sibling['siblings'].remove(pid)
    data['people'] = [person if p['id'] == pid else p for p in data['people']]
    marriages = copy.deepcopy(request.get('marriages', old_marriages))
    if any(pid not in r['personIds'] for r in marriages):
        raise ValidationError('marriage_invalid', 'Małżeństwo musi dotyczyć edytowanej osoby.')
    untouched = [r for r in data['relationships'] if pid not in r['personIds']]
    if set(r['id'] for r in untouched) & set(r['id'] for r in marriages):
        raise ValidationError('marriage_id_taken', 'Identyfikator małżeństwa jest już zajęty.')
    replacements = {r['id']: r for r in marriages}
    original_ids = {r['id'] for r in data['relationships']}
    data['relationships'] = [replacements.get(r['id'], r) for r in data['relationships']
                             if pid not in r['personIds'] or r['id'] in replacements]
    data['relationships'].extend(r for r in marriages if r['id'] not in original_ids)
    validate_document(data, schema)
    return data, translations, person, original
