"""مكوّنات مشتركة تُعرَّف مرة وتُستعمل في كل الصفحات: إطار القسم والأكورديون ووسم الصفحة."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QLabel, QSizePolicy, QToolButton, QVBoxLayout,
                               QWidget)

from . import theme


class Card(QFrame):
    """إطار قسم بتمايز لوني (الزوايا 8px والحدّ واضح) يتبع الوضع الفاتح والداكن."""

    def __init__(self, tint: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._tint = tint
        self.restyle()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 12, 14, 12)
        self.lay.setSpacing(6)

    def restyle(self) -> None:
        """يعيد تطبيق النمط (عند تغيّر وضع النظام)."""
        self.setStyleSheet(theme.card_style(self._tint))


class Accordion(QFrame):
    """أكورديون مغلق افتراضيًّا، بسهم في بداية عنوانه (يمين الصفحة العربية) يدور عند الفتح."""

    def __init__(self, title: str, body: QWidget, tint: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setStyleSheet(theme.card_style(tint))
        self._header = QToolButton()
        self._header.setObjectName("AccordionHeader")
        self._header.setText(title)
        self._header.setCheckable(True)
        self._header.setChecked(False)
        self._header.setArrowType(Qt.ArrowType.LeftArrow)
        self._header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._header.toggled.connect(self._toggle)
        self._body = body
        self._body.setVisible(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 8)
        lay.addWidget(self._header)
        lay.addWidget(self._body)

    def is_open(self) -> bool:
        """هل الأكورديون مفتوح."""
        return self._header.isChecked()

    def _toggle(self, opened: bool) -> None:
        """يفتح/يغلق ويدوّر السهم."""
        self._body.setVisible(opened)
        self._header.setArrowType(Qt.ArrowType.DownArrow if opened else Qt.ArrowType.LeftArrow)


def page_title(text: str, subtitle: str = "") -> QWidget:
    """ترويسة صفحة: عنوان كبير وسطر شرح خافت."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 6)
    title = QLabel(text)
    title.setObjectName("PageTitle")
    lay.addWidget(title)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("Subtle")
        sub.setWordWrap(True)
        lay.addWidget(sub)
    return box


def wrapped_label(text: str, mono: bool = False) -> QLabel:
    """وسم نصّي يلتفّ، قابل للتحديد بالفأرة (لنسخ الأدلة والأوامر)."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if mono:
        label.setObjectName("Mono")
        label.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    return label
