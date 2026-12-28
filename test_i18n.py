import unittest
from string import Formatter
from unittest.mock import patch

import guard_i18n as i18n


class LanguageTests(unittest.TestCase):
    def test_windows_display_language_includes_all_chinese_sublanguages(self):
        with patch.object(i18n.ct, 'windll', create=True) as dll:
            read = dll.kernel32.GetUserDefaultUILanguage
            for langid in (0x0404, 0x0804, 0x0c04, 0x1004, 0x1404, 0x7804, 0x7c04):
                with self.subTest(langid=langid):
                    read.return_value = langid
                    self.assertEqual('zh-CN', i18n.system_language())
            for langid in (0x0409, 0x0411, 0x040c, 0):
                with self.subTest(langid=langid):
                    read.return_value = langid
                    self.assertEqual('en', i18n.system_language())
            read.side_effect = OSError()
            self.assertEqual('en', i18n.system_language())

    def test_auto_is_a_preference_not_a_saved_language_snapshot(self):
        with patch.object(i18n, 'system_language', side_effect=['zh-CN', 'en', 'zh-CN']) as detect:
            tr = i18n.I18n()
            self.assertEqual('auto', tr.preference)
            self.assertEqual('触发记录', tr('触发记录'))
            tr = i18n.I18n(tr.preference)
            self.assertEqual('Activity', tr('触发记录'))
            tr.set_language('zh-CN')
            self.assertEqual('解锁全部', tr('解锁全部'))
            tr.set_language('en')
            self.assertEqual('Unlock all', tr('解锁全部'))
            self.assertEqual(2, detect.call_count)
            tr.set_language('auto')
            self.assertEqual('zh-CN', tr.language)
            self.assertEqual('auto', tr.preference)

    def test_invalid_preferences_revert_to_auto(self):
        for value in (None, True, 0, [], {}, 'en-US', 'invalid'):
            with self.subTest(value=value):
                self.assertEqual('auto', i18n.valid_language(value))
        for value in ('zh-CN', 'en', 'auto'):
            self.assertEqual(value, i18n.valid_language(value))

    def test_formatting_does_not_interpret_user_data_as_a_template(self):
        tr = i18n.I18n('en')
        app = '示例{count}.exe'
        self.assertEqual(app, tr(app))
        self.assertIn(app, tr('移除 {app} 的保护并恢复由本程序收起的窗口？', app=app))
        self.assertEqual('App exited', tr('程序已退出'))
        self.assertEqual('Relocked', tr('已重新上锁'))
        self.assertEqual('未收录的记录', tr('未收录的记录'))

    def test_dynamic_templates_and_english_plurals(self):
        tr = i18n.I18n('en')
        self.assertEqual('0 windows', tr('{count} 个窗口', count=0))
        self.assertEqual('1 window', tr('{count} 个窗口', count=1))
        self.assertEqual('2 windows', tr('{count} 个窗口', count=2))
        self.assertEqual('1 event', tr('{count} 条', count=1))
        self.assertIn('1 app.', tr('输入一次 PIN，解锁 {count} 个应用。', count=1))
        self.assertIn('3 apps.', tr('输入一次 PIN，解锁 {count} 个应用。', count=3))
        self.assertIn('1 second.', tr('尝试次数过多，请在 {seconds} 秒后重试。', seconds=1))
        self.assertEqual('已上锁 2 / 3', i18n.I18n('zh-CN')('已上锁 {locked} / {total}', locked=2, total=3))

        def fields(template):
            return sorted(name for _, name, _, _ in Formatter().parse(template) if name is not None)

        for source, translated in i18n.EN.items():
            with self.subTest(source=source):
                self.assertTrue(translated.strip())
                self.assertEqual(fields(source), fields(translated))
                self.assertEqual(source, i18n.I18n('zh-CN')(source))
                self.assertEqual(translated, tr(source))
