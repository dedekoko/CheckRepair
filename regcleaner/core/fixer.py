"""Backup, fix and restore.

Every fix session creates a folder ``<backup_dir>/<timestamp>/`` holding one
``.reg`` export per touched key (made with Windows' own ``reg export`` *before*
anything is deleted) and a ``manifest.json``. Restoring imports those files
back with ``reg import``.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime

from . import registry as reg
from .protection import is_protected
from .scanners import Issue

_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW: don't flash consoles from the GUI


def is_admin() -> bool:
    """True when the process runs elevated (needed to change HKLM)."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False


def _reg_cmd(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["reg", *args], capture_output=True, text=True,
                          creationflags=_NO_WINDOW)


def _view_arg(view: int) -> list[str]:
    return [f"/reg:{view}"] if view in (32, 64) else []


@dataclass
class FixResult:
    """Outcome of one issue: ``ok`` plus an Arabic message on failure."""

    issue: Issue
    ok: bool
    message: str = ""


def create_restore_point(description: str = "RegCleaner") -> tuple[bool, str]:
    """Ask Windows to create a System Restore point (admin only).

    Windows silently skips it if one was created in the last 24 hours, which
    is reported as success because a recent point already exists.
    """
    ps = (f"Checkpoint-Computer -Description '{description}' "
          "-RestorePointType MODIFY_SETTINGS -ErrorAction Stop")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, text=True, creationflags=_NO_WINDOW)
    if r.returncode == 0:
        return True, "تم إنشاء نقطة الاستعادة (أو توجد نقطة حديثة خلال 24 ساعة)"
    return False, (r.stderr or r.stdout).strip()


def fix_issues(issues: list[Issue], backup_dir: str) -> tuple[str, list[FixResult]]:
    """Back up then fix ``issues``. Returns ``(session_folder, results)``.

    A key is exported once even if several issues live in it. If its backup
    fails, every issue in that key is skipped — nothing is ever deleted
    without a backup.
    """
    session = os.path.join(backup_dir, datetime.now().strftime("%Y%m%d-%H%M%S"))
    os.makedirs(session, exist_ok=True)
    exported: dict[reg.KeyRef, str | None] = {}
    manifest, results = [], []

    for n, issue in enumerate(issues, 1):
        deleting_key = issue.value_name is None
        if is_protected(issue.key, deleting_key):
            results.append(FixResult(issue, False, "مفتاح محمي — رُفض الحذف"))
            continue

        if issue.key not in exported:
            fname = f"{n:04d}.reg"
            out = os.path.join(session, fname)
            r = _reg_cmd("export", f"{issue.key.root}\\{issue.key.path}", out, "/y",
                         *_view_arg(issue.key.view))
            exported[issue.key] = fname if r.returncode == 0 else None
        fname = exported[issue.key]
        if fname is None:
            results.append(FixResult(issue, False, "تعذّر أخذ نسخة احتياطية — لم يُحذف"))
            continue

        try:
            if deleting_key:
                reg.delete_tree(issue.key)
            else:
                reg.delete_value(issue.key, issue.value_name)
        except PermissionError:
            results.append(FixResult(issue, False, "يحتاج صلاحيات المدير"))
            continue
        except OSError as e:
            results.append(FixResult(issue, False, f"فشل الحذف: {e.strerror or e}"))
            continue

        results.append(FixResult(issue, True))
        manifest.append({"file": fname, "root": issue.key.root, "path": issue.key.path,
                         "view": issue.key.view, "value": issue.value_name,
                         "title": issue.title, "category": issue.category})

    with open(os.path.join(session, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"created": datetime.now().isoformat(timespec="seconds"),
                   "items": manifest}, f, ensure_ascii=False, indent=2)
    return session, results


def list_sessions(backup_dir: str) -> list[dict]:
    """Return backup sessions, newest first: ``{folder, created, items}``."""
    out = []
    if not os.path.isdir(backup_dir):
        return out
    for name in sorted(os.listdir(backup_dir), reverse=True):
        mf = os.path.join(backup_dir, name, "manifest.json")
        try:
            with open(mf, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if data.get("items"):
            out.append({"folder": os.path.join(backup_dir, name),
                        "created": data.get("created", name), "items": data["items"]})
    return out


def restore_session(folder: str) -> tuple[int, list[str]]:
    """Re-import every ``.reg`` of a session. Returns ``(ok_count, errors)``."""
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        items = json.load(f)["items"]
    ok, errors, done = 0, [], set()
    for it in items:
        if it["file"] in done:
            continue
        done.add(it["file"])
        r = _reg_cmd("import", os.path.join(folder, it["file"]), *_view_arg(it["view"]))
        if r.returncode == 0:
            ok += 1
        else:
            errors.append(f"{it['title']}: {(r.stderr or r.stdout).strip()}")
    return ok, errors
