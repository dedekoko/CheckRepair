"""رقم الإصدار (من `version.json`) وبصمة الـ commit التي يختمها `build.py` في `_version.py`.

الرقم ثلاثة مقاطع فقط MAJOR.MINOR.PATCH؛ وكل بناء يُميَّز ببصمة الـ commit لا برقم رابع.
"""
from __future__ import annotations

import json

from .resources import resource_path


def base_version() -> str:
    """`MAJOR.MINOR.PATCH` من version.json."""
    data = json.loads(resource_path("version.json").read_text(encoding="utf-8"))
    return f"{data['major']}.{data['minor']}.{data['patch']}"


def commit() -> str:
    """بصمة الـ commit المختومة وقت البناء، أو `dev` حين يعمل من المصدر دون بناء."""
    try:
        from . import _version  # يولّده build.py
        return _version.__commit__
    except (ImportError, AttributeError):
        return "dev"


def version_string() -> str:
    """النص المعروض في الواجهة: `1.0.0 · ba9f018`."""
    return f"{base_version()} · {commit()}"
