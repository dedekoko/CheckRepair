"""نصوص الواجهة والتقارير من `locales/ar.json` بمفاتيح: `t(key, **params)`.

لا نص ظاهر للمستخدم يُكتب في الكود؛ المفتاح المفقود يُعاد كما هو ليظهر الخطأ بدل أن يختفي.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from .fmt import ltr
from .resources import resource_path


_ARABIC = re.compile("[؀-ۿ]")  # نص عربي مختلط يعزل أرقامه بنفسه (مثل المدّة)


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
    # القيم اللاتينية/الرقمية تُعزل اتجاهيًّا كي لا يضطرب ترتيب «27.91 GB» داخل جملة عربية
    safe = {k: (ltr(v) if isinstance(v, str) and re.search(r"[A-Za-z0-9]", v) and not _ARABIC.search(v) else v)
            for k, v in params.items()}
    try:
        return text.format(**safe) if safe else text
    except (KeyError, IndexError):
        return text


def all_keys() -> set[str]:
    """كل مفاتيح الجدول (للاختبارات)."""
    return set(_table())
