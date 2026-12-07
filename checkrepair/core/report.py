"""تقارير نصّية للّقطة وللحكم، بنصوص `locales/ar.json` (تُنسخ وتُلصق في المحادثة بلا مسارات شخصية)."""
from __future__ import annotations

import time

from ..fmt import fmt_bytes
from ..strings import t
from .diagnose import CloseResult, Finding
from .snapshot import Snapshot


def finding_title(f: Finding) -> str:
    """عنوان الاحتمال."""
    return t(f"finding.{f.code}.title")


def finding_body(f: Finding) -> str:
    """شرح الاحتمال بأدلته (معاملاته)."""
    return t(f"finding.{f.code}.body", **f.params)


def verdict_title(r: CloseResult) -> str:
    """عنوان الحكم."""
    return t(f"verdict.{r.verdict}.title", name=r.name)


def verdict_body(r: CloseResult) -> str:
    """شرح الحكم بأرقامه."""
    sep, empty = t("report.list_sep"), t("report.list_empty")
    tags = sep.join(f"{tag} ({fmt_bytes(size, signed=True)})" for tag, size in r.tags) or empty
    return t(f"verdict.{r.verdict}.body", name=r.name, freed=fmt_bytes(r.freed),
             gain=fmt_bytes(r.gain, signed=True),
             free_gain=fmt_bytes(r.free_gain or 0, signed=True),
             standby_gain=fmt_bytes(r.standby_gain or 0, signed=True),
             pool_gain=fmt_bytes(r.pool_gain, signed=True),
             others=fmt_bytes(r.others), tags=tags,
             pids=sep.join(str(p) for p in r.alive) or empty)


def summary_lines(snap: Snapshot) -> list[str]:
    """أسطر ملخّص الأرقام الأساسية للقطة."""
    standby = fmt_bytes(snap.standby) if snap.standby is not None else t("na")
    return [
        t("sum.physical", used=fmt_bytes(snap.used_phys), total=fmt_bytes(snap.total_phys)),
        t("sum.available", value=fmt_bytes(snap.avail_phys)),
        t("sum.standby", value=standby),
        t("sum.kernel", paged=fmt_bytes(snap.kernel_paged), nonpaged=fmt_bytes(snap.kernel_nonpaged)),
        t("sum.commit", used=fmt_bytes(snap.commit_total), limit=fmt_bytes(snap.commit_limit)),
        t("sum.counts", processes=str(snap.process_count), handles=str(snap.handle_count)),
    ]


def snapshot_report(snap: Snapshot, findings: list[Finding], top_n: int) -> str:
    """تقرير نصّي كامل للقطة: ملخّص، احتمالات بأدلتها، أكبر العمليات."""
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(snap.taken or time.time()))
    lines = [t("report.snapshot_title", when=when), ""]
    lines += summary_lines(snap)
    lines += ["", t("report.findings")]
    if not findings:
        lines.append("  " + t("report.no_findings"))
    for f in findings:
        lines.append(f"  [{t('severity.' + f.severity)} · {t('confidence.' + f.confidence)}] {finding_title(f)}")
        lines.append(f"    {finding_body(f)}")
    lines += ["", t("report.top_processes")]
    for p in snap.top_processes(top_n):
        lines.append(f"  {p.name} (PID {p.pid}): {fmt_bytes(p.private)}")
    return "\n".join(lines) + "\n"


def close_report(r: CloseResult) -> str:
    """تقرير نصّي لحكم «بعد الإغلاق»."""
    return f"{verdict_title(r)}\n{verdict_body(r)}\n"
