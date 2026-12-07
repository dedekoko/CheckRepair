"""اختبارات التشغيل الفعلي: اللقطة الحيّة وحفظها والسجلّ وفتح الواجهة بلا شاشة."""
from __future__ import annotations

import sys

import pytest

from checkrepair.core import logbook, report, snapshot
from checkrepair.core.diagnose import diagnose
from checkrepair.core.settings import Settings

from .helpers import cfg, proc, snap

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="ويندوز فقط")


def test_snapshot_json_roundtrip():
    s = snap(procs=[proc(1, "a.exe", 10)])
    again = snapshot.Snapshot.from_json(s.to_json())
    assert again.total_phys == s.total_phys
    assert again.procs[0].name == "a.exe"
    assert again.lists == s.lists


def test_save_writes_file(tmp_path):
    path = snapshot.save(snap(taken=1_700_000_000.0))
    assert path.exists() and path.suffix == ".json"


def test_redact_removes_user_paths(monkeypatch):
    from pathlib import Path
    home = str(Path.home())
    text = logbook.redact(f"error at {home}\\Documents\\x.py")
    assert home not in text and "%USERPROFILE%" in text


def test_problem_report_has_version_and_no_home():
    from pathlib import Path
    out = logbook.problem_report("1.0.0 · test", f"path {Path.home()}")
    assert out.startswith("CheckRepair 1.0.0") and str(Path.home()) not in out


def test_log_rotation_setup_creates_file():
    import logging
    logging.getLogger(logbook.LOGGER_NAME).handlers.clear()
    logbook.setup_logging().info("hello")
    for h in logging.getLogger(logbook.LOGGER_NAME).handlers:
        h.flush()
    assert "hello" in logbook.tail_log()


def test_snapshot_report_renders_without_missing_keys():
    s = snap(is_admin=False, lists=None, procs=[proc(1, "a.exe", 10)])
    text = report.snapshot_report(s, diagnose(s, cfg()), 5)
    assert "a.exe" in text
    assert "finding." not in text and "sum." not in text


@windows_only
def test_live_capture_has_real_numbers():
    s = snapshot.capture()
    assert s.total_phys > 0 and 0 < s.avail_phys <= s.total_phys
    assert s.kernel_paged > 0 and s.kernel_nonpaged > 0
    assert len(s.procs) > 5
    assert any(p.private > 0 for p in s.procs)


@windows_only
def test_ui_builds_and_shows_snapshot():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from checkrepair.ui import theme
    from checkrepair.ui.main_window import MainWindow
    from checkrepair.ui.widgets import Accordion

    app = QApplication.instance() or QApplication([])
    theme.apply(app, "light")
    win = MainWindow(Settings())
    assert win.nav.count() == 5 and win.stack.count() == 5
    win.snapshot_page.capture()
    assert win.snapshot_page.table.rowCount() > 0
    for acc in win.snapshot_page.findChildren(Accordion):
        assert not acc.is_open(), "الأكورديون مغلق افتراضيًّا"
    page = win.snapshot_page
    assert not page.recover_card.isHidden(), "بطاقة «ما الذي يمكن استرجاعه؟» يجب أن تظهر بعد اللقطة"
    first_line = page.recover_text.text().split("\n")[0]
    assert "recover." not in first_line and first_line.strip()
    assert page.recover_text.text().count("\n") >= 2, "الجواب ثم التفصيل"
    win.pool_page.show_snapshot(win.snapshot_page.snap)
    from checkrepair import version
    assert version.base_version() in win.windowTitle()


@windows_only
def test_ui_candidates_have_checkboxes_and_close_button():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from checkrepair.core import recover
    from checkrepair.ui import theme
    from checkrepair.ui.main_window import MainWindow

    from .helpers import MIB

    app = QApplication.instance() or QApplication([])
    theme.apply(app, "light")
    win = MainWindow(Settings())
    page = win.snapshot_page
    s = snap(procs=[proc(1, "big.exe", 900), proc(2, "svchost.exe", 900), proc(3, "vmmemWSL", 2000)])
    s.procs[0].cpu_pct = 0.0
    page.show_snapshot(s)
    boxes = {c.name: b for b, c in page._picks}
    assert set(boxes) == {"big.exe", "vmmemWSL"}  # العمليات النظامية ليست مرشّحة أصلًا
    assert all(b.isEnabled() and not b.isChecked() for b in boxes.values())
    assert not page.close_btn.isHidden()
    assert page.selected_candidates() == []
    boxes["big.exe"].setChecked(True)
    assert [c.name for c in page.selected_candidates()] == ["big.exe"]
    assert isinstance(page._rec, recover.Recoverable) and page._rec.candidates[0].private >= 900 * MIB
