"""منطق التشخيص النقي: احتمالات بأدلة من لقطة، وحكم «بعد إغلاق برنامج» من لقطتين.

لا يلمس النظام ولا الواجهة، فيُختبر كله بلقطات مصطنعة. العتبات كلها من الإعدادات (`cfg`)، والنصوص من
`locales/ar.json` بمفاتيح `finding.<code>.*` و`verdict.<code>.*`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import pooltags
from .snapshot import ProcInfo, Snapshot

_MIB = 1024 * 1024


@dataclass
class Finding:
    """احتمال واحد: رمزه (يحدّد النص)، خطورته، ثقته، ومعاملات النص (أدلة)."""

    code: str
    severity: str  # high | medium | info
    confidence: str  # high | medium | low
    params: dict[str, str] = field(default_factory=dict)


def _top_tag(snap: Snapshot, kind: str) -> pooltags.PoolTag | None:
    """أكبر وسم استعمالًا في نوع التجمّع إن توفّرت الوسوم."""
    if not snap.pool_tags:
        return None
    ranked = pooltags.top_by(snap.pool_tags, kind, 1)
    return ranked[0] if ranked else None


def diagnose(snap: Snapshot, cfg: dict) -> list[Finding]:
    """احتمالات اللقطة مرتّبة بالخطورة. المدخلات: لقطة وقسم `diagnose` من الإعدادات."""
    from ..fmt import fmt_bytes, fmt_pct

    out: list[Finding] = []
    total = snap.total_phys or 1

    if snap.lists is None or snap.pool_tags is None:
        # الشرط على ما تعذّرت قراءته فعلًا لا على IsUserAnAdmin: قد تُمنح الامتيازات بلا صفة مدير كاملة
        out.append(Finding("need_admin", "info", "high"))

    standby = snap.standby
    if standby is not None and standby / total >= cfg["standby_info_ratio"]:
        out.append(Finding("cache_standby", "info", "high", {
            "standby": fmt_bytes(standby), "total": fmt_bytes(total),
            "pct": fmt_pct(standby / total)}))

    if snap.total_phys and snap.avail_phys / total < cfg["low_available_ratio"]:
        top = snap.top_processes(1)
        out.append(Finding("low_available", "medium", "medium", {
            "avail": fmt_bytes(snap.avail_phys), "pct": fmt_pct(snap.avail_phys / total),
            "top_name": top[0].name if top else "-",
            "top_size": fmt_bytes(top[0].private) if top else "-"}))

    for kind, size, warn_key, code in (
            ("nonpaged", snap.kernel_nonpaged, "nonpaged_warn_mib", "nonpaged_high"),
            ("paged", snap.kernel_paged, "paged_warn_mib", "paged_high")):
        if size >= cfg[warn_key] * _MIB:
            tag = _top_tag(snap, kind)
            out.append(Finding(code, "high", "high" if tag else "medium", {
                "size": fmt_bytes(size), "limit": fmt_bytes(cfg[warn_key] * _MIB),
                "tag": tag.tag if tag else "-",
                "tag_used": fmt_bytes(tag.used(kind)) if tag else "-",
                "hint": pooltags.driver_search_command(tag.tag) if tag else "-"}))

    if snap.commit_limit and snap.commit_total / snap.commit_limit >= cfg["commit_warn_ratio"]:
        out.append(Finding("commit_high", "medium", "medium", {
            "used": fmt_bytes(snap.commit_total), "limit": fmt_bytes(snap.commit_limit),
            "pct": fmt_pct(snap.commit_total / snap.commit_limit)}))

    heavy = max(snap.procs, key=lambda p: p.handles, default=None)
    if heavy and heavy.handles >= cfg["handles_warn"]:
        out.append(Finding("handles_high", "medium", "medium", {
            "name": heavy.name, "pid": str(heavy.pid), "count": str(heavy.handles)}))

    order = {"high": 0, "medium": 1, "info": 2}
    out.sort(key=lambda f: order[f.severity])
    return out


@dataclass
class CloseResult:
    """حكم «بعد الإغلاق»: الرمز (`verdict.<code>`) وأرقام الدليل بالبايت."""

    verdict: str
    name: str
    freed: int = 0
    gain: int = 0
    free_gain: int | None = None
    standby_gain: int | None = None
    pool_gain: int = 0
    others: int = 0
    tags: list[tuple[str, int]] = field(default_factory=list)
    alive: list[int] = field(default_factory=list)


def matches_name(proc: ProcInfo, name: str) -> bool:
    """مطابقة اسم العملية دون حساسية حالة ودون لاحقة .exe."""
    def norm(value: str) -> str:
        value = value.lower()
        return value[:-4] if value.endswith(".exe") else value
    return norm(proc.name) == norm(name)


def analyze_close(before: Snapshot, after: Snapshot, name: str, cfg: dict) -> CloseResult:
    """يحكم على ما حدث للذاكرة بعد إغلاق عملية بالاسم `name` بين اللقطتين.

    الحالات: not_found (لم تكن تعمل قبل)، still_running (ما زالت تعمل)، too_small (أصغر من العتبة)،
    returned_free (عادت حرّة)، returned_cache (عادت لكن معظمها كاش Standby قابل للاسترداد)،
    returned (عادت، بلا تفصيل لأن القوائم غير متاحة)، pool_growth (نما تجمّع النواة)،
    others_grew (نمت عمليات أخرى)، unclear (لا تفسير بالأدلة).
    """
    mine = [p for p in before.procs if matches_name(p, name)]
    if not mine:
        return CloseResult("not_found", name)
    alive = [p.pid for p in after.procs if matches_name(p, name)]
    if alive:
        return CloseResult("still_running", name, alive=alive)

    freed = sum(p.private for p in mine)
    if freed < cfg["close_min_mib"] * _MIB:
        return CloseResult("too_small", name, freed=freed)

    gain = after.avail_phys - before.avail_phys
    pool_gain = (after.kernel_paged + after.kernel_nonpaged) - (before.kernel_paged + before.kernel_nonpaged)
    free_gain = standby_gain = None
    if before.lists is not None and after.lists is not None:
        free_gain = (after.lists["free"] + after.lists["zero"]) - (before.lists["free"] + before.lists["zero"])
        standby_gain = after.lists["standby"] - before.lists["standby"]
    result = CloseResult("unclear", name, freed=freed, gain=gain, free_gain=free_gain,
                         standby_gain=standby_gain, pool_gain=pool_gain)

    if gain >= freed * cfg["close_recovered_ratio"]:
        if free_gain is None or standby_gain is None:
            result.verdict = "returned"
        else:
            result.verdict = "returned_cache" if standby_gain > free_gain else "returned_free"
        return result

    missing = freed - gain
    if before.pool_tags is not None and after.pool_tags is not None:
        kind = "nonpaged" if after.kernel_nonpaged - before.kernel_nonpaged >= \
            after.kernel_paged - before.kernel_paged else "paged"
        result.tags = pooltags.growth(before.pool_tags, after.pool_tags, kind)
    if pool_gain >= cfg["close_pool_growth_mib"] * _MIB and pool_gain >= missing * 0.5:
        result.verdict = "pool_growth"
        return result

    old_private = {p.pid: p.private for p in before.procs}
    result.others = sum(max(p.private - old_private.get(p.pid, 0), 0) for p in after.procs)
    if result.others >= missing * 0.5:
        result.verdict = "others_grew"
    return result
