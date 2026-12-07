"""سجلّ الأيقونات الملوّنة: `icon(name)` من `icons/icons.json`. لا SVG مبعثر في الكود، ولكلٍّ لونه."""
from __future__ import annotations

import json
from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..resources import resource_path

_SIZE = 64


@lru_cache(maxsize=1)
def _registry() -> dict[str, dict[str, str]]:
    """يحمّل السجلّ مرة واحدة."""
    return json.loads(resource_path("icons/icons.json").read_text(encoding="utf-8"))


def names() -> set[str]:
    """أسماء الأيقونات المسجَّلة (للاختبارات)."""
    return set(_registry())


@lru_cache(maxsize=64)
def icon(name: str) -> QIcon:
    """أيقونة ملوّنة باسمها؛ اسم مجهول يعيد أيقونة فارغة بدل استثناء."""
    entry = _registry().get(name)
    if entry is None:
        return QIcon()
    svg = entry["svg"].replace("{c}", entry["color"])
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    image = QImage(_SIZE, _SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    return QIcon(QPixmap.fromImage(image))
