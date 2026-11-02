"""Backup, fix and restore.

Every fix session creates a folder ``<backup_dir>/<timestamp>/`` holding one
``.reg`` export per touched key (made with Windows' own ``reg export`` *before*
anything is deleted) and a ``manifest.json``.

The manifest is rewritten after every step, so a crash in the middle of a fix
still leaves a record of everything already deleted. A deleted *value* is also
saved in the manifest itself and restored alone; a deleted *key* is restored by
importing its ``.reg`` export with ``reg import``.
"""

from __future__ import annotations

import base64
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


def _new_session_folder(backup_dir: str) -> str:
    """Create and return a session folder no other session uses.

    The name sorts by time (``list_sessions`` relies on that) and carries
    microseconds; ``exist_ok=False`` plus a counter guarantees two fixes in the
    same instant never share — and overwrite — each other's backups.
    """
    os.makedirs(backup_dir, exist_ok=True)
    base = os.path.join(backup_dir, datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    path, n = base, 1
    while True:
        try:
            os.makedirs(path)
            return path
        except FileExistsError:
            n += 1
            path = f"{base}-{n}"


def _write_manifest(session: str, created: str, items: list[dict]) -> None:
    """Write ``manifest.json`` atomically (temp file + replace), so a crash
    never leaves a half-written manifest that ``list_sessions`` would skip."""
    path = os.path.join(session, "manifest.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"created": created, "items": items}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def encode_value(data: object, kind: int) -> dict:
    """JSON-safe copy of a registry value as returned by ``QueryValueEx``."""
    if isinstance(data, bytes):
        return {"type": kind, "b64": base64.b64encode(data).decode("ascii")}
    return {"type": kind, "data": data}  # str, int, list[str] or None


def decode_value(saved: dict) -> tuple[object, int]:
    """Inverse of ``encode_value``: ``(data, type)`` ready for ``SetValueEx``."""
    if "b64" in saved:
        return base64.b64decode(saved["b64"]), int(saved["type"])
    return saved.get("data"), int(saved["type"])


def fix_issues(issues: list[Issue], backup_dir: str) -> tuple[str, list[FixResult]]:
    """Back up then fix ``issues``. Returns ``(session_folder, results)``.

    A key is exported once even if several issues live in it. If its backup
    fails, every issue in that key is skipped — nothing is ever deleted
    without a backup. Each item enters the manifest (state ``pending``, with
    the value's data for value deletions) *before* it is deleted, and becomes
    ``deleted`` after; a failed deletion is taken out again.
    """
    session = _new_session_folder(backup_dir)
    created = datetime.now().isoformat(timespec="seconds")
    exported: dict[reg.KeyRef, str | None] = {}
    manifest, results = [], []
    _write_manifest(session, created, manifest)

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

        entry = {"file": fname, "root": issue.key.root, "path": issue.key.path,
                 "view": issue.key.view, "value": issue.value_name,
                 "title": issue.title, "category": issue.category, "state": "pending"}
        if not deleting_key:
            raw = reg.get_value_raw(issue.key, issue.value_name)
            if raw is not None:
                entry["saved"] = encode_value(*raw)
        manifest.append(entry)
        _write_manifest(session, created, manifest)  # recorded before anything is deleted

        try:
            if deleting_key:
                reg.delete_tree(issue.key)
            else:
                reg.delete_value(issue.key, issue.value_name)
        except OSError as e:
            message = "يحتاج صلاحيات المدير" if isinstance(e, PermissionError) else f"فشل الحذف: {e.strerror or e}"
            if deleting_key:
                # delete_tree removes children first, so a failure may come after some of them are
                # gone: the entry stays (state "failed") and restore re-imports the key's export.
                entry["state"] = "failed"
            else:
                manifest.pop()  # deleting one value is all-or-nothing: nothing changed
            if not _try_write_manifest(session, created, manifest):
                results.append(FixResult(issue, False, message + " — وتعذّر تحديث سجلّ النسخة الاحتياطية، فأُوقف الإصلاح"))
                break
            results.append(FixResult(issue, False, message))
            continue

        entry["state"] = "deleted"
        if not _try_write_manifest(session, created, manifest):
            # The entry is already on disk as "pending", which restore handles; stop rather than
            # keep deleting while the record cannot be updated.
            results.append(FixResult(issue, True, "حُذف، لكن تعذّر تحديث سجلّ النسخة الاحتياطية، فأُوقف الإصلاح"))
            break
        results.append(FixResult(issue, True))

    return session, results


def _try_write_manifest(session: str, created: str, items: list[dict]) -> bool:
    """``_write_manifest`` after a deletion: False instead of raising, so the caller can stop
    the fix and still return the results of what was already done."""
    try:
        _write_manifest(session, created, items)
        return True
    except OSError:
        return False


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
    """Undo a session. Returns ``(ok_count, messages)``.

    * A deleted key: its ``.reg`` export is imported (``reg import``).
    * A deleted value with its data saved in the manifest: only that value is
      written back, and only if it does not exist now — importing the whole
      key's export would also roll back every other value of the key (e.g. the
      whole Run key) to how it was at fix time.
    * A deleted value from an older manifest without saved data: the export is
      imported, as before.
    Keys are imported first, so a value restored by an import is not written twice.
    """
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        items = json.load(f)["items"]
    ok, errors, done = 0, [], set()
    for it in items:
        if it.get("value") is not None and "saved" in it:
            continue  # restored on its own below
        if it["file"] in done:
            continue
        done.add(it["file"])
        r = _reg_cmd("import", os.path.join(folder, it["file"]), *_view_arg(it["view"]))
        if r.returncode == 0:
            ok += 1
        else:
            errors.append(f"{it['title']}: {(r.stderr or r.stdout).strip()}")
    for it in items:
        if it.get("value") is None or "saved" not in it:
            continue
        if it["file"] in done:
            continue  # its key's export was imported above, which already brought the value back
        ref = reg.KeyRef(it["root"], it["path"], it["view"])
        try:
            data, kind = decode_value(it["saved"])
            if reg.set_value_if_absent(ref, it["value"], data, kind):
                ok += 1
            else:
                errors.append(f"{it['title']}: القيمة موجودة الآن (أحدث من النسخة الاحتياطية)، فلم تُستبدل")
        except (OSError, ValueError, KeyError, TypeError) as e:
            errors.append(f"{it['title']}: تعذّرت الاستعادة: {getattr(e, 'strerror', None) or e}")
    return ok, errors
