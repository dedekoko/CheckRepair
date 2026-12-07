"""أداة فحص أخطاء النظام: تبويبات الفحص والإصلاح والتقارير فوق حزمة `tools.syscheck`.

الفحص للقراءة فقط. الإصلاح لا يعمل إلا بضغطة صريحة على إجراء بعينه بعد نافذة تأكيد تعرض أوامره
الحرفية؛ والإجراءات التفاعلية الطويلة (sfc وDISM وchkdsk) لا تُنفَّذ من الواجهة بل تُنسخ أوامرها.
"""
from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMessageBox, QPushButton, QSpinBox, QVBoxLayout,
                               QWidget)

from ..core.settings import Settings, app_dir
from ..strings import t
from ..tools.syscheck import fixes, report, runner
from ..tools.syscheck.models import Finding, SEVERITY_LABEL
from . import theme, worker
from .pages import _button, _scrollable
from .tool_page import ToolPage
from .widgets import Accordion, Card, page_title, wrapped_label

_SEVERITY_TINT = {"critical": theme.TINT_HIGH, "high": theme.TINT_HIGH,
                  "medium": theme.TINT_WARN, "info": theme.TINT_INFO}


def reports_dir() -> Path:
    """مجلد تقارير الفحص وإصلاحاته ضمن بيانات التطبيق."""
    return app_dir() / "syscheck"


class SyscheckPage(ToolPage):
    """صفحة الأداة: تبويب الفحص ونتائجه، تبويب الإصلاح، تبويب التقارير."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(t("nav.syscheck"), "syscheck")
        self.settings = settings
        self.result: runner.ScanResult | None = None
        self.actions: list[fixes.FixAction] = []
        self.manual: list[Finding] = []
        self.last_report: Path | None = None
        self._worker: worker.Worker | None = None
        self._build_scan_tab()
        self._build_fix_tab()
        self._build_reports_tab()

    # ---- تبويب الفحص ----
    def _build_scan_tab(self) -> None:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.addWidget(page_title(t("sys.tab.scan"), t("sys.page.sub")))
        row = QHBoxLayout()
        row.addWidget(QLabel(t("sys.days")))
        self.days = QSpinBox()
        self.days.setRange(1, 90)
        self.days.setValue(int(self.settings.get("syscheck.days")))
        self.days.valueChanged.connect(lambda v: self.settings.set("syscheck.days", int(v)))
        row.addWidget(self.days)
        self.scan_btn = _button(t("sys.scan_btn"), "syscheck", "Accent")
        self.scan_btn.clicked.connect(self.start_scan)
        row.addWidget(self.scan_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.status = QLabel("")
        self.status.setObjectName("Subtle")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.results = QVBoxLayout()
        lay.addLayout(self.results)
        lay.addStretch(1)
        self.add_tab(_scrollable(inner), t("sys.tab.scan"), "syscheck")

    def start_scan(self) -> None:
        """يبدأ الفحص في خيط خلفي (قراءة فقط)."""
        self.scan_btn.setEnabled(False)
        self.status.setText(t("sys.scanning"))
        self._worker = worker.start(
            worker.Worker(runner.run_all, int(self.days.value()), parent=self),
            self.show_result, self._scan_failed)

    def _scan_failed(self, message: str) -> None:
        self.scan_btn.setEnabled(True)
        self.status.setText(message)

    def show_result(self, result: runner.ScanResult) -> None:
        """يعرض النتيجة بطاقات أكورديون، ويحفظ التقرير ويجهّز الإصلاح."""
        self.result = result
        self.scan_btn.setEnabled(True)
        while self.results.count():
            item = self.results.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        count = len(result.findings)
        self.status.setText(t("sys.done", count=count) if count else t("sys.done_none"))
        for f in report.sort_findings(result.findings):
            self.results.addWidget(self._finding_card(f))
        if result.errors:
            card = Card(theme.TINT_CAUTION)
            card.lay.addWidget(wrapped_label(t("sys.errors") + "\n" + "\n".join(result.errors)))
            self.results.addWidget(card)
        if result.facts:
            body = wrapped_label("\n".join(f"{k}: {v}" for k, v in result.facts.items()))
            self.results.addWidget(Accordion(t("sys.facts"), body, theme.TINT_INFO))
        self.actions, self.manual = fixes.plan_fixes(result.findings)
        self._fill_fixes()
        self._save_report()

    def _finding_card(self, f: Finding) -> QWidget:
        """احتمال واحد: عنوان بخطورته وثقته، والشرح، وأدلته أكورديون."""
        card = Card(_SEVERITY_TINT.get(f.severity, theme.TINT_INFO))
        head = QLabel(f"{f.title}  ·  {SEVERITY_LABEL.get(f.severity, f.severity)}  ·  {f.confidence}")
        head.setObjectName("CardTitle")
        head.setWordWrap(True)
        card.lay.addWidget(head)
        card.lay.addWidget(wrapped_label(f.explanation))
        card.lay.addWidget(wrapped_label(t("sys.suggestion") + ": " + f.suggestion))
        if f.evidence:
            body = wrapped_label("\n".join(f.evidence), mono=True)
            card.lay.addWidget(Accordion(t("sys.evidence"), body, theme.TINT_INFO))
        return card

    # ---- تبويب الإصلاح ----
    def _build_fix_tab(self) -> None:
        inner = QWidget()
        self.fix_lay = QVBoxLayout(inner)
        self.fix_lay.addWidget(page_title(t("sys.tab.fix"), t("sys.fix.intro")))
        self.fix_items = QVBoxLayout()
        self.fix_lay.addLayout(self.fix_items)
        self.fix_log = QLabel("")
        self.fix_log.setObjectName("Subtle")
        self.fix_log.setWordWrap(True)
        self.fix_lay.addWidget(self.fix_log)
        self.fix_lay.addStretch(1)
        self.add_tab(_scrollable(inner), t("sys.tab.fix"), "shield")
        self._fill_fixes()

    def _fill_fixes(self) -> None:
        """يبني بطاقة لكل إجراء مقترح بأوامره الحرفية وزرّ تنفيذه."""
        while self.fix_items.count():
            item = self.fix_items.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not self.actions and not self.manual:
            self.fix_items.addWidget(wrapped_label(t("sys.fix.none")))
            return
        for action in self.actions:
            card = Card(theme.TINT_WARN if action.needs_admin else theme.TINT_OK)
            title = QLabel(action.title)
            title.setObjectName("CardTitle")
            card.lay.addWidget(title)
            card.lay.addWidget(wrapped_label(action.description))
            card.lay.addWidget(wrapped_label("\n".join(s.display() for s in action.steps), mono=True))
            interactive = any(s.interactive for s in action.steps)
            if action.needs_admin:
                card.lay.addWidget(wrapped_label(t("sys.fix.admin")))
            btn = _button(t("btn.copy_cmd") if interactive else t("sys.fix.run"),
                          "copy" if interactive else "shield", "" if interactive else "Danger")
            btn.clicked.connect(lambda _=False, a=action: self.run_action(a))
            btn_row = QHBoxLayout()
            btn_row.addWidget(btn)
            btn_row.addStretch(1)
            card.lay.addLayout(btn_row)
            self.fix_items.addWidget(card)
        if self.manual:
            body = wrapped_label("\n".join(f"- {f.title}: {f.suggestion}" for f in self.manual))
            self.fix_items.addWidget(Accordion(t("sys.fix.manual_header"), body, theme.TINT_CAUTION))

    def run_action(self, action: fixes.FixAction) -> str:
        """ينسخ أوامر الإجراء التفاعلي، أو ينفّذ غيره بعد تأكيد؛ يعيد النتيجة (للاختبار)."""
        if any(s.interactive for s in action.steps):
            QGuiApplication.clipboard().setText("\n".join(s.display() for s in action.steps))
            self.fix_log.setText(t("sys.fix.manual_cmd"))
            return "copied"
        steps = "\n".join(s.display() for s in action.steps)
        answer = QMessageBox.question(self, t("sys.fix.confirm_title"),
                                      t("sys.fix.confirm_body", title=action.title, steps=steps))
        if answer != QMessageBox.StandardButton.Yes:
            return "skipped"
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        session = fixes.FixSession(backup_dir=str(reports_dir() / "backups" / stamp),
                                   ask=lambda _p: "y", say=lambda _m: None,
                                   runner=subprocess.run, admin=fixes.is_admin())
        outcome = session.execute(action)
        self.fix_log.setText(t("sys.fix.result", title=action.title, result=t(f"sys.fix.res.{outcome}")))
        return outcome

    # ---- تبويب التقارير ----
    def _build_reports_tab(self) -> None:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.addWidget(page_title(t("sys.tab.reports")))
        self.report_label = wrapped_label(t("sys.reports.none"))
        box = Card(theme.TINT_INFO)  # القسم بإطار وتمايز لوني
        box.lay.addWidget(self.report_label)
        lay.addWidget(box)
        btn = _button(t("sys.reports.open"), "folder")
        btn.clicked.connect(self.open_reports)
        btn_row = QHBoxLayout()
        btn_row.addWidget(btn)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)
        lay.addStretch(1)
        self.add_tab(_scrollable(inner), t("sys.tab.reports"), "folder")

    def _save_report(self) -> None:
        """يحفظ تقرير HTML للنتيجة الأخيرة في مجلد التقارير ويعرض مساره."""
        if self.result is None:
            return
        from .. import version
        folder = reports_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"report-{datetime.now():%Y%m%d-%H%M%S}.html"
        path.write_text(report.render_html(self.result.findings, self.result.facts,
                                           version.version_string(), self.result.errors),
                        encoding="utf-8")
        self.last_report = path
        self.report_label.setText(t("sys.reports.saved", path=str(path)))

    def open_reports(self) -> None:
        """يفتح مجلد التقارير في المستكشف."""
        folder = reports_dir()
        folder.mkdir(parents=True, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(folder)  # noqa: S606 - مجلد المستخدم نفسه
