"""فحص سلامة cmd.exe وpowershell.exe: الوجود، والحجم، وبصمة SHA-256، وحالة التوقيع الرقمي.

لا توجد قاعدة بيانات بصمات مرجعية دون اتصال، لذلك الفحص يكشف ما يمكن كشفه محليًّا:
ملف مفقود، توقيع غير صالح، أو موقّع من جهة غير Microsoft. أمر sfc يُوصى به للتحقق الكامل
ولا يُنفَّذ هنا لأنه يحتاج صلاحيات مدير ويغيّر الملفات عند الإصلاح.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from typing import Callable

from .models import Finding

# المسارات نسبيةً إلى System32: powershell.exe الافتراضي موجود في مجلد WindowsPowerShell\v1.0
BINARIES = (
    ("cmd.exe", "cmd.exe"),
    ("powershell.exe", r"WindowsPowerShell\v1.0\powershell.exe"),
)
SIGNATURE_SCRIPT = (
    "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
    "$s=Get-AuthenticodeSignature -LiteralPath '{path}';"
    "[pscustomobject]@{{status=[string]$s.Status;signer=[string]$s.SignerCertificate.Subject}}"
    " | ConvertTo-Json -Compress"
)


def sha256_of(path: str) -> str:
    """يحسب SHA-256 للملف بقراءة متدفّقة (لا يحمّل الملف كله في الذاكرة)."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def signature_status(path: str, runner: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict[str, str]:
    """يستعلم حالة التوقيع الرقمي عبر PowerShell ويُرجع {status, signer}.

    المدخلات: مسار الملف ومنفّذ اختياري للاختبار. يُرجع قيمًا فارغة إن تعذّر الاستعلام.
    """
    safe_path = path.replace("'", "''")  # الاقتباس المفرد داخل PowerShell
    proc = runner(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SIGNATURE_SCRIPT.format(path=safe_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    try:
        data = json.loads(proc.stdout.strip() or "{}")
    except json.JSONDecodeError:
        data = {}
    return {"status": str(data.get("status", "")), "signer": str(data.get("signer", ""))}


def collect_binary_info(path: str, runner=subprocess.run) -> dict[str, object]:
    """يجمع حقائق ملف واحد: الوجود والحجم والبصمة وحالة التوقيع.

    المدخلات: مسار الملف. المخرجات: قاموس بالحقائق، والبصمة فارغة إن كان الملف مفقودًا.
    """
    if not os.path.isfile(path):
        return {"path": path, "exists": False, "size": 0, "sha256": "", "status": "", "signer": ""}
    sig = signature_status(path, runner)
    return {
        "path": path,
        "exists": True,
        "size": os.path.getsize(path),
        "sha256": sha256_of(path),
        "status": sig["status"],
        "signer": sig["signer"],
    }


def analyze_binary(info: dict[str, object]) -> list[Finding]:
    """يحوّل حقائق ملف إلى احتمالات. نقية لتُختبر دون نظام.

    قواعد: مفقود = حرج؛ توقيع غير صالح أو غير موقّع = مرتفع؛ موقّع من جهة غير Microsoft = مرتفع.
    ملف سليم لا يُعطي احتمالًا، فيُعدّ الفحص نظيفًا لهذا الملف.
    """
    name = os.path.basename(str(info.get("path", "")))
    if not info.get("exists"):
        return [
            Finding(
                key=f"binary-missing-{name.lower()}",
                category="integrity",
                severity="critical",
                confidence="مرتفعة",
                title=f"{name} مفقود من System32",
                explanation="ملف أساسي للنظام غير موجود في المسار المتوقع، وهذا يفسّر فشل تشغيل cmd أو PowerShell.",
                suggestion="شغّل sfc /scannow من موجّه مدير بعد موافقتك. لم يُنفَّذ شيء.",
                evidence=[str(info.get("path"))],
            )
        ]
    findings: list[Finding] = []
    status = str(info.get("status", ""))
    signer = str(info.get("signer", ""))
    evidence = [f"{info.get('path')} | الحجم {info.get('size')} بايت | SHA-256 {info.get('sha256')}"]
    if status and status != "Valid":
        findings.append(
            Finding(
                key=f"binary-sig-{name.lower()}",
                category="integrity",
                severity="high",
                confidence="متوسطة",
                title=f"التوقيع الرقمي لـ {name} ليس صالحًا ({status})",
                explanation="الملف تغيّر بعد التوقيع أو توقيعه تالف، وهذا يحتاج تحققًا قبل الاعتماد عليه.",
                suggestion="شغّل sfc /scannow بعد موافقتك. لم يُستبدل أي ملف.",
                evidence=evidence + [f"حالة التوقيع: {status}"],
            )
        )
    elif signer and "microsoft" not in signer.lower():
        findings.append(
            Finding(
                key=f"binary-signer-{name.lower()}",
                category="integrity",
                severity="high",
                confidence="مرتفعة",
                title=f"{name} موقّع من جهة غير Microsoft",
                explanation="ملفات ويندوز الأساسية موقّعة من Microsoft. توقيع غيرها يعني أن الملف مستبدل.",
                suggestion="لا تشغّل هذا الملف. راجع مصدره بعد موافقتك.",
                evidence=evidence + [f"الموقّع: {signer}"],
            )
        )
    return findings


def run_integrity_checks(system_root: str, runner=subprocess.run) -> tuple[list[Finding], dict[str, object]]:
    """يفحص الملفات الأساسية في System32 ويُرجع احتمالاتها وحقائقها.

    المدخلات: مجلد ويندوز ومنفّذ اختياري. المخرجات: (الاحتمالات، حقائق للعرض).
    """
    findings: list[Finding] = []
    facts: dict[str, object] = {}
    for name, relative in BINARIES:
        info = collect_binary_info(os.path.join(system_root, "System32", relative), runner)
        findings += analyze_binary(info)
        facts[name] = f"موجود، توقيعه: {info.get('status') or 'غير معروف'}" if info["exists"] else "مفقود"
    return findings, facts
