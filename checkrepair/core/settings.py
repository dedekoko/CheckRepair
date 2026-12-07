"""الإعدادات: الافتراضيات من `defaults.json` وحده، وما غيّره المستخدم في ملف بيانات التطبيق.

كل قيمة يحتاجها الكود (عتبات التشخيص، الواجهة) تُقرأ من هنا، وتُعدَّل من صفحة الإعدادات.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from ..resources import resource_path

# حقول صفحة الإعدادات: (المسار، النوع، الأدنى، الأعلى، الخطوة). النص من `setting.<المسار>`.
SCHEMA: list[tuple[str, str, float, float, float]] = [
    ("diagnose.nonpaged_warn_mib", "int", 64, 65536, 64),
    ("diagnose.paged_warn_mib", "int", 64, 65536, 64),
    ("diagnose.low_available_ratio", "float", 0.01, 0.9, 0.01),
    ("diagnose.standby_info_ratio", "float", 0.05, 0.9, 0.05),
    ("diagnose.close_min_mib", "int", 1, 65536, 50),
    ("diagnose.recover_min_mib", "int", 50, 65536, 50),
    ("diagnose.active_cpu_pct", "float", 0.1, 100.0, 0.5),
    ("diagnose.close_settle_seconds", "int", 0, 60, 1),
    ("syscheck.days", "int", 1, 90, 1),
    ("snapshot.top_processes", "int", 5, 100, 5),
    ("ui.theme", "choice", 0, 0, 0),
    ("ui.allow_standby_purge", "bool", 0, 0, 0),
]
THEMES = ("system", "light", "dark")


def app_dir() -> Path:
    """مجلد بيانات التطبيق (إعدادات، تقارير، سجلّ). يُستبدل بالمتغيّر CHECKREPAIR_HOME في الاختبارات."""
    override = os.environ.get("CHECKREPAIR_HOME")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "CheckRepair"


def load_defaults() -> dict[str, Any]:
    """الافتراضيات من `defaults.json` المرافق."""
    return json.loads(resource_path("defaults.json").read_text(encoding="utf-8"))


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    """يدمج `over` فوق `base` بعمق، ويتجاهل مفاتيح لا وجود لها في الافتراضيات."""
    for key, value in over.items():
        if key not in base:
            continue
        if isinstance(base[key], dict) and isinstance(value, dict):
            _merge(base[key], value)
        elif isinstance(value, type(base[key])) or (
            isinstance(base[key], float) and isinstance(value, int)
        ):
            base[key] = value
    return base


class Settings:
    """إعدادات حيّة: `get("a.b")` و`set("a.b", v)` مع حفظ فوري."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_dir() / "settings.json")
        self.data: dict[str, Any] = copy.deepcopy(load_defaults())
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                _merge(self.data, saved)
        except (OSError, ValueError):
            pass  # لا ملف أو تالف: تبقى الافتراضيات

    def get(self, dotted: str) -> Any:
        """قيمة بمسار منقّط مثل `diagnose.low_available_ratio`."""
        node: Any = self.data
        for part in dotted.split("."):
            node = node[part]
        return node

    def set(self, dotted: str, value: Any) -> None:
        """يغيّر القيمة ويحفظ الملف."""
        parts = dotted.split(".")
        node = self.data
        for part in parts[:-1]:
            node = node[part]
        node[parts[-1]] = value
        self.save()

    def save(self) -> None:
        """يكتب الإعدادات في ملف المستخدم (يُنشئ المجلد)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def diagnose_cfg(self) -> dict[str, Any]:
        """قسم التشخيص كقاموس للدوال النقية."""
        return dict(self.data["diagnose"])
