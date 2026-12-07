"""السجلّ المنظّم، والتقاط الانهيارات، وتقرير المشكلة القابل للّصق (بلا مسارات المستخدم)."""
from __future__ import annotations

import getpass
import logging
import os
import platform
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .settings import app_dir

LOGGER_NAME = "checkrepair"
_MAX_BYTES = 512 * 1024
_BACKUPS = 3


def log_dir() -> Path:
    """مجلد السجلّات ضمن بيانات التطبيق."""
    return app_dir() / "logs"


def log_file() -> Path:
    """ملف السجلّ الحالي."""
    return log_dir() / "checkrepair.log"


def setup_logging() -> logging.Logger:
    """يهيّئ سجلًّا دوّارًا (512KB × 4) ويلتقط الاستثناءات غير المعالجة. آمن للاستدعاء مرتين."""
    logger = logging.getLogger(LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    try:
        log_dir().mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log_file(), maxBytes=_MAX_BYTES, backupCount=_BACKUPS,
                                      encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    except OSError:
        logger.addHandler(logging.NullHandler())  # لا نعطّل البرنامج لعجز عن الكتابة

    def _hook(exc_type, exc, tb):
        logger.error("استثناء غير معالَج\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = _hook
    return logger


def redact(text: str) -> str:
    """يحذف مسار مجلد المستخدم واسمه من نص التقرير قبل مشاركته."""
    out = text
    home = str(Path.home())
    for variant in {home, home.replace("\\", "/")}:
        if variant:
            out = out.replace(variant, "%USERPROFILE%")
    try:
        user = getpass.getuser()
    except Exception:
        user = os.environ.get("USERNAME", "")
    if user and len(user) > 2:
        out = out.replace(user, "<user>")
    return out


def tail_log(lines: int = 80) -> str:
    """آخر أسطر السجلّ (فارغ إن لم يوجد)."""
    try:
        content = log_file().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(content[-lines:])


def problem_report(version: str, extra: str = "") -> str:
    """تقرير مشكلة: الإصدار والنظام و`extra` (لقطة/تقرير) وآخر السجلّ، منقّى من المسارات."""
    parts = [
        f"CheckRepair {version}",
        f"Windows: {platform.platform()}",
        f"Python: {platform.python_version()}",
        "",
        extra.strip(),
        "",
        "--- log ---",
        tail_log(),
    ]
    return redact("\n".join(parts).strip() + "\n")
