"""نصوص أداة فحص أخطاء النظام: تفويض إلى جدول النصوص الموحَّد بمقدّمة `sc.`.

كل مفتاح في هذه الحزمة يُكتب بلا المقدّمة (`t("fix.action_done")`) ويُقرأ من `locales/ar.json` الرئيسي
بمفتاح `sc.fix.action_done`، فلا جدول نصوص ثانٍ.
"""
from __future__ import annotations

from ...strings import t as _t


def t(key: str, **params: object) -> str:
    """نص المفتاح من الجدول الموحَّد (مقدّمة `sc.`)، مع عزل القيم اللاتينية اتجاهيًّا."""
    return _t("sc." + key, **params)
