"""الواجهة الموحَّدة: الرئيسية والأدوات الثلاث، ببيانات مزيّفة (لا فحص ولا إصلاح حقيقيّ للسجلّ)."""
from __future__ import annotations

import re

import pytest

from checkrepair.core.settings import Settings

pytest.importorskip("PySide6")

ARABIC_INDIC = re.compile("[٠-٩۰-۹]")


@pytest.fixture()
def win():
    from PySide6.QtWidgets import QApplication

    from checkrepair.ui import theme
    from checkrepair.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    theme.apply(app, "light")
    return MainWindow(Settings())


def test_home_cards_open_each_tool(win):
    from checkrepair.ui.main_window import ORDER

    assert set(win.home_page.buttons) == {"memory", "syscheck", "regclean"}
    for tool in ("memory", "syscheck", "regclean"):
        win.home_page.buttons[tool].click()
        assert win.stack.currentIndex() == ORDER.index(tool)
        win.stack.currentWidget().back_btn.click()
        assert win.stack.currentIndex() == 0


def test_memory_tool_has_three_tabs(win):
    assert win.memory_page.tabs.count() == 3


def test_syscheck_shows_fake_result_and_plans_fixes(win, tmp_path, monkeypatch):
    from checkrepair.tools.syscheck import runner
    from checkrepair.tools.syscheck.models import Finding
    from checkrepair.ui import syscheck_page
    from checkrepair.ui.widgets import Accordion

    monkeypatch.setattr(syscheck_page, "reports_dir", lambda: tmp_path / "rep")
    page = win.syscheck_page
    finding = Finding("k1", "events", "high", "مرتفعة", "عنوان تجريبي", "شرح", "اقتراح", ["دليل 1"])
    page.show_result(runner.ScanResult(findings=[finding], facts={"a": 1}, errors=["خطأ فحص"]))
    assert "1" in page.status.text() and not ARABIC_INDIC.search(page.status.text())
    assert page.last_report is not None and page.last_report.exists()
    assert all(not a.is_open() for a in page.findChildren(Accordion))
    assert page.tabs.count() == 3


def test_syscheck_interactive_action_only_copies(win):
    from PySide6.QtGui import QGuiApplication

    from checkrepair.tools.syscheck.fixes import FixAction, Step

    action = FixAction("a", ["k"], "sfc", "d", [Step("command", ["sfc", "/scannow"], interactive=True)], True)
    assert win.syscheck_page.run_action(action) == "copied"
    assert "sfc" in QGuiApplication.clipboard().text()


def _issue(root="HKCU", n=1):
    from checkrepair.tools.regclean.core.registry import KeyRef
    from checkrepair.tools.regclean.core.scanners import Issue

    return Issue("startup", KeyRef(root, f"Software\\X{n}"), "v", f"عنصر {n}", "مسار مفقود", "C:\\gone.exe")


def test_regclean_table_selection_and_summary(win):
    page = win.regclean_page
    page.show_result([_issue(n=1), _issue("HKLM", 2)], [])
    assert page.table.rowCount() == 2 and len(page.checked_issues()) == 2
    page.set_all_checked(False)
    assert page.checked_issues() == [] and not page.fix_btn.isEnabled()
    page.set_all_checked(True)
    assert page.fix_btn.isEnabled()
    assert not ARABIC_INDIC.search(page.status.text())


def test_regclean_failed_category_is_not_reported_clean(win):
    from checkrepair.tools.regclean.core import scanners

    cid = scanners.CATEGORIES[0].id
    win.regclean_page.show_result([], [(cid, "boom")])
    assert scanners.CATEGORIES[0].title in win.regclean_page.status.text()


def test_regclean_category_choice_is_saved(win):
    page = win.regclean_page
    first = next(iter(page.checks))
    page.checks[first].setChecked(False)
    assert first not in page.reg.categories


def test_settings_card_saves_regclean_options(win, tmp_path):
    page = win.settings_page
    page.backup_edit.setText(str(tmp_path / "bk"))
    page.backup_edit.editingFinished.emit()
    page.rp_check.setChecked(False)
    assert win.reg_settings.backup_dir == str(tmp_path / "bk") and win.reg_settings.restore_point is False


def test_scan_button_guards_empty_selection(win):
    page = win.regclean_page
    for box in page.checks.values():
        box.setChecked(False)
    page.start_scan()
    assert page.scan_btn.isEnabled()
