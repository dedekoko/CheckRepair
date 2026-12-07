"""تنفيذ إغلاق ما اختاره المستخدم من مرشّحي الاسترجاع.

الإغلاق **لطيف دائمًا**: برنامج عادي يُرسَل إليه طلب إغلاق نوافذه (`taskkill` بلا `/F`) فيسأل عن حفظ
عمله إن لزم، ولا نُنهيه قسرًا. والآلة الافتراضية WSL تُوقَف بـ `wsl --shutdown`. لا يُغلق البرنامج نفسه
ولا عملية نظام. كل ما يُشغَّل يمرّ عبر `runner` يُحقن في الاختبار فلا يلمس الاختبار النظام.
"""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable

from .recover import SYSTEM_NAMES, Candidate

Runner = Callable[[list[str]], int]
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


@dataclass
class ActionResult:
    """نتيجة محاولة إغلاق مرشّح: الاسم، هل قُبل الطلب، وسبب الرفض إن رُفض (مفتاح نص)."""

    name: str
    ok: bool
    reason: str = ""


def default_runner(cmd: list[str]) -> int:
    """يشغّل أمرًا بلا نافذة ولا shell ويعيد رمز الخروج (-1 إن لم يوجد الأمر)."""
    try:
        return subprocess.run(cmd, capture_output=True, timeout=30,
                              creationflags=_NO_WINDOW if sys.platform == "win32" else 0).returncode
    except (OSError, subprocess.SubprocessError):
        return -1


def _own_names() -> set[str]:
    """أسماء عملية هذا البرنامج (exe أو python) كي لا يغلق نفسه."""
    return {os.path.basename(sys.executable).lower(), "checkrepair.exe"}


def can_close(c: Candidate) -> str:
    """يعيد «» إن أمكن إغلاق المرشّح، وإلا مفتاح سبب الرفض."""
    key = c.name.lower()
    if key in SYSTEM_NAMES:
        return "action.reason.system"
    if key in _own_names() or key.startswith("checkrepair"):
        return "action.reason.self"
    if c.kind == "vm" and key != "vmmemwsl":
        return "action.reason.vm_other"
    return ""


def close_candidate(c: Candidate, runner: Runner = default_runner) -> ActionResult:
    """يطلب إغلاق مرشّح واحد. ينجح الطلب برمز خروج 0؛ لا يعني ذلك أن الذاكرة عادت (تُقاس بعدها)."""
    reason = can_close(c)
    if reason:
        return ActionResult(c.name, False, reason)
    cmd = ["wsl.exe", "--shutdown"] if c.kind == "vm" else ["taskkill", "/IM", c.name]
    code = runner(cmd)
    return ActionResult(c.name, code == 0, "" if code == 0 else "action.reason.failed")


def close_many(cands: list[Candidate], runner: Runner = default_runner) -> list[ActionResult]:
    """يغلق المرشّحين المختارين بالترتيب ويعيد نتيجة كل منهم."""
    return [close_candidate(c, runner) for c in cands]
