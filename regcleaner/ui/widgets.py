"""Shared building blocks used by every page, so all pages look the same."""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from . import icons, theme


class Card(QFrame):
    """Framed section with a coloured tint, an icon + title header and a body.

    Args:
        title: Header text.
        icon_name: Name from ``icons``.
        tint: Hex colour giving the card its border and light background.
        subtitle: Optional grey line under the title.

    Add content to ``card.body`` (a ``QVBoxLayout``).
    """

    _all: list["Card"] = []

    def __init__(self, title: str, icon_name: str, tint: str, subtitle: str = "",
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.tint = tint
        Card._all.append(self)
        self.refresh_style()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(8)
        head = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon_name, 22))
        head.addWidget(ic)
        t = QLabel(title)
        t.setObjectName("CardTitle")
        head.addWidget(t)
        head.addStretch()
        self.head = head  # pages may append header widgets
        outer.addLayout(head)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("Subtle")
            s.setWordWrap(True)
            outer.addWidget(s)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        outer.addLayout(self.body)

    def refresh_style(self) -> None:
        """Re-apply the tint (after a light/dark switch)."""
        self.setStyleSheet(theme.card_style(self.tint))

    @classmethod
    def refresh_all(cls) -> None:
        """Re-style every live card."""
        for c in list(cls._all):
            try:
                c.refresh_style()
            except RuntimeError:  # deleted C++ object
                cls._all.remove(c)


def button(text: str, icon_name: str = "", tip: str = "", accent: bool = False) -> QPushButton:
    """Standard button with a coloured icon and a (red) tooltip.

    ``accent=True`` gives the filled system-accent primary button.
    """
    b = QPushButton(text)
    if icon_name:
        b.setIcon(icons.icon(icon_name))
        b.setIconSize(QSize(18, 18))
    if tip:
        b.setToolTip(tip)
    if accent:
        b.setObjectName("Accent")
    return b


def page_header(title: str, subtitle: str) -> QWidget:
    """Large page title with a grey description below it."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 4)
    t = QLabel(title)
    t.setObjectName("PageTitle")
    s = QLabel(subtitle)
    s.setObjectName("Subtle")
    s.setWordWrap(True)
    lay.addWidget(t)
    lay.addWidget(s)
    return w
