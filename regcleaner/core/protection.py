"""Hard safety net: keys the program must never delete, whatever a scanner says.

Checked by the fixer right before every deletion, independent of the scanners,
so a bug in a scanner cannot reach critical parts of the system.
"""

from __future__ import annotations

from .registry import KeyRef

# Prefixes (case-insensitive) relative to the root. A key equal to one of these
# or *above* it is protected; keys below the "allowed" scanner areas are not.
_PROTECTED = {
    "HKLM": [
        r"SYSTEM",
        r"SAM",
        r"SECURITY",
        r"HARDWARE",
        r"BCD00000000",
        r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon",
        r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options",
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies",
        r"SOFTWARE\Policies",
        r"SOFTWARE\Classes\CLSID",
        r"SOFTWARE\Classes\Interface",
        r"SOFTWARE\Classes\TypeLib",
    ],
    "HKCU": [
        r"Software\Microsoft\Windows\CurrentVersion\Policies",
        r"Software\Policies",
        r"Control Panel",
        r"Environment",
    ],
}

# The roots of the areas scanners work in must never be deleted themselves.
_NEVER_DELETE_EXACT = {
    r"software\microsoft\windows\currentversion\uninstall",
    r"software\microsoft\windows\currentversion\run",
    r"software\microsoft\windows\currentversion\runonce",
    r"software\microsoft\windows\currentversion\app paths",
    r"software\microsoft\windows\currentversion\shareddlls",
    r"software\microsoft\windows\currentversion\installer\folders",
    r"software\classes",
    r"software",
}


# The only roots the scanners work in. Anything else (HKCR, HKU, …) is refused
# outright: HKCR is a merged view of both Classes hives and HKU holds every
# user's hive, and neither has its own entry in ``_PROTECTED`` above.
_ALLOWED_ROOTS = {"HKLM", "HKCU"}


def is_protected(ref: KeyRef, deleting_key: bool) -> bool:
    """Return True when deleting ``ref`` (the key itself, or a value inside it
    when ``deleting_key`` is False) must be refused.

    Fails closed: a root outside ``_ALLOWED_ROOTS`` or an empty path is always
    protected, so a scanner bug cannot reach an unguarded hive.
    """
    if ref.root.upper() not in _ALLOWED_ROOTS:
        return True
    path = ref.path.lower().rstrip("\\")
    if not path:
        return True
    if deleting_key and path in _NEVER_DELETE_EXACT:
        return True
    for prefix in _PROTECTED.get(ref.root.upper(), []):
        p = prefix.lower()
        if path == p or path.startswith(p + "\\"):
            return True
    return False
