"""Pure tests for the safety fixes: protected roots, unique session folders,
the manifest, and value encoding for restore. None of them touches the registry."""

import json
import os
import shutil
import tempfile
import unittest
import winreg

from checkrepair.tools.regclean.core import fixer
from checkrepair.tools.regclean.core import scanners
from checkrepair.tools.regclean.core.protection import is_protected
from checkrepair.tools.regclean.core.registry import KeyRef


class ProtectedRoots(unittest.TestCase):
    def test_hkcr_and_hku_always_protected(self):
        for root in ("HKCR", "HKU", "HKCC", "hkcr"):
            self.assertTrue(is_protected(KeyRef(root, r"Software\Anything", 0), False), root)
            self.assertTrue(is_protected(KeyRef(root, r"Software\Anything", 0), True), root)

    def test_empty_path_protected(self):
        self.assertTrue(is_protected(KeyRef("HKCU", "", 0), False))
        self.assertTrue(is_protected(KeyRef("HKLM", "\\", 64), True))

    def test_lowercase_root_still_guarded(self):
        self.assertTrue(is_protected(KeyRef("hklm", r"SYSTEM\CurrentControlSet", 64), True))

    def test_allowed_area_unchanged(self):
        run = r"Software\Microsoft\Windows\CurrentVersion\Run"
        self.assertFalse(is_protected(KeyRef("HKCU", run, 0), False))


class Sessions(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="regcleaner-test-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_folders_never_shared(self):
        made = {fixer._new_session_folder(self.dir) for _ in range(50)}
        self.assertEqual(len(made), 50)
        self.assertTrue(all(os.path.isdir(p) for p in made))

    def test_manifest_atomic_and_listed(self):
        s = fixer._new_session_folder(self.dir)
        fixer._write_manifest(s, "2026-11-02T12:00:00", [])
        self.assertEqual(fixer.list_sessions(self.dir), [])  # empty sessions are not offered
        item = {"file": "0001.reg", "root": "HKCU", "path": "Software\\X", "view": 0,
                "value": "v", "title": "t", "category": "c", "state": "pending"}
        fixer._write_manifest(s, "2026-11-02T12:00:00", [item])
        self.assertFalse(os.path.exists(os.path.join(s, "manifest.json.tmp")))
        listed = fixer.list_sessions(self.dir)
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["items"][0]["state"], "pending")
        with open(os.path.join(s, "manifest.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["items"][0]["path"], "Software\\X")


class ValueEncoding(unittest.TestCase):
    def test_round_trip_every_type(self):
        cases = [
            ("C:\\a b\\x.exe", winreg.REG_SZ),
            ("%SystemRoot%\\x.dll", winreg.REG_EXPAND_SZ),
            (["a", "ب", ""], winreg.REG_MULTI_SZ),
            (0xFFFFFFFF, winreg.REG_DWORD),
            (2 ** 40, winreg.REG_QWORD),
            (b"\x00\x01\xffabc", winreg.REG_BINARY),
            (None, winreg.REG_NONE),
        ]
        for data, kind in cases:
            saved = json.loads(json.dumps(fixer.encode_value(data, kind)))  # survives the manifest
            self.assertEqual(fixer.decode_value(saved), (data, kind), kind)


class ScanErrors(unittest.TestCase):
    def test_failing_scanner_is_reported(self):
        def boom():
            raise RuntimeError("broken")
            yield  # pragma: no cover — makes this a generator

        cat = scanners.CATEGORIES[0]
        original = cat.scan
        try:
            object.__setattr__(cat, "scan", boom)  # Category is a frozen dataclass
            errors = []
            self.assertEqual(scanners.run_scan([cat.id], errors=errors), [])
            self.assertEqual(errors[0][0], cat.id)
            self.assertIn("broken", errors[0][1])
        finally:
            object.__setattr__(cat, "scan", original)


if __name__ == "__main__":
    unittest.main()
