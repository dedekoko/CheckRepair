"""إعداد مشترك: بيانات التطبيق في مجلد مؤقت لكل اختبار، وQt بلا شاشة."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """يمنع الاختبارات من لمس إعدادات المستخدم الحقيقية أو سجلّاته."""
    monkeypatch.setenv("CHECKREPAIR_HOME", str(tmp_path / "home"))
    from checkrepair.tools.regclean.core import settings as reg_settings
    monkeypatch.setattr(reg_settings, "APP_DIR", str(tmp_path / "regclean"))
    monkeypatch.setattr(reg_settings, "_FILE", str(tmp_path / "regclean" / "settings.json"))
    yield
