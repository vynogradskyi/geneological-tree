#!/usr/bin/env python3
"""One-time import of the local story drafts (STORY-025) into the story database: the plan (STORY-028, EPIC-001).

The drafts live outside Git (Data/stories: index.json and one Markdown file per draft). This tool only reads them and
builds an import plan `familyTree/stories-import@1` (schema: Data/Information/family-tree-story.schema.json,
$defs/storiesImport). The plan is applied by the platform command `npm run family:stories-import` (repository
platform, Admin SDK: every story goes through the same store as the API, so the server checks - participants exist,
the author is linked to a card, savedName, audit - stay in one place and the stories flag can stay off).

  python3 scripts/story_drafts.py --drafts Data/stories --tree Data/Information/family-tree.ru.json
        [--skip <draft file>]... [--output <plan under Data/, tmp/ or output/>]

Without --output nothing is written: only the listing (dry run: titles, participants, author, narrator, unresolved
mentions, skipped drafts). The files of --drafts are never modified; the plan contains the story texts, so it is
written only into a folder ignored by Git.

How a draft becomes a story (nothing is invented or reworded):
  - title = `title` of index.json (the `# ` heading of the Markdown must be equal to it, otherwise the import stops);
  - the metadata block under the heading (status, participants, unresolved) is not text of the story and is dropped,
    except the line with the narrator ("Автор воспоминаний: Name (`person_NNNN`)."), which becomes the first line of
    the story with a mark (display text = Name as written, personId): the model has no field for the narrator, so the
    narrator is shown as a person of the tree inside the text. Its ID must be equal to `narratorId`;
  - text = the Markdown body up to the "## Источники" section (the list of local source files is not story text),
    unchanged except the explicit marker `person_NNNN` in backticks, which becomes a mark of that person (the display
    text is empty, so the story shows the name from the card);
  - participants = `participantIds` of the index (via 'mention' when the person is marked in the text, otherwise 'plus');
  - unresolved participants are not participants and get no mark: they stay plain text and are only listed;
  - the language is `language` of index.json; the author is not part of the plan (the platform command takes the UID
    of the owner's account and refuses an account that is not linked to a card);
  - the story ID is derived from the draft file name (20 letters and digits), so a repeated import finds the same
    story and changes nothing.
Any mismatch (a marker or participant that is not in the tree, a narrator that differs, a heading that differs, an
unknown status) stops the whole import before anything is written.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN_SCHEMA = 'familyTree/stories-import@1'
TREE_ID = 'main'
LANGUAGES = ('pl', 'ru', 'en', 'uk')
STORY_ID = re.compile(r'^[A-Za-z0-9]{20}$')
PERSON_ID = re.compile(r'^person_[0-9]{4,}$')
MARKER = re.compile(r'`(person_[0-9]{4,})`')
LIMITS = {'title': 200, 'text': 20_000, 'mentionText': 100, 'segments': 2_000, 'mentions': 200, 'participants': 50}
# The wording of the drafts of STORY-025 (Russian, as written in Data/stories).
NARRATOR_LABEL = 'Автор воспоминаний:'
NARRATOR_LINE = re.compile(r'^' + re.escape(NARRATOR_LABEL) + r' (?P<name>.+?) \(`(?P<id>person_[0-9]{4,})`\)(?P<tail>[.]?)\s*$')
META_LABELS = ('Статус:', NARRATOR_LABEL, 'Участники из дерева:', 'Неустановленные участники:')
SOURCES_HEADING = '## Источники'
WAITING = 'ждёт решения владельца'
IMPORTABLE_STATUS = 'draft'
PRIVATE_FOLDERS = ('Data', 'tmp', 'output')  # ignored by Git (.gitignore)


class ImportStop(Exception):
    """A reason to stop the whole import; the message names the draft and the problem, never the text."""


def story_id(draft_file):
    """20 letters and digits derived from the draft file name: the same draft always gets the same story."""
    alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
    number = int.from_bytes(hashlib.sha256(f'{PLAN_SCHEMA}:{TREE_ID}:{draft_file}'.encode('utf-8')).digest(), 'big')
    out = ''
    for _ in range(20):
        number, digit = divmod(number, len(alphabet))
        out += alphabet[digit]
    return out


def load_tree(path):
    """{personId: display name} of a Data/Information/family-tree.<lang>.json."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    return {p['id']: ' '.join(x for x in (p.get('firstName'), p.get('lastName')) if x) or p['id'] for p in data['people']}


def parse_draft(draft_file, text, title, narrator_id):
    """(narrator name, narrator tail, body text) of a draft; the metadata block and the sources are cut off."""
    lines = text.replace('\r\n', '\n').split('\n')
    if not lines or lines[0] != f'# {title}':
        raise ImportStop(f'{draft_file}: the heading differs from the title of index.json')
    index = 1
    while index < len(lines) and lines[index] == '':
        index += 1
    narrator = None
    while index < len(lines) and lines[index].startswith(META_LABELS):
        found = NARRATOR_LINE.match(lines[index])
        if lines[index].startswith(NARRATOR_LABEL):
            if not found:
                raise ImportStop(f'{draft_file}: the narrator line is not "{NARRATOR_LABEL} Name (`person_NNNN`)."')
            narrator = found
        index += 1
    if not narrator:
        raise ImportStop(f'{draft_file}: no narrator line in the draft')
    if narrator.group('id') != narrator_id:
        raise ImportStop(f'{draft_file}: the narrator of the draft differs from narratorId of index.json')
    body = '\n'.join(lines[index:])
    cut = re.search(r'(?:^|\n)' + re.escape(SOURCES_HEADING) + r'[ \t]*(?:\n|$)', body)  # a heading on its own line only
    if cut:
        body = body[:cut.start()]
    body = body.strip()
    if not body:
        raise ImportStop(f'{draft_file}: the draft has no text')
    return narrator.group('name'), narrator.group('tail'), body


def segments_of(narrator_id, narrator_name, tail, body):
    """The story text as segments: the narrator line, then the body with the explicit markers turned into marks."""
    out = [{'type': 'text', 'text': NARRATOR_LABEL + ' '},
           {'type': 'mention', 'personId': narrator_id, 'text': narrator_name}]
    rest = tail + '\n\n'
    position = 0
    for found in MARKER.finditer(body):
        rest += body[position:found.start()]
        if rest:
            out.append({'type': 'text', 'text': rest})
        out.append({'type': 'mention', 'personId': found.group(1), 'text': None})
        rest = ''
        position = found.end()
    rest += body[position:]
    if rest:
        out.append({'type': 'text', 'text': rest})
    return out


def build_story(draft_file, entry, language, people, draft_text):
    title, narrator_id = entry['title'], entry['narratorId']
    name, tail, body = parse_draft(draft_file, draft_text, title, narrator_id)
    segments = segments_of(narrator_id, name, tail, body)
    ids = entry['participantIds']
    where = draft_file
    if not (1 <= len(title) <= LIMITS['title']) or not title.strip():
        raise ImportStop(f'{where}: the title is empty or longer than {LIMITS["title"]}')
    if not (1 <= len(ids) <= LIMITS['participants']) or len(set(ids)) != len(ids):
        raise ImportStop(f'{where}: participantIds is empty, too long or has repeats')
    if narrator_id not in ids:
        raise ImportStop(f'{where}: the narrator is not among participantIds')
    for person in [*ids, *(s['personId'] for s in segments if s['type'] == 'mention')]:
        if not PERSON_ID.match(person) or person not in people:
            raise ImportStop(f'{where}: {person} is not in the tree')
    marked = {s['personId'] for s in segments if s['type'] == 'mention'}
    if not marked <= set(ids):
        raise ImportStop(f'{where}: a mark of {sorted(marked - set(ids))[0]} has no participant in participantIds')
    if len([s for s in segments if s['type'] == 'mention']) > LIMITS['mentions']:
        raise ImportStop(f'{where}: too many marks')
    if len(segments) > LIMITS['segments'] or sum(len(s['text']) for s in segments if s['type'] == 'text') > LIMITS['text']:
        raise ImportStop(f'{where}: the text is longer than the limit')
    for s in segments:
        if s['type'] == 'text' and ('\u0000' in s['text']):
            raise ImportStop(f'{where}: the text has a NUL character')
    unresolved = entry.get('unresolvedParticipants', [])
    return {
        'draft': draft_file,
        'narratorId': narrator_id,
        'unresolved': list(unresolved),
        'request': {
            'id': story_id(draft_file),
            'title': title,
            'language': language,
            'body': segments,
            'participants': [{'personId': p, 'via': ['mention'] if p in marked else ['plus']} for p in ids],
        },
    }


def build_plan(drafts_dir, tree, skip=()):
    """Plan {schema, treeId, stories, skipped} from Data/stories; raises ImportStop on any mismatch."""
    drafts_dir = Path(drafts_dir)
    index = json.loads((drafts_dir / 'index.json').read_text(encoding='utf-8'))
    language = index.get('language')
    if language not in LANGUAGES:
        raise ImportStop('index.json: unknown language')
    entries = index.get('stories')
    if not isinstance(entries, list) or not entries:
        raise ImportStop('index.json: no stories')
    files = [e.get('file') for e in entries]
    if len(set(files)) != len(files):
        raise ImportStop('index.json: a draft file is listed twice')
    unknown = sorted(set(skip) - set(files))
    if unknown:
        raise ImportStop(f'--skip names a draft that is not in index.json: {unknown[0]}')
    stories, skipped = [], []
    for entry in entries:
        file = entry['file']
        if file in skip:
            skipped.append({'draft': file, 'title': entry['title'], 'reason': 'skipped by the owner (--skip)'})
        elif WAITING in str(entry.get('status', '')):
            skipped.append({'draft': file, 'title': entry['title'], 'reason': f'status "{WAITING}"'})
        elif entry.get('status') != IMPORTABLE_STATUS:
            raise ImportStop(f'{file}: unknown status; expected "{IMPORTABLE_STATUS}" or one with "{WAITING}"')
        else:
            stories.append(build_story(file, entry, language, tree, (drafts_dir / file).read_text(encoding='utf-8')))
    ids = [s['request']['id'] for s in stories]
    assert len(set(ids)) == len(ids)
    return {'schema': PLAN_SCHEMA, 'treeId': TREE_ID, 'stories': stories, 'skipped': skipped}


def listing(plan, tree):
    """Dry-run text: what would be written. Titles, people and counts; the story texts are not printed."""
    out = [f'Import plan {PLAN_SCHEMA}: {len(plan["stories"])} stories to write, {len(plan["skipped"])} skipped.',
           'Author of every story: the owner account (UID is given to the platform command; it must be linked to a card).']
    name = lambda pid: f'{pid} ({tree.get(pid, "?")})'
    for number, story in enumerate(plan['stories'], 1):
        request = story['request']
        marks = [s['personId'] for s in request['body'] if s['type'] == 'mention']
        out += ['',
                f'{number}. {request["title"]}',
                f'   draft: {story["draft"]}   story ID: {request["id"]}   language: {request["language"]}',
                f'   narrator: {name(story["narratorId"])}',
                f'   participants ({len(request["participants"])}): ' + '; '.join(
                    f'{name(p["personId"])} [{"+".join(p["via"])}]' for p in request['participants']),
                f'   marks in the text: {len(marks)}; text length: {sum(len(s["text"]) for s in request["body"] if s["type"] == "text")}']
        out.append('   unresolved mentions (plain text, no link): ' + ('; '.join(story['unresolved']) or 'none'))
    for item in plan['skipped']:
        out += ['', f'NOT imported: {item["title"]} ({item["draft"]}) - {item["reason"]}']
    return '\n'.join(out)


def private_output(path):
    """The plan holds story texts: only a path inside Data/, tmp/ or output/ (ignored by Git) is accepted."""
    target = Path(path).resolve()
    for folder in PRIVATE_FOLDERS:
        if (ROOT / folder).resolve() in target.parents:
            if target.exists():
                raise ImportStop(f'--output {target.name} exists already: a plan is never written over a file')
            return target
    raise ImportStop(f'--output must be inside one of {", ".join(PRIVATE_FOLDERS)}/ (outside Git)')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--drafts', default=str(ROOT / 'Data/stories'), help='folder with index.json and the drafts')
    parser.add_argument('--tree', default=str(ROOT / 'Data/Information/family-tree.ru.json'),
                        help='Data/Information/family-tree.<lang>.json: the IDs (and names for the listing) of the tree')
    parser.add_argument('--skip', action='append', default=[], metavar='DRAFT', help='a draft file not to import (repeatable)')
    parser.add_argument('--output', help='write the plan here (only inside Data/, tmp/ or output/); no write without it')
    args = parser.parse_args(argv)
    try:
        tree = load_tree(args.tree)
        plan = build_plan(args.drafts, tree, args.skip)
        target = private_output(args.output) if args.output else None
    except (ImportStop, OSError, ValueError, KeyError) as error:
        print(f'Import stopped, nothing written: {error}', file=sys.stderr)
        return 1
    print(listing(plan, tree))
    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as handle:
            handle.write(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')
        print(f'\nPlan written: {target}')
    else:
        print('\nDry run: nothing written.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
