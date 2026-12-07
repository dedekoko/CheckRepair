"""النافذة الرئيسية: شريط تنقّل جانبي وصفحات متراصّة."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import (QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow,
                               QStackedWidget, QWidget)

from .. import version
from ..core.settings import Settings
from ..strings import t
from . import theme
from .icons import icon
from .pages import AboutPage, ClosePage, PoolPage, SettingsPage, SnapshotPage


class MainWindow(QMainWindow):
    """يجمع الصفحات الخمس ويربط اللقطة بصفحة التجمّعات."""

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.setWindowTitle(f"{t('app.title')} {version.version_string()}")
        self.resize(1020, 700)
        self.snapshot_page = SnapshotPage(settings)
        self.close_page = ClosePage(settings)
        self.pool_page = PoolPage(settings)
        self.settings_page = SettingsPage(settings)
        self.about_page = AboutPage()
        pages = [
            ("nav.snapshot", "snapshot", self.snapshot_page),
            ("nav.close", "after_close", self.close_page),
            ("nav.pool", "pool", self.pool_page),
            ("nav.settings", "settings", self.settings_page),
            ("nav.about", "about", self.about_page),
        ]
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setFixedWidth(200)
        self.stack = QStackedWidget()
        for key, icon_name, page in pages:
            item = QListWidgetItem(icon(icon_name), t(key))
            self.nav.addItem(item)
            self.stack.addWidget(page)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        central = QWidget()
        row = QHBoxLayout(central)
        row.addWidget(self.nav)
        row.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.snapshot_page.taken.connect(self.pool_page.show_snapshot)
        self.settings_page.theme_changed.connect(self._reapply_theme)
        self.settings_page.purge_toggled.connect(self.snapshot_page.refresh_visibility)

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
