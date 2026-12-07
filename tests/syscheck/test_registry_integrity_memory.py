"""اختبارات التحليل النقي لفحوص السجلّ وسلامة الملفات والذاكرة والتقرير."""
import os

from checkrepair.tools.syscheck import integrity, memory, registry
from checkrepair.tools.syscheck.models import Finding
from checkrepair.tools.syscheck.report import render_html, render_text, sort_findings

ROOT = r"C:\Windows"


def test_appinit_enabled_with_missing_dll_is_high():
    found = registry.analyze_appinit("1", "C:\\bad\\evil.dll", file_exists=lambda p: False)
    assert found and found[0].severity == "high"


def test_appinit_disabled_gives_nothing():
    assert registry.analyze_appinit("0", "C:\\x.dll", file_exists=lambda p: True) == []


def test_ifeo_on_cmd_is_critical_and_others_medium():
    entries = [("cmd.exe", "C:\\tools\\hook.exe"), ("notepad.exe", "C:\\x.exe"), ("tool.exe", "")]
    found = registry.analyze_ifeo(entries)
    by_key = {f.key: f for f in found}
    assert by_key["ifeo-cmd.exe"].severity == "critical"
    assert by_key["ifeo-notepad.exe"].severity == "medium"
    assert "ifeo-tool.exe" not in by_key


def test_path_without_system32_is_high():
    found = registry.analyze_path("C:\\Tools", "", ROOT, dir_exists=lambda d: False, file_in_dir=lambda d, f: False)
    assert any(f.key == "path-no-system32" and f.severity == "high" for f in found)


def test_path_shadow_before_system32_is_critical():
    shadow = os.path.join("C:\\Evil", "cmd.exe")
    found = registry.analyze_path(
        "C:\\Evil;" + os.path.join(ROOT, "System32"),
        "",
        ROOT,
        dir_exists=lambda d: True,
        file_in_dir=lambda d, f: f == "cmd.exe" and d == "C:\\Evil",
    )
    shadows = [f for f in found if f.key.startswith("path-shadow-cmd.exe")]
    assert shadows and shadows[0].severity == "critical" and shadow.lower() in shadows[0].evidence[0].lower()


def test_path_entry_after_system32_is_ignored():
    found = registry.analyze_path(
        os.path.join(ROOT, "System32") + ";C:\\Late",
        "",
        ROOT,
        dir_exists=lambda d: True,
        file_in_dir=lambda d, f: True,
    )
    assert not any("Late" in f.key for f in found)


def test_run_entry_missing_target_is_flagged():
    entry = registry.RegistryValue("HKCU", "Run", "Updater", '"C:\\gone\\up.exe" /silent')
    found = registry.analyze_run_entries([entry], file_exists=lambda p: False)
    assert found and "الملف غير موجود" in found[0].explanation


def test_extract_exe_handles_quoted_and_bare_commands():
    assert registry._extract_exe('"C:\\Program Files\\a.exe" -x') == "C:\\Program Files\\a.exe"
    assert registry._extract_exe("C:\\b\\c.exe /run") == "C:\\b\\c.exe"
    assert registry._extract_exe("") == ""


def test_missing_binary_is_critical():
    found = integrity.analyze_binary({"path": "C:\\Windows\\System32\\cmd.exe", "exists": False})
    assert found[0].severity == "critical"


def test_valid_microsoft_binary_gives_no_finding():
    info = {"path": "C:\\Windows\\System32\\cmd.exe", "exists": True, "size": 10, "sha256": "ab",
            "status": "Valid", "signer": "CN=Microsoft Windows, O=Microsoft Corporation"}
    assert integrity.analyze_binary(info) == []


def test_binary_signed_by_other_vendor_is_high():
    info = {"path": "C:\\Windows\\System32\\powershell.exe", "exists": True, "size": 1, "sha256": "x",
            "status": "Valid", "signer": "CN=Someone Else"}
    assert integrity.analyze_binary(info)[0].severity == "high"


def test_binary_with_bad_signature_is_high():
    info = {"path": "C:\\Windows\\System32\\cmd.exe", "exists": True, "size": 1, "sha256": "x",
            "status": "HashMismatch", "signer": "CN=Microsoft Windows"}
    assert integrity.analyze_binary(info)[0].severity == "high"


def test_powershell_path_uses_its_real_location():
    relative = dict(integrity.BINARIES)["powershell.exe"]
    assert relative.lower() == r"windowspowershell\v1.0\powershell.exe"


def test_sha256_matches_known_value(tmp_path):
    target = tmp_path / "f.bin"
    target.write_bytes(b"abc")
    assert integrity.sha256_of(str(target)) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_low_memory_triggers_medium_finding():
    total = 16 * 1024 ** 3
    found, facts = memory.analyze_memory({"total_phys": total, "avail_phys": int(total * 0.05)})
    assert found and found[0].severity == "medium"
    assert "الذاكرة الفعلية" in facts


def test_healthy_memory_gives_no_finding():
    total = 16 * 1024 ** 3
    found, _ = memory.analyze_memory({"total_phys": total, "avail_phys": int(total * 0.5)})
    assert found == []


def test_sort_puts_critical_first():
    a = Finding("a", "x", "medium", "مرتفعة", "A", "e", "s")
    b = Finding("b", "x", "critical", "متوسطة", "B", "e", "s")
    assert sort_findings([a, b])[0].key == "b"


def test_html_escapes_untrusted_text_and_closes_accordions():
    evil = Finding("x", "x", "high", "مرتفعة", "<script>alert(1)</script>", "شرح", "اقتراح", ["<b>دليل</b>"])
    page = render_html([evil], {"k": "v"}, "0.1.0 · abc", [])
    assert "<script>alert(1)" not in page
    assert "&lt;script&gt;" in page
    assert "<details open" not in page
    assert "<details>" in page


def test_text_report_states_no_fix_applied():
    text = render_text([], {}, "0.1.0 · abc", [])
    assert "لم يُنفَّذ أي إصلاح" in text
