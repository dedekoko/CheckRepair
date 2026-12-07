"""الصفحة الرئيسية: ثلاث بطاقات أدوات، لكلٍّ عنوان ووصف وثلاث نقاط وسطر حالة وزرّ فتح."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..strings import t
from . import theme
from .icons import icon
from .widgets import Card, page_title

# (معرّف الأداة، اسم الأيقونة، لون التمايز)
TOOLS = [
    ("memory", "memory", theme.TINT_INFO),
    ("syscheck", "syscheck", theme.TINT_OK),
    ("regclean", "regclean", theme.TINT_WARN),
]


class HomePage(QWidget):
    """يبثّ `open_tool(id)` عند اختيار أداة."""

    open_tool = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(page_title(t("home.title"), t("home.lead")))
        grid = QGridLayout()
        self.buttons: dict[str, QPushButton] = {}
        self.status: dict[str, QLabel] = {}
        for col, (tool, icon_name, tint) in enumerate(TOOLS):
            card = Card(tint)
            top = QHBoxLayout()
            mark = QLabel()
            mark.setPixmap(icon(icon_name).pixmap(40, 40))
            title = QLabel(t(f"tool.{tool}.title"))
            title.setObjectName("CardTitle")
            top.addWidget(mark)
            top.addWidget(title, 1)
            card.lay.addLayout(top)
            desc = QLabel(t(f"tool.{tool}.desc"))
            desc.setWordWrap(True)
            card.lay.addWidget(desc)
            for n in (1, 2, 3):
                bullet = QLabel("• " + t(f"tool.{tool}.b{n}"))
                bullet.setWordWrap(True)
                card.lay.addWidget(bullet)
            state = QLabel(t(f"tool.{tool}.status_none"))
            state.setObjectName("Subtle")
            state.setWordWrap(True)
            self.status[tool] = state
            card.lay.addStretch(1)
            card.lay.addWidget(state)
            btn = QPushButton(t("home.open"))
            btn.setObjectName("Accent")
            btn.clicked.connect(lambda _=False, tl=tool: self.open_tool.emit(tl))
            self.buttons[tool] = btn
            card.lay.addWidget(btn)
            grid.addWidget(card, 0, col)
        lay.addLayout(grid)
        lay.addStretch(1)

    def set_status(self, tool: str, text: str) -> None:
        """يحدّث سطر حالة بطاقة الأداة (آخر نتيجة في هذه الجلسة)."""
        self.status[tool].setText(text)
