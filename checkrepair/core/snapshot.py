"""لقطة الذاكرة: التقاطها وحفظها وقراءتها. البيانات الخام فقط، والحكم في diagnose.py."""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import winmem
from .pooltags import PoolTag, parse_pool_tags
from .settings import app_dir

try:
    import psutil
except ImportError:  # CI بلا psutil أو بيئة ناقصة: تبقى اللقطة بلا عمليات
    psutil = None  # type: ignore[assignment]


@dataclass
class ProcInfo:
    """عملية واحدة: الذاكرة الخاصة والمقيمة بالبايت وعدد المقابض وما تستهلكه من التجمّعات."""

    pid: int
    name: str
    private: int = 0
    rss: int = 0
    handles: int = 0
    paged_pool: int = 0
    nonpaged_pool: int = 0
    create_time: float = 0.0
    cpu_seconds: float = 0.0
    cpu_pct: float = -1.0  # نسبة المعالج أثناء الالتقاط؛ -1 = لم تُقَس
    has_window: bool = False


@dataclass
class Snapshot:
    """لقطة كاملة. `lists` و`pool_tags` يكونان `None` حين تتعذّر قراءتهما (بلا صلاحيات مدير)."""

    taken: float = 0.0
    is_admin: bool = False
    total_phys: int = 0
    avail_phys: int = 0
    commit_total: int = 0
    commit_limit: int = 0
    system_cache: int = 0
    kernel_paged: int = 0
    kernel_nonpaged: int = 0
    handle_count: int = 0
    process_count: int = 0
    lists: dict[str, int] | None = None
    pool_tags: list[PoolTag] | None = None
    procs: list[ProcInfo] = field(default_factory=list)

    @property
    def used_phys(self) -> int:
        """المستعمل فعليًّا = الإجمالي − المتاح (والمتاح يشمل Standby)."""
        return max(self.total_phys - self.avail_phys, 0)

    @property
    def standby(self) -> int | None:
        """حجم Standby إن توفّرت القوائم."""
        return None if self.lists is None else self.lists["standby"]

    def top_processes(self, n: int) -> list[ProcInfo]:
        """أكبر `n` عمليات بالذاكرة الخاصة."""
        return sorted(self.procs, key=lambda p: p.private, reverse=True)[:n]

    def to_json(self) -> str:
        """تسلسل JSON لحفظ اللقطة."""
        data = asdict(self)
        return json.dumps(data, ensure_ascii=False, indent=1)

    @staticmethod
    def from_json(text: str) -> "Snapshot":
        """يعيد اللقطة من JSON، ويتجاهل الحقول المجهولة."""
        raw = json.loads(text)
        procs = [ProcInfo(**{k: v for k, v in p.items() if k in ProcInfo.__dataclass_fields__})
                 for p in raw.pop("procs", [])]
        tags_raw = raw.pop("pool_tags", None)
        tags = None if tags_raw is None else [PoolTag(**t) for t in tags_raw]
        known = {k: v for k, v in raw.items() if k in Snapshot.__dataclass_fields__}
        return Snapshot(procs=procs, pool_tags=tags, **known)


def _read_processes() -> list[ProcInfo]:
    """كل العمليات الظاهرة للمستخدم الحالي؛ ما رُفض الوصول إليه يظهر باسمه وأصفاره."""
    if psutil is None:
        return []
    found: list[ProcInfo] = []
    for proc in psutil.process_iter(["pid", "name"]):
        info = ProcInfo(pid=proc.info["pid"], name=proc.info["name"] or "?")
        try:
            mem = proc.memory_info()
            info.rss = int(getattr(mem, "rss", 0))
            info.private = int(getattr(mem, "private", info.rss))
            info.paged_pool = int(getattr(mem, "paged_pool", 0))
            info.nonpaged_pool = int(getattr(mem, "nonpaged_pool", 0))
            info.handles = int(proc.num_handles()) if hasattr(proc, "num_handles") else 0
            info.create_time = float(proc.create_time())
            times = proc.cpu_times()
            info.cpu_seconds = float(times.user + times.system)
        except Exception:  # noqa: BLE001 - psutil يرمي AccessDenied وNoSuchProcess وغيرها
            pass
        found.append(info)
    return found


def _sample_activity(procs: list[ProcInfo], started: float) -> None:
    """يقيس نشاط المعالج لكل عملية بين قراءتها الأولى والآن، ويحدّد من لها نافذة ظاهرة.

    `started` لحظة القراءة الأولى (`time.monotonic`). ما تعذّرت قراءته يبقى `cpu_pct = -1`.
    """
    if psutil is None:
        return
    elapsed = max(time.monotonic() - started, 0.05)
    visible = winmem.visible_window_pids()
    for info in procs:
        info.has_window = info.pid in visible
        if info.cpu_seconds <= 0:
            continue
        try:
            times = psutil.Process(info.pid).cpu_times()
        except Exception:  # noqa: BLE001
            continue
        info.cpu_pct = max((times.user + times.system - info.cpu_seconds) / elapsed * 100.0, 0.0)


def capture() -> Snapshot:
    """يلتقط لقطة حيّة. ما يحتاج مدير يُترك `None` بهدوء."""
    perf = winmem.performance_info() or {}
    first_read = time.monotonic()
    snap = Snapshot(
        taken=time.time(),
        is_admin=winmem.is_admin(),
        total_phys=perf.get("total_phys", 0),
        avail_phys=perf.get("avail_phys", 0),
        commit_total=perf.get("commit_total", 0),
        commit_limit=perf.get("commit_limit", 0),
        system_cache=perf.get("system_cache", 0),
        kernel_paged=perf.get("kernel_paged", 0),
        kernel_nonpaged=perf.get("kernel_nonpaged", 0),
        handle_count=perf.get("handle_count", 0),
        process_count=perf.get("process_count", 0),
        procs=_read_processes(),
    )
    snap.lists = winmem.memory_lists(perf.get("page_size", 4096))
    raw = winmem.pool_tag_bytes()
    snap.pool_tags = parse_pool_tags(raw) if raw else None
    time.sleep(max(0.0, 0.6 - (time.monotonic() - first_read)))  # فسحة كافية لقياس نشاط المعالج
    _sample_activity(snap.procs, first_read)
    return snap


def reports_dir() -> Path:
    """مجلد حفظ اللقطات والتقارير."""
    return app_dir() / "reports"


def save(snap: Snapshot, label: str = "snapshot") -> Path:
    """يحفظ اللقطة JSON باسم فيه الوقت. يعيد المسار."""
    folder = reports_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(snap.taken or time.time()))
    path = folder / f"{label}-{stamp}.json"
    path.write_text(snap.to_json(), encoding="utf-8")
    return path
