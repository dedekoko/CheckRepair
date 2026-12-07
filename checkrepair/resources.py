"""مسارات الموارد المرافقة للبرنامج (النصوص، الأيقونات، الافتراضيات).

تعمل من الشجرة المصدرية ومن ملف PyInstaller التنفيذي (مجلد `_MEIPASS`).
"""
from __future__ import annotations

import sys
from pathlib import Path


def root_dir() -> Path:
    """جذر الموارد: مجلد الحزمة المفكوكة عند التجميد، وإلا جذر المشروع."""
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen)
    return Path(__file__).resolve().parent.parent


def resource_path(relative: str) -> Path:
    """المسار المطلق لمورد نسبةً إلى جذر الموارد.

    المدخلات: مسار نسبي مثل `locales/ar.json`. المخرجات: `Path` (قد لا يكون موجودًا).
    """
    return root_dir() / relative
