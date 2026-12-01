"""Reference write model (STORY-024): one person edit applied to the Firestore documents of the tree.

The platform API (PUT /v1/family-tree/people/{personId}, TypeScript port) must give the same result; both are
checked against tests/fixtures/firestore/write-cases.json (contract familyTree/write-cases@1).

    apply(documents, request, schema) -> {'personId', 'language', 'changedFields', 'translatedFields',
                                          'documents': {path: new document}}   # only documents that changed

`documents` are the current documents of the tree ({path: document}, as in a bundle). The edit reads the tree,
cards/pl and every details/{id}_pl (the whole tree is validated, as in the local editor), and for a translation
cards/{lang} and details/{personId}_{lang}. The request is the local editor's (scripts/person_change.py):
  * conflicts are per person: basePerson / baseMarriages / baseTranslation differ from the stored ones ->
    version_conflict, nothing changes (cards/{lang} is one document for everybody, so its sha256 is not the lock);
  * RU/EN/UK edits change only the translation (cards/{lang}, details/{id}_{lang}); the Polish source of every
    translated value must equal the current Polish text, so an outdated translation is still recognised;
  * portraits cannot change until they move to Cloud Storage (STORY-023): photo_unsupported;
  * other refusals carry the codes of editor_validation / person_change; a malformed request (missing person,
    basePerson, baseMarriages, marriages, or baseTranslation next to a translation) is request_invalid;
  * missing or damaged stored documents raise SourceDocumentsError (a server fault, not a ValidationError).
Record metadata (who and when, updatedAt/updatedBy) is never written into the sealed documents — it goes to the
audit record (platform, apps/familyTree/audit), so the versions depend only on the family records.
New documents are sealed (sha256 of the canonical JSON); open questions in Details are kept as they are.
"""
import copy

from editor_validation import ValidationError
from family_store import TRANSLATED
import firestore_model as model
import person_change


class SourceDocumentsError(ValueError):
    """The stored documents are missing or do not match their sha256: a server fault (API: 503), not a bad request."""


def _check_request(request):
    """Shape of the request (the API requires every base, unlike the old local form): request_invalid otherwise."""
    if (not isinstance(request, dict) or not isinstance(request.get('person'), dict)
            or not isinstance(request['person'].get('id'), str) or not isinstance(request.get('basePerson'), dict)
            or not isinstance(request.get('baseMarriages'), list) or not isinstance(request.get('marriages'), list)
            or request.get('translation') is not None and (not isinstance(request['translation'], dict)
                                                           or 'baseTranslation' not in request)):
        raise ValidationError('request_invalid', 'Nieprawidłowe żądanie zapisu.')
    return request['person']['id']


def apply(documents, request, schema):
    pid = _check_request(request)
    entry = request.get('translation')
    lang = entry.get('language') if entry else None
    try:
        tree = model._get(documents, model.tree_path())
        data = model.polish_data(documents)
        translations = {}
        if lang in TRANSLATED and pid in tree['people']:
            current = model.translation_entry(documents, pid, lang)
            translations[lang] = {'language': lang, 'people': {pid: current} if current else {}, 'issues': {}}
    except (ValueError, KeyError, TypeError) as error:
        raise SourceDocumentsError(f'Dokumenty drzewa są niekompletne lub uszkodzone: {error}') from None
    try:
        data, translations, person, original = person_change.apply_change(data, translations, request, schema,
                                                                           photos=False)
    except ValidationError:
        raise
    except (KeyError, TypeError, AttributeError):
        raise ValidationError('request_invalid', 'Nieprawidłowe żądanie zapisu.') from None

    changed = {}

    def put(path, document):
        sealed = model.seal(path, document)
        if sealed['sha256'] != documents[path]['sha256']:
            changed[path] = sealed

    put(model.tree_path(), model.tree_document(data))
    put(model.cards_path('pl'), model.cards_polish_document(data))
    details = model.details_path(pid, 'pl')
    put(details, model.details_polish_document(person, copy.deepcopy(documents[details]['issues'])))
    translated = []
    if entry:
        new_entry = translations[lang]['people'].get(pid)
        cards = {k: copy.deepcopy(v) for k, v in documents[model.cards_path(lang)].items() if k != 'sha256'}
        part = model.card_translation(new_entry)
        if part:
            cards['people'][pid] = part
        else:
            cards['people'].pop(pid, None)
        put(model.cards_path(lang), cards)
        details = model.details_path(pid, lang)
        put(details, model.details_translation_document(pid, lang, new_entry,
                                                        copy.deepcopy(documents[details]['issues'])))
        translated = sorted(entry['values'])
    return {'personId': pid, 'language': lang if entry else 'pl',
            'changedFields': sorted(person_change.changed_fields(person, original)), 'translatedFields': translated,
            'documents': changed}
