"""مكوّنات مشتركة تُعرَّف مرة وتُستعمل في كل الصفحات: إطار القسم والأكورديون ووسم الصفحة."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from . import theme


class Card(QFrame):
    """إطار قسم بتمايز لوني (الزوايا 8px والحدّ واضح) يتبع الوضع الفاتح والداكن."""

    def __init__(self, tint: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.set_tint(tint)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 12, 16, 12)
        self.lay.setSpacing(8)

    def set_tint(self, tint: str) -> None:
        """يغيّر لون التمايز (النمط من ورقة النمط العامة، فيتبع الوضعين دون إعادة تطبيق)."""
        theme.apply_tint(self, tint)


class LevelBar(QFrame):
    """شريط عمودي ملوّن بجانب بند يدلّ على أهميته؛ لونه من `theme.LEVEL_COLOR` عبر ورقة النمط."""

    def __init__(self, level: str, tip: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("LevelBar")
        self.setFixedWidth(6)
        self.setProperty("level", level)
        self.setToolTip(tip)


class Accordion(QFrame):
    """أكورديون مغلق افتراضيًّا، بسهم في بداية عنوانه (يمين الصفحة العربية) يدور عند الفتح."""

    def __init__(self, title: str, body: QWidget, tint: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        theme.apply_tint(self, tint)
        self._header = QPushButton()
        self._header.setObjectName("AccordionHeader")
        self._title = title
        self._header.setText(self._label(False))
        self._header.setCheckable(True)
        self._header.setChecked(False)
        self._header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._header.toggled.connect(self._toggle)
        self._body = body
        self._body.setVisible(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 4, 12, 8)
        lay.addWidget(self._header)
        lay.addWidget(self._body)

    def _label(self, opened: bool) -> str:
        """عنوان الرأس بسهم في بدايته (يمين الصفحة العربية): ◂ مغلق، ▾ مفتوح."""
        return f"{'▾' if opened else '◂'}  {self._title}"

    def is_open(self) -> bool:
        """هل الأكورديون مفتوح."""
        return self._header.isChecked()

    def _toggle(self, opened: bool) -> None:
        """يفتح/يغلق ويدوّر السهم."""
        self._body.setVisible(opened)
        self._header.setText(self._label(opened))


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
