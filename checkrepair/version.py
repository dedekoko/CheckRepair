"""رقم الإصدار من `version.json`: ثلاثة مقاطع فقط MAJOR.MINOR.PATCH، بلا حروف ولا بصمة.

أي تعديل يُحسب في المقطع الثالث (يرفعه `build.py` مع كل بناء).
"""
from __future__ import annotations

import json

from .resources import resource_path


def base_version() -> str:
    """`MAJOR.MINOR.PATCH` من version.json."""
    data = json.loads(resource_path("version.json").read_text(encoding="utf-8"))
    return f"{data['major']}.{data['minor']}.{data['patch']}"


def version_string() -> str:
    """النص المعروض في الواجهة والتقارير: `1.0.0` فقط."""
    return base_version()
