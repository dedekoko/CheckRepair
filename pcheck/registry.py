"""فحص مواضع الحقن الشائعة في السجلّ: AppInit_DLLs، وIFEO، وPATH، ومفاتيح التشغيل التلقائي.

القراءة تتم عبر winreg (مكتبة ويندوز القياسية) للقراءة فقط؛ لا يكتب هذا الوحدة أي قيمة.
الدوال التي تُحلّل القيم (analyze_*) نقية لتُختبر بلا سجلّ حقيقي.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .models import Finding

try:  # winreg متاحة على ويندوز فقط؛ الاختبارات النقية لا تحتاجها
    import winreg
except ImportError:  # pragma: no cover - على غير ويندوز
    winreg = None

WINDOWS_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows"
IFEO_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options"
RUN_KEYS = (
    (r"HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
    (r"HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce"),
    (r"HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"),
    (r"HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce"),
)
PROTECTED_EXES = ("cmd.exe", "powershell.exe")  # البرامج الحسّاسة التي يُتوقّع أن لا تُعاد توجيهها
SUSPICIOUS_DIR_MARKERS = ("\\temp\\", "\\appdata\\local\\temp", "\\downloads\\")


@dataclass(frozen=True)
class RegistryValue:
    """قيمة واحدة مقروءة من السجلّ: المسار والاسم والقيمة كنص."""

    hive: str
    key: str
    name: str
    data: str


# ---------- القراءة من السجلّ (تعتمد على ويندوز) ----------

def read_key_values(hive_name: str, key_path: str) -> list[RegistryValue]:
    """يقرأ كل القيم المباشرة لمفتاح، ويُرجع قائمة فارغة إن لم يوجد المفتاح.

    المدخلات: اسم الخلية (HKLM أو HKCU) والمسار. يُعيد القراءة فقط.
    """
    if winreg is None:
        return []
    hive = winreg.HKEY_LOCAL_MACHINE if hive_name == "HKLM" else winreg.HKEY_CURRENT_USER
    values: list[RegistryValue] = []
    try:
        with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ) as key:
            index = 0
            while True:
                try:
                    name, data, _ = winreg.EnumValue(key, index)
                except OSError:
                    break
                values.append(RegistryValue(hive_name, key_path, name, str(data)))
                index += 1
    except OSError:
        return []
    return values


def list_subkeys(hive_name: str, key_path: str) -> list[str]:
    """يُرجع أسماء المفاتيح الفرعية المباشرة، أو قائمة فارغة إن تعذّرت القراءة."""
    if winreg is None:
        return []
    hive = winreg.HKEY_LOCAL_MACHINE if hive_name == "HKLM" else winreg.HKEY_CURRENT_USER
    names: list[str] = []
    try:
        with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ) as key:
            index = 0
            while True:
                try:
                    names.append(winreg.EnumKey(key, index))
                except OSError:
                    break
                index += 1
    except OSError:
        return []
    return names


def read_path_values() -> dict[str, str]:
    """يقرأ PATH من النطاقين (النظام والمستخدم) ويُرجع القيم الخام للتحليل."""
    return {
        "النظام": next((v.data for v in read_key_values("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") if v.name.lower() == "path"), ""),
        "المستخدم": next((v.data for v in read_key_values("HKCU", r"Environment") if v.name.lower() == "path"), ""),
    }


# ---------- التحليل (نقي) ----------

def analyze_appinit(load_flag: str, dll_list: str, file_exists=os.path.exists) -> list[Finding]:
    """يحلّل AppInit_DLLs: كل DLL محمّل في كل عملية يحتاج تدقيقًا.

    المدخلات: قيمة LoadAppInit_DLLs، وقيمة AppInit_DLLs، ودالة فحص وجود الملف للاختبار.
    يعطي احتمالًا عند تفعيل التحميل مع وجود DLL، ويرفع الخطورة إن كان الملف مفقودًا.
    """
    dlls = [d.strip().strip('"') for d in re.split(r"[ ,;]+", dll_list or "") if d.strip()]
    if str(load_flag).strip() not in ("1", "0x1") or not dlls:
        return []
    evidence = [f"DLL محمّل: {d}" + ("" if file_exists(d) else " (الملف غير موجود)") for d in dlls]
    missing = any(not file_exists(d) for d in dlls)
    return [
        Finding(
            key="appinit-dlls",
            category="registry",
            severity="high" if missing else "medium",
            confidence="مرتفعة",
            title="AppInit_DLLs مفعّل ويحمّل مكتبات في كل عملية",
            explanation=(
                "هذا المفتاح يجعل ويندوز يحمّل المكتبات المذكورة في كل برنامج تقريبًا. "
                "فشل تحميل مكتبة هنا يسبب أخطاء مثل 0xc0000142 في cmd وPowerShell."
                + (" وبعض الملفات المذكورة مفقود." if missing else "")
            ),
            suggestion="راجع كل DLL وناشره وجهته. لا تُعدّل المفتاح إلا بعد موافقتك وأخذ نسخة احتياطية.",
            evidence=evidence,
            fix_data={"hive": "HKLM", "key": WINDOWS_KEY},
        )
    ]


def analyze_ifeo(entries: list[tuple[str, str]]) -> list[Finding]:
    """يحلّل مفاتيح IFEO: وجود Debugger على ملف تنفيذي يعيد توجيه تشغيله.

    المدخلات: أزواج (اسم الملف التنفيذي، قيمة Debugger). المخرجات: احتمال لكل توجيه.
    التوجيه على cmd.exe أو powershell.exe يُعدّ مرتفع الخطورة لأنه يغيّر برنامجًا أساسيًّا.
    """
    findings: list[Finding] = []
    for exe_name, debugger in entries:
        if not debugger.strip():
            continue
        protected = exe_name.lower() in PROTECTED_EXES
        findings.append(
            Finding(
                key=f"ifeo-{exe_name.lower()}",
                category="registry",
                severity="critical" if protected else "medium",
                confidence="مرتفعة",
                title=f"توجيه تشغيل مفعّل على {exe_name} (IFEO Debugger)",
                explanation=(
                    "مفتاح Image File Execution Options يعيد توجيه تشغيل هذا الملف إلى برنامج آخر. "
                    "قد يكون مشروعًا (مطوّر) أو أثرًا لبرنامج خبيث."
                    + (" الملف محمي وتوجيهه غير طبيعي." if protected else "")
                ),
                suggestion="تحقّق من البرنامج المذكور في Debugger. لن يُحذف شيء إلا بموافقتك.",
                evidence=[f"{exe_name} ← {debugger.strip()}"],
                fix_data={"hive": "HKLM", "key": f"{IFEO_KEY}\\{exe_name}", "value": "Debugger"},
            )
        )
    return findings


def analyze_path(
    system_path: str,
    user_path: str,
    system_root: str,
    dir_exists=os.path.isdir,
    file_in_dir=lambda d, f: os.path.isfile(os.path.join(d, f)),
) -> list[Finding]:
    """يحلّل PATH: هل System32 موجود؟ وهل يسبقه مجلد يحوي cmd.exe أو powershell.exe؟

    المدخلات: PATH النظام والمستخدم، ومسار ويندوز، ودوال فحص للاختبار.
    الخطر الحقيقي هو مجلد قبل System32 يحوي نسخة من cmd أو powershell، فيُشغَّل بدلها.
    """
    findings: list[Finding] = []
    sys32 = os.path.join(system_root, "System32").lower()
    combined = [("النظام", p) for p in system_path.split(";") if p.strip()]
    combined += [("المستخدم", p) for p in user_path.split(";") if p.strip()]
    if not any(os.path.normcase(p.strip()).lower() == sys32 for _, p in combined):
        findings.append(
            Finding(
                key="path-no-system32",
                category="registry",
                severity="high",
                confidence="مرتفعة",
                title="مجلد System32 غير موجود في PATH",
                explanation="بدونه قد لا تُعثر الأوامر الأساسية مثل cmd وPowerShell على ملفاتها.",
                suggestion="أعد PATH الافتراضي من إعدادات ويندوز بعد موافقتك، ولا تعدّله يدويًّا دون نسخة.",
                evidence=["لم يُعثر على System32 في أيّ من النطاقين"],
            )
        )
    for scope, raw in combined:
        entry = os.path.expandvars(raw.strip().strip('"'))
        low = entry.lower()
        if any(marker in low + "\\" for marker in SUSPICIOUS_DIR_MARKERS):
            findings.append(
                Finding(
                    key=f"path-temp-{low}",
                    category="registry",
                    severity="medium",
                    confidence="متوسطة",
                    title="مجلد في PATH داخل مجلد مؤقت أو تنزيلات",
                    explanation="المجلدات المؤقتة وقابلة الكتابة تُستغل لوضع ملفات تنفيذية منتحلة.",
                    suggestion="راجع محتوى المجلد وأزِله من PATH إن لم تعرف سببه، بعد موافقتك.",
                    evidence=[f"{scope}: {entry}"],
                    # الإدخال الخام كما في السجلّ (قبل توسيع المتغيّرات) ليُحذف هو بعينه
                    fix_data={"scope": "system" if scope == "النظام" else "user", "entry": raw.strip()},
                )
            )
        if os.path.normcase(entry).lower() == sys32:
            break  # ما بعد System32 لا يؤثر على cmd وPowerShell
        if dir_exists(entry):
            for exe in PROTECTED_EXES:
                if file_in_dir(entry, exe):
                    findings.append(
                        Finding(
                            key=f"path-shadow-{exe}-{low}",
                            category="registry",
                            severity="critical",
                            confidence="مرتفعة",
                            title=f"نسخة من {exe} تسبق System32 في PATH",
                            explanation="أي تشغيل لـ" + f" {exe} بالاسم المجرد يصل إلى هذه النسخة أولًا.",
                            suggestion="تحقّق من هوية الملف (التوقيع والحجم) ومن سبب وجوده. لم يُحذف شيء.",
                            evidence=[f"{scope}: {os.path.join(entry, exe)}"],
                        )
                    )
    return findings


def analyze_run_entries(entries: list[RegistryValue], file_exists=os.path.exists) -> list[Finding]:
    """يحلّل مفاتيح التشغيل التلقائي: أمر يشير إلى ملف غير موجود أو داخل مجلد مؤقت.

    المدخلات: قيم Run وRunOnce من النطاقات. المخرجات: احتمال متوسط لكل مدخل مريب.
    """
    findings: list[Finding] = []
    for value in entries:
        target = _extract_exe(value.data)
        if not target:
            continue
        expanded = os.path.expandvars(target)
        missing = not file_exists(expanded)
        suspicious_dir = any(m in expanded.lower() + "\\" for m in SUSPICIOUS_DIR_MARKERS)
        if not (missing or suspicious_dir):
            continue
        reasons = []
        if missing:
            reasons.append("الملف غير موجود")
        if suspicious_dir:
            reasons.append("داخل مجلد مؤقت أو تنزيلات")
        findings.append(
            Finding(
                key=f"run-{value.hive}-{value.name.lower()}",
                category="registry",
                severity="medium",
                confidence="متوسطة",
                title=f"تشغيل تلقائي مريب: {value.name}",
                explanation="مدخل يبدأ مع ويندوز ويشير إلى ما يبدو بقايا برنامج أو ملف غير آمن: " + "، ".join(reasons) + ".",
                suggestion="راجع المدخل في إدارة المهام ثم قرّر. لم يُحذف شيء.",
                evidence=[f"{value.hive}\\{value.key}\\{value.name} = {value.data[:200]}"],
                fix_data={"hive": value.hive, "key": value.key, "value": value.name},
            )
        )
    return findings


def _extract_exe(command: str) -> str:
    """يستخرج مسار الملف التنفيذي من أمر تشغيل، مع الاسم المقتبس وغير المقتبس."""
    command = command.strip()
    if command.startswith('"'):
        end = command.find('"', 1)
        return command[1:end] if end > 0 else ""
    match = re.match(r"(\S+?\.(?:exe|bat|cmd|com|ps1|vbs|lnk))\b", command, re.IGNORECASE)
    return match.group(1) if match else ""


# ---------- التجميع ----------

def run_registry_checks(system_root: str) -> tuple[list[Finding], dict[str, object]]:
    """يجمع كل فحوص السجلّ ويُرجع الاحتمالات مع حقائق تُعرض في التقرير.

    المدخلات: مجلد ويندوز. المخرجات: (الاحتمالات، قاموس الحقائق للعرض).
    """
    findings: list[Finding] = []
    win = read_key_values("HKLM", WINDOWS_KEY)
    load_flag = next((v.data for v in win if v.name == "LoadAppInit_DLLs"), "0")
    dll_list = next((v.data for v in win if v.name == "AppInit_DLLs"), "")
    findings += analyze_appinit(load_flag, dll_list)

    ifeo_entries: list[tuple[str, str]] = []
    for sub in list_subkeys("HKLM", IFEO_KEY):
        for v in read_key_values("HKLM", f"{IFEO_KEY}\\{sub}"):
            if v.name.lower() == "debugger":
                ifeo_entries.append((sub, v.data))
    findings += analyze_ifeo(ifeo_entries)

    paths = read_path_values()
    findings += analyze_path(paths["النظام"], paths["المستخدم"], system_root)

    run_values: list[RegistryValue] = []
    for hive, key in RUN_KEYS:
        run_values += read_key_values(hive, key)
    findings += analyze_run_entries(run_values)

    facts = {
        "AppInit_DLLs مفعّل": load_flag.strip() in ("1", "0x1"),
        "مدخلات IFEO المفعّلة": len(ifeo_entries),
        "قيم التشغيل التلقائي المفحوصة": len(run_values),
    }
    return findings, facts
