"""Scanners: each one inspects one area of the registry and reports *issues*.

Design rules every scanner follows:
  * Read-only. Scanners never modify anything; the fixer does.
  * Evidence-based. An entry is reported only when it points to an absolute
    path on an available drive that does not exist (``path_state == "missing"``).
    Anything ambiguous is skipped, never guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Iterator

from . import registry as reg
from .registry import KeyRef

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
RUN_KEYS = [r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce"]
APP_PATHS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
SHARED_DLLS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\SharedDLLs"
INSTALLER_FOLDERS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Installer\Folders"
MUICACHE = r"Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"
CLASSES = {"HKLM": r"SOFTWARE\Classes", "HKCU": r"Software\Classes"}

# Huge or system-owned class areas that are not file associations.
_CLASS_SKIP = {"clsid", "interface", "typelib", "appid", "wow6432node", "installer",
               "local settings", "record", "directshow", "mediatype", "mime",
               "applications", "systemfileassociations", "protocols", "component categories"}


@dataclass
class Issue:
    """One problem found in the registry.

    Attributes:
        category: Id of the ``Category`` that found it.
        key: Key holding the problem.
        value_name: Value to delete, or ``None`` to delete the whole ``key``.
        title: Short label shown in the list (program / value name).
        problem: Arabic explanation of what is wrong.
        evidence: The missing path that proves it.
        risk: ``"low"`` or ``"medium"``.
        selected: Pre-selected in the UI by default.
    """

    category: str
    key: KeyRef
    value_name: str | None
    title: str
    problem: str
    evidence: str = ""
    risk: str = "low"
    selected: bool = True
    uid: str = field(init=False)

    def __post_init__(self) -> None:
        self.uid = f"{self.key.display}|{self.value_name}"

    @property
    def location(self) -> str:
        """Key path plus value name, for display and logs."""
        if self.value_name is None:
            return self.key.display
        return f"{self.key.display}  ←  {self.value_name or '(افتراضي)'}"


@dataclass(frozen=True)
class Category:
    """Static description of a scanner, used by the UI (title, icon, colour)."""

    id: str
    title: str
    description: str
    icon: str
    color: str
    scan: Callable[[], Iterator[Issue]]
    default_on: bool = True


def _software_views(root: str) -> Iterable[int]:
    """HKLM\\SOFTWARE has separate 64- and 32-bit views; HKCU is shared."""
    return (64, 32) if root == "HKLM" else (0,)


def _missing(path_or_cmd: str, is_command: bool = True) -> str | None:
    """Return the resolved path if it is provably missing, else ``None``."""
    path = reg.extract_path(path_or_cmd) if is_command else path_or_cmd
    return path if reg.path_state(path) == "missing" else None


# ----------------------------------------------------------------- scanners

def scan_uninstall() -> Iterator[Issue]:
    """Uninstall entries (Apps & features) of programs whose files are gone.

    MSI-managed products are skipped: Windows Installer keeps its own database
    and removing only the ARP key would desynchronise it.
    """
    for root in ("HKLM", "HKCU"):
        for view in _software_views(root):
            base = KeyRef(root, UNINSTALL, view)
            for name in reg.subkeys(base):
                k = base.child(name)
                if reg.get_value(k, "WindowsInstaller") == 1:
                    continue
                uninst = reg.get_value(k, "UninstallString") or ""
                if "msiexec" in str(uninst).lower():
                    continue
                display = reg.get_value(k, "DisplayName")
                if not display or not uninst:
                    continue
                gone = _missing(uninst)
                if not gone:
                    continue
                loc = reg.get_value(k, "InstallLocation") or ""
                if loc and reg.path_state(reg.expand(loc).strip('"')) != "missing":
                    continue  # folder still there: maybe a broken uninstaller only
                yield Issue("uninstall", k, None, str(display),
                            "برنامج مسجّل في قائمة إزالة التثبيت لكن ملفاته محذوفة",
                            gone)


def scan_startup() -> Iterator[Issue]:
    """Run / RunOnce values that launch a file that no longer exists."""
    for root in ("HKLM", "HKCU"):
        for view in _software_views(root):
            for path in RUN_KEYS:
                k = KeyRef(root, path, view)
                for name, data, _ in reg.values(k):
                    gone = _missing(str(data))
                    if gone:
                        yield Issue("startup", k, name, name or "(افتراضي)",
                                    "يحاول ويندوز تشغيل ملف غير موجود عند بدء التشغيل",
                                    gone)


def scan_app_paths() -> Iterator[Issue]:
    """App Paths registrations (``Win+R`` names) pointing to missing programs."""
    for root in ("HKLM", "HKCU"):
        for view in _software_views(root):
            base = KeyRef(root, APP_PATHS, view)
            for name in reg.subkeys(base):
                k = base.child(name)
                target = reg.get_value(k, "")
                if not target:
                    continue
                gone = _missing(str(target))
                if gone:
                    yield Issue("app_paths", k, None, name,
                                "اسم برنامج مسجّل يشير إلى ملف محذوف", gone)


def scan_file_assoc() -> Iterator[Issue]:
    """Context-menu / open verbs (``shell\\<verb>\\command``) whose program is gone.

    Only the broken verb key is removed, not the whole ProgID, so other working
    verbs and the file type itself stay intact.
    """
    for root, classes in CLASSES.items():
        base = KeyRef(root, classes, 0)
        for name in reg.subkeys(base):
            if name.lower() in _CLASS_SKIP:
                continue
            shell = base.child(name).child("shell")
            for verb in reg.subkeys(shell):
                cmd_key = shell.child(verb).child("command")
                cmd = reg.get_value(cmd_key, "")
                if not cmd or reg.get_value(cmd_key, "DelegateExecute") is not None:
                    continue
                gone = _missing(str(cmd))
                if gone:
                    yield Issue("file_assoc", shell.child(verb), None, f"{name} ← {verb}",
                                "أمر فتح أو قائمة سياق يستدعي برنامجًا محذوفًا",
                                gone, risk="medium")


def scan_shared_dlls() -> Iterator[Issue]:
    """SharedDLLs reference counters for DLL files that no longer exist."""
    for view in (64, 32):
        k = KeyRef("HKLM", SHARED_DLLS, view)
        for name, _, _ in reg.values(k):
            gone = _missing(name, is_command=False) if reg._DRIVE_RE.match(name) else None
            if gone:
                yield Issue("shared_dlls", k, name, name.rsplit("\\", 1)[-1],
                            "عدّاد مكتبة مشتركة لملف لم يعد موجودًا", gone)


def scan_installer_folders() -> Iterator[Issue]:
    """Installer\\Folders entries for folders that were removed."""
    k = KeyRef("HKLM", INSTALLER_FOLDERS, 64)
    for name, _, _ in reg.values(k):
        path = name.rstrip("\\")
        if reg._DRIVE_RE.match(name) and reg.path_state(path) == "missing":
            yield Issue("installer_folders", k, name, path.rsplit("\\", 1)[-1] or path,
                        "مجلد تثبيت مسجّل لم يعد موجودًا", path)


def scan_muicache() -> Iterator[Issue]:
    """MuiCache: cached display names of programs that were deleted."""
    k = KeyRef("HKCU", MUICACHE, 0)
    for name, _, _ in reg.values(k):
        # Value names look like "C:\path\app.exe.FriendlyAppName".
        path = name.rsplit(".", 1)[0] if "." in name else name
        if reg._DRIVE_RE.match(path) and reg.path_state(path) == "missing":
            yield Issue("muicache", k, name, path.rsplit("\\", 1)[-1],
                        "اسم محفوظ لبرنامج محذوف (أثر قديم)", path)


def scan_empty_keys() -> Iterator[Issue]:
    """Empty vendor keys directly under HKCU\\Software (no values, no sub-keys).

    Harmless leftovers, but an application could check for the key's existence,
    so they are reported unselected and the user decides.
    """
    base = KeyRef("HKCU", "Software", 0)
    for name in reg.subkeys(base):
        k = base.child(name)
        if name.lower() in {"classes", "microsoft", "policies", "wow6432node"}:
            continue
        if reg.counts(k) == (0, 0):
            yield Issue("empty_keys", k, None, name, "مفتاح شركة فارغ تمامًا",
                        "لا قيم ولا مفاتيح فرعية", selected=False)


CATEGORIES: list[Category] = [
    Category("uninstall", "بقايا البرامج المُزالة",
             "مدخلات في «التطبيقات المثبّتة» لبرامج حُذفت ملفاتها",
             "package", "#F7630C", scan_uninstall),
    Category("startup", "بدء التشغيل",
             "برامج تبدأ مع ويندوز وملفاتها غير موجودة",
             "rocket", "#E81123", scan_startup),
    Category("app_paths", "مسارات التطبيقات",
             "أسماء برامج (Win+R) تشير إلى ملفات محذوفة",
             "link", "#00B7C3", scan_app_paths),
    Category("file_assoc", "اقترانات الملفات",
             "أوامر فتح وقوائم سياق تستدعي برامج محذوفة",
             "document", "#8764B8", scan_file_assoc),
    Category("shared_dlls", "المكتبات المشتركة",
             "عدّادات SharedDLLs لملفات DLL مفقودة",
             "puzzle", "#10893E", scan_shared_dlls),
    Category("installer_folders", "مجلدات التثبيت",
             "مجلدات تثبيت مسجّلة لم تعد موجودة",
             "folder", "#FFB900", scan_installer_folders),
    Category("muicache", "آثار البرامج المحذوفة",
             "أسماء محفوظة في MuiCache لبرامج لم تعد موجودة",
             "eraser", "#E3008C", scan_muicache),
    Category("empty_keys", "المفاتيح الفارغة",
             "مفاتيح شركات فارغة تحت HKCU\\Software (غير محدّدة افتراضيًّا)",
             "key", "#CA5010", scan_empty_keys),
]

CATEGORY_BY_ID = {c.id: c for c in CATEGORIES}


def run_scan(category_ids: Iterable[str],
             progress: Callable[[str, int], None] | None = None,
             errors: list[tuple[str, str]] | None = None) -> list[Issue]:
    """Run the selected scanners and return de-duplicated issues.

    ``progress(category_id, found_so_far)`` is called as each category starts.
    A failing scanner is skipped so one broken area never aborts the scan, but
    the failure is not hidden: ``(category_id, message)`` is appended to
    ``errors`` when given — otherwise "no issues" would look like a clean result
    for a category that was never actually checked.
    """
    found: dict[str, Issue] = {}
    for cid in category_ids:
        cat = CATEGORY_BY_ID[cid]
        if progress:
            progress(cid, len(found))
        try:
            for issue in cat.scan():
                found.setdefault(issue.uid, issue)
        except Exception as e:  # noqa: BLE001 — isolate scanner failures
            if errors is not None:
                errors.append((cid, f"{type(e).__name__}: {e}"))
            continue
    return list(found.values())
