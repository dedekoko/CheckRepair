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
    rss: int = 0
    oldest: float = 0.0  # أقدم وقت بدء لعملية في المجموعة (0 = مجهول)
    cpu_pct: float = -1.0  # مجموع نشاط المعالج؛ -1 = لم يُقَس
    has_window: bool = False

    @property
    def cold(self) -> int:
        """الجزء غير المقيم في الرام (منقول للقرص)، أي غير مستعمل حاليًّا."""
        return max(self.private - self.rss, 0)

    def level(self, active_cpu_pct: float, idle_cold_ratio: float = 0.5) -> str:
        """أهمية الاستعمال بخمسة مستويات: active يعمل الآن (أحمر)، open نافذة بلا نشاط (برتقالي)،
        stale نافذة خاملة ومعظم ذاكرتها منقول للقرص (أصفر)، background متروك بلا نافذة (أخضر)،
        unknown لم يُقَس نشاطه (أزرق)."""
        if self.cpu_pct < 0:
            return "unknown"
        if self.cpu_pct >= active_cpu_pct:
            return "active"
        if not self.has_window:
            return "background"
        cold_share = self.cold / self.private if self.private else 0.0
        return "stale" if cold_share >= idle_cold_ratio else "open"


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
    idle_cold_ratio: float = 0.5
    active_cpu_pct: float = 1.0  # من الإعدادات؛ يحدّد متى يُعدّ البرنامج «يعمل الآن»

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
        active_cpu_pct=float(cfg["active_cpu_pct"]),
        idle_cold_ratio=float(cfg["idle_cold_ratio"]),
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
        entry.rss += proc.rss
        entry.count += 1
        entry.has_window = entry.has_window or proc.has_window
        if proc.create_time and (not entry.oldest or proc.create_time < entry.oldest):
            entry.oldest = proc.create_time
        if proc.cpu_pct >= 0:
            entry.cpu_pct = max(entry.cpu_pct, 0.0) + proc.cpu_pct
    floor = cfg["recover_min_mib"] * _MIB
    big = sorted((c for c in groups.values() if c.private >= floor), key=lambda c: c.private, reverse=True)
    result.candidates = big[:_TOP]
    result.extra = sum(c.private for c in result.candidates)
    return result
