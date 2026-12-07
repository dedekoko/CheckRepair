"""Entry point: ``python -m regcleaner`` (also used by the PyInstaller build)."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from regcleaner.core.settings import Settings
from regcleaner.ui import theme
from regcleaner.ui.main_window import MainWindow


def main() -> int:
    """Create the application, apply the theme and show the main window."""
    app = QApplication(sys.argv)
    app.setApplicationName("RegCleaner")
    app.setLayoutDirection(Qt.RightToLeft)  # Arabic UI
    settings = Settings.load()
    theme.apply(app, settings.theme)
    win = MainWindow(app, settings)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
