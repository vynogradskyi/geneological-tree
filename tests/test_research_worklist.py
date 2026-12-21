"""Research worklist generator (STORY-047 phase 1; TC-STORY-047-01, -02, -03, -07 and the console/privacy rules).

Run: python3 tests/test_research_worklist.py. INVENTED fixtures only: invented IDs, years, and placeholder names that are
not real. The real-data checks (TC-04, 05) are run once locally by qa-tester and print counts only.
"""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import research_worklist as rw

NAMES = ('Zzfirst', 'Zzlast', 'Zzmaiden', 'Zzpatro', 'Zzcity', 'Zzregion', 'Zzcountry', 'Zznote')


def person(number, birth, living=False, death=None, **extra):
    base = {'id': f'person_{number:04d}', 'firstName': f'Zzfirst{number}', 'lastName': 'Zzlast', 'patronymic': 'Zzpatro',
            'maidenName': 'Zzmaiden', 'formerLastNames': [], 'birthYear': birth, 'deathYear': death, 'isLiving': living,
            'birthDate': None, 'deathDate': None, 'Mommy': None, 'Daddy': None, 'siblings': [], 'photo': None,
            'notes': 'Zznote', 'birthPlace': {'city': 'Zzcity', 'country': 'Zzcountry', 'region': 'Zzregion'},
            'deathPlace': {'city': None, 'country': None, 'region': None}}
    base.update(extra)
    return base


def tree(people, relationships=()):
    return {'version': '1.2', 'language': 'pl', 'rootPersonId': None, 'people': list(people), 'relationships': list(relationships)}


def nine():
    # 9 people: mixed birth years, a tie in 1890 (ids 3 and 2: the lower ID first), deceased / living / unknown
    return tree([
        person(1, 1950, living=True),
        person(2, 1890), person(3, 1890), person(4, 1880), person(5, 1870), person(6, 1900, death=1960, living=None),
        person(7, 1895), person(8, 1860, living=None),  # unknown status, old
        person(9, 1885),
    ])


class Project:
    """A temporary project root with Data/Information/family-tree.pl.json."""

    def __init__(self, data):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        info = self.root / 'Data' / 'Information'
        info.mkdir(parents=True)
        self.path = info / 'family-tree.pl.json'
        self.path.write_text(json.dumps(data), encoding='utf-8')

    def run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = rw.main(list(argv) + ['--root', str(self.root)])
            except SystemExit as exit_:
                code = exit_.code if isinstance(exit_.code, int) else 2
                print(exit_.code, file=err) if not isinstance(exit_.code, int) else None
        return code, out.getvalue(), err.getvalue()

    def worklist(self):
        return json.loads((self.root / 'Data' / 'Research' / 'worklist.json').read_text(encoding='utf-8'))

    def information_hash(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def cleanup(self):
        self.dir.cleanup()


class WorklistTests(unittest.TestCase):
    def project(self, data):
        project = Project(data)
        self.addCleanup(project.cleanup)
        return project

    def test_TC_STORY_047_01_five_oldest_deceased_with_tie_by_id(self):
        project = self.project(nine())
        self.assertEqual(project.run('snapshot')[0], 0)
        self.assertEqual(project.run('worklist')[0], 0)
        ids = [entry['id'] for entry in project.worklist()['entries']]
        # deceased by birth year: 1870 (5), 1880 (4), 1885 (9), 1890 (2), 1890 (3); 1895 and 1900 come after; 1860 is unknown status
        self.assertEqual(ids, ['person_0005', 'person_0004', 'person_0009', 'person_0002', 'person_0003'])
        for entry in project.worklist()['entries']:
            self.assertEqual(set(entry), {'id', 'knownFacts', 'notesPresent', 'placesToSearch', 'relatives', 'relativesOmittedCount'})
            self.assertEqual(set(entry['placesToSearch']), {'city', 'region', 'country'})
            self.assertTrue(entry['placesToSearch']['city'])

    def test_TC_STORY_047_02_eligibility_rules(self):
        data = tree([
            person(1, 1850, living=False, death=None),            # isLiving false, no death year: eligible
            person(2, 1851, living=None, death=1920),             # death year only: eligible
            person(3, 1852, living=True),                         # living: never
            person(4, 1853, living=None),                         # unknown status: skipped for the owner
            person(5, 1950, living=False),                        # minor with isLiving false: not listed, not a candidate
            person(6, 1955, living=None),                         # minor, unknown status: not a candidate either
            person(7, 1940, living=False, death=2010),            # born after 1908 with a death year: eligible, no age rule
            person(8, 1854, living=True, death=1930),             # living contradicted by a death year: never
            person(9, 1855), person(10, 1856), person(11, 1857),
        ])
        project = self.project(data)
        project.run('snapshot')
        self.assertEqual(project.run('worklist')[0], 0)
        work = project.worklist()
        self.assertEqual([entry['id'] for entry in work['entries']],
                         ['person_0001', 'person_0002', 'person_0009', 'person_0010', 'person_0011'])
        self.assertEqual(work['skippedUnknownStatusIds'], ['person_0004'])
        listed = json.dumps(work)
        for banned in ('person_0003', 'person_0005', 'person_0006', 'person_0008'):
            self.assertNotIn(banned, listed)
        # person 7 is eligible but not among the 5 oldest here; check it directly
        eligible, _, counts = rw.classify(data['people'])
        self.assertIn('person_0007', [p['id'] for p in eligible])
        self.assertEqual((counts['minors'], counts['living'], counts['conflicting'], counts['unknownStatus']), (2, 2, 1, 1))

    def test_TC_STORY_047_03_shortage_stops_without_padding(self):
        data = tree([person(1, 1880), person(2, 1881), person(3, 1882), person(4, 1883, living=None), person(5, 1884, living=True)])
        project = self.project(data)
        project.run('snapshot')
        code, out, _ = project.run('worklist')
        self.assertEqual(code, 1)
        self.assertIn('Shortage: eligible=3 of 5', out)
        research = project.root / 'Data' / 'Research'
        self.assertFalse((research / 'worklist.json').exists() or (research / 'worklist.md').exists())

    def test_relatives_only_as_id_and_role_and_only_if_deceased(self):
        data = tree([
            person(1, 1830, Daddy='person_0002', Mommy='person_0003'),
            person(2, 1840),                       # deceased father: listed
            person(3, 1845, living=True),          # living mother: omitted
            person(4, 1871), person(5, 1872), person(6, 1873), person(7, 1874),
            person(8, 1875, living=False),         # spouse of person 1, deceased: listed
            person(9, 1950, living=False),         # minor spouse (invented oddity): omitted
        ], [{'id': 'relation_0001', 'type': 'małżeństwo', 'personIds': ['person_0001', 'person_0008'], 'status': None,
             'startYear': None, 'endYear': None, 'previousRelationshipId': None},
            {'id': 'relation_0002', 'type': 'małżeństwo', 'personIds': ['person_0009', 'person_0001'], 'status': None,
             'startYear': None, 'endYear': None, 'previousRelationshipId': None}])
        project = self.project(data)
        project.run('snapshot')
        project.run('worklist')
        first = project.worklist()['entries'][0]
        self.assertEqual(first['id'], 'person_0001')
        self.assertEqual(first['relatives'], [{'id': 'person_0002', 'role': 'father'}, {'id': 'person_0008', 'role': 'spouse'}])
        self.assertEqual(first['relativesOmittedCount'], 2)
        self.assertTrue(all(set(rel) == {'id', 'role'} for rel in first['relatives']))
        self.assertTrue(first['notesPresent'])
        self.assertNotIn('Zznote', json.dumps(project.worklist()))  # notes text is never copied

    def test_TC_STORY_047_07_read_only_and_writes_only_inside_research(self):
        project = self.project(nine())
        before = project.information_hash()
        project.run('snapshot')
        project.run('worklist')
        project.run('compare')
        self.assertEqual(project.information_hash(), before)
        written = sorted(str(p.relative_to(project.root)) for p in project.root.rglob('*') if p.is_file())
        self.assertEqual(written, ['Data/Information/family-tree.pl.json', 'Data/Research/snapshot-start.json',
                                   'Data/Research/worklist.json', 'Data/Research/worklist.md'])

    def test_console_shows_counts_only(self):
        project = self.project(nine())
        outputs = [project.run('snapshot'), project.run('worklist'), project.run('compare')]
        for _, out, err in outputs:
            for banned in NAMES + ('person_', '1860', '1870', '1880', '1885', '1890', '1895', '1900'):
                self.assertNotIn(banned, out + err)
        project2 = self.project(tree([person(1, 1880)]))
        project2.run('snapshot')
        code, out, err = project2.run('worklist')  # the shortage path is quiet too
        self.assertEqual(code, 1)
        for banned in NAMES + ('person_', '1880'):
            self.assertNotIn(banned, out + err)

    def test_worklist_needs_the_step_0_snapshot_and_does_not_overwrite(self):
        project = self.project(nine())
        code, _, err = project.run('worklist')
        self.assertNotEqual(code, 0)
        self.assertIn('snapshot', err)
        project.run('snapshot')
        self.assertNotEqual(project.run('snapshot')[0], 0)  # step 0 is taken once
        self.assertEqual(project.run('worklist')[0], 0)
        self.assertNotEqual(project.run('worklist')[0], 0)  # the owner's reviewed list is not overwritten silently
        self.assertEqual(project.run('worklist', '--force')[0], 0)

    def test_snapshot_counts_and_compare(self):
        data = nine()
        project = self.project(data)
        project.run('snapshot')
        snapshot = json.loads((project.root / 'Data' / 'Research' / 'snapshot-start.json').read_text())
        self.assertEqual(set(snapshot), {'people', 'relationships', 'facts'})
        self.assertEqual(snapshot['people'], 9)
        self.assertEqual(rw.count_facts({'id': 'x', 'a': None, 'b': '', 'c': 1, 'd': [1, 2], 'e': {'f': 'y', 'g': None}}), 4)
        self.assertNotIn('Zz', json.dumps(snapshot))
        data['people'][0]['patronymic'] = None
        project.path.write_text(json.dumps(data), encoding='utf-8')
        code, out, _ = project.run('compare')
        self.assertEqual(code, 0)
        self.assertIn('people: start=9 now=9 difference=0', out)
        self.assertIn('facts: start=%d now=%d difference=-1' % (snapshot['facts'], snapshot['facts'] - 1), out)


if __name__ == '__main__':
    unittest.main()
