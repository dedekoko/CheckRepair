"""حاوية الأداة: شريط علوي بزرّ العودة إلى الرئيسية وعنوان الأداة، وتحته تبويبات الأداة."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QTabWidget, QVBoxLayout, QWidget

from ..strings import t
from .icons import icon


class ToolPage(QWidget):
    """صفحة أداة بتبويبات؛ `back` يُبثّ عند ضغط «الرئيسية»."""

    back = Signal()

    def __init__(self, title: str, icon_name: str) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.back_btn = QPushButton(t("nav.home"))
        self.back_btn.setIcon(icon("home"))
        self.back_btn.clicked.connect(self.back.emit)
        head = QLabel(title)
        head.setObjectName("PageTitle")
        mark = QLabel()
        mark.setPixmap(icon(icon_name).pixmap(28, 28))
        bar.addWidget(mark)
        bar.addWidget(head)
        bar.addStretch(1)
        bar.addWidget(self.back_btn)
        lay.addLayout(bar)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("ToolTabs")
        lay.addWidget(self.tabs, 1)

    def add_tab(self, widget: QWidget, title: str, icon_name: str = "") -> None:
        """يضيف تبويبًا، بأيقونة ملوّنة إن سُمّيت."""
        if icon_name:
            self.tabs.addTab(widget, icon(icon_name), title)
        else:
            self.tabs.addTab(widget, title)
