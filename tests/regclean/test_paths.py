"""Tests for command-line path extraction and the protection list."""

import os
import unittest

from checkrepair.tools.regclean.core import registry as reg
from checkrepair.tools.regclean.core.protection import is_protected
from checkrepair.tools.regclean.core.registry import KeyRef


class ExtractPath(unittest.TestCase):
    def test_quoted_with_args(self):
        self.assertEqual(reg.extract_path(r'"C:\Program Files\App\app.exe" /min'),
                         r"C:\Program Files\App\app.exe")

    def test_unquoted_with_spaces(self):
        self.assertEqual(reg.extract_path(r"C:\Program Files\App\app.exe -silent"),
                         r"C:\Program Files\App\app.exe")

    def test_rundll32_target(self):
        self.assertEqual(reg.extract_path(r"rundll32.exe C:\Tools\x.dll,Entry"),
                         r"C:\Tools\x.dll")

    def test_env_vars(self):
        p = reg.extract_path(r"%SystemRoot%\notepad.exe %1")
        self.assertEqual(p.lower(), os.path.join(os.environ["SystemRoot"], "notepad.exe").lower())

    def test_bare_name_is_unknown(self):
        self.assertIsNone(reg.extract_path("notepad.exe %1"))

    def test_state(self):
        self.assertEqual(reg.path_state(os.environ["SystemRoot"] + r"\notepad.exe"), "exists")
        self.assertEqual(reg.path_state(r"C:\__nope__\x.exe"), "missing")
        self.assertEqual(reg.path_state(None), "unknown")

    def test_wow64_alternative(self):
        sysw = os.environ["SystemRoot"] + r"\SysWOW64\notepad.exe"
        if os.path.exists(sysw):
            self.assertEqual(reg.path_state(os.environ["SystemRoot"] + r"\Sysnative\notepad.exe"),
                             "exists")


class Protection(unittest.TestCase):
    def test_system_protected(self):
        self.assertTrue(is_protected(KeyRef("HKLM", r"SYSTEM\CurrentControlSet"), True))

    def test_area_roots_protected(self):
        self.assertTrue(is_protected(
            KeyRef("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run"), True))

    def test_value_in_run_allowed(self):
        self.assertFalse(is_protected(
            KeyRef("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run"), False))

    def test_uninstall_entry_allowed(self):
        self.assertFalse(is_protected(
            KeyRef("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Foo"), True))


if __name__ == "__main__":
    unittest.main()
