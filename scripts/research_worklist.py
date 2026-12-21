"""Private research worklist generator (STORY-047, phase 1).

Reads the local export `Data/Information/family-tree.pl.json` READ-ONLY and writes only inside `Data/Research/`
(outside Git). It makes no network request. The console shows COUNTS ONLY: never names, dates, places or IDs.

    python3 scripts/research_worklist.py snapshot    # step 0: count-only snapshot of the tree (once, before the worklist)
    python3 scripts/research_worklist.py worklist    # the 5 oldest explicitly deceased people -> worklist.json / worklist.md
    python3 scripts/research_worklist.py compare     # counts now vs the step-0 snapshot (criterion 9 basis)

Option `--root DIR` points to the project root that holds `Data/` (default: this repository).

Rules (sdlc/backlog.md, STORY-047):
- Deceased = `isLiving` is explicitly `false`, or a death year is recorded. An unknown status is NOT deceased: the
  person is skipped and listed (IDs only) for the owner.
- `isLiving: true` is never listed (also when a death year contradicts it).
- Minor = no recorded death year and a birth year after 1908: never listed anywhere, not even as a skipped candidate.
- Only people with a known birth year can be ranked. Ties in the birth year: the lower ID first.
- Relatives appear only as person IDs with a generic role (father, mother, spouse), and only if deceased and not minors.
- The `notes` text is NOT copied (it may name relatives); the worklist only says whether notes exist.
- Fewer than 5 eligible people: the generator reports the shortage (count) and stops without writing a worklist.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
WORKLIST_SIZE = 5
MINOR_BIRTH_YEAR_AFTER = 1908  # criterion 2: no death year and birth year after 1908
RESEARCH_DIR = 'Research'
SNAPSHOT_FILE = 'snapshot-start.json'
WORKLIST_JSON = 'worklist.json'
WORKLIST_MD = 'worklist.md'
KNOWN_FACT_FIELDS = ('firstName', 'lastName', 'maidenName', 'patronymic', 'formerLastNames', 'birthYear', 'birthDate',
                     'deathYear', 'deathDate', 'isLiving', 'birthPlace', 'deathPlace')


def year(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def is_minor(person):
    birth = year(person.get('birthYear'))
    return year(person.get('deathYear')) is None and birth is not None and birth > MINOR_BIRTH_YEAR_AFTER


def is_deceased(person):
    """Explicit only: isLiving false or a death year; a person marked living is never deceased."""
    if person.get('isLiving') is True:
        return False
    return person.get('isLiving') is False or year(person.get('deathYear')) is not None


def is_unknown_status(person):
    return person.get('isLiving') is None and year(person.get('deathYear')) is None


def id_key(person_id):
    digits = ''.join(ch for ch in str(person_id) if ch.isdigit())
    return (int(digits) if digits else 0, str(person_id))


def classify(people):
    """Returns (eligible sorted oldest first, unknown-status IDs for the owner, counts)."""
    eligible, unknown, counts = [], [], {'people': len(people), 'living': 0, 'minors': 0, 'noBirthYear': 0,
                                        'conflicting': 0, 'unknownStatus': 0, 'deceased': 0}
    for person in people:
        if person.get('isLiving') is True:
            counts['living'] += 1
            if year(person.get('deathYear')) is not None:
                counts['conflicting'] += 1
        elif is_minor(person):
            counts['minors'] += 1
        elif is_unknown_status(person):
            counts['unknownStatus'] += 1
            unknown.append(person['id'])
        elif is_deceased(person):
            counts['deceased'] += 1
            if year(person.get('birthYear')) is None:
                counts['noBirthYear'] += 1
            else:
                eligible.append(person)
    eligible.sort(key=lambda p: (p['birthYear'], id_key(p['id'])))
    unknown.sort(key=id_key)
    counts['eligible'] = len(eligible)
    return eligible, unknown, counts


def relatives(person, by_id, marriages):
    """Deceased, non-minor relatives only, as {id, role}; also returns how many relatives were left out."""
    candidates = [('father', person.get('Daddy')), ('mother', person.get('Mommy'))]
    for marriage in marriages:
        ids = marriage.get('personIds') or []
        if person['id'] in ids:
            candidates += [('spouse', other) for other in ids if other != person['id']]
    listed, omitted, seen = [], 0, set()
    for role, relative_id in candidates:
        relative = by_id.get(relative_id)
        if relative is None or (role, relative_id) in seen:
            continue
        seen.add((role, relative_id))
        if is_deceased(relative) and not is_minor(relative):
            listed.append({'id': relative_id, 'role': role})
        else:
            omitted += 1
    return listed, omitted


def worklist_entry(person, by_id, marriages):
    place = person.get('birthPlace') or {}
    listed, omitted = relatives(person, by_id, marriages)
    return {
        'id': person['id'],
        'knownFacts': {field: person.get(field) for field in KNOWN_FACT_FIELDS},
        'notesPresent': bool(person.get('notes')),
        'placesToSearch': {'city': place.get('city'), 'region': place.get('region'), 'country': place.get('country')},
        'relatives': listed,
        'relativesOmittedCount': omitted,
    }


def build_worklist(data):
    """Returns (worklist dict or None when there are fewer than 5 eligible people, counts)."""
    people = data.get('people') or []
    by_id = {person['id']: person for person in people}
    eligible, unknown, counts = classify(people)
    if len(eligible) < WORKLIST_SIZE:
        return None, counts
    marriages = data.get('relationships') or []
    entries = [worklist_entry(person, by_id, marriages) for person in eligible[:WORKLIST_SIZE]]
    return {'source': 'Data/Information/family-tree.pl.json', 'size': WORKLIST_SIZE, 'entries': entries,
            'skippedUnknownStatusIds': unknown}, counts


def count_facts(value):
    """Non-empty scalar values in a person or a marriage, lists counted per item, ids not counted."""
    if isinstance(value, dict):
        return sum(count_facts(item) for key, item in value.items() if key != 'id')
    if isinstance(value, list):
        return sum(count_facts(item) for item in value)
    return 0 if value is None or value == '' else 1


def tree_counts(data):
    people, marriages = data.get('people') or [], data.get('relationships') or []
    return {'people': len(people), 'relationships': len(marriages),
            'facts': sum(count_facts(item) for item in people) + sum(count_facts(item) for item in marriages)}


def render_markdown(worklist):
    out = ['# Research worklist (STORY-047, phase 1)', '',
           'Private. Stays in Data/Research/. Search by hand with your own account, low volume. Never search for living '
           'people or minors. A match needs a quoted record line AND a corroborating fact; never a name alone.', '']
    for index, entry in enumerate(worklist['entries'], 1):
        facts = entry['knownFacts']
        out += [f"## {index}. {entry['id']}", '', '### Known facts']
        out += [f'- {field}: {json.dumps(facts[field], ensure_ascii=False)}' for field in KNOWN_FACT_FIELDS]
        out += [f"- notes: {'present in the tree (not copied)' if entry['notesPresent'] else 'none'}", '',
                '### Places to search']
        out += [f"- {field}: {json.dumps(value, ensure_ascii=False)}" for field, value in entry['placesToSearch'].items()]
        out += ['', '### Relatives (deceased only; ID and role)']
        out += [f"- {rel['role']}: {rel['id']}" for rel in entry['relatives']] or ['- none']
        out += ['']
    out += ['## Skipped for the owner: unknown living status (IDs only)', '']
    out += [f'- {person_id}' for person_id in worklist['skippedUnknownStatusIds']] or ['- none']
    return '\n'.join(out) + '\n'


def research_dir(root):
    return Path(root) / 'Data' / RESEARCH_DIR


def load_export(root):
    path = Path(root) / 'Data' / 'Information' / 'family-tree.pl.json'
    if not path.is_file():
        raise SystemExit('The local export Data/Information/family-tree.pl.json was not found.')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except ValueError:
        raise SystemExit('The local export is not valid JSON.') from None
    if not isinstance(data, dict) or not isinstance(data.get('people'), list):
        raise SystemExit('The local export has no list of people.')
    return data


def write_new(path, text, force=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        raise SystemExit(f'{path.name} already exists in Data/Research/; refusing to overwrite (use --force).')
    path.write_text(text, encoding='utf-8')


def command_snapshot(root, force=False):
    counts = tree_counts(load_export(root))
    write_new(research_dir(root) / SNAPSHOT_FILE, json.dumps(counts, indent=2) + '\n', force)
    print(f"Step-0 snapshot saved: people={counts['people']} relationships={counts['relationships']} facts={counts['facts']}")
    return 0


def command_worklist(root, force=False):
    directory = research_dir(root)
    if not (directory / SNAPSHOT_FILE).is_file():
        raise SystemExit('No step-0 snapshot: run the "snapshot" command first.')
    worklist, counts = build_worklist(load_export(root))
    print('Counts: ' + ' '.join(f'{key}={value}' for key, value in counts.items()))
    if worklist is None:
        print(f"Shortage: eligible={counts['eligible']} of {WORKLIST_SIZE} needed; no worklist written.")
        return 1
    write_new(directory / WORKLIST_JSON, json.dumps(worklist, indent=2, ensure_ascii=False) + '\n', force)
    write_new(directory / WORKLIST_MD, render_markdown(worklist), force)
    print(f"Worklist written: entries={len(worklist['entries'])} skippedUnknownStatus={len(worklist['skippedUnknownStatusIds'])}")
    return 0


def command_compare(root):
    path = research_dir(root) / SNAPSHOT_FILE
    if not path.is_file():
        raise SystemExit('No step-0 snapshot to compare with.')
    before, after = json.loads(path.read_text(encoding='utf-8')), tree_counts(load_export(root))
    for key in ('people', 'relationships', 'facts'):
        print(f'{key}: start={before.get(key)} now={after[key]} difference={after[key] - before.get(key, 0)}')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('command', choices=('snapshot', 'worklist', 'compare'))
    parser.add_argument('--root', default=str(ROOT), help='project root that holds Data/')
    parser.add_argument('--force', action='store_true', help='overwrite an existing snapshot or worklist')
    args = parser.parse_args(argv)
    if args.command == 'snapshot':
        return command_snapshot(args.root, args.force)
    if args.command == 'worklist':
        return command_worklist(args.root, args.force)
    return command_compare(args.root)


if __name__ == '__main__':
    sys.exit(main())
