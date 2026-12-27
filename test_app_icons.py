"""Read-only checks. No application is opened and no user profiles are accessed."""
import ctypes as ct
import os
import sys
import unittest
from unittest.mock import patch

from PIL import Image
import app_icons as icons


@unittest.skipUnless(sys.platform == 'win32', 'Windows icon resources')
class IconTests(unittest.TestCase):
    def setUp(self):
        icons._cached.cache_clear()
        self.path = os.path.join(os.environ['SystemRoot'], 'System32', 'notepad.exe')

    def test_bundled_icons_match_manifest(self):
        import hashlib
        import json
        import guard_ui
        folder = guard_ui.ICONS
        manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf8'))
        self.assertEqual(set(guard_ui.GLYPHS), set(manifest['icons']))
        self.assertTrue(guard_ui.icons_ready())
        for name, record in manifest['icons'].items():
            data = (folder / (name + '.png')).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), record['png_sha256'])
        with patch.object(guard_ui, 'ICONS', folder / 'missing'):
            self.assertFalse(guard_ui.icons_ready())

    def test_rgba_and_independent_copies(self):
        for size in (32, 40, 48):
            with self.subTest(size=size):
                first = icons.load_app_icon(self.path, size)
                self.assertIsInstance(first, Image.Image)
                self.assertEqual(first.mode, 'RGBA')
                self.assertEqual(first.size, (size, size))
                lo, hi = first.getchannel('A').getextrema()
                self.assertEqual(lo, 0)
                self.assertGreaterEqual(hi, 245)  # scaling can round an opaque pixel to 254
                first.paste(0, (0, 0, size, size))
                self.assertTrue(icons.load_app_icon(self.path, size).getbbox())
        self.assertGreaterEqual(icons._cached.cache_info().hits, 3)

    def test_untrusted_input_rejected_before_io(self):
        with patch.object(icons, '_cached', side_effect=AssertionError('unsafe path')):
            for path in (None, '', 'notes.exe', r'\\example.invalid\app.exe',
                         r'\\?\X:\test.exe', r'X:\..\folder\test.exe', 'X:notes.exe',
                         r'X:\notes.lnk', r'X:\NUL.exe', r'X:\%TEMP%\test.exe',
                         r'X:\unsafe:more.exe', r'X:\etc.\test.exe', 'X:\\\0x.exe'):
                self.assertIsNone(icons.load_app_icon(path, 32))
            for size in (True, '32', 4, 128, 2**40):
                self.assertIsNone(icons.load_app_icon(self.path, size))

    def test_no_extraction_on_reparse_or_remote_drive(self):
        with patch.object(icons, '_extract', side_effect=AssertionError('not local')):
            with patch.object(icons, '_drive_name', return_value=0):
                self.assertIsNone(icons.load_app_icon(self.path, 32))
            with patch.object(icons, '_attributes', return_value=0x400):
                self.assertIsNone(icons.load_app_icon(self.path, 48))

    def test_missing_executable(self):
        self.assertIsNone(icons.load_app_icon(self.path + '.missing.exe', 32))

    def test_repeated_extraction_releases_handles(self):
        resources = ct.windll.user32.GetGuiResources
        current = ct.c_void_p(-1)
        self.assertIsNotNone(icons.load_app_icon(self.path, 32))
        before = tuple(resources(current, kind) for kind in (0, 1))
        for _ in range(50):
            icons._cached.cache_clear()
            self.assertIsNotNone(icons.load_app_icon(self.path, 32))
        after = tuple(resources(current, kind) for kind in (0, 1))
        self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
