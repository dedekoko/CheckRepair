"""«ما الذي يمكن استرجاعه؟»: يفصل الذاكرة إلى ما يعود وحده وما يعود بقرارك وما لا يعود بإغلاق شيء.

منطق نقي على لقطة، بلا لمس للنظام. الأرقام تقدير أعلى (حدّ أقصى): إغلاق برنامج لا يضمن عودة كل ما
يستعمله (قد يبقى بعضه كاش Standby)، ولهذا يُنصح بصفحة «بعد الإغلاق» للتحقق.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .snapshot import Snapshot

_MIB = 1024 * 1024
_TOP = 8
# عمليات نظام لا يُنصح بإغلاقها: تُحسب «ثابتة» ولا تُعرض كمرشّحة للاسترجاع.
SYSTEM_NAMES = frozenset({
    "system", "registry", "memcompression", "memory compression", "msmpeng.exe", "svchost.exe",
    "lsass.exe", "csrss.exe", "wininit.exe", "services.exe", "dwm.exe", "smss.exe",
    "explorer.exe", "winlogon.exe", "fontdrvhost.exe",
})


@dataclass
class Candidate:
    """مرشّح للاسترجاع بقرار المستخدم: اسم، مجموع ذاكرته الخاصة، عدد عملياته، ونوعه (vm أو app)."""

    name: str
    private: int
    count: int
    kind: str


@dataclass
class Recoverable:
    """تقسيم الذاكرة: متاح الآن، قابل للاسترجاع بقرار، ثابت."""

    available: int
    free: int | None
    standby: int | None
    modified: int | None
    candidates: list[Candidate] = field(default_factory=list)
    extra: int = 0
    kernel: int = 0
    system: int = 0

    @property
    def has_extra(self) -> bool:
        """هل توجد ذاكرة قابلة للاسترجاع بإغلاق شيء."""
        return bool(self.candidates)


def analyze(snap: Snapshot, cfg: dict) -> Recoverable:
    """يقسّم لقطة إلى متاح/قابل للاسترجاع/ثابت. المدخلات: لقطة وقسم `diagnose` من الإعدادات."""
    lists = snap.lists
    result = Recoverable(
        available=snap.avail_phys,
        free=None if lists is None else lists["free"] + lists["zero"],
        standby=None if lists is None else lists["standby"],
        modified=None if lists is None else lists["modified"],
        kernel=snap.kernel_paged + snap.kernel_nonpaged,
    )
    groups: dict[str, Candidate] = {}
    for proc in snap.procs:
        key = proc.name.lower()
        if key in SYSTEM_NAMES:
            result.system += proc.private
            continue
        kind = "vm" if key.startswith("vmmem") else "app"
        entry = groups.setdefault(key, Candidate(proc.name, 0, 0, kind))
        entry.private += proc.private
        entry.count += 1
    floor = cfg["recover_min_mib"] * _MIB
    big = sorted((c for c in groups.values() if c.private >= floor), key=lambda c: c.private, reverse=True)
    result.candidates = big[:_TOP]
    result.extra = sum(c.private for c in result.candidates)
    return result
