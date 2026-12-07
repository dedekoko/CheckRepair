"""مظهر Windows 11: نمط `windows11` الأصلي في Qt + أنماط مشتركة تُعرَّف هنا مرة واحدة.

الأحجام والزوايا بمعيار Fluent: 4px للعناصر الصغيرة، 8px للأطر والنوافذ، حدود واضحة، تلميح أحمر،
وألوان تتبع وضع النظام (فاتح/داكن) ولون التمييز.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

_SCHEMES = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark,
            "system": Qt.ColorScheme.Unknown}

# ألوان الأقسام (كل إطار بتمايز لوني): معلومة، تحذير، خطر، نجاح.
TINT_INFO = "#0F6CBD"
TINT_WARN = "#CA5010"
TINT_HIGH = "#C42B1C"
TINT_OK = "#107C10"
SEVERITY_TINT = {"high": TINT_HIGH, "medium": TINT_WARN, "info": TINT_INFO}


def is_dark() -> bool:
    """هل الوضع الفعلي داكن."""
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def rgba(color: str | QColor, alpha: float) -> str:
    """لون CSS بشفافية من لون hex."""
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha:.2f})"


def card_style(tint: str) -> str:
    """نمط إطار قسم واحد بتمايز لوني (يُطبَّق على QFrame باسم Card)."""
    return (f"QFrame#Card {{ background: {rgba(tint, 0.10 if is_dark() else 0.07)};"
            f" border: 1px solid {rgba(tint, 0.55)}; border-radius: 8px; }}")


def _stylesheet() -> str:
    acc = QApplication.palette().color(QPalette.ColorRole.Accent)
    dark = is_dark()
    text2 = "#C5C5C5" if dark else "#5D5D5D"
    acc_text = "#000000" if dark else "#FFFFFF"
    hover = acc.lighter(112).name() if dark else acc.darker(110).name()
    return f"""
    QToolTip {{ background: #C42B1C; color: #FFFFFF; border: 1px solid #8E1F14;
        border-radius: 4px; padding: 6px 9px; font-size: 9.5pt; }}
    QLabel#PageTitle {{ font-size: 20pt; font-weight: 600; }}
    QLabel#Subtle {{ color: {text2}; }}
    QLabel#CardTitle {{ font-size: 12pt; font-weight: 600; }}
    QLabel#Mono {{ font-family: Consolas; }}
    QPushButton#Accent {{ background: {acc.name()}; color: {acc_text};
        border: 1px solid {acc.darker(115).name()}; border-radius: 4px; padding: 6px 18px;
        font-weight: 600; min-height: 22px; }}
    QPushButton#Accent:hover {{ background: {hover}; }}
    QPushButton#Accent:disabled {{ background: {rgba(acc, 0.35)}; color: {rgba(acc_text, 0.6)}; }}
    QPushButton#Danger {{ background: #C42B1C; color: #FFFFFF; border: 1px solid #8E1F14;
        border-radius: 4px; padding: 6px 18px; font-weight: 600; min-height: 22px; }}
    QPushButton#Danger:hover {{ background: #A52315; }}
    QListWidget#Nav {{ background: transparent; border: none; outline: 0; font-size: 10.5pt; }}
    QListWidget#Nav::item {{ padding: 9px 10px; margin: 2px 4px; border-radius: 4px; }}
    QListWidget#Nav::item:hover {{ background: {rgba('#808080', 0.15)}; }}
    QListWidget#Nav::item:selected {{ background: {rgba(acc, 0.22)}; color: palette(text);
        border-right: 3px solid {acc.name()}; }}
    QToolButton#AccordionHeader {{ border: none; font-weight: 600; text-align: right; padding: 6px; }}
    QTableWidget {{ border: 1px solid {rgba('#808080', 0.45)}; border-radius: 4px; }}
    """


def apply(app: QApplication, scheme: str = "system") -> None:
    """يطبّق نمط windows11 والوضع المطلوب والأنماط المشتركة؛ يُستدعى ثانيةً عند تغيّر الإعداد."""
    if "windows11" in [s.lower() for s in QStyleFactory.keys()]:
        app.setStyle("windows11")
    else:
        app.setStyle("Fusion")
    app.styleHints().setColorScheme(_SCHEMES.get(scheme, Qt.ColorScheme.Unknown))
    app.setFont(QFont("Segoe UI Variable Text", 10))
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    app.setStyleSheet(_stylesheet())
