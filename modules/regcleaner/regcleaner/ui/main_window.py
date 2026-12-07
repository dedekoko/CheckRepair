"""Main window: navigation + Scan, Backups, Settings and About pages."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Callable

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QProgressBar,
                               QScrollArea, QStackedWidget, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from .. import _version
from ..core import fixer
from ..core.scanners import CATEGORIES, CATEGORY_BY_ID, Issue, run_scan
from ..core.settings import Settings
from . import icons, theme
from .widgets import Card, button, page_header

VERSION_TEXT = f"الإصدار {_version.__version__} ({_version.__commit__})"


class Worker(QThread):
    """Runs ``fn(progress_callback)`` off the UI thread.

    Signals:
        progress(str): status text from the worker.
        done(object): ``fn``'s return value.
        failed(str): exception text if ``fn`` raised.
    """

    progress = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:  # noqa: D401 — QThread API
        try:
            self.done.emit(self._fn(self.progress.emit))
        except Exception as e:  # noqa: BLE001 — surface any failure in the UI
            self.failed.emit(str(e))


def restart_as_admin() -> bool:
    """Relaunch the program elevated (UAC prompt). True if the relaunch started."""
    import ctypes
    if getattr(sys, "frozen", False):
        exe, args = sys.executable, sys.argv[1:]
    else:
        exe, args = sys.executable, ["-m", "regcleaner"]
    cwd = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe,
                                             subprocess.list2cmdline(args), cwd, 1)
    return rc > 32


def _scroll(widget: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setWidget(widget)
    return sa


# ======================================================================= Scan

class ScanPage(QWidget):
    """Choose categories, scan, review results and fix the selected ones."""

    fixed = Signal()  # emitted after a fix session so Backups can refresh

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.issues: list[Issue] = []
        self.worker: Worker | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(page_header("فحص الريجستري",
                                  "يفحص ولا يغيّر شيئًا. تراجع النتائج وتختار ما يُصلح، "
                                  "وتؤخذ نسخة احتياطية تلقائيًّا قبل أي حذف."))

        if not fixer.is_admin():
            ban = QFrame()
            ban.setObjectName("Banner")
            bl = QHBoxLayout(ban)
            ic = QLabel()
            ic.setPixmap(icons.pixmap("warning", 20))
            bl.addWidget(ic)
            msg = QLabel("البرنامج يعمل بلا صلاحيات المدير: عناصر HKLM ستُعرض لكن لن يمكن إصلاحها.")
            msg.setWordWrap(True)
            bl.addWidget(msg, 1)
            b = button("تشغيل كمدير", "admin", "إعادة فتح البرنامج بصلاحيات المدير (يظهر طلب UAC)")
            b.clicked.connect(self._elevate)
            bl.addWidget(b)
            lay.addWidget(ban)

        # --- categories
        cats = Card("ما الذي يُفحص؟", "scan", "#0078D4")
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        self.checks: dict[str, QCheckBox] = {}
        enabled = set(settings.categories or [c.id for c in CATEGORIES if c.default_on])
        for i, c in enumerate(CATEGORIES):
            cb = QCheckBox(c.title)
            cb.setIcon(icons.icon(c.icon))
            cb.setIconSize(QSize(20, 20))
            cb.setToolTip(c.description)
            cb.setChecked(c.id in enabled)
            cb.toggled.connect(self._save_categories)
            self.checks[c.id] = cb
            grid.addWidget(cb, i // 2, i % 2)
        cats.body.addLayout(grid)
        row = QHBoxLayout()
        self.scan_btn = button("ابدأ الفحص", "scan", "فحص الفئات المحددة (قراءة فقط)", accent=True)
        self.scan_btn.clicked.connect(self.start_scan)
        row.addWidget(self.scan_btn)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(6)
        self.progress.hide()
        row.addWidget(self.progress, 1)
        self.status = QLabel("")
        self.status.setObjectName("Subtle")
        row.addWidget(self.status)
        row.addStretch()
        cats.body.addLayout(row)
        lay.addWidget(cats)

        # --- results
        res = Card("النتائج", "wrench", "#F7630C",
                   "مرّر الفأرة فوق أي عنصر لترى مكانه في الريجستري والملف المفقود الذي يثبت الخلل.")
        b_all = button("تحديد الكل", "check_all", "تحديد كل العناصر")
        b_none = button("إلغاء التحديد", "check_none", "إلغاء تحديد كل العناصر")
        b_all.clicked.connect(lambda: self._check_all(True))
        b_none.clicked.connect(lambda: self._check_all(False))
        res.head.addWidget(b_all)
        res.head.addWidget(b_none)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["العنصر", "المشكلة", "الدليل (الملف المفقود)", "المكان"])
        self.tree.setUniformRowHeights(True)
        self.tree.setIconSize(QSize(18, 18))
        self.tree.setMinimumHeight(280)
        h = self.tree.header()
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.resizeSection(0, 230)
        h.resizeSection(1, 280)
        h.resizeSection(2, 320)
        self.tree.itemChanged.connect(self._update_summary)
        res.body.addWidget(self.tree, 1)

        foot = QHBoxLayout()
        self.summary = QLabel("لم يُجرَ فحص بعد.")
        self.summary.setObjectName("Subtle")
        foot.addWidget(self.summary, 1)
        self.fix_btn = button("إصلاح المحدد", "wrench",
                              "نسخ احتياطي ثم حذف العناصر المحددة فقط", accent=True)
        self.fix_btn.setEnabled(False)
        self.fix_btn.clicked.connect(self.start_fix)
        foot.addWidget(self.fix_btn)
        res.body.addLayout(foot)
        lay.addWidget(res, 1)

    # ---------------------------------------------------------------- helpers
    def _elevate(self) -> None:
        if restart_as_admin():
            self.window().close()

    def _save_categories(self) -> None:
        self.settings.categories = [k for k, cb in self.checks.items() if cb.isChecked()]
        self.settings.save()

    def _busy(self, busy: bool, text: str = "") -> None:
        self.scan_btn.setEnabled(not busy)
        self.fix_btn.setEnabled(not busy and bool(self.issues))
        self.progress.setVisible(busy)
        self.progress.setRange(0, 0)
        self.status.setText(text)

    def _check_all(self, on: bool) -> None:
        state = Qt.Checked if on else Qt.Unchecked
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setCheckState(0, state)

    def _selected(self) -> list[Issue]:
        out = []
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                ch = top.child(j)
                if ch.checkState(0) == Qt.Checked:
                    out.append(ch.data(0, Qt.UserRole))
        return out

    def _update_summary(self, *_):
        if not self.issues:
            return
        sel = len(self._selected())
        self.summary.setText(f"وُجد {len(self.issues)} عنصرًا — المحدد للإصلاح: {sel}")
        self.fix_btn.setEnabled(sel > 0 and self.worker is None)

    # ------------------------------------------------------------------- scan
    def start_scan(self) -> None:
        ids = [k for k, cb in self.checks.items() if cb.isChecked()]
        if not ids:
            QMessageBox.information(self, "الفحص", "اختر فئة واحدة على الأقل.")
            return
        self._busy(True, "جارٍ الفحص…")

        def job(report):
            errors: list[tuple[str, str]] = []
            issues = run_scan(ids, lambda cid, n: report(
                f"جارٍ فحص: {CATEGORY_BY_ID[cid].title} — وُجد حتى الآن {n}"), errors)
            return issues, errors

        self.worker = Worker(job, self)
        self.worker.progress.connect(self.status.setText)
        self.worker.done.connect(self._scan_done)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _scan_done(self, result: tuple[list[Issue], list[tuple[str, str]]]) -> None:
        """Shows the scan result; a category whose scanner failed is named, so its
        silence is never mistaken for a clean result."""
        issues, errors = result
        self.worker = None
        self.issues = issues
        self._fill_tree()
        failed = "، ".join(CATEGORY_BY_ID[cid].title for cid, _ in errors)
        self._busy(False, f"اكتمل الفحص، وتعذّر فحص: {failed}." if errors else "اكتمل الفحص.")
        self._update_summary()
        if not issues:
            self.summary.setText("لم يُعثر على مشكلات في الفئات التي فُحصت."
                                 if errors else "لم يُعثر على مشكلات. الريجستري سليم في الفئات المفحوصة.")
        if errors:
            QMessageBox.warning(self, "تعذّر فحص بعض الفئات",
                                "لم تُفحص هذه الفئات بسبب خطأ، فلا تعني قلة نتائجها أنها سليمة:\n\n"
                                + "\n".join(f"• {CATEGORY_BY_ID[cid].title}: {msg}" for cid, msg in errors[:10]))

    def _fill_tree(self) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        admin = fixer.is_admin()
        groups: dict[str, list[Issue]] = {}
        for it in self.issues:
            groups.setdefault(it.category, []).append(it)
        for c in CATEGORIES:
            items = groups.get(c.id)
            if not items:
                continue
            top = QTreeWidgetItem([f"{c.title}  ({len(items)})"])
            top.setIcon(0, icons.icon(c.icon))
            top.setFlags(top.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            top.setToolTip(0, c.description)
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            for it in items:
                ch = QTreeWidgetItem([it.title, it.problem, it.evidence, it.location])
                ch.setFlags(ch.flags() | Qt.ItemIsUserCheckable)
                ch.setCheckState(0, Qt.Checked if it.selected else Qt.Unchecked)
                ch.setData(0, Qt.UserRole, it)
                tip = (f"المكان: {it.location}\nالدليل: {it.evidence}\n"
                       f"الخطورة: {'متوسطة' if it.risk == 'medium' else 'منخفضة'}")
                if it.key.root == "HKLM" and not admin:
                    tip += "\n⚠ يحتاج صلاحيات المدير لإصلاحه"
                for col in range(4):
                    ch.setToolTip(col, tip)
                top.addChild(ch)
            self.tree.addTopLevelItem(top)
        self.tree.blockSignals(False)

    # -------------------------------------------------------------------- fix
    def start_fix(self) -> None:
        sel = self._selected()
        if not sel:
            return
        admin = fixer.is_admin()
        hklm = sum(1 for i in sel if i.key.root == "HKLM")
        msg = f"سيُحذف {len(sel)} عنصرًا بعد أخذ نسخة احتياطية منها.\n"
        if hklm and not admin:
            msg += f"\n⚠ {hklm} منها في HKLM ولن تُصلح دون صلاحيات المدير.\n"
        if self.settings.restore_point and admin:
            msg += "\nستُنشأ نقطة استعادة للنظام أولًا.\n"
        msg += "\nهل تريد المتابعة؟"
        if QMessageBox.question(self, "تأكيد الإصلاح", msg) != QMessageBox.Yes:
            return
        self._busy(True, "جارٍ الإصلاح…")
        backup_dir = self.settings.backup_dir
        want_rp = self.settings.restore_point and admin

        def job(report):
            rp = None
            if want_rp:
                report("جارٍ إنشاء نقطة استعادة للنظام…")
                rp = fixer.create_restore_point()
            report("جارٍ النسخ الاحتياطي والحذف…")
            session, results = fixer.fix_issues(sel, backup_dir)
            return rp, session, results

        self.worker = Worker(job, self)
        self.worker.progress.connect(self.status.setText)
        self.worker.done.connect(self._fix_done)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _fix_done(self, payload) -> None:
        rp, session, results = payload
        self.worker = None
        ok_ids = {r.issue.uid for r in results if r.ok}
        failed = [r for r in results if not r.ok]
        self.issues = [i for i in self.issues if i.uid not in ok_ids]
        self._fill_tree()
        self._busy(False, "اكتمل الإصلاح.")
        self._update_summary()
        text = f"أُصلح {len(ok_ids)} عنصرًا.\nالنسخة الاحتياطية في:\n{session}"
        if rp and not rp[0]:
            text += f"\n\nتعذّر إنشاء نقطة الاستعادة: {rp[1]}"
        if failed:
            text += f"\n\nلم يُصلح {len(failed)}:\n" + "\n".join(
                f"• {r.issue.title}: {r.message}" for r in failed[:12])
            if len(failed) > 12:
                text += f"\n… و{len(failed) - 12} غيرها"
        QMessageBox.information(self, "نتيجة الإصلاح", text)
        self.fixed.emit()

    def _failed(self, err: str) -> None:
        self.worker = None
        self._busy(False, "")
        QMessageBox.critical(self, "خطأ", err)


# ==================================================================== Backups

class BackupsPage(QWidget):
    """Lists previous fix sessions and restores any of them."""

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(page_header("النسخ الاحتياطية",
                                  "كل عملية إصلاح تُحفظ هنا. الاستعادة تعيد المفاتيح والقيم كما كانت."))
        card = Card("عمليات الإصلاح السابقة", "shield", "#10893E")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["التاريخ / العنصر", "المكان"])
        self.tree.header().resizeSection(0, 320)
        self.tree.setIconSize(QSize(18, 18))
        card.body.addWidget(self.tree, 1)
        row = QHBoxLayout()
        b_restore = button("استعادة المحدد", "restore",
                           "إعادة كل ما حُذف في العملية المحددة", accent=True)
        b_restore.clicked.connect(self.restore)
        b_open = button("فتح المجلد", "open_folder", "فتح مجلد النسخ الاحتياطية في المستكشف")
        b_open.clicked.connect(self.open_folder)
        b_ref = button("تحديث", "restore", "إعادة قراءة قائمة النسخ")
        b_ref.clicked.connect(self.reload)
        row.addWidget(b_restore)
        row.addWidget(b_open)
        row.addWidget(b_ref)
        row.addStretch()
        card.body.addLayout(row)
        lay.addWidget(card, 1)
        self.reload()

    def reload(self) -> None:
        """Re-read the backup folder."""
        self.tree.clear()
        for s in fixer.list_sessions(self.settings.backup_dir):
            top = QTreeWidgetItem([f"{s['created'].replace('T', '  ')}   ({len(s['items'])} عنصر)",
                                   s["folder"]])
            top.setIcon(0, icons.icon("shield"))
            top.setData(0, Qt.UserRole, s["folder"])
            for it in s["items"]:
                c = CATEGORY_BY_ID.get(it["category"])
                loc = f"{it['root']}\\{it['path']}" + (f"  ←  {it['value']}" if it["value"] else "")
                ch = QTreeWidgetItem([it["title"], loc])
                if c:
                    ch.setIcon(0, icons.icon(c.icon))
                ch.setToolTip(1, loc)
                top.addChild(ch)
            self.tree.addTopLevelItem(top)

    def restore(self) -> None:
        item = self.tree.currentItem()
        if item is None:
            QMessageBox.information(self, "الاستعادة", "اختر عملية من القائمة أولًا.")
            return
        while item.parent():
            item = item.parent()
        folder = item.data(0, Qt.UserRole)
        if QMessageBox.question(self, "تأكيد الاستعادة",
                                f"إعادة كل ما حُذف في:\n{folder}\n؟") != QMessageBox.Yes:
            return
        ok, errors = fixer.restore_session(folder)
        text = f"استُعيد {ok} ملف نسخة احتياطية."
        if errors:
            text += "\n\nأخطاء:\n" + "\n".join(errors[:10])
            if not fixer.is_admin():
                text += "\n\n(استعادة عناصر HKLM تحتاج صلاحيات المدير)"
        QMessageBox.information(self, "نتيجة الاستعادة", text)

    def open_folder(self) -> None:
        os.makedirs(self.settings.backup_dir, exist_ok=True)
        os.startfile(self.settings.backup_dir)


# =================================================================== Settings

class SettingsPage(QWidget):
    """All options are edited here and saved immediately (no manual file edits)."""

    theme_changed = Signal(str)
    backup_dir_changed = Signal()

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(page_header("الإعدادات", "تُحفظ كل التغييرات فورًا."))

        safety = Card("الأمان والنسخ الاحتياطي", "shield", "#10893E")
        row = QHBoxLayout()
        row.addWidget(QLabel("مجلد النسخ الاحتياطية:"))
        self.dir_edit = QLineEdit(settings.backup_dir)
        self.dir_edit.setToolTip("هنا تُحفظ ملفات .reg قبل كل إصلاح")
        self.dir_edit.editingFinished.connect(self._dir_edited)
        row.addWidget(self.dir_edit, 1)
        b = button("تصفّح…", "open_folder", "اختيار مجلد آخر")
        b.clicked.connect(self._browse)
        row.addWidget(b)
        safety.body.addLayout(row)
        self.rp = QCheckBox("إنشاء نقطة استعادة للنظام قبل كل إصلاح (يحتاج صلاحيات المدير)")
        self.rp.setIcon(icons.icon("restore"))
        self.rp.setToolTip("شبكة أمان إضافية فوق ملفات .reg؛ يتخطّاها ويندوز إن وُجدت نقطة خلال 24 ساعة")
        self.rp.setChecked(settings.restore_point)
        self.rp.toggled.connect(self._rp_toggled)
        safety.body.addWidget(self.rp)
        lay.addWidget(safety)

        look = Card("المظهر", "settings", "#8764B8")
        row = QHBoxLayout()
        row.addWidget(QLabel("الوضع:"))
        self.theme_box = QComboBox()
        for key, label in (("system", "حسب ويندوز"), ("light", "فاتح"), ("dark", "داكن")):
            self.theme_box.addItem(label, key)
        self.theme_box.setCurrentIndex(max(0, self.theme_box.findData(settings.theme)))
        self.theme_box.setToolTip("فاتح أو داكن أو تلقائي حسب إعداد ويندوز")
        self.theme_box.currentIndexChanged.connect(self._theme)
        row.addWidget(self.theme_box)
        row.addStretch()
        look.body.addLayout(row)
        lay.addWidget(look)
        lay.addStretch()

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "مجلد النسخ الاحتياطية", self.settings.backup_dir)
        if d:
            self.dir_edit.setText(os.path.normpath(d))
            self._dir_edited()

    def _dir_edited(self) -> None:
        path = self.dir_edit.text().strip()
        if path and path != self.settings.backup_dir:
            self.settings.backup_dir = path
            self.settings.save()
            self.backup_dir_changed.emit()

    def _rp_toggled(self, on: bool) -> None:
        self.settings.restore_point = on
        self.settings.save()

    def _theme(self) -> None:
        self.settings.theme = self.theme_box.currentData()
        self.settings.save()
        self.theme_changed.emit(self.settings.theme)


# ====================================================================== About

class AboutPage(QWidget):
    """Version, build stamp and an honest note about what the program does."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(page_header("حول RegCleaner", VERSION_TEXT))
        card = Card("كيف يعمل", "info", "#0078D4")
        for line in (
            "• يحذف فقط ما يملك عليه دليلًا: مسار مطلق على قرص موجود يشير إلى ملف غير موجود.",
            "• الأقراص غير المتصلة (USB أو الشبكة) لا تُعدّ خللًا أبدًا.",
            "• مناطق النظام الحساسة محمية بقائمة ثابتة يرفض البرنامج الحذف منها.",
            "• قبل أي حذف تؤخذ نسخة .reg، ويمكن الاستعادة من صفحة «النسخ الاحتياطية».",
            "• ملاحظة صادقة: تنظيف الريجستري نادرًا ما يسرّع الجهاز؛ فائدته الترتيب "
            "وإزالة أخطاء بدء التشغيل والقوائم المعطوبة.",
        ):
            lb = QLabel(line)
            lb.setWordWrap(True)
            card.body.addWidget(lb)
        lay.addWidget(card)
        lay.addStretch()


# ================================================================ MainWindow

class MainWindow(QMainWindow):
    """Top-level window with Fluent-style side navigation."""

    def __init__(self, app, settings: Settings):
        super().__init__()
        self.app = app
        self.settings = settings
        self.setWindowTitle(f"RegCleaner — {_version.__version__}")
        self.setWindowIcon(icons.icon("app"))
        self.resize(1180, 780)
        self.setMinimumSize(900, 600)

        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(6, 6, 0, 0)
        h.setSpacing(0)

        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setFixedWidth(210)
        self.nav.setIconSize(QSize(22, 22))
        self.stack = QStackedWidget()

        self.scan = ScanPage(settings)
        self.backups = BackupsPage(settings)
        self.settings_page = SettingsPage(settings)
        pages = [("الفحص والإصلاح", "scan", self.scan),
                 ("النسخ الاحتياطية", "shield", self.backups),
                 ("الإعدادات", "settings", self.settings_page),
                 ("حول", "info", AboutPage())]
        for title, ic, page in pages:
            it = QListWidgetItem(icons.icon(ic), title)
            it.setToolTip(title)
            self.nav.addItem(it)
            self.stack.addWidget(_scroll(page) if page is not self.scan else page)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        h.addWidget(self.nav)
        h.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        ver = QLabel(VERSION_TEXT + ("   •   مدير" if fixer.is_admin() else "   •   مستخدم عادي"))
        ver.setObjectName("Subtle")
        self.statusBar().addPermanentWidget(ver)

        self.scan.fixed.connect(self.backups.reload)
        self.settings_page.backup_dir_changed.connect(self.backups.reload)
        self.settings_page.theme_changed.connect(self.apply_theme)
        app.styleHints().colorSchemeChanged.connect(lambda *_: self._restyle())

    def apply_theme(self, scheme: str) -> None:
        """Switch light/dark/system and re-tint the cards."""
        theme.apply(self.app, scheme)
        Card.refresh_all()

    def _restyle(self) -> None:
        self.app.setStyleSheet(theme._stylesheet())
        Card.refresh_all()
