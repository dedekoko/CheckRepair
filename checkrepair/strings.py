"""نصوص الواجهة والتقارير من `locales/ar.json` بمفاتيح: `t(key, **params)`.

لا نص ظاهر للمستخدم يُكتب في الكود؛ المفتاح المفقود يُعاد كما هو ليظهر الخطأ بدل أن يختفي.
"""
from __future__ import annotations

import json
from functools import lru_cache

from .resources import resource_path


@lru_cache(maxsize=1)
def _table() -> dict[str, str]:
    """يحمّل جدول النصوص مرة واحدة."""
    path = resource_path("locales/ar.json")
    return json.loads(path.read_text(encoding="utf-8"))


def t(key: str, **params: object) -> str:
    """نص المفتاح مع استبدال `{الاسم}` بالمعاملات. يعيد المفتاح نفسه إن لم يوجد."""
    text = _table().get(key)
    if text is None:
        return key
    try:
        return text.format(**params) if params else text
    except (KeyError, IndexError):
        return text


def all_keys() -> set[str]:
    """كل مفاتيح الجدول (للاختبارات)."""
    return set(_table())
