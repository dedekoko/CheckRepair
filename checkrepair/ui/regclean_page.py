"""أداة منظّف الريجستري: تبويب الفحص والعناصر، وتبويب النسخ والاستعادة، فوق حزمة `tools.regclean`.

الفحص لا يغيّر شيئًا. الإصلاح يحذف ما اختاره المستخدم فقط بعد نافذة تأكيد، وتُؤخذ نسخة `.reg`
قبل كل حذف، وتُنشأ نقطة استعادة إن فُعّل ذلك. الصفحة تقبل إعدادات المنظّف وسجلّه من الخارج
(للاختبار بلا لمس السجلّ الحقيقي).
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..strings import t
from ..tools.regclean.core import fixer, scanners
from ..tools.regclean.core.settings import Settings as RegSettings
from . import theme, worker
from .pages import _button, _scrollable, _table
from .tool_page import ToolPage
from .widgets import Card, page_title, wrapped_label


class RegcleanPage(ToolPage):
    """صفحة الأداة؛ `issues` هي نتيجة الفحص الأخيرة و`checks` مربعات اختيار الفئات."""

    def __init__(self, reg_settings: RegSettings | None = None) -> None:
        super().__init__(t("nav.regclean"), "regclean")
        self.reg = reg_settings or RegSettings.load()
        self.issues: list[scanners.Issue] = []
        self.failed_categories: list[str] = []
        self._worker: worker.Worker | None = None
        self._build_scan_tab()
        self._build_backups_tab()

    # ---- تبويب الفحص ----
    def _build_scan_tab(self) -> None:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.addWidget(page_title(t("reg.tab.scan"), t("reg.page.sub")))
        if not fixer.is_admin():
            warn = Card(theme.TINT_CAUTION)
            warn.lay.addWidget(wrapped_label(t("reg.no_admin")))
            lay.addWidget(warn)
        cats = Card(theme.TINT_INFO)
        head = QLabel(t("reg.cats"))
        head.setObjectName("CardTitle")
        cats.lay.addWidget(head)
        grid = QGridLayout()
        self.checks: dict[str, QCheckBox] = {}
        enabled = set(self.reg.categories) if self.reg.categories else None
        for n, cat in enumerate(scanners.CATEGORIES):
            box = QCheckBox(cat.title)
            box.setToolTip(cat.description)
            box.setChecked(cat.default_on if enabled is None else cat.id in enabled)
            box.toggled.connect(self._save_categories)
            self.checks[cat.id] = box
            grid.addWidget(box, n // 2, n % 2)
        cats.lay.addLayout(grid)
        lay.addWidget(cats)
        self.scan_btn = _button(t("reg.scan_btn"), "regclean", "Accent")
        self.scan_btn.clicked.connect(self.start_scan)
        lay.addWidget(self.scan_btn)
        self.status = QLabel(t("reg.none_yet"))
        self.status.setObjectName("Subtle")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.table: QTableWidget = _table(["", t("reg.col.item"), t("reg.col.problem"),
                                           t("reg.col.evidence"), t("reg.col.location")])
        self.table.setMinimumHeight(260)
        self.table.itemChanged.connect(self._update_summary)
        lay.addWidget(self.table)
        row_btns = QHBoxLayout()  # أزرار Fluent بعرض محتواها لا ممتدة بعرض الصفحة
        all_btn = _button(t("reg.check_all"), "refresh")
        all_btn.clicked.connect(lambda: self.set_all_checked(True))
        none_btn = _button(t("reg.check_none"), "refresh")
        none_btn.clicked.connect(lambda: self.set_all_checked(False))
        self.fix_btn = _button(t("reg.fix_btn"), "purge", "Danger")
        self.fix_btn.clicked.connect(self.fix_selected)
        self.fix_btn.setEnabled(False)
        for b in (all_btn, none_btn, self.fix_btn):
            row_btns.addWidget(b)
        row_btns.addStretch(1)
        lay.addLayout(row_btns)
        self.add_tab(_scrollable(inner), t("reg.tab.scan"), "regclean")

    def selected_category_ids(self) -> list[str]:
        """معرّفات الفئات المحدّدة بالترتيب المعرَّف."""
        return [c.id for c in scanners.CATEGORIES if self.checks[c.id].isChecked()]

    def _save_categories(self) -> None:
        """يحفظ اختيار الفئات في إعدادات المنظّف."""
        self.reg.categories = self.selected_category_ids()
        self.reg.save()

    def start_scan(self) -> None:
        """يفحص الفئات المحدّدة في خيط خلفي (قراءة فقط)."""
        ids = self.selected_category_ids()
        if not ids:
            self.status.setText(t("reg.pick_cat"))
            return
        self.scan_btn.setEnabled(False)
        self.status.setText(t("reg.scanning"))

        def job(emit, cids):
            errors: list[tuple[str, str]] = []
            found = scanners.run_scan(cids, lambda cid, n: emit(cid, n), errors)
            return found, errors

        w = worker.Worker(job, ids, wants_emit=True, parent=self)
        w.progress.connect(lambda cid, n: self.status.setText(
            t("reg.scanning_cat", title=scanners.CATEGORY_BY_ID[cid].title, count=n)))
        self._worker = worker.start(w, lambda res: self.show_result(*res), self._scan_failed)

    def _scan_failed(self, message: str) -> None:
        self.scan_btn.setEnabled(True)
        self.status.setText(message)

    def show_result(self, issues: list[scanners.Issue], errors: list[tuple[str, str]]) -> None:
        """يملأ الجدول بالنتائج، ويذكر الفئات التي تعذّر فحصها بدل أن يوهم بأنها سليمة."""
        self.scan_btn.setEnabled(True)
        self.issues = list(issues)
        self.failed_categories = [scanners.CATEGORY_BY_ID[c].title for c, _m in errors
                                  if c in scanners.CATEGORY_BY_ID]
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.issues))
        for r, issue in enumerate(self.issues):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            check.setCheckState(Qt.CheckState.Checked if issue.selected else Qt.CheckState.Unchecked)
            self.table.setItem(r, 0, check)
            risk = t("reg.risk." + issue.risk) if issue.risk in ("low", "medium") else issue.risk
            tip = t("reg.tip", location=issue.location, evidence=issue.evidence, risk=risk)
            if issue.key.root == "HKLM" and not fixer.is_admin():
                tip += "\n" + t("reg.tip_admin")
            for c, text in enumerate((issue.title, issue.problem, issue.evidence, issue.location), 1):
                it = QTableWidgetItem(text)
                it.setToolTip(tip)
                self.table.setItem(r, c, it)
        self.table.blockSignals(False)
        self._update_summary()
        if self.failed_categories:
            self.status.setText(t("reg.done_failed", failed=t("report.list_sep").join(self.failed_categories)))
        elif not self.issues:
            self.status.setText(t("reg.clean"))

    def checked_issues(self) -> list[scanners.Issue]:
        """العناصر المعلَّمة للإصلاح."""
        out = []
        for r, issue in enumerate(self.issues):
            item = self.table.item(r, 0)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                out.append(issue)
        return out

    def set_all_checked(self, on: bool) -> None:
        """يعلّم الكل أو يلغي التعليم."""
        self.table.blockSignals(True)
        for r in range(self.table.rowCount()):
            self.table.item(r, 0).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._update_summary()

    def _update_summary(self, *_args: object) -> None:
        """يحدّث سطر الملخّص وحالة زرّ الإصلاح."""
        picked = len(self.checked_issues())
        self.fix_btn.setEnabled(picked > 0)
        if self.issues:
            self.status.setText(t("reg.summary", total=len(self.issues), selected=picked))

    # ---- الإصلاح ----
    def fix_selected(self) -> None:
        """يؤكّد ثم يأخذ نقطة استعادة (إن فُعّلت) ويحذف المحدّد بنسخة احتياطية."""
        chosen = self.checked_issues()
        if not chosen:
            return
        body = t("reg.fix.confirm_body", count=len(chosen))
        hklm = sum(1 for i in chosen if i.key.root == "HKLM")
        if hklm and not fixer.is_admin():
            body += "\n" + t("reg.fix.hklm_warn", count=hklm)
        if self.reg.restore_point:
            body += "\n" + t("reg.fix.rp_note")
        body += "\n\n" + t("reg.fix.proceed")
        if QMessageBox.question(self, t("reg.fix.confirm_title"), body) != QMessageBox.StandardButton.Yes:
            return
        note = ""
        if self.reg.restore_point:
            ok, message = fixer.create_restore_point()
            if not ok:
                note = t("reg.fix.rp_failed", error=message) + "\n\n"
        self.fix_btn.setEnabled(False)
        self.status.setText(t("reg.fixing"))
        w = worker.Worker(fixer.fix_issues, chosen, self.reg.backup_dir, parent=self)
        self._worker = worker.start(w, lambda res: self._after_fix(res, note),
                                    lambda m: QMessageBox.warning(self, t("reg.error_title"), m))

    def _after_fix(self, res: tuple[str, list[fixer.FixResult]], note: str) -> None:
        """يعرض نتيجة الإصلاح ويحدّث قائمة النسخ."""
        session, results = res
        ok = [r for r in results if r.ok]
        bad = [r for r in results if not r.ok]
        text = note + t("reg.fix.result_ok", count=len(ok), session=session)
        if bad:
            text += "\n\n" + t("reg.fix.some_failed", count=len(bad)) + "\n" + "\n".join(
                t("reg.fix.failed_line", title=r.issue.title, message=r.message) for r in bad)
        QMessageBox.information(self, t("reg.fix.result_title"), text)
        done = {r.issue.uid for r in ok}
        self.show_result([i for i in self.issues if i.uid not in done], [])
        self.refresh_backups()

    # ---- تبويب النسخ والاستعادة ----
    def _build_backups_tab(self) -> None:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.addWidget(page_title(t("reg.backups.title"), t("reg.backups.sub")))
        self.sessions = QListWidget()
        self.sessions.setMinimumHeight(240)
        lay.addWidget(self.sessions)
        restore = _button(t("reg.restore_btn"), "after_close", "Accent")
        restore.clicked.connect(self.restore_selected)
        opener = _button(t("reg.open_folder"), "folder")
        opener.clicked.connect(self.open_backup_folder)
        refresh = _button(t("reg.refresh"), "refresh")
        refresh.clicked.connect(self.refresh_backups)
        btn_row = QHBoxLayout()
        for b in (restore, opener, refresh):
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)
        about = Card(theme.TINT_INFO)  # القسم بإطار وتمايز لوني لا نصًّا سائبًا
        about.lay.addWidget(wrapped_label(t("reg.about")))
        lay.addWidget(about)
        lay.addStretch(1)
        self.add_tab(_scrollable(inner), t("reg.tab.backups"), "after_close")
        self.refresh_backups()

    def refresh_backups(self) -> None:
        """يعيد قراءة عمليات الإصلاح السابقة من مجلد النسخ."""
        self.sessions.clear()
        for s in fixer.list_sessions(self.reg.backup_dir):
            item = QListWidgetItem(t("reg.backups.items", created=s["created"], count=len(s["items"])))
            item.setData(Qt.ItemDataRole.UserRole, s["folder"])
            self.sessions.addItem(item)

    def restore_selected(self) -> None:
        """يستعيد العملية المحدّدة بعد تأكيد."""
        item = self.sessions.currentItem()
        if item is None:
            QMessageBox.information(self, t("reg.restore.confirm_title"), t("reg.restore.pick"))
            return
        folder = item.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self, t("reg.restore.confirm_title"),
                                t("reg.restore.confirm_body", folder=folder)
                                ) != QMessageBox.StandardButton.Yes:
            return
        count, errors = fixer.restore_session(folder)
        text = t("reg.restore.result", count=count)
        if errors:
            text += "\n\n" + t("reg.restore.errors") + "\n" + "\n".join(errors)
        QMessageBox.information(self, t("reg.restore.result_title"), text)

    def open_backup_folder(self) -> None:
        """يفتح مجلد النسخ الاحتياطية."""
        os.makedirs(self.reg.backup_dir, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(self.reg.backup_dir)  # noqa: S606 - مجلد المستخدم نفسه
