"""إصدار أداة فحص أخطاء النظام = إصدار البرنامج كله (ثلاثة مقاطع، بلا بصمة ولا حروف)."""
from __future__ import annotations

from ... import version

VERSION = version.base_version()


def display_version() -> str:
    """نص الإصدار كما يظهر في التقرير: `X.Y.Z` فقط."""
    return version.version_string()
