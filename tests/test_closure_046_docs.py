"""Checks of the documents of STORY-046 (TC-STORY-046-11 .. 16): the support runbook, the history labels of deploy.md, the wording about the
deferred contacts button, the minors rule and the support-mode definition, the exposure record. Run: python3 tests/test_closure_046_docs.py.
The commands of the runbook were also checked against the tools themselves (`--help`) by the developer on 18.12.2026 (gcloud: `firestore databases
update`, `firestore backups schedules create`, `monitoring uptime create`, `monitoring snoozes create`, `monitoring policies update`); here each
`npm run` name must be written in deploy.md or firebase-backend-plan.md and each script path must exist.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SDLC = ROOT / 'sdlc'
SUPPORT = (SDLC / 'support.md').read_text(encoding='utf-8')
CYRILLIC = re.compile('[А-Яа-яЁёІіЇїЄєҐґ]')
HISTORY = 'History — not current'
SECTIONS = ['add a family member', 'remove a member', 'reset a password', 'publish a data change', 'back up and restore', 'alerts',
            'where secrets live', 'who to call', 'account security', 'consent and exposure', 'checks of `platform`', 'domain']


def text(*parts):
    return (ROOT.joinpath(*parts)).read_text(encoding='utf-8')


class SupportRunbookTest(unittest.TestCase):
    def test_TC_STORY_046_11_sections_size_language_and_no_secrets(self):
        headings = [line[3:].strip().lower() for line in SUPPORT.splitlines() if line.startswith('## ')]
        for section in SECTIONS:
            self.assertTrue(any(h.startswith(section) for h in headings), (section, headings))
        self.assertLessEqual(len(SUPPORT.splitlines()), 80)
        self.assertIsNone(CYRILLIC.search(SUPPORT), 'support.md is written in English')
        for pattern, name in ((r'[\w.+-]+@[\w-]+\.[\w.-]+', 'e-mail address'), (r'AIza[0-9A-Za-z_-]{20,}', 'Google API key'), (r'gh[pousr]_[0-9A-Za-z]{20,}', 'GitHub token'),
                              (r'-----BEGIN', 'private key'), (r'\b[0-9a-f]{40,}\b', 'long hex string'), (r'\b[A-Za-z0-9+/]{40,}={0,2}\b', 'long base64 string')):
            self.assertIsNone(re.search(pattern, SUPPORT), name)
        self.assertIn('MFA', SUPPORT.replace('multi-factor authentication off', 'MFA') if 'multi-factor authentication off' in SUPPORT else SUPPORT)  # the known risk is written
        self.assertIn('known risk', SUPPORT)
        self.assertIn('to be named by the owner', SUPPORT)  # the second admin is not invented
        self.assertIn('decision 8', SUPPORT)

    def test_TC_STORY_046_12_commands_exist_and_production_changes_are_marked_owner_only(self):
        known = text('sdlc', 'deploy.md') + text('sdlc', 'firebase-backend-plan.md')
        commands = re.findall(r'`((?:npm run|gcloud|\.venv/bin/python) [^`]+)`', SUPPORT)
        self.assertGreaterEqual(len(commands), 12)
        for command in commands:
            if command.startswith('npm run'):
                name = command.split()[2]
                self.assertIn('npm run ' + name, known, command)
            if command.startswith('.venv/bin/python'):
                self.assertTrue((ROOT / command.split()[1]).is_file(), command)
        for line in SUPPORT.splitlines():
            changes = '--apply' in line or re.search(r'gcloud (firestore databases update|firestore backups schedules create|monitoring (snoozes create|policies update))', line) \
                or ('publish_family.py' in line and 'release' in line)
            if changes:
                self.assertIn('owner only', line.lower(), line)
        for script in re.findall(r'scripts/[\w./-]+\.py', SUPPORT):
            self.assertTrue((ROOT / script).is_file(), script)


class DeployHistoryTest(unittest.TestCase):
    deploy = text('sdlc', 'deploy.md')

    def labelled(self, marker):
        index = self.deploy.index(marker)
        window = self.deploy[max(0, index - 600):index + 400]
        self.assertIn(HISTORY, window, marker)
        self.assertIn('18.12.2026', window, marker)
        self.assertIn('rules.md', window, marker)

    def test_TC_STORY_046_13_stale_parts_are_labelled_history_and_not_deleted(self):
        lines = self.deploy.splitlines()
        self.assertIn(HISTORY, '\n'.join(lines[2:6]))  # the header, line 3 of the file: kept text, labelled
        self.assertIn('The tree site is a public read-only view; the shared platform backend exists separately.', self.deploy)
        self.assertIn('has not been released to production', self.deploy)  # the STORY-027 section is kept
        self.assertIn(HISTORY, self.deploy[self.deploy.index('## Site sign-in and "family" mode'):][:900])
        self.labelled('`git@github.com:vynogradskyi/geneological-tree.git`')  # the remote row: kept, with the HTTPS remote in front
        self.assertIn('| Git remote | `https://github.com/vynogradskyi/geneological-tree.git`', self.deploy)
        self.labelled('The GitHub SSH key provided by the 1Password agent')
        self.labelled('If the 1Password SSH agent temporarily does not sign requests')
        rules = text('sdlc', 'rules.md')
        self.assertIn('HTTPS remotes only', rules)  # the target of the links
        self.assertIn('History — not current (18.12.2026; see the Git transport rule above): SSH through 1Password', rules)


class DecisionsInDocumentsTest(unittest.TestCase):
    def test_TC_STORY_046_14_no_document_promises_a_contacts_edit_button(self):
        for name in ('AGENTS.md', 'sdlc/project.md'):
            document = text(*name.split('/'))
            for sentence in re.split(r'(?<=[.;])\s+', document.replace('\n', ' ')):
                if re.search(r'edit button|кнопк\w* .?редактир', sentence, re.I):
                    self.assertTrue('DEFERRED' in sentence or 'no such button' in sentence or 'nothing of the kind' in sentence, (name, sentence))
            self.assertIn('STORY-010', document)
            self.assertIn('DEFERRED', document)
            self.assertIn('18.12.2026', document)

    def test_TC_STORY_046_15_minors_rule_and_support_mode_are_in_both_files_with_the_date(self):
        for name in ('rules.md', 'project.md'):
            document = text('sdlc', name)
            lower = document.lower()
            for phrase in ('no story, comment or photo of a child (under 18)', "parent's or guardian's agreement", 'for a child unless a parent is present and agrees',
                           "may ask at any time to remove a child's story, comment or photo", 'the owner or an admin does it', 'bug fixes (p0 and p1 first)',
                           'data corrections through the documented data task', 'granting and revoking access', 'security and dependency updates',
                           'a monthly backup check', 'any change to what the public snapshot shows', 'any change to the privacy rules'):
                self.assertIn(phrase, lower, (name, phrase))
            for title in ('Minors rule', 'Support mode'):
                self.assertIn('18.12.2026', document[document.index(title):][:200], (name, title))  # dated next to the title

    def test_TC_STORY_046_16_the_exposure_fact_and_the_decision_are_written(self):
        for document in (SUPPORT, text('sdlc', 'rules.md')):
            for phrase in ('first name, last name', 'birth and death year', '`isliving`', 'birth city', 'no consent', 'hiding anyone is a new story', 'do not hide the data from a person who has the address'):
                self.assertIn(phrase, document.lower().replace('does not hide', 'do not hide').replace('they do not hide', 'do not hide'), phrase)
        self.assertIn('decision 3: keep as is', SUPPORT.lower().replace('(fact; decision 3: keep as is)', 'decision 3: keep as is'))

if __name__ == '__main__':
    unittest.main()
