"""Low-level helpers around ``winreg``.

Everything that touches the registry goes through this module so that the
32/64-bit view handling, root-name mapping and path resolution live in one
place and the scanners stay declarative.
"""

from __future__ import annotations

import os
import re
import winreg
from dataclasses import dataclass
from typing import Iterator

ROOTS = {
    "HKLM": winreg.HKEY_LOCAL_MACHINE,
    "HKCU": winreg.HKEY_CURRENT_USER,
    "HKCR": winreg.HKEY_CLASSES_ROOT,
    "HKU": winreg.HKEY_USERS,
}

# Registry "views": the same HKLM\SOFTWARE path maps to two physical hives on
# 64-bit Windows (native and WOW6432Node). 0 means "no explicit view".
VIEW_FLAGS = {64: winreg.KEY_WOW64_64KEY, 32: winreg.KEY_WOW64_32KEY, 0: 0}


@dataclass(frozen=True)
class KeyRef:
    """Fully qualified reference to a registry key.

    Attributes:
        root: Short root name, one of ``ROOTS`` keys (e.g. ``"HKLM"``).
        path: Sub-key path below the root, backslash separated.
        view: 64, 32 or 0 (default view) — see ``VIEW_FLAGS``.
    """

    root: str
    path: str
    view: int = 0

    @property
    def display(self) -> str:
        """Human readable form, with ``(32-bit)`` suffix for the WOW64 view."""
        suffix = " (32-bit)" if self.view == 32 else ""
        return f"{self.root}\\{self.path}{suffix}"

    def child(self, name: str) -> "KeyRef":
        """Return a reference to the sub-key ``name`` in the same view."""
        return KeyRef(self.root, f"{self.path}\\{name}" if self.path else name, self.view)


def open_key(ref: KeyRef, write: bool = False):
    """Open ``ref`` and return a winreg handle (use as context manager).

    Raises ``OSError`` if the key does not exist or access is denied.
    """
    access = (winreg.KEY_ALL_ACCESS if write else winreg.KEY_READ) | VIEW_FLAGS[ref.view]
    return winreg.OpenKey(ROOTS[ref.root], ref.path, 0, access)


def key_exists(ref: KeyRef) -> bool:
    """True if the key can be opened for reading."""
    try:
        with open_key(ref):
            return True
    except OSError:
        return False


def subkeys(ref: KeyRef) -> Iterator[str]:
    """Yield names of the direct sub-keys of ``ref`` (empty if missing)."""
    try:
        with open_key(ref) as h:
            i = 0
            while True:
                try:
                    yield winreg.EnumKey(h, i)
                except OSError:
                    return
                i += 1
    except OSError:
        return


def values(ref: KeyRef) -> Iterator[tuple[str, object, int]]:
    """Yield ``(name, data, type)`` for every value of ``ref``."""
    try:
        with open_key(ref) as h:
            i = 0
            while True:
                try:
                    yield winreg.EnumValue(h, i)
                except OSError:
                    return
                i += 1
    except OSError:
        return


def get_value(ref: KeyRef, name: str = "", default=None):
    """Return the data of value ``name`` (``""`` = default value) or ``default``."""
    try:
        with open_key(ref) as h:
            return winreg.QueryValueEx(h, name)[0]
    except OSError:
        return default


def counts(ref: KeyRef) -> tuple[int, int] | None:
    """Return ``(subkey_count, value_count)`` or ``None`` if the key is missing."""
    try:
        with open_key(ref) as h:
            n_keys, n_vals, _ = winreg.QueryInfoKey(h)
            return n_keys, n_vals
    except OSError:
        return None


def get_value_raw(ref: KeyRef, name: str) -> tuple[object, int] | None:
    """Return ``(data, type)`` of value ``name`` exactly as stored, or ``None`` if missing."""
    try:
        with open_key(ref) as h:
            data, kind = winreg.QueryValueEx(h, name)
            return data, kind
    except OSError:
        return None


def set_value_if_absent(ref: KeyRef, name: str, data: object, kind: int) -> bool:
    """Write value ``name`` only when it does not exist now; create the key if needed.

    Used by restore: a value the user (or a program) set again after the fix is
    newer than the backup and must not be overwritten. Returns True if written,
    False if the value already exists. Raises ``OSError`` on failure.
    """
    if get_value_raw(ref, name) is not None:
        return False
    with winreg.CreateKeyEx(ROOTS[ref.root], ref.path, 0,
                            winreg.KEY_SET_VALUE | VIEW_FLAGS[ref.view]) as h:
        winreg.SetValueEx(h, name, 0, kind, data)
    return True


def delete_value(ref: KeyRef, name: str) -> None:
    """Delete one value. Raises ``OSError`` on failure."""
    with open_key(ref, write=True) as h:
        winreg.DeleteValue(h, name)


def delete_tree(ref: KeyRef) -> None:
    """Delete ``ref`` and everything below it.

    ``winreg.DeleteKeyEx`` only removes leaf keys, so children are removed
    depth-first first. Raises ``OSError`` on failure.
    """
    for name in list(subkeys(ref)):
        delete_tree(ref.child(name))
    parent, _, leaf = ref.path.rpartition("\\")
    with winreg.OpenKey(ROOTS[ref.root], parent, 0,
                        winreg.KEY_ALL_ACCESS | VIEW_FLAGS[ref.view]) as h:
        winreg.DeleteKeyEx(h, leaf, VIEW_FLAGS[ref.view], 0)


# --------------------------------------------------------------------------
# Path extraction / existence checks
# --------------------------------------------------------------------------

_EXEC_EXT = r"exe|com|bat|cmd|dll|scr|cpl|msc|lnk|vbs|js|ps1|ocx|sys"
_UNQUOTED_RE = re.compile(rf"^(.+?\.(?:{_EXEC_EXT}))(?=\s|,|$)", re.IGNORECASE)
_DRIVE_RE = re.compile(r"^[A-Za-z]:\\")
# Launchers whose *argument* is the real target (rundll32 shell32.dll,... etc.)
_LAUNCHERS = {"rundll32.exe", "regsvr32.exe", "wscript.exe", "cscript.exe", "mshta.exe"}


def expand(text: str) -> str:
    """Expand ``%VAR%`` environment variables and strip whitespace/quotes noise."""
    return os.path.expandvars(text.strip())


def extract_path(command: str) -> str | None:
    """Extract the executable/file path a command line refers to.

    Handles quoted paths, unquoted paths containing spaces (up to the first
    known executable extension) and launchers such as ``rundll32`` whose first
    argument is the real target. Returns ``None`` when no *absolute* path can be
    determined — callers must treat that as "unknown", never as "missing".
    """
    if not command or not isinstance(command, str):
        return None
    cmd = expand(command)
    if cmd.startswith("@"):  # resource strings like @%SystemRoot%\...dll,-123
        cmd = cmd[1:]
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        if end == -1:
            return None
        path, rest = cmd[1:end], cmd[end + 1:].strip()
    else:
        m = _UNQUOTED_RE.match(cmd)
        if m:
            path, rest = m.group(1), cmd[m.end():].strip()
        else:
            path, rest = cmd.split(",")[0], ""

    if os.path.basename(path).lower() in _LAUNCHERS and rest:
        inner = extract_path(rest.lstrip(", "))
        if inner:
            return inner

    path = path.strip().rstrip(",")
    if not _DRIVE_RE.match(path):
        return None  # relative / bare name: resolved via PATH, can't judge
    return os.path.normpath(path)


def _alternatives(path: str) -> list[str]:
    """Paths that may legitimately stand for ``path`` because of WOW64
    file-system redirection (System32 <-> SysWOW64, Program Files (x86))."""
    alts = [path]
    low = path.lower()
    win = os.environ.get("SystemRoot", r"C:\Windows").lower()
    pairs = [
        (win + r"\system32", win + r"\syswow64"),
        (win + r"\sysnative", win + r"\system32"),
        (r"c:\program files", r"c:\program files (x86)"),
    ]
    for a, b in pairs:
        for x, y in ((a, b), (b, a)):
            if low.startswith(x + "\\"):
                alts.append(y + path[len(x):])
    return alts


def path_state(path: str | None) -> str:
    """Classify a path as ``"exists"``, ``"missing"`` or ``"unknown"``.

    ``"unknown"`` is returned when the drive is not currently available (USB,
    network, unmapped), so a removed disk never causes entries to be flagged.
    """
    if not path:
        return "unknown"
    drive = os.path.splitdrive(path)[0]
    if not drive or not os.path.exists(drive + "\\"):
        return "unknown"
    if any(os.path.exists(p) for p in _alternatives(path)):
        return "exists"
    return "missing"
