"""Windows 11 look: native ``windows11`` Qt style + a small shared stylesheet.

The native style draws buttons, check boxes, combo boxes, scroll bars etc. the
way Windows 11 does (and follows the system light/dark mode and accent colour),
so the stylesheet only adds what Qt does not provide: tinted section cards,
the navigation list, accent buttons and the red tooltips.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

_SCHEMES = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark,
            "system": Qt.ColorScheme.Unknown}


def is_dark() -> bool:
    """True when the effective colour scheme is dark."""
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def accent() -> QColor:
    """System accent colour (Windows Settings → Personalisation → Colours)."""
    return QApplication.palette().color(QPalette.ColorRole.Accent)


def rgba(color: str | QColor, alpha: float) -> str:
    """CSS ``rgba()`` string for ``color`` with opacity ``alpha`` (0..1)."""
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha:.2f})"


def _stylesheet() -> str:
    dark = is_dark()
    text2 = "#C5C5C5" if dark else "#5D5D5D"
    acc = accent()
    acc_hover = acc.lighter(112).name() if dark else acc.darker(110).name()
    acc_text = "#000000" if dark else "#FFFFFF"
    nav_sel = rgba(acc, 0.22)
    return f"""
    QToolTip {{
        background: #C42B1C; color: #FFFFFF; border: 1px solid #8E1F14;
        border-radius: 6px; padding: 6px 9px; font-size: 9.5pt;
    }}
    QLabel#PageTitle {{ font-size: 20pt; font-weight: 600; }}
    QLabel#Subtle {{ color: {text2}; }}
    QLabel#CardTitle {{ font-size: 12pt; font-weight: 600; }}
    QPushButton#Accent {{
        background: {acc.name()}; color: {acc_text}; border: 1px solid {acc.darker(115).name()};
        border-radius: 5px; padding: 6px 18px; font-weight: 600; min-height: 22px;
    }}
    QPushButton#Accent:hover {{ background: {acc_hover}; }}
    QPushButton#Accent:disabled {{ background: {rgba(acc, 0.35)}; color: {rgba(acc_text, 0.6)}; }}
    QListWidget#Nav {{ background: transparent; border: none; outline: 0; font-size: 10.5pt; }}
    QListWidget#Nav::item {{ padding: 9px 10px; margin: 2px 4px; border-radius: 5px; }}
    QListWidget#Nav::item:hover {{ background: {rgba('#808080', 0.15)}; }}
    QListWidget#Nav::item:selected {{ background: {nav_sel}; color: palette(text);
        border-right: 3px solid {acc.name()}; }}
    QFrame#Banner {{ background: {rgba('#FFB900', 0.18)}; border: 1px solid {rgba('#FFB900', 0.7)};
        border-radius: 6px; }}
    """


def apply(app: QApplication, scheme: str = "system") -> None:
    """Apply the native Windows 11 style, ``scheme`` and the shared stylesheet.

    Call again whenever the theme setting or the system colour scheme changes.
    """
    if "windows11" in [s.lower() for s in QStyleFactory.keys()]:
        app.setStyle("windows11")
    else:  # older Qt / Windows 10 fallback
        app.setStyle("Fusion")
    app.styleHints().setColorScheme(_SCHEMES.get(scheme, Qt.ColorScheme.Unknown))
    app.setFont(QFont("Segoe UI Variable Text", 10))
    app.setStyleSheet(_stylesheet())


def card_style(tint: str) -> str:
    """Stylesheet for one section card tinted with ``tint`` (a hex colour)."""
    return (f"QFrame#Card {{ background: {rgba(tint, 0.07 if not is_dark() else 0.10)};"
            f" border: 1px solid {rgba(tint, 0.55)}; border-radius: 8px; }}")
