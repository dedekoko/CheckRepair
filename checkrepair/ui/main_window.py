"""النافذة الرئيسية: شريط تنقّل جانبي، والرئيسية بثلاث بطاقات، وكل أداة صفحة بتبويباتها."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import (QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow,
                               QStackedWidget, QWidget)

from .. import version
from ..core.settings import Settings
from ..fmt import fmt_bytes
from ..strings import t
from ..tools.regclean.core.settings import Settings as RegSettings
from . import theme
from .home import HomePage
from .icons import icon
from .pages import AboutPage, ClosePage, PoolPage, SettingsPage, SnapshotPage
from .regclean_page import RegcleanPage
from .syscheck_page import SyscheckPage
from .tool_page import ToolPage

# ترتيب الصفحات في الشريط والمكدّس
ORDER = ["home", "memory", "syscheck", "regclean", "settings", "about"]


class MainWindow(QMainWindow):
    """يجمع الرئيسية والأدوات الثلاث والإعدادات وحول، ويربط اللقطة بصفحة التجمّعات."""

    def __init__(self, settings: Settings, reg_settings: RegSettings | None = None) -> None:
        super().__init__()
        self.settings = settings
        self.setWindowTitle(f"{t('app.title')} {version.version_string()}")
        self.resize(1100, 740)
        self.reg_settings = reg_settings or RegSettings.load()
        self.home_page = HomePage()
        self.snapshot_page = SnapshotPage(settings)
        self.close_page = ClosePage(settings)
        self.pool_page = PoolPage(settings)
        self.memory_page = ToolPage(t("nav.memory"), "memory")
        self.memory_page.add_tab(self.snapshot_page, t("nav.snapshot"), "snapshot")
        self.memory_page.add_tab(self.close_page, t("nav.close"), "after_close")
        self.memory_page.add_tab(self.pool_page, t("nav.pool"), "pool")
        self.syscheck_page = SyscheckPage(settings)
        self.regclean_page = RegcleanPage(self.reg_settings)
        self.settings_page = SettingsPage(settings, self.reg_settings)
        self.about_page = AboutPage()
        pages = {
            "home": ("nav.home", "home", self.home_page),
            "memory": ("nav.memory", "memory", self.memory_page),
            "syscheck": ("nav.syscheck", "syscheck", self.syscheck_page),
            "regclean": ("nav.regclean", "regclean", self.regclean_page),
            "settings": ("nav.settings", "settings", self.settings_page),
            "about": ("nav.about", "about", self.about_page),
        }
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setFixedWidth(210)
        self.stack = QStackedWidget()
        for name in ORDER:
            key, icon_name, page = pages[name]
            self.nav.addItem(QListWidgetItem(icon(icon_name), t(key)))
            self.stack.addWidget(page)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        central = QWidget()
        row = QHBoxLayout(central)
        row.addWidget(self.nav)
        row.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.home_page.open_tool.connect(self.open_page)
        for page in (self.memory_page, self.syscheck_page, self.regclean_page):
            page.back.connect(lambda: self.open_page("home"))
        self.snapshot_page.taken.connect(self.pool_page.show_snapshot)
        self.snapshot_page.taken.connect(self._memory_status)
        self.settings_page.theme_changed.connect(self._reapply_theme)
        self.settings_page.purge_toggled.connect(self.snapshot_page.refresh_visibility)

    def open_page(self, name: str) -> None:
        """ينتقل إلى صفحة باسمها (من بطاقة الرئيسية أو زرّ العودة)."""
        self.nav.setCurrentRow(ORDER.index(name))

    def _memory_status(self, snap) -> None:
        """سطر حالة بطاقة الذاكرة في الرئيسية بعد كل لقطة."""
        top = snap.top_processes(1)
        name = top[0].name if top else "-"
        self.home_page.set_status("memory", t("tool.memory.status", available=fmt_bytes(snap.avail_phys),
                                              top=name))

    def _reapply_theme(self) -> None:
        """يعيد تطبيق المظهر بعد تغيير الوضع في الإعدادات."""
        theme.apply(QApplication.instance(), self.settings.get("ui.theme"))


def run() -> int:
    """يشغّل التطبيق ويعيد رمز الخروج."""
    app = QApplication.instance() or QApplication(sys.argv)
    settings = Settings()
    theme.apply(app, settings.get("ui.theme"))
    window = MainWindow(settings)
    window.show()
    return app.exec()
