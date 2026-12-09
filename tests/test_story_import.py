"""Import of the story drafts of STORY-025 into the story database: the plan side (STORY-028, EPIC-001).

scripts/story_drafts.py turns Data/stories (index.json + Markdown drafts) into the plan familyTree/stories-import@1.
Here it runs on the synthetic set tests/fixtures/stories/drafts/ (six invented drafts: one with an unresolved
mention, one marked "ждёт решения владельца", one with no marks in the text). Applying the plan to the database
(idempotency, the author, the server checks) is the platform command `npm run family:stories-import`, tested there on
the emulator with a copy of the same fixtures (tests/family-stories-import.emulator.test.ts).
Test cases: TC-STORY-028-01 (dry run), -02 (plan content, stop on a missing person), -03 (repeat: same plan, files
untouched, the waiting draft never imported), -06 (the plan and the texts stay out of Git).
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import story_drafts  # noqa: E402
from editor_validation import validate_schema  # noqa: E402

FIXTURES = ROOT / 'tests/fixtures/stories/drafts'
SCHEMA = json.loads((ROOT / 'Data/Information/family-tree-story.schema.json').read_text(encoding='utf-8'))
STORY_ID = re.compile(r'^[A-Za-z0-9]{20}$')


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = story_drafts.main(list(args))
    return code, out.getvalue(), err.getvalue()


def digests(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).iterdir())}


def expected_text(draft_file):
    """The story text the owner expects, worked out separately from the tool: the narrator line, then the body of the
    draft (between the metadata block and the sources) with every `person_NNNN` replaced by a placeholder."""
    text = (FIXTURES / draft_file).read_text(encoding='utf-8')
    head, _, rest = text.partition('\n\n')
    narrator_line = next(line for line in rest.split('\n') if line.startswith('Автор воспоминаний:'))
    body = rest.split('\n\n', 1)[1].split('## Источники')[0].strip()
    name, tail = re.match(r'^Автор воспоминаний: (.+?) \(`person_\d+`\)(\.?)$', narrator_line).groups()
    return f'Автор воспоминаний: <{name}>{tail}\n\n' + re.sub(r'`person_\d+`', '<>', body)


def flatten(segments):
    return ''.join(s['text'] if s['type'] == 'text' else f'<{s["text"] or ""}>' for s in segments)


class DraftPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = story_drafts.load_tree(FIXTURES / 'tree.json')
        cls.index = json.loads((FIXTURES / 'index.json').read_text(encoding='utf-8'))
        cls.plan = story_drafts.build_plan(FIXTURES, cls.tree)

    def copy_set(self):
        folder = Path(tempfile.mkdtemp(prefix='story-drafts-'))
        self.addCleanup(shutil.rmtree, folder, True)
        for item in FIXTURES.iterdir():
            shutil.copy(item, folder / item.name)
        return folder

    def test_TC_STORY_028_01_dry_run_lists_the_stories_and_writes_nothing(self):
        folder = self.copy_set()
        before = digests(folder)
        code, out, err = run('--drafts', str(folder), '--tree', str(folder / 'tree.json'))
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(digests(folder), before)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted(before))  # no plan, no other file
        self.assertIn('5 stories to write, 1 skipped', out)
        for entry in self.index['stories']:
            if 'waiting' not in entry['file']:
                self.assertIn(entry['title'], out)
        # participants with ID and name, the narrator, the author line and the unresolved mention
        self.assertIn('person_0002 (Борис Пробин)', out)
        self.assertIn('narrator: person_0005 (Дина Примерова)', out)
        self.assertIn('Author of every story: the owner account', out)
        self.assertIn('двенадцать гостей без имён', out)
        self.assertIn('Dry run: nothing written.', out)
        self.assertIn('NOT imported: Вымышленная история в ожидании', out)
        # the texts of the stories are not printed
        self.assertNotIn('Второй абзац', out)

    def test_TC_STORY_028_02_every_draft_becomes_one_story_with_the_expected_content(self):
        stories = {s['draft']: s for s in self.plan['stories']}
        self.assertEqual(len(stories), 5)
        for entry in self.index['stories']:
            if 'waiting' in entry['file']:
                continue
            with self.subTest(draft=entry['file']):
                request = stories[entry['file']]['request']
                self.assertEqual(request['title'], entry['title'])
                self.assertEqual(request['language'], self.index['language'])
                self.assertEqual(flatten(request['body']), expected_text(entry['file']))
                self.assertEqual([p['personId'] for p in request['participants']], entry['participantIds'])
                marks = {s['personId'] for s in request['body'] if s['type'] == 'mention'}
                for participant in request['participants']:
                    self.assertEqual(participant['via'], ['mention'] if participant['personId'] in marks else ['plus'])
                self.assertLessEqual(marks, set(entry['participantIds']))
                self.assertEqual(stories[entry['file']]['narratorId'], entry['narratorId'])
                # the first line: the narrator as a person of the tree, display text as written in the draft
                first = request['body'][:2]
                self.assertEqual(first[0], {'type': 'text', 'text': 'Автор воспоминаний: '})
                self.assertEqual((first[1]['personId'], first[1]['type']), (entry['narratorId'], 'mention'))
                self.assertTrue(first[1]['text'])
                # a mark in the body shows the name from the card; no text segment is empty
                self.assertTrue(all(s['text'] is None for s in request['body'][2:] if s['type'] == 'mention'))
                self.assertTrue(all(s['text'] for s in request['body'] if s['type'] == 'text'))
                self.assertEqual(set(request), {'id', 'title', 'language', 'body', 'participants'})  # no author, no server fields
        # unresolved mentions stay plain text: no participant, no mark, only listed
        two = stories['02-synthetic-two.md']
        self.assertEqual(two['unresolved'], ['двенадцать гостей без имён (число из рассказа)'])
        self.assertIn('Гостей было двенадцать', flatten(two['request']['body']))
        self.assertEqual(len(two['request']['participants']), 2)
        # the pieces of the retelling note and the symbols of the text are kept as written
        one = flatten(stories['01-synthetic-one.md']['request']['body'])
        self.assertIn('Это краткий пересказ вымышленного рассказа.', one)
        self.assertIn('<b>не разметка</b> & «кавычки»', one)
        self.assertNotIn('`', one)
        self.assertNotIn('Статус:', one)
        self.assertNotIn('Источники', one)
        self.assertNotIn('Уточнение владельца', one)

    def test_plan_follows_the_contract_and_the_server_limits(self):
        validate_schema(self.plan, SCHEMA, {'$ref': '#/$defs/storiesImport'}, 'storiesImport')
        ids = [s['request']['id'] for s in self.plan['stories']]
        self.assertTrue(all(STORY_ID.match(i) for i in ids))
        self.assertEqual(len(set(ids)), len(ids))
        for story in self.plan['stories']:
            self.assertEqual(story['request']['id'], story_drafts.story_id(story['draft']))

    def test_TC_STORY_028_02_a_missing_person_stops_the_import_before_anything_is_written(self):
        cases = {
            'participant not in the tree': lambda e, f: e['stories'][0]['participantIds'].append('person_0999'),
            'narrator differs': lambda e, f: e['stories'][0].update(narratorId='person_0002'),
            'title differs': lambda e, f: e['stories'][0].update(title='Другой заголовок'),
            'unknown status': lambda e, f: e['stories'][0].update(status='черновик?'),
            'participants repeat': lambda e, f: e['stories'][0]['participantIds'].append('person_0001'),
            'marked person is not a participant': lambda e, f: e['stories'][0]['participantIds'].remove('person_0003'),
            'language unknown': lambda e, f: e.update(language='xx'),
            'a draft listed twice': lambda e, f: e['stories'].append(dict(e['stories'][0])),
            'draft file missing': lambda e, f: e['stories'][0].update(file='nope.md'),
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                folder = self.copy_set()
                index = json.loads((folder / 'index.json').read_text(encoding='utf-8'))
                change(index, folder)
                (folder / 'index.json').write_text(json.dumps(index, ensure_ascii=False), encoding='utf-8')
                target = ROOT / 'tmp' / f'story-import-stop-{os.getpid()}.json'
                self.addCleanup(lambda t=target: t.unlink(missing_ok=True))
                code, out, err = run('--drafts', str(folder), '--tree', str(folder / 'tree.json'), '--output', str(target))
                self.assertEqual(code, 1)
                self.assertIn('Import stopped, nothing written', err)
                self.assertEqual(out, '')
                self.assertFalse(target.exists())

    def test_a_marker_of_a_person_outside_the_tree_stops_the_import(self):
        folder = self.copy_set()
        path = folder / '06-synthetic-six.md'
        path.write_text(path.read_text(encoding='utf-8').replace('`person_0005`', '`person_0998`'), encoding='utf-8')
        code, _, err = run('--drafts', str(folder), '--tree', str(folder / 'tree.json'))
        self.assertEqual(code, 1)
        self.assertIn('person_0998 is not in the tree', err)
        self.assertNotIn('Зою', err)  # the message names the draft and the ID, never the text

    def test_TC_STORY_028_03_repeat_gives_the_same_plan_and_leaves_the_files_alone(self):
        folder = self.copy_set()
        before = digests(folder)
        first = story_drafts.build_plan(folder, self.tree)
        second = story_drafts.build_plan(folder, self.tree)
        self.assertEqual(first, second)
        self.assertEqual(first, self.plan)
        self.assertEqual(digests(folder), before)
        for plan in (first, second):  # the draft marked as waiting is never in the plan; the message names it
            self.assertNotIn('04-synthetic-waiting.md', [s['draft'] for s in plan['stories']])
            self.assertEqual([s['draft'] for s in plan['skipped']], ['04-synthetic-waiting.md'])

    def test_the_plan_fixture_of_platform_is_what_the_tool_builds(self):
        """tests/fixtures/stories/drafts-plan.json is copied to the platform tests (tests/fixtures/family-stories-import/)."""
        stored = json.loads((FIXTURES.parent / 'drafts-plan.json').read_text(encoding='utf-8'))
        self.assertEqual(stored, self.plan, 'regenerate drafts-plan.json with story_drafts.build_plan and copy it to platform')

    def test_marks_point_at_the_person_written_in_the_marker(self):
        for story in self.plan['stories']:
            draft = (FIXTURES / story['draft']).read_text(encoding='utf-8').split('## Источники')[0]
            body = draft.split('\n\n', 2)[2]
            expected = re.findall(r'`(person_\d+)`', body)
            actual = [s['personId'] for s in story['request']['body'][2:] if s['type'] == 'mention']
            self.assertEqual(actual, expected, story['draft'])

    def test_sources_heading_cuts_only_on_its_own_line_and_crlf_is_read(self):
        folder = self.copy_set()
        path = folder / '05-synthetic-five.md'
        text = path.read_text(encoding='utf-8').replace('Короткий текст.', 'Про ## Источники в тексте.')
        path.write_bytes(text.replace('\n', '\r\n').encode('utf-8'))
        plan = story_drafts.build_plan(folder, self.tree)
        body = flatten(next(s for s in plan['stories'] if s['draft'] == path.name)['request']['body'])
        self.assertIn('Про ## Источники в тексте.', body)
        self.assertNotIn('\r', body)
        self.assertNotIn('answers.txt', body)

    def test_the_plan_is_never_written_over_an_existing_file(self):
        target = ROOT / 'tmp' / f'story-import-exists-{os.getpid()}.json'
        target.parent.mkdir(exist_ok=True)
        target.write_text('keep', encoding='utf-8')
        self.addCleanup(lambda: target.unlink(missing_ok=True))
        code, _, err = run('--drafts', str(FIXTURES), '--tree', str(FIXTURES / 'tree.json'), '--output', str(target))
        self.assertEqual(code, 1)
        self.assertIn('exists already', err)
        self.assertEqual(target.read_text(encoding='utf-8'), 'keep')

    def test_skip_names_a_draft_the_owner_defers(self):
        plan = story_drafts.build_plan(FIXTURES, self.tree, skip=['02-synthetic-two.md'])
        self.assertEqual(len(plan['stories']), 4)
        self.assertEqual({s['draft'] for s in plan['skipped']}, {'02-synthetic-two.md', '04-synthetic-waiting.md'})
        with self.assertRaises(story_drafts.ImportStop):
            story_drafts.build_plan(FIXTURES, self.tree, skip=['no-such-draft.md'])

    def test_TC_STORY_028_06_the_plan_is_written_only_into_folders_ignored_by_git(self):
        code, _, err = run('--drafts', str(FIXTURES), '--tree', str(FIXTURES / 'tree.json'),
                           '--output', str(ROOT / 'tests/fixtures/stories/plan-must-not-be-here.json'))
        self.assertEqual(code, 1)
        self.assertIn('outside Git', err)
        self.assertFalse((ROOT / 'tests/fixtures/stories/plan-must-not-be-here.json').exists())
        target = ROOT / 'tmp' / f'story-import-plan-{os.getpid()}.json'
        target.parent.mkdir(exist_ok=True)
        self.addCleanup(lambda: target.unlink(missing_ok=True))
        code, out, err = run('--drafts', str(FIXTURES), '--tree', str(FIXTURES / 'tree.json'), '--output', str(target))
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(json.loads(target.read_text(encoding='utf-8')), self.plan)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        ignored = subprocess.run(['git', 'check-ignore', '-q', str(target)], cwd=ROOT)
        self.assertEqual(ignored.returncode, 0)  # tmp/ and Data/ are ignored; the real plan is never staged


if __name__ == '__main__':
    unittest.main()
