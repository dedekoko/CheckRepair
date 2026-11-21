"""فحص ذاكرة الجهاز: الذاكرة الفعلية المتاحة لحظة الفحص.

يستعمل GlobalMemoryStatusEx من kernel32 عبر ctypes، فلا يحتاج PowerShell ولا صلاحيات.
القيمة لقطة زمنية؛ لذلك تُعطى الثقة متوسطة لا مرتفعة. أخطاء الذاكرة الفعلية تأتي من
أحداث WHEA وMemoryDiagnostic عبر محرّك القواعد في events.py.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from .models import Finding

LOW_AVAILABLE_RATIO = 0.10  # أقل من 10% متاحة وقت الفحص = احتمال متوسط


class MEMORYSTATUSEX(ctypes.Structure):
    """البنية التي يملؤها GlobalMemoryStatusEx (انظر وثائق Microsoft)."""

    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def read_memory_status() -> dict[str, int]:
    """يقرأ الذاكرة الفعلية والافتراضية بالبايت. يرمي OSError إن فشلت الدالة.

    المخرجات: قاموس بمفاتيح total_phys وavail_phys وtotal_page وavail_page.
    """
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("فشل GlobalMemoryStatusEx")
    return {
        "total_phys": int(status.ullTotalPhys),
        "avail_phys": int(status.ullAvailPhys),
        "total_page": int(status.ullTotalPageFile),
        "avail_page": int(status.ullAvailPageFile),
    }


def analyze_memory(stats: dict[str, int]) -> tuple[list[Finding], dict[str, object]]:
    """يحلّل لقطة الذاكرة. نقية لتُختبر دون نظام.

    المدخلات: قاموس read_memory_status. المخرجات: (احتمالات، حقائق للعرض).
    الاحتمال يظهر فقط إن كانت الذاكرة المتاحة الفعلية أقل من 10% من الإجمالي.
    """
    total = stats.get("total_phys", 0)
    avail = stats.get("avail_phys", 0)
    gib = 1024 ** 3
    facts: dict[str, object] = {
        "الذاكرة الفعلية": f"{total / gib:.1f} جيجابايت",
        "المتاح لحظة الفحص": f"{avail / gib:.1f} جيجابايت",
    }
    if total <= 0:
        return [], facts
    ratio = avail / total
    if ratio >= LOW_AVAILABLE_RATIO:
        return [], facts
    finding = Finding(
        key="memory-low-available",
        category="memory",
        severity="medium",
        confidence="متوسطة",
        title="الذاكرة المتاحة منخفضة وقت الفحص",
        explanation=(
            "لقطة واحدة فقط، فقد تكون مؤقتة بسبب برنامج ثقيل. تكرارها في أحداث نفاد الموارد "
            "يرفع الثقة."
        ),
        suggestion="أغلق البرامج الثقيلة وأعد الفحص. لم يُغيَّر أي إعداد.",
        evidence=[f"المتاح {avail / total:.0%} من {total / gib:.1f} جيجابايت"],
    )
    return [finding], facts
