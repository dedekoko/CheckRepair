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
TINT_CAUTION = "#B8860B"  # أصفر داكن مقروء على الفاتح والداكن
# لون شريط الأهمية: أحمر مهم، برتقالي متوسط، أصفر منخفض نسبيًّا، أخضر يمكن إغلاقه، أزرق غير معروف
LEVEL_COLOR = {"active": TINT_HIGH, "open": TINT_WARN, "stale": TINT_CAUTION,
               "background": TINT_OK, "unknown": TINT_INFO}
SEVERITY_TINT = {"high": TINT_HIGH, "medium": TINT_WARN, "info": TINT_INFO}
_TINTS = (TINT_INFO, TINT_WARN, TINT_HIGH, TINT_OK)

# التلميح الأحمر (شكل المشروع) وزرّ الخطر: خلفية، حدّ، تحويم، ضغط.
RED_BG = "#C42B1C"
RED_BORDER = "#8E1F14"
RED_HOVER = "#A52315"
RED_PRESSED = "#8E1F14"

# الخط: Segoe UI للعربية (Segoe UI Variable لا يدعم العربية). الأحجام بالنقطة تقابل سلّم Fluent
# بالبكسل (px × 0.75): Caption 12px=9pt، Body 14px=10.5pt، Body Large 18px=13.5pt، Title 28px=21pt.
FONT_FAMILY = "Segoe UI"
PT_CAPTION = 9
PT_BODY = 10.5
PT_BODY_LARGE = 13.5
PT_TITLE = 21


def is_dark() -> bool:
    """هل الوضع الفعلي داكن."""
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def rgba(color: str | QColor, alpha: float) -> str:
    """لون CSS بشفافية من لون hex."""
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha:.2f})"


def apply_tint(widget, tint: str) -> None:
    """يضبط لون تمايز إطار قسم (Card/Accordion): النمط نفسه من ورقة النمط العامة فيتبع الوضعين."""
    widget.setProperty("tint", tint)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


def _card_rules(dark: bool) -> str:
    """قواعد إطار القسم لكل لون تمايز (الزوايا 8px، حدّ 1px واضح)."""
    return "\n".join(
        f'    QFrame#Card[tint="{tint}"] {{ background: {rgba(tint, 0.10 if dark else 0.07)};'
        f' border: 1px solid {rgba(tint, 0.55)}; border-radius: 8px; }}'
        for tint in _TINTS)


def _level_rules() -> str:
    """قواعد شريط الأهمية الملوّن لكل مستوى (عرض ثابت وزوايا مستديرة)."""
    return "\n".join(f'    QFrame#LevelBar[level="{k}"] {{ background: {v}; border-radius: 3px; }}'
                     for k, v in LEVEL_COLOR.items())


def _stylesheet() -> str:
    acc = QApplication.palette().color(QPalette.ColorRole.Accent)
    dark = is_dark()
    text2 = "#C5C5C5" if dark else "#5D5D5D"
    acc_text = "#000000" if dark else "#FFFFFF"
    hover = acc.lighter(112).name() if dark else acc.darker(110).name()
    pressed = acc.lighter(125).name() if dark else acc.darker(125).name()
    return f"""
    QToolTip {{ background: {RED_BG}; color: #FFFFFF; border: 1px solid {RED_BORDER};
        border-radius: 4px; padding: 4px 8px; font-size: {PT_CAPTION}pt; }}
{_card_rules(dark)}
{_level_rules()}
    QLabel#PageTitle {{ font-size: {PT_TITLE}pt; font-weight: 600; }}
    QLabel#Subtle {{ color: {text2}; }}
    QLabel#CardTitle {{ font-size: {PT_BODY_LARGE}pt; font-weight: 600; }}
    QLabel#Mono {{ font-family: Consolas; }}
    QPushButton#Accent {{ background: {acc.name()}; color: {acc_text};
        border: 1px solid {acc.darker(115).name()}; border-radius: 4px; padding: 4px 16px;
        font-weight: 600; min-height: 22px; }}
    QPushButton#Accent:hover {{ background: {hover}; }}
    QPushButton#Accent:pressed {{ background: {pressed}; }}
    QPushButton#Accent:focus {{ border: 1px solid palette(text); }}
    QPushButton#Accent:disabled {{ background: {rgba(acc, 0.35)}; color: {rgba(acc_text, 0.6)}; }}
    QPushButton#Danger {{ background: {RED_BG}; color: #FFFFFF; border: 1px solid {RED_BORDER};
        border-radius: 4px; padding: 4px 16px; font-weight: 600; min-height: 22px; }}
    QPushButton#Danger:hover {{ background: {RED_HOVER}; }}
    QPushButton#Danger:pressed {{ background: {RED_PRESSED}; }}
    QPushButton#Danger:focus {{ border: 1px solid palette(text); }}
    QPushButton#Danger:disabled {{ background: {rgba(RED_BG, 0.35)}; color: {rgba('#FFFFFF', 0.6)}; }}
    QListWidget#Nav {{ background: transparent; border: none; outline: 0; font-size: {PT_BODY}pt; }}
    QListWidget#Nav::item {{ padding: 8px 12px; margin: 2px 4px; border-radius: 4px; }}
    QListWidget#Nav::item:hover {{ background: {rgba('#808080', 0.15)}; }}
    QListWidget#Nav::item:selected {{ background: {rgba(acc, 0.22)}; color: palette(text);
        border-right: 3px solid {acc.name()}; }}
    QPushButton#AccordionHeader {{ border: 1px solid transparent; border-radius: 4px;
        font-weight: 600; text-align: left; padding: 8px; }}
    QPushButton#AccordionHeader:hover {{ background: {rgba('#808080', 0.15)}; }}
    QPushButton#AccordionHeader:pressed {{ background: {rgba('#808080', 0.25)}; }}
    QPushButton#AccordionHeader:focus {{ border: 1px solid {acc.name()}; }}
    QTableWidget {{ border: 1px solid {rgba('#808080', 0.45)}; border-radius: 4px; }}
    QTabWidget#ToolTabs::pane {{ border: 1px solid {rgba('#808080', 0.45)}; border-radius: 8px; top: -1px; }}
    QTabWidget#ToolTabs QTabBar::tab {{ padding: 8px 16px; margin: 0 2px; border: 1px solid transparent;
        border-top-left-radius: 4px; border-top-right-radius: 4px; }}
    QTabWidget#ToolTabs QTabBar::tab:hover {{ background: {rgba('#808080', 0.15)}; }}
    QTabWidget#ToolTabs QTabBar::tab:selected {{ background: {rgba(acc, 0.18)};
        border-bottom: 3px solid {acc.name()}; font-weight: 600; }}
    """


def apply(app: QApplication, scheme: str = "system") -> None:
    """يطبّق نمط windows11 والوضع المطلوب والأنماط المشتركة؛ يُستدعى ثانيةً عند تغيّر الإعداد."""
    if "windows11" in [s.lower() for s in QStyleFactory.keys()]:
        app.setStyle("windows11")
    else:
        app.setStyle("Fusion")
    app.styleHints().setColorScheme(_SCHEMES.get(scheme, Qt.ColorScheme.Unknown))
    font = QFont(FONT_FAMILY)
    font.setPointSizeF(PT_BODY)
    app.setFont(font)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    app.setStyleSheet(_stylesheet())
