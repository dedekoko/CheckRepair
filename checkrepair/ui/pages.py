"""صفحات الواجهة: اللقطة، بعد الإغلاق، وسوم التجمّعات، الإعدادات، حول."""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout,
                               QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from .. import version
from ..core import actions, diagnose, logbook, pooltags, recover, report, snapshot, winmem
from ..core.settings import SCHEMA, THEMES, Settings
from ..fmt import fmt_bytes, ltr
from ..strings import t
from . import theme
from .icons import icon
from .widgets import Accordion, Card, LevelBar, page_title, wrapped_label


def _scrollable(inner: QWidget) -> QScrollArea:
    """يلفّ محتوى صفحة بشريط تمرير."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setWidget(inner)
    return area


def _table(headers: list[str]) -> QTableWidget:
    """جدول للقراءة فقط بصفوف متناوبة وتمدّد للأعمدة."""
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


def _button(text: str, icon_name: str, kind: str = "") -> QPushButton:
    """زرّ بأيقونة ملوّنة ونمط مشترك (Accent أو Danger)."""
    btn = QPushButton(text)
    btn.setIcon(icon(icon_name))
    if kind:
        btn.setObjectName(kind)
    return btn


class SnapshotPage(QWidget):
    """لقطة الذاكرة الآن: ملخّص، احتمالات بأدلتها (أكورديون)، أكبر العمليات."""

    taken = Signal(object)

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.snap: snapshot.Snapshot | None = None
        self._report_text = ""
        inner = QWidget()
        self.body = QVBoxLayout(inner)
        self.body.addWidget(page_title(t("page.snapshot"), t("page.snapshot.sub")))

        bar = QHBoxLayout()
        self.capture_btn = _button(t("btn.capture"), "refresh", "Accent")
        self.capture_btn.clicked.connect(self.capture)
        self.copy_btn = _button(t("btn.copy_report"), "copy")
        self.copy_btn.clicked.connect(self.copy_report)
        self.admin_btn = _button(t("btn.run_admin"), "shield")
        self.admin_btn.setToolTip(t("tip.run_admin"))
        self.admin_btn.clicked.connect(self._relaunch)
        self.purge_btn = _button(t("btn.purge"), "purge", "Danger")
        self.purge_btn.setToolTip(t("tip.purge"))
        self.purge_btn.clicked.connect(self.purge)
        for b in (self.capture_btn, self.copy_btn, self.admin_btn, self.purge_btn):
            bar.addWidget(b)
        bar.addStretch(1)
        self.body.addLayout(bar)

        self.status = QLabel("")
        self.status.setObjectName("Subtle")
        self.body.addWidget(self.status)
        self.summary_card = Card(theme.TINT_INFO)
        self.summary = wrapped_label("")
        self.summary_card.lay.addWidget(self.summary)
        self.body.addWidget(self.summary_card)
        self.recover_card = Card(theme.TINT_OK)
        title = QLabel(t("recover.title"))
        title.setObjectName("CardTitle")
        self.recover_card.lay.addWidget(title)
        self.recover_text = wrapped_label("")
        self.recover_card.lay.addWidget(self.recover_text)
        self.pick_hint = wrapped_label(t("recover.pick_hint"))
        self.pick_hint.setObjectName("Subtle")
        self.recover_card.lay.addWidget(self.pick_hint)
        self.legend = wrapped_label(self._legend_html())
        self.legend.setTextFormat(Qt.TextFormat.RichText)
        self.recover_card.lay.addWidget(self.legend)
        self.pick_box = QVBoxLayout()
        self.recover_card.lay.addLayout(self.pick_box)
        self.close_btn = _button(t("recover.close_btn"), "purge", "Danger")
        self.close_btn.clicked.connect(self.close_selected)
        self.recover_card.lay.addWidget(self.close_btn)
        self._picks: list[tuple[QCheckBox, recover.Candidate]] = []
        self._rec: recover.Recoverable | None = None
        self.recover_card.setVisible(False)
        self.body.addWidget(self.recover_card)

        self.findings_box = QVBoxLayout()
        self.body.addLayout(self.findings_box)
        self.table = _table([t("col.process"), t("col.pid"), t("col.private")])
        self.body.addWidget(self.table)
        self.body.addStretch(1)
        lay = QVBoxLayout(self)
        lay.addWidget(_scrollable(inner))
        self.refresh_visibility()

    def refresh_visibility(self) -> None:
        """يُظهر زرّ المدير إن لم نكن مديرًا، وزرّ التفريغ إن فعّله المستخدم في الإعدادات."""
        self.admin_btn.setVisible(not winmem.is_admin())
        self.purge_btn.setVisible(bool(self.settings.get("ui.allow_standby_purge")))

    def capture(self) -> None:
        """يلتقط ويعرض."""
        self.snap = snapshot.capture()
        self.show_snapshot(self.snap)
        self.taken.emit(self.snap)

    def show_snapshot(self, snap: snapshot.Snapshot) -> None:
        """يملأ الملخّص والاحتمالات والجدول من لقطة."""
        findings = diagnose.diagnose(snap, self.settings.diagnose_cfg())
        top_n = self.settings.get("snapshot.top_processes")
        rec = recover.analyze(snap, self.settings.diagnose_cfg())
        self._report_text = report.snapshot_report(snap, findings, top_n, rec)
        self.summary.setText("\n".join(report.summary_lines(snap)))
        self.recover_text.setText("\n".join(report.recover_lines(rec, items=False)))
        self._fill_picks(rec)
        self.recover_card.setVisible(True)
        while self.findings_box.count():
            item = self.findings_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for f in findings:
            body = wrapped_label(report.finding_body(f))
            head = f"{report.finding_title(f)}  ·  {t('severity.' + f.severity)}  ·  {t('confidence.' + f.confidence)}"
            self.findings_box.addWidget(Accordion(head, body, theme.SEVERITY_TINT[f.severity]))
        rows = snap.top_processes(top_n)
        self.table.setRowCount(len(rows))
        for r, p in enumerate(rows):
            for c, text in enumerate((p.name, str(p.pid), ltr(fmt_bytes(p.private)))):
                self.table.setItem(r, c, QTableWidgetItem(text))
        self.refresh_visibility()

    @staticmethod
    def _legend_html() -> str:
        """مفتاح ألوان شريط الأهمية: مربع ملوّن ثم معناه، لكل مستوى."""
        parts = [f'<span style="color:{theme.LEVEL_COLOR[k]}">&#9632;</span> {t("recover.bar." + k)}'
                 for k in theme.LEVEL_COLOR]
        return "&nbsp;&nbsp;&nbsp;".join(parts)

    def _fill_picks(self, rec: recover.Recoverable) -> None:
        """يبني لكل مرشّح مربع اختيار بشرحه وأهمية استعماله، ويعطّل ما لا يجوز إغلاقه."""
        self._rec = rec
        self._picks = []
        while self.pick_box.count():
            item = self.pick_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for c in rec.candidates:
            box = QCheckBox(t("recover.pick", name=c.name, size=fmt_bytes(c.private), count=str(c.count)))
            reason = actions.can_close(c)
            if reason:
                box.setEnabled(False)
                box.setToolTip(t(reason))
            detail = "\n".join([report.candidate_detail(c)] + report.candidate_usage_lines(c, rec))
            note = wrapped_label(detail)
            note.setObjectName("Subtle")
            level = c.level(rec.active_cpu_pct, rec.idle_cold_ratio)
            text_col = QVBoxLayout()
            text_col.addWidget(box)
            text_col.addWidget(note)
            row = QHBoxLayout()
            row.addWidget(LevelBar(level, t(f"recover.bar.{level}")))
            row.addLayout(text_col, 1)
            self.pick_box.addLayout(row)
            self._picks.append((box, c))
        has = bool(self._picks)
        self.pick_hint.setVisible(has)
        self.legend.setVisible(has)
        self.close_btn.setVisible(has)

    def selected_candidates(self) -> list[recover.Candidate]:
        """المرشّحون الذين عُلِّمت مربعاتهم."""
        return [c for box, c in self._picks if box.isChecked() and box.isEnabled()]

    def close_selected(self) -> None:
        """يؤكّد مع المستخدم ثم يطلب إغلاق المحدد لطيفًا، ثم يعيد قياس الذاكرة بعد فسحة الاستقرار."""
        chosen = self.selected_candidates()
        if not chosen:
            self.status.setText(t("recover.none_selected"))
            return
        names = "\n".join(f"• {c.name}" for c in chosen)
        answer = QMessageBox.warning(self, t("action.confirm_title"), t("action.confirm_body", names=names),
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                     QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        before = self.snap.avail_phys if self.snap else 0
        results = actions.close_many(chosen)
        logging.getLogger(logbook.LOGGER_NAME).info("close requested: %s", [(r.name, r.ok) for r in results])
        refused = [t("action.refused", name=r.name, reason=t(r.reason)) for r in results if not r.ok]
        self.status.setText(t("action.running"))
        settle = int(self.settings.get("diagnose.close_settle_seconds")) * 1000
        QTimer.singleShot(settle, lambda: self._after_close(results, before, refused))

    def _after_close(self, results: list, before: int, refused: list[str]) -> None:
        """يلتقط لقطة جديدة ويعرض الفرق الفعلي في المتاح، مع ما رُفض."""
        self.capture()
        after = self.snap.avail_phys if self.snap else 0
        done = t("action.done", ok=str(sum(r.ok for r in results)), total=str(len(results)),
                 before=fmt_bytes(before), after=fmt_bytes(after), delta=fmt_bytes(after - before, signed=True))
        self.status.setText("\n".join([done] + refused))

    def copy_report(self) -> None:
        """ينسخ تقرير المشكلة (الإصدار والنظام واللقطة وآخر السجلّ، بلا مسارات شخصية)."""
        if self.snap is None:
            self.capture()
        text = logbook.problem_report(version.version_string(), self._report_text)
        QGuiApplication.clipboard().setText(text)
        self.status.setText(t("status.copied"))

    def purge(self) -> None:
        """تفريغ Standby بعد تأكيد وتحذير صريحين."""
        answer = QMessageBox.warning(self, t("dlg.purge_title"), t("dlg.purge_body"),
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                     QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        ok = winmem.purge_standby()
        self.status.setText(t("status.purge_ok" if ok else "status.purge_failed"))
        if ok:
            self.capture()

    def _relaunch(self) -> None:
        """يعيد التشغيل كمدير ثم يغلق هذه النسخة إن قُبل الطلب."""
        if winmem.relaunch_as_admin():
            QGuiApplication.quit()
        else:
            self.status.setText(t("status.admin_declined"))


class ClosePage(QWidget):
    """قبل/بعد إغلاق برنامج: لقطتان وحكم بدليله."""

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.before: snapshot.Snapshot | None = None
        self._left = 0
        self._result_text = ""
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.addWidget(page_title(t("page.close"), t("page.close.sub")))

        form = QFormLayout()
        self.name_box = QComboBox()
        self.name_box.setEditable(True)
        form.addRow(t("lbl.process_name"), self.name_box)
        lay.addLayout(form)
        self.step1 = _button(t("btn.step1"), "snapshot", "Accent")
        self.step1.clicked.connect(self.take_before)
        self.step2 = _button(t("btn.step2"), "after_close", "Accent")
        self.step2.setEnabled(False)
        self.step2.clicked.connect(self.take_after)
        row = QHBoxLayout()
        row.addWidget(self.step1)
        row.addWidget(self.step2)
        row.addStretch(1)
        lay.addLayout(row)
        self.state = QLabel(t("state.idle"))
        self.state.setObjectName("Subtle")
        self.state.setWordWrap(True)
        lay.addWidget(self.state)

        self.result_card = Card(theme.TINT_OK)
        self.result_title = QLabel("")
        self.result_title.setObjectName("CardTitle")
        self.result_title.setWordWrap(True)
        self.result_body = wrapped_label("")
        self.copy_btn = _button(t("btn.copy_report"), "copy")
        self.copy_btn.clicked.connect(self._copy)
        for w in (self.result_title, self.result_body, self.copy_btn):
            self.result_card.lay.addWidget(w)
        self.result_card.setVisible(False)
        lay.addWidget(self.result_card)
        lay.addStretch(1)
        outer = QVBoxLayout(self)
        outer.addWidget(_scrollable(inner))
        self.reload_names()

    def reload_names(self) -> None:
        """يملأ القائمة بأسماء أكبر العمليات الآن."""
        try:
            snap = snapshot.capture()
        except Exception:  # noqa: BLE001 - القائمة اختيارية؛ لا نمنع الصفحة
            return
        current = self.name_box.currentText()
        self.name_box.clear()
        seen: list[str] = []
        for p in snap.top_processes(60):
            if p.name not in seen:
                seen.append(p.name)
        self.name_box.addItems(seen)
        self.name_box.setCurrentText(current)

    def take_before(self) -> None:
        """يلتقط لقطة «قبل» ويطلب من المستخدم إغلاق البرنامج."""
        name = self.name_box.currentText().strip()
        if not name:
            self.state.setText(t("state.need_name"))
            return
        self.before = snapshot.capture()
        if not any(diagnose.matches_name(p, name) for p in self.before.procs):
            self.before = None
            self.state.setText(t("state.not_running", name=name))
            self.step2.setEnabled(False)
            return
        self.state.setText(t("state.close_now", name=name))
        self.step2.setEnabled(True)
        self.result_card.setVisible(False)

    def take_after(self) -> None:
        """يبدأ عدّادًا تنازليًّا ظاهرًا (لتستقرّ الذاكرة) ثم يلتقط «بعد»."""
        self._left = int(self.settings.get("diagnose.close_settle_seconds"))
        self.step2.setEnabled(False)
        self._tick(first=True)
        if self._left > 0:
            self._timer.start()

    def _tick(self, first: bool = False) -> None:
        """تحديث العدّاد؛ عند الصفر يلتقط ويحكم."""
        if not first:
            self._left -= 1
        if self._left > 0:
            self.state.setText(t("state.countdown", seconds=str(self._left)))
            return
        self._timer.stop()
        self._finish()

    def _finish(self) -> None:
        """يلتقط «بعد» ويعرض الحكم."""
        if self.before is None:
            return
        name = self.name_box.currentText().strip()
        after = snapshot.capture()
        result = diagnose.analyze_close(self.before, after, name, self.settings.diagnose_cfg())
        self._result_text = report.close_report(result)
        self.result_title.setText(report.verdict_title(result))
        self.result_body.setText(report.verdict_body(result))
        self.result_card.set_tint(
            theme.TINT_OK if result.verdict.startswith("returned") else theme.TINT_WARN)
        self.result_card.setVisible(True)
        self.state.setText(t("state.done"))
        self.step2.setEnabled(False)
        self.before = None

    def _copy(self) -> None:
        """ينسخ الحكم مع تقرير المشكلة."""
        QGuiApplication.clipboard().setText(
            logbook.problem_report(version.version_string(), self._result_text))


class PoolPage(QWidget):
    """أكبر وسوم تجمّعات النواة، وأمر معرفة التعريف المتّهم. تحتاج صلاحيات مدير."""

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self._rows: list[tuple[str, str]] = []
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.addWidget(page_title(t("page.pool"), t("page.pool.sub")))
        self.notice = Card(theme.TINT_WARN)
        self.notice.lay.addWidget(wrapped_label(t("pool.need_admin")))
        lay.addWidget(self.notice)
        self.table = _table([t("col.tag"), t("col.kind"), t("col.used"), t("col.outstanding"),
                             t("col.desc")])
        self.table.itemSelectionChanged.connect(self._selected)
        lay.addWidget(self.table)
        self.hint_title = QLabel(t("pool.hint_title"))
        self.hint_title.setObjectName("CardTitle")
        self.hint = wrapped_label("", mono=True)
        lay.addWidget(self.hint_title)
        lay.addWidget(self.hint)
        lay.addStretch(1)
        outer = QVBoxLayout(self)
        outer.addWidget(_scrollable(inner))
        self.hint_title.setVisible(False)

    def show_snapshot(self, snap: snapshot.Snapshot) -> None:
        """يعرض الوسوم من لقطة؛ بلا وسوم تظهر ملاحظة الصلاحيات."""
        tags = snap.pool_tags
        self.notice.setVisible(not tags)
        self.table.setRowCount(0)
        self._rows = []
        if not tags:
            return
        n = self.settings.get("snapshot.top_pool_tags")
        rows = [(tg, "nonpaged") for tg in pooltags.top_by(tags, "nonpaged", n)]
        rows += [(tg, "paged") for tg in pooltags.top_by(tags, "paged", n)]
        self.table.setRowCount(len(rows))
        for r, (tg, kind) in enumerate(rows):
            cells = (tg.tag, t("kind." + kind), ltr(fmt_bytes(tg.used(kind))),
                     str(tg.outstanding(kind)), pooltags.describe(tg.tag))
            for c, text in enumerate(cells):
                self.table.setItem(r, c, QTableWidgetItem(text))
            self._rows.append((tg.tag, kind))

    def _selected(self) -> None:
        """يعرض أمر البحث عن مصدر الوسم المحدّد."""
        row = self.table.currentRow()
        if 0 <= row < len(self._rows):
            self.hint.setText(pooltags.driver_search_command(self._rows[row][0]))
            self.hint_title.setVisible(True)


class SettingsPage(QWidget):
    """حقول الإعدادات من `SCHEMA`؛ كل تغيير يُحفظ فورًا."""

    theme_changed = Signal()
    purge_toggled = Signal()

    def __init__(self, settings: Settings, reg_settings=None) -> None:
        super().__init__()
        self.settings = settings
        self.reg = reg_settings
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.addWidget(page_title(t("page.settings"), t("page.settings.sub")))
        form = QFormLayout()
        for path, kind, lo, hi, step in SCHEMA:
            label = t("setting." + path)
            value = settings.get(path)
            if kind == "int":
                w = QSpinBox()
                w.setRange(int(lo), int(hi))
                w.setSingleStep(int(step))
                w.setValue(int(value))
                w.valueChanged.connect(lambda v, p=path: self.settings.set(p, int(v)))
            elif kind == "float":
                w = QDoubleSpinBox()
                w.setRange(lo, hi)
                w.setSingleStep(step)
                w.setDecimals(2)
                w.setValue(float(value))
                w.valueChanged.connect(lambda v, p=path: self.settings.set(p, round(float(v), 2)))
            elif kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(value))
                w.toggled.connect(lambda v, p=path: self._set_bool(p, v))
            else:
                w = QComboBox()
                for theme_name in THEMES:
                    w.addItem(t("theme." + theme_name), theme_name)
                w.setCurrentIndex(THEMES.index(value) if value in THEMES else 0)
                w.currentIndexChanged.connect(lambda _i, c=w, p=path: self._set_theme(p, c))
            form.addRow(label, w)
        lay.addLayout(form)
        warn = Card(theme.TINT_HIGH)
        warn.lay.addWidget(wrapped_label(t("settings.purge_warning")))
        lay.addWidget(warn)
        if self.reg is not None:
            lay.addWidget(self._regclean_card())
        lay.addStretch(1)
        outer = QVBoxLayout(self)
        outer.addWidget(_scrollable(inner))

    def _regclean_card(self) -> Card:
        """إعدادات منظّف الريجستري (مجلد النسخ، ونقطة الاستعادة)؛ تُحفظ في ملفه فورًا."""
        card = Card(theme.TINT_WARN)
        head = QLabel(t("reg.settings.title"))
        head.setObjectName("CardTitle")
        card.lay.addWidget(head)
        card.lay.addWidget(QLabel(t("reg.settings.backup_dir")))
        row = QHBoxLayout()
        self.backup_edit = QLineEdit(self.reg.backup_dir)
        self.backup_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.backup_edit.editingFinished.connect(self._save_backup_dir)
        browse = _button(t("reg.settings.browse"), "folder")
        browse.clicked.connect(self._browse_backup_dir)
        row.addWidget(self.backup_edit, 1)
        row.addWidget(browse)
        card.lay.addLayout(row)
        self.rp_check = QCheckBox(t("reg.settings.restore_point"))
        self.rp_check.setChecked(bool(self.reg.restore_point))
        self.rp_check.toggled.connect(self._save_restore_point)
        card.lay.addWidget(self.rp_check)
        return card

    def _save_backup_dir(self) -> None:
        """يحفظ مجلد النسخ الاحتياطية المكتوب (فارغ يُتجاهل)."""
        text = self.backup_edit.text().strip()
        if text:
            self.reg.backup_dir = text
            self.reg.save()

    def _browse_backup_dir(self) -> None:
        """يختار مجلد النسخ من نافذة اختيار المجلد."""
        folder = QFileDialog.getExistingDirectory(self, t("reg.settings.backup_dir"), self.reg.backup_dir)
        if folder:
            self.backup_edit.setText(folder)
            self._save_backup_dir()

    def _save_restore_point(self, on: bool) -> None:
        """يحفظ خيار نقطة الاستعادة قبل كل إصلاح."""
        self.reg.restore_point = bool(on)
        self.reg.save()

    def _set_bool(self, path: str, value: bool) -> None:
        """يحفظ خيارًا منطقيًّا ويُعلم النافذة (لإظهار/إخفاء زرّ التفريغ)."""
        self.settings.set(path, bool(value))
        self.purge_toggled.emit()

    def _set_theme(self, path: str, combo: QComboBox) -> None:
        """يحفظ الوضع ويُعلم النافذة لإعادة التطبيق."""
        self.settings.set(path, combo.currentData())
        self.theme_changed.emit()


class AboutPage(QWidget):
    """الإصدار مع بصمة الـ commit، وفتح مجلد السجلّ."""

    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(page_title(t("app.title"), t("about.tagline")))
        lay.addWidget(wrapped_label(t("about.version", version=version.version_string())))
        lay.addWidget(wrapped_label(t("about.privacy")))
        btn = _button(t("btn.open_logs"), "folder")
        btn.clicked.connect(self._open_logs)
        lay.addWidget(btn)
        lay.addStretch(1)

    def _open_logs(self) -> None:
        """يفتح مجلد السجلّات في المستكشف."""
        folder = logbook.log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(folder)  # noqa: S606 - مجلد المستخدم نفسه
