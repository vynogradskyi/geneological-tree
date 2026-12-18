"""Checks of the retry marker for the known flaky tests (STORY-046, criterion 9a; TC-STORY-046-09 and -10).

Run: python3 tests/test_flaky_retry.py. Synthetic tests only. The meta-test runs tests that carry the marker through a real unittest run:
a test that always fails still FAILS (the second failure is not hidden), a test that fails once passes and prints one FLAKY-RETRY line, a
skipped test is not retried. The marked tests are checked by name in the source (no browser is started).

Known flaky tests (they pass alone; the cause is UNKNOWN, it was not investigated, nothing is guessed). The "EXIF e2e flake" of the card is the
test `test_TC_STORY_034_03_a_photo_rotated_by_exif_…` (tests/test_story_photos_e2e.py), the same test as `test_TC_STORY_034_03`:
  test_TC_STORY_036_08_* (7 methods, tests/test_stories_tab_e2e.py), test_TC_STORY_034_03_* (1 method, tests/test_story_photos_e2e.py),
  test_TC_STORY_038_07_* (3 methods, tests/test_story_likes_e2e.py).
"""
import ast
import io
from pathlib import Path
import sys
import unittest
from contextlib import redirect_stderr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flaky_retry import LINE, MARK, retry_once

TESTS = Path(__file__).resolve().parent
KNOWN = {'test_stories_tab_e2e.py': ('test_TC_STORY_036_08', 7), 'test_story_photos_e2e.py': ('test_TC_STORY_034_03', 1),
         'test_story_likes_e2e.py': ('test_TC_STORY_038_07', 3)}


def run(case_class):
    stream, errors = io.StringIO(), io.StringIO()
    with redirect_stderr(errors):
        result = unittest.TextTestRunner(stream=stream, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromTestCase(case_class))
    return result, errors.getvalue()


def always():
    class Always(unittest.TestCase):  # defined here so the loader of this file does not collect it
        calls = setups = tears = 0

        def setUp(self):
            type(self).setups += 1

        def tearDown(self):
            type(self).tears += 1

        @retry_once
        def test_always_fails(self):
            type(self).calls += 1
            self.fail('a real defect')
    return Always


def once():
    class Once(unittest.TestCase):
        calls = 0

        @retry_once
        def test_fails_once(self):
            type(self).calls += 1
            if type(self).calls == 1:
                raise AssertionError('a flake')
    return Once


def subtests(always_fails):
    class Sub(unittest.TestCase):
        calls = 0

        @retry_once
        def test_sub(self):
            type(self).calls += 1
            for n in range(3):
                with self.subTest(n=n):  # a failure in here is recorded by unittest, not raised
                    self.assertTrue(n != 1 or (not always_fails and type(self).calls > 1), f'n={n}')
    return Sub


def skipped():
    class Skipped(unittest.TestCase):
        calls = 0

        @retry_once
        @unittest.skip('not here')
        def test_skipped(self):
            type(self).calls += 1
    return Skipped


def plain():
    class Plain(unittest.TestCase):
        calls = 0

        @retry_once
        def test_passes(self):
            type(self).calls += 1
    return Plain


class RetryMarkerTest(unittest.TestCase):
    def test_TC_STORY_046_09_a_test_that_always_fails_still_fails_the_run(self):
        Always = always()
        result, errors = run(Always)
        self.assertEqual((result.testsRun, len(result.failures), len(result.errors), result.wasSuccessful()), (1, 1, 0, False))
        self.assertEqual(Always.calls, 2)  # one retry, no more
        self.assertEqual((Always.setups, Always.tears), (2, 2))  # the second attempt starts from a fresh setUp
        self.assertIn('a real defect', result.failures[0][1])
        self.assertEqual(errors.count(LINE), 1)

    def test_TC_STORY_046_10_a_flake_passes_on_the_retry_and_is_reported(self):
        Once = once()
        result, errors = run(Once)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(Once.calls, 2)
        self.assertEqual(errors.count(LINE), 1)
        self.assertIn('Once.test_fails_once', errors)
        self.assertIn('a flake', errors)

    def test_TC_STORY_046_09_a_failed_subtest_is_retried_and_a_second_failure_still_fails(self):
        Flaky = subtests(False)
        result, errors = run(Flaky)
        self.assertTrue(result.wasSuccessful(), result.failures)
        self.assertEqual((Flaky.calls, errors.count(LINE)), (2, 1))
        self.assertIn('n=1', errors)
        Broken = subtests(True)
        result, errors = run(Broken)
        self.assertFalse(result.wasSuccessful())
        self.assertEqual((Broken.calls, len(result.failures), errors.count(LINE)), (2, 1, 1))  # the first attempt's failure was taken back, the second stays

    def test_passing_subtests_do_not_cause_a_retry(self):
        Good = subtests(False)
        Good.calls = 1  # the "flake" of the helper (calls > 1) is already over: every subTest passes at once
        result, errors = run(Good)
        self.assertEqual((result.wasSuccessful(), Good.calls, errors), (True, 2, ''))  # run once (calls 1 -> 2), no FLAKY-RETRY line

    def test_a_passing_test_runs_once_and_a_skipped_test_is_not_retried(self):
        Plain, Skipped = plain(), skipped()
        result, errors = run(Plain)
        self.assertEqual((result.wasSuccessful(), Plain.calls, errors), (True, 1, ''))
        result, errors = run(Skipped)
        self.assertEqual((len(result.skipped), Skipped.calls, errors), (1, 0, ''))

    def test_TC_STORY_046_10_the_known_flaky_tests_carry_the_marker_and_only_they(self):
        for name, (prefix, count) in KNOWN.items():
            tree = ast.parse((TESTS / name).read_text(encoding='utf-8'))
            methods = [n for c in ast.walk(tree) if isinstance(c, ast.ClassDef) for n in c.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
            marked = [m.name for m in methods if any(isinstance(d, ast.Name) and d.id == 'retry_once' for d in m.decorator_list)]
            self.assertEqual(sorted(marked), sorted(m.name for m in methods if m.name.startswith(prefix)), name)
            self.assertEqual(len(marked), count, name)
        self.assertTrue(getattr(retry_once(lambda self: None), MARK))


if __name__ == '__main__':
    unittest.main()
