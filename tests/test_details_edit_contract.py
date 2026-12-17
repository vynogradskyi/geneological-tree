"""Contract of the Details editing API on the site side (STORY-045): the copy of the shared contract and schema is byte-identical to the platform
one (when the platform repository is next to this one), it is valid against its schema, and the test mock and the site code keep to it.
TC-STORY-045-31 (mirror of the contract); synthetic data only."""
import json
import os
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
FIXTURES = ROOT / 'tests/fixtures/details-edit'
HOME = Path.home()
CANDIDATES = [Path(os.environ['PLATFORM_DIR']) if os.environ.get('PLATFORM_DIR') else None, ROOT.parent / 'platform', ROOT.parent.parent / 'platform',
              HOME / 'Documents/ChatGPT/platform-worktrees/STORY-045', HOME / 'Documents/ChatGPT/platform']
PAIRS = {'contract.json': 'tests/fixtures/family-details/contract.json', 'family-details.schema.json': 'tests/fixtures/family-details/family-details.schema.json'}


def neighbour():
    for base in CANDIDATES:
        if base and all((base / path).is_file() for path in PAIRS.values()):
            return base
    return None


class DetailsContractTest(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads((FIXTURES / 'contract.json').read_text(encoding='utf-8'))

    def test_TC_STORY_045_31_the_copy_equals_the_platform_files_byte_for_byte(self):
        base = neighbour()
        if base is None:
            self.skipTest('the platform repository is not next to this one (set PLATFORM_DIR); CI compares nothing here')
        for name, path in PAIRS.items():
            self.assertEqual((FIXTURES / name).read_bytes(), (base / path).read_bytes(), f'{name} differs from {base / path}')

    def test_TC_STORY_045_31_the_contract_has_the_shape_the_site_relies_on(self):
        contract = self.contract
        self.assertEqual(contract['schema'], 'familyTree/details-contract@1')
        self.assertEqual(contract['get']['response']['schema'], 'familyTree/details-edit@1')
        self.assertEqual(contract['put']['request']['body']['schema'], 'familyTree/details-write@1')
        self.assertEqual(contract['put']['response200']['schema'], 'familyTree/details-write-result@1')
        self.assertEqual(set(contract['get']['response']['fields']), {'patronymic', 'notes', 'deathPlace'})
        for key in ('patronymic', 'deathPlacePart', 'notes', 'bodyBytes', 'writesPerMinute', 'counterFromPercent'):
            self.assertIsInstance(contract['limits'][key], int, key)

    def test_TC_STORY_045_31_the_examples_are_valid_against_the_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema is not installed')
        schema = json.loads((FIXTURES / 'family-details.schema.json').read_text(encoding='utf-8'))
        validator = jsonschema.Draft202012Validator(schema)
        self.assertEqual(list(validator.iter_errors(self.contract['get']['response'])), [])

    def test_TC_STORY_045_31_the_site_limits_equal_the_contract(self):
        code = (ROOT / 'web/details-write.js').read_text(encoding='utf-8')
        limits = self.contract['limits']
        for value in (limits['patronymic'], limits['deathPlacePart'], limits['notes'], limits['counterFromPercent']):
            self.assertRegex(code, rf'\b{value}\b')
        self.assertNotIn('localStorage', code)

    def test_TC_STORY_045_31_every_error_code_of_the_contract_is_known_to_the_site(self):
        code = (ROOT / 'web/details-write.js').read_text(encoding='utf-8') + (ROOT / 'web/family-source.js').read_text(encoding='utf-8')
        # Codes the site branches on; the others (401, 403, 404, 413, 429) are told apart by the status alone.
        codes = {e['error'] for e in self.contract['errors'] if e['status'] in (400, 409, 422, 503)} - {'unavailable'}  # a plain 503 is the generic error
        self.assertTrue({'version_conflict', 'request_invalid', 'editing_off'} <= codes)
        missing = sorted(c for c in codes if c not in code and c not in (ROOT / 'web/details-edit.js').read_text(encoding='utf-8'))
        self.assertEqual(missing, [])


if __name__ == '__main__':
    unittest.main(verbosity=1)
