"""One automatic retry for the known flaky browser tests (STORY-046, criterion 9a).

`@retry_once` on a test method of a unittest.TestCase: when the first attempt fails, the test is set up from scratch (tearDown, setUp) and run
ONCE more; a second failure is raised as it is, so a real defect still fails the blocking run (TC-STORY-046-09). The assertions of the test are
not touched. Every retry prints one `FLAKY-RETRY` line (test id, the first failure) so a flake is seen in the log and not hidden
(TC-STORY-046-10). A skipped test is not retried.

A failure inside `with self.subTest(...)` is not raised by unittest: it is recorded in the result and the method returns normally. The wrapper
sees it as new entries in `result.failures` / `result.errors`, takes them back out of the result (they are reported in the FLAKY-RETRY line) and
retries once; the failures of the second attempt stay recorded, so the run fails if the test is really broken. The list of marked tests is
checked in tests/test_flaky_retry.py.
"""
import functools
import sys
import unittest

MARK = '_retry_once'
LINE = 'FLAKY-RETRY'


def _recorded(case):
    """How many failures the test has recorded so far without raising them. Python 3.11+: in result.failures / result.errors; Python 3.10: in the
    list `errors` of the private outcome object, which is given to the result when the test ends."""
    outcome = getattr(case, '_outcome', None)
    result = getattr(outcome, 'result', None)
    results = (len(result.failures), len(result.errors)) if result is not None and hasattr(result, 'failures') and hasattr(result, 'errors') else (0, 0)
    raw = outcome.errors if isinstance(getattr(outcome, 'errors', None), list) else []
    return results + (len(raw), sum(1 for _, exc_info in raw if exc_info))  # Python 3.10 keeps an entry (subtest, None) for a subTest that passed


def _take_back(case, before):
    """Remove what the failed attempt recorded after `before`; returns the texts of the removed failures."""
    outcome, taken = case._outcome, []
    result = getattr(outcome, 'result', None)
    if result is not None and hasattr(result, 'failures') and hasattr(result, 'errors'):
        taken += [text for _, text in result.failures[before[0]:] + result.errors[before[1]:]]
        del result.failures[before[0]:], result.errors[before[1]:]
    if isinstance(getattr(outcome, 'errors', None), list):
        taken += [str(exc_info[1]) for _, exc_info in outcome.errors[before[2]:] if exc_info]
        del outcome.errors[before[2]:]
    if hasattr(outcome, 'success'):
        outcome.success = True
    return taken


def _first_line(reason):
    text = str(reason).strip()
    return text.splitlines()[0][:200] if text else ''


def _report(case, what):
    print(f'\n{LINE} {case.id()}: first attempt failed with {what}', file=sys.stderr, flush=True)


def _fresh(case):
    """The state of the first attempt is closed, then the test is set up again."""
    try:
        case.tearDown()
    except Exception:
        pass  # the first failure is already reported
    ui = getattr(case, 'ui', None)
    if ui is not None:
        try:
            ui.close()  # a tearDown that failed before closing the browser context must not leak it
        except Exception:
            pass
        case.ui = None
    case.setUp()


def retry_once(test):
    @functools.wraps(test)
    def run(self, *args, **kwargs):
        before = _recorded(self)
        try:
            outcome = test(self, *args, **kwargs)
        except (unittest.SkipTest, unittest.case._ShouldStop):  # a skip, or --failfast stopping the run: not a flake
            raise
        except Exception as first:  # AssertionError or an error of the browser: the same rule
            _report(self, f'{type(first).__name__}: {_first_line(first)}')
            _fresh(self)
            return test(self, *args, **kwargs)  # the second failure is the failure of the test
        now = _recorded(self)
        if (now[0], now[1], now[3]) != (before[0], before[1], before[3]):  # failures of subTest blocks were recorded, not raised
            taken = _take_back(self, before)
            _report(self, f'{len(taken)} failed subTest(s): {_first_line(taken[-1].strip().splitlines()[-1]) if taken else ""}')
            _fresh(self)
            return test(self, *args, **kwargs)  # its own failures stay recorded
        return outcome
    setattr(run, MARK, True)
    return run
