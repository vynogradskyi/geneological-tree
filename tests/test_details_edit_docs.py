"""The documents say what STORY-045 changed (TC-STORY-045-32): the owner's exception of 17.12.2026 in the rules, AGENTS.md and the project profile; the
design rules section; the deploy section with both platform switches and the rollback; the guest rule unchanged; no limit numbers in rules.md."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


class DetailsEditDocsTest(unittest.TestCase):
    def test_TC_STORY_045_32_rules_agents_and_project_carry_the_exception_of_17_12_2026(self):
        for name in ('sdlc/rules.md', 'AGENTS.md', 'sdlc/project.md'):
            text = read(name)
            self.assertIn('STORY-045', text, name)
            self.assertRegex(text, r'patronymic', name)
        for name in ('sdlc/rules.md', 'AGENTS.md'):
            text = read(name)
            self.assertIn('17.12.2026', text, name)
            self.assertIn('`editor`', text, name)
            self.assertRegex(text, r'only through the platform API', name)
            self.assertRegex(text, r'never contains Details', name)  # the guest rule is unchanged
        rules = read('sdlc/rules.md')
        self.assertIn('All other editing (names, dates, links, marriages, photos, contacts beyond STORY-010, open questions) stays in the local editor.', rules)
        self.assertIn('every successful write is recorded in the closed audit', rules)

    def test_TC_STORY_045_32_the_limits_are_not_in_the_rules(self):
        bullet = [line for line in read('sdlc/rules.md').split('\n') if '17.12.2026' in line and 'STORY-045' in line]
        self.assertEqual(len(bullet), 1)
        self.assertNotRegex(bullet[0], r'\b(80|120|5000|32768)\b')
        self.assertNotRegex(read('AGENTS.md'), r'\b(5000|32768)\b')

    def test_TC_STORY_045_32_design_rules_deploy_and_cases_describe_the_feature(self):
        design = read('sdlc/design-rules.md')
        self.assertIn('## Editing Details on the site (STORY-045)', design)
        for word in ('Potwierdź bez zmian', 'Niezapisane zmiany', '44x44', '48 px', '5000', 'Esc'):
            self.assertIn(word, design)
        deploy = read('sdlc/deploy.md')
        self.assertIn('## Details editing on the site (STORY-045)', deploy)
        for word in ('FAMILY_TREE_DETAILS_WRITE_ENABLED', 'FAMILY_TREE_WRITE_ENABLED', 'web/details-edit-flag.js', 'Rollback', 'platform first'):
            self.assertIn(word, deploy)
        cases = read('sdlc/test-cases.md')
        self.assertIn('STORY-045', cases)
        for number in (1, 3, 5, 6, 10, 11, 13, 15, 16, 20, 21, 22, 23, 27, 28, 29, 30, 31, 32):
            self.assertIn(f'TC-STORY-045-{number:02d}', cases)

    def test_TC_STORY_045_32_agents_md_has_the_whole_wording_of_the_card(self):
        agents = read('AGENTS.md')
        for part in ("the right is checked on the server at every save; the author is the token's account; every successful write is recorded in the closed audit",
                     'the guest snapshot (site, ZIP, `file://` package) still never contains Details', 'stays in the local editor'):
            self.assertIn(part, agents)

    def test_TC_STORY_045_21_the_global_bar_rules_apply_only_when_the_entry_exists(self):
        css = read('web/styles.css')
        self.assertNotRegex(css, r'\.mobile-view \.dialog-(bar|actions)\{flex-wrap')  # no rule that changes the bar without the editor entry
        self.assertIn('.mobile-view .person-dialog:has(#edit-details) .dialog-bar{flex-wrap:wrap}', css)
        self.assertIn('.mobile-view .person-dialog:has(#edit-details) .dialog-actions{', css)

    def test_TC_STORY_045_29_the_texts_of_decision_10_in_the_four_languages(self):
        import json
        want = {
            'Edytuj': ('Edytuj', 'Изменить', 'Edit', 'Змінити'), 'Edycja': ('Edycja', 'Редактирование', 'Editing', 'Редагування'),
            'Imię odojcowskie': ('Imię odojcowskie', 'Отчество', 'Patronymic', 'По батькові'),
            'Miejsce śmierci': ('Miejsce śmierci', 'Место смерти', 'Place of death', 'Місце смерті'),
            'Miasto': ('Miasto', 'Город', 'City', 'Місто'), 'Region': ('Region', 'Регион', 'Region', 'Регіон'), 'Kraj': ('Kraj', 'Страна', 'Country', 'Країна'),
            'Historia i uwagi': ('Historia i uwagi', 'История и заметки', 'History and notes', 'Історія та нотатки'),
            'Zapisuję…': ('Zapisuję…', 'Сохраняю…', 'Saving…', 'Зберігаю…'), 'Nieaktualne': ('Nieaktualne', 'Устарело', 'Outdated', 'Застаріло'),
            'Puste: pokazano tekst polski': ('Puste: pokazano tekst polski', 'Пусто: показан польский текст', 'Empty: Polish text shown', 'Порожньо: показано польський текст'),
            'Wróć do edycji': ('Wróć do edycji', 'Продолжить правку', 'Keep editing', 'Продовжити редагування'),
            'Odrzuć zmiany': ('Odrzuć zmiany', 'Отбросить изменения', 'Discard changes', 'Відхилити зміни')}
        locales = {code: json.loads(read(f'locales/{code}.json')) for code in ('pl', 'ru', 'en', 'uk')}
        for key, texts in want.items():
            self.assertEqual(tuple(locales[code][key] for code in ('pl', 'ru', 'en', 'uk')), texts, key)

    def test_TC_STORY_045_32_status_and_history_lines_exist(self):
        self.assertIn('STORY-045', read('sdlc/sdlc.md'))
        lines = [line for line in read('sdlc/history.md').split('\n') if '| STORY-045 |' in line]
        self.assertEqual(len(lines), 1)
        self.assertLessEqual(len(lines[0].split('|')[3].strip()), 100)
        self.assertFalse(re.search(r'[А-Яа-я]', lines[0]))

    def test_TC_STORY_045_32_the_guest_rule_text_is_unchanged(self):
        agents = read('AGENTS.md')
        self.assertIn('the guest site is a self-contained, read-only static snapshot', agents)
        self.assertIn('no request to Firebase/Storage/API until "Войти" is pressed explicitly', agents)


if __name__ == '__main__':
    unittest.main(verbosity=1)
