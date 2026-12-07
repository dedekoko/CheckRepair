r"""User settings, edited from the in-app Settings page (never by hand).

Stored as JSON in ``%LocalAppData%\RegCleaner\settings.json``.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field

APP_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "RegCleaner")
_FILE = os.path.join(APP_DIR, "settings.json")


@dataclass
class Settings:
    """All persisted options.

    Attributes:
        backup_dir: Where fix sessions store their ``.reg`` backups.
        restore_point: Create a System Restore point before fixing.
        theme: ``"system"``, ``"light"`` or ``"dark"``.
        categories: Ids of the scan categories the user enabled.
    """

    backup_dir: str = os.path.join(APP_DIR, "backups")
    restore_point: bool = True
    theme: str = "system"
    categories: list[str] = field(default_factory=list)

    @classmethod
    def load(cls) -> "Settings":
        """Read settings, falling back to defaults for missing/corrupt files."""
        s = cls()
        try:
            with open(_FILE, encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    if hasattr(s, k):
                        setattr(s, k, v)
        except (OSError, ValueError):
            pass
        return s

    def save(self) -> None:
        """Write settings atomically (temp file + replace)."""
        os.makedirs(APP_DIR, exist_ok=True)
        tmp = _FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, _FILE)
