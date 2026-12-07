"""الإصدار وبصمة البناء. الرقم ثلاثة مقاطع فقط MAJOR.MINOR.PATCH، ويُرفع عند الإصدار لا عند كل بناء.

البصمة هي الـ commit القصير الذي يُعرض مع الرقم، مثل «0.1.0 · 1d27ea7».
"""
from __future__ import annotations

import os
import subprocess

from .i18n import t

VERSION = "0.1.0"


def commit_stamp(repo_dir: str | None = None) -> str:
    """يُرجع الـ commit القصير للمستودع، أو «غير معروف» إن تعذّر.

    المدخلات: مجلد المستودع (افتراضيًّا مجلد المشروع). لا يرمي استثناءً أبدًا.
    """
    cwd = repo_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd, capture_output=True, text=True, timeout=10,
        )
        commit = out.stdout.strip()
        return commit if out.returncode == 0 and commit else t("common.unknown")
    except (OSError, subprocess.SubprocessError):
        return t("common.unknown")


def display_version() -> str:
    """نص الإصدار كما يظهر في التقرير: الرقم مع البصمة."""
    return f"{VERSION} · {commit_stamp()}"
