"""وضع الإصلاح (--fix): يحوّل الاحتمالات إلى إجراءات، ويطلب موافقة المستخدم قبل كل إجراء.

القواعد الثابتة لهذا الوضع:
- لا يعمل إلا إذا طلبه المستخدم صراحةً بـ --fix؛ الفحص العادي يبقى للقراءة فقط.
- كل إجراء يُعرض بأوامره الحرفية ويُسأل عنه وحده؛ الجواب الافتراضي «لا».
- كل تعديل على السجلّ تسبقه نسخة احتياطية (reg export)؛ إن فشلت النسخة لا يُنفَّذ الإجراء.
- لا يُحذف أي ملف من القرص. الإجراءات: تعديل قيمة سجلّ، أو حذفها، أو أدوات ويندوز الرسمية
  (DISM وsfc وchkdsk وأداة تشخيص الذاكرة).
- كل ما نُفّذ أو تُخطّي يُكتب في سجلّ الإصلاح بجانب التقرير.

الدوالّ plan_fixes وremove_path_entry نقية لتُختبر؛ والتنفيذ يأخذ المنفّذ ودالة السؤال حقنًا.
"""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Protocol

from .i18n import t
from .models import Finding

Runner = Callable[..., subprocess.CompletedProcess]

ENV_KEYS = {
    "system": ("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    "user": ("HKCU", r"Environment"),
}
YES_ANSWERS = ("ن", "نعم", "y", "yes")
STOP_ANSWERS = ("ق", "قف", "توقف", "q", "quit")


@dataclass
class Step:
    """خطوة واحدة داخل إجراء: أمر يُشغَّل، أو تعديل PATH.

    kind: "command" (argv في command) أو "path-remove" (scope وentry).
    interactive: الأمر يطبع تقدّمه للمستخدم مباشرة (sfc وDISM وchkdsk) فلا تُلتقط مخرجاته.
    """

    kind: str
    command: list[str] = field(default_factory=list)
    scope: str = ""
    entry: str = ""
    interactive: bool = False

    def display(self) -> str:
        """نص الخطوة كما يُعرض للمستخدم قبل الموافقة."""
        if self.kind == "path-remove":
            return t("fix.step_path_remove", entry=self.entry, scope=t(f"fix.scope_{self.scope}"))
        return subprocess.list2cmdline(self.command)


@dataclass
class FixAction:
    """إجراء إصلاح واحد يُسأل عنه المستخدم مرة واحدة.

    المدخلات: معرّف ثابت (لمنع التكرار)، ومفاتيح الاحتمالات التي يعالجها، والعنوان والشرح،
    ومسار السجلّ الذي يُنسخ احتياطيًّا قبل التعديل (أو لا شيء)، والخطوات، والحاجة إلى صلاحيات مدير.
    """

    action_id: str
    finding_keys: list[str]
    title: str
    description: str
    steps: list[Step]
    needs_admin: bool
    backup_key: str = ""  # مثل HKLM\SOFTWARE\...؛ فارغ للأدوات التي لا تعدّل السجلّ


class PathStore(Protocol):
    """واجهة قراءة PATH وكتابته؛ التطبيق الحقيقي winreg، والاختبار يمرّر بديلًا."""

    def read(self, scope: str) -> tuple[str, int]: ...

    def write(self, scope: str, value: str, value_type: int) -> None: ...


# ---------- التخطيط (نقي) ----------

def _reg_path(hive: str, key: str) -> str:
    return f"{hive}\\{key}"


def plan_fixes(findings: list[Finding], system_drive: str = "C:") -> tuple[list[FixAction], list[Finding]]:
    """يبني إجراءات الإصلاح من الاحتمالات.

    المدخلات: الاحتمالات من الفحص، وحرف قرص النظام (لـ chkdsk).
    المخرجات: (الإجراءات بلا تكرار وبترتيب الاحتمالات، الاحتمالات التي لا إصلاح آليًّا لها).
    """
    actions: dict[str, FixAction] = {}
    manual: list[Finding] = []

    def add(action: FixAction, key: str) -> None:
        if action.action_id in actions:
            actions[action.action_id].finding_keys.append(key)
        else:
            actions[action.action_id] = action

    for f in findings:
        data = f.fix_data
        if f.key == "appinit-dlls" and data:
            reg = _reg_path(data["hive"], data["key"])
            add(FixAction(
                "appinit-disable", [f.key], t("fix.appinit.title"), t("fix.appinit.description"),
                [Step("command", ["reg", "add", reg, "/v", "LoadAppInit_DLLs", "/t", "REG_DWORD", "/d", "0", "/f"])],
                needs_admin=True, backup_key=reg,
            ), f.key)
        elif f.key.startswith("ifeo-") and data:
            reg = _reg_path(data["hive"], data["key"])
            add(FixAction(
                f"ifeo-{data['key'].lower()}", [f.key], t("fix.ifeo.title", name=data["key"].rsplit("\\", 1)[-1]),
                t("fix.ifeo.description"),
                [Step("command", ["reg", "delete", reg, "/v", data["value"], "/f"])],
                needs_admin=True, backup_key=reg,
            ), f.key)
        elif f.key.startswith("run-") and data:
            reg = _reg_path(data["hive"], data["key"])
            add(FixAction(
                f"run-{reg.lower()}-{data['value'].lower()}", [f.key], t("fix.run.title", name=data["value"]),
                t("fix.run.description"),
                [Step("command", ["reg", "delete", reg, "/v", data["value"], "/f"])],
                needs_admin=data["hive"] == "HKLM", backup_key=reg,
            ), f.key)
        elif f.key.startswith("path-temp-") and data:
            hive, key = ENV_KEYS[data["scope"]]
            add(FixAction(
                f"path-{data['scope']}-{data['entry'].lower()}", [f.key], t("fix.path.title", entry=data["entry"]),
                t("fix.path.description"),
                [Step("path-remove", scope=data["scope"], entry=data["entry"])],
                needs_admin=data["scope"] == "system", backup_key=_reg_path(hive, key),
            ), f.key)
        elif f.key.startswith("binary-"):
            # DISM يصلح مخزن مكوّنات ويندوز أولًا، ثم sfc يستعيد الملفات منه (ترتيب Microsoft الموصى به)
            add(FixAction(
                "system-files", [f.key], t("fix.sfc.title"), t("fix.sfc.description"),
                [
                    Step("command", ["DISM", "/Online", "/Cleanup-Image", "/RestoreHealth"], interactive=True),
                    Step("command", ["sfc", "/scannow"], interactive=True),
                ],
                needs_admin=True,
            ), f.key)
        elif f.key in ("event-whea", "event-memory-diagnostic"):
            add(FixAction(
                "memory-diagnostic", [f.key], t("fix.mdsched.title"), t("fix.mdsched.description"),
                [Step("command", ["mdsched.exe"])],
                needs_admin=True,
            ), f.key)
        elif f.key in ("event-disk-io", "event-volsnap"):
            # /scan فحص على الإنترنت بلا إعادة تشغيل ولا قفل القرص
            add(FixAction(
                "disk-scan", [f.key], t("fix.chkdsk.title", drive=system_drive), t("fix.chkdsk.description"),
                [Step("command", ["chkdsk", system_drive, "/scan"], interactive=True)],
                needs_admin=True,
            ), f.key)
        else:
            manual.append(f)
    return list(actions.values()), manual


def remove_path_entry(path_value: str, entry: str) -> tuple[str, int]:
    """يحذف كل تكرار للإدخال من نص PATH ويحافظ على ترتيب الباقي.

    المقارنة بلا حساسية لحالة الأحرف، وبتجاهل الاقتباس والشرطة المائلة الأخيرة.
    المخرجات: (PATH الجديد، عدد ما حُذف).
    """
    def norm(p: str) -> str:
        return p.strip().strip('"').rstrip("\\").lower()

    target = norm(entry)
    parts = path_value.split(";")
    kept = [p for p in parts if not (p.strip() and norm(p) == target)]
    return ";".join(kept), len(parts) - len(kept)


def parse_answer(answer: str) -> str:
    """يحوّل جواب المستخدم إلى "yes" أو "stop" أو "no" (الافتراضي)."""
    a = answer.strip().lower()
    if a in YES_ANSWERS:
        return "yes"
    if a in STOP_ANSWERS:
        return "stop"
    return "no"


# ---------- التنفيذ (يعدّل النظام بعد الموافقة فقط) ----------

class WinregPathStore:
    """قراءة PATH وكتابته عبر winreg مع الحفاظ على نوع القيمة (REG_EXPAND_SZ عادة)."""

    def _open(self, scope: str, access: int):
        import winreg

        hive_name, key = ENV_KEYS[scope]
        hive = winreg.HKEY_LOCAL_MACHINE if hive_name == "HKLM" else winreg.HKEY_CURRENT_USER
        return winreg.OpenKey(hive, key, 0, access)

    def read(self, scope: str) -> tuple[str, int]:
        import winreg

        with self._open(scope, winreg.KEY_READ) as key:
            value, value_type = winreg.QueryValueEx(key, "Path")
        return str(value), value_type

    def write(self, scope: str, value: str, value_type: int) -> None:
        import winreg

        with self._open(scope, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "Path", 0, value_type, value)
        _broadcast_environment_change()


def _broadcast_environment_change() -> None:
    """يُعلم البرامج المفتوحة بتغيّر المتغيّرات (WM_SETTINGCHANGE)؛ فشله لا يُفشل الإصلاح."""
    try:
        import ctypes

        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, ctypes.byref(result))
    except Exception:  # pragma: no cover - إعلام اختياري
        pass


def is_admin() -> bool:
    """هل يعمل البرنامج بصلاحيات مدير؟ (False على غير ويندوز أو عند التعذّر)."""
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _safe_name(text: str) -> str:
    return re.sub(r"[^\w.-]+", "_", text)[:120]


@dataclass
class FixSession:
    """ينفّذ الإجراءات واحدًا واحدًا بعد موافقة المستخدم ويكتب سجلّها.

    المدخلات: مجلد النسخ الاحتياطية، ودالة السؤال (input افتراضيًّا)، ودالة الطباعة، والمنفّذ،
    ومخزن PATH، وهل الصلاحيات صلاحيات مدير. كلها قابلة للحقن في الاختبارات.
    """

    backup_dir: str
    ask: Callable[[str], str] = input
    say: Callable[[str], None] = print
    runner: Runner = subprocess.run
    path_store: PathStore | None = None
    admin: bool = False
    log: list[str] = field(default_factory=list)

    def _record(self, line: str) -> None:
        self.log.append(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}")

    def _run(self, step: Step) -> tuple[bool, str]:
        if step.kind == "path-remove":
            store = self.path_store or WinregPathStore()
            value, value_type = store.read(step.scope)
            new_value, removed = remove_path_entry(value, step.entry)
            if not removed:
                return False, t("fix.path_not_found")
            store.write(step.scope, new_value, value_type)
            return True, t("fix.path_removed", count=removed)
        if step.interactive:
            proc = self.runner(step.command)
            return proc.returncode == 0, t("fix.exit_code", code=proc.returncode)
        proc = self.runner(step.command, capture_output=True, text=True, errors="replace")
        detail = (proc.stdout or "").strip() or (proc.stderr or "").strip()
        return proc.returncode == 0, detail or t("fix.exit_code", code=proc.returncode)

    def _backup(self, action: FixAction) -> tuple[bool, str]:
        os.makedirs(self.backup_dir, exist_ok=True)
        target = os.path.join(self.backup_dir, _safe_name(action.backup_key) + ".reg")
        proc = self.runner(["reg", "export", action.backup_key, target, "/y"], capture_output=True, text=True, errors="replace")
        if proc.returncode != 0:
            return False, (proc.stderr or proc.stdout or "").strip()
        return True, target

    def execute(self, action: FixAction) -> str:
        """يعرض الإجراء ويسأل عنه وينفّذه عند الموافقة.

        المخرجات: "done" أو "failed" أو "skipped" أو "stop" (طلب المستخدم إنهاء الوضع).
        """
        self.say("\n" + t("fix.action_header", title=action.title))
        self.say(action.description)
        for step in action.steps:
            self.say("  > " + step.display())
        if action.backup_key:
            self.say(t("fix.backup_note", target=action.backup_key))
        if action.needs_admin and not self.admin:
            self.say(t("fix.needs_admin"))
            self._record(t("fix.log_skipped_admin", title=action.title))
            return "skipped"

        answer = parse_answer(self.ask(t("fix.prompt")))
        if answer == "stop":
            self._record(t("fix.log_stopped"))
            return "stop"
        if answer != "yes":
            self._record(t("fix.log_declined", title=action.title))
            return "skipped"

        if action.backup_key:
            ok, info = self._backup(action)
            if not ok:
                self.say(t("fix.backup_failed", error=info))
                self._record(t("fix.log_backup_failed", title=action.title, error=info))
                return "failed"
            self.say(t("fix.backup_saved", path=info))
            self._record(t("fix.log_backup", title=action.title, path=info))

        for step in action.steps:
            try:
                ok, detail = self._run(step)
            except Exception as exc:  # خطأ في خطوة يُسجَّل ولا يوقف الإجراءات الأخرى
                ok, detail = False, str(exc)
            self._record(t("fix.log_step", step=step.display(), result="OK" if ok else "FAIL", detail=detail))
            if not ok:
                self.say(t("fix.step_failed", detail=detail))
                return "failed"
        self.say(t("fix.action_done"))
        return "done"

    def run(self, actions: list[FixAction], manual: list[Finding]) -> dict[str, int]:
        """يمرّ على كل الإجراءات بالترتيب، ثم يذكر ما يحتاج إصلاحًا يدويًّا.

        المخرجات: عدد كل نتيجة (done/failed/skipped) لملخّص نهائي.
        """
        counts = {"done": 0, "failed": 0, "skipped": 0}
        if not actions:
            self.say(t("fix.no_actions"))
        if actions and not self.admin and any(a.needs_admin for a in actions):
            self.say(t("fix.admin_hint"))
        for index, action in enumerate(actions):
            result = self.execute(action)
            if result == "stop":
                counts["skipped"] += len(actions) - index
                break
            counts[result] += 1
        if manual:
            self.say("\n" + t("fix.manual_header"))
            for f in manual:
                self.say(f"- {f.title}: {f.suggestion}")
        self.say("\n" + t("fix.summary", **counts))
        return counts
