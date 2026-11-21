"""نصوص الواجهة: تحميل ملف اللغة مرة واحدة وإرجاع النص بمفتاحه.

ملف المصدر pcheck/locales/ar.json (كائن مسطّح بمفاتيح منقّطة). لإضافة لغة ضع ملفًا
بجانبه باسم <لغة>.json وعيّن المتغيّر البيئي PCHECK_LANG؛ ولا تغيير في الكود.
"""
from __future__ import annotations

import json
import logging
import os
import re

SOURCE_LANG = "ar"
_LOCALES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locales")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_log = logging.getLogger(__name__)
_strings: dict[str, str] | None = None


def _load() -> dict[str, str]:
    """يحمّل ملف اللغة المختارة مرة واحدة (والعربية احتياطًا إن غاب الملف)."""
    global _strings
    if _strings is None:
        lang = os.environ.get("PCHECK_LANG", SOURCE_LANG)
        path = os.path.join(_LOCALES_DIR, f"{lang}.json")
        if not os.path.isfile(path):
            _log.warning("ملف اللغة غير موجود: %s، يُستعمل %s", path, SOURCE_LANG)
            path = os.path.join(_LOCALES_DIR, f"{SOURCE_LANG}.json")
        with open(path, encoding="utf-8") as handle:
            _strings = json.load(handle)
    return _strings


def t(key: str, **params: object) -> str:
    """يعيد نص المفتاح بعد تعويض {name} بقيم params.

    إن غاب المفتاح أعاد المفتاح نفسه وسجّل تحذيرًا؛ وإن غاب متغيّر تُرك كما هو.
    """
    text = _load().get(key)
    if text is None:
        _log.warning("مفتاح نص مفقود: %s", key)
        return key
    return _PLACEHOLDER.sub(lambda m: str(params.get(m.group(1), m.group(0))), text)
