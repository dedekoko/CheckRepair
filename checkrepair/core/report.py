"""تقارير نصّية للّقطة وللحكم، بنصوص `locales/ar.json` (تُنسخ وتُلصق في المحادثة بلا مسارات شخصية)."""
from __future__ import annotations

import time

from ..fmt import fmt_age, fmt_bytes, ltr, rtl_line
from ..strings import t
from .diagnose import CloseResult, Finding
from .recover import Candidate, Recoverable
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
    return [rtl_line(ln) for ln in [
        t("sum.physical", used=fmt_bytes(snap.used_phys), total=fmt_bytes(snap.total_phys)),
        t("sum.available", value=fmt_bytes(snap.avail_phys)),
        t("sum.standby", value=standby),
        t("sum.kernel", paged=fmt_bytes(snap.kernel_paged), nonpaged=fmt_bytes(snap.kernel_nonpaged)),
        t("sum.commit", used=fmt_bytes(snap.commit_total), limit=fmt_bytes(snap.commit_limit)),
        t("sum.counts", processes=str(snap.process_count), handles=str(snap.handle_count)),
    ]]


def candidate_usage_lines(c: Candidate, rec: Recoverable, now: float | None = None) -> list[str]:
    """أسطر أهمية استعمال مرشّح: مستوى الأهمية، ومدة التشغيل، والمقيم فعلًا مقابل المنقول للقرص."""
    level = c.level(rec.active_cpu_pct, rec.idle_cold_ratio)
    cpu = "" if c.cpu_pct < 0 else ltr(f"{c.cpu_pct:.1f}%")
    lines = [t(f"recover.level.{level}", cpu=cpu)]
    parts = dict(resident=fmt_bytes(c.rss), size=fmt_bytes(c.private), cold=fmt_bytes(c.cold))
    if c.oldest:
        age = fmt_age((now or time.time()) - c.oldest)
        lines.append(t("recover.usage", age=age, **parts))
    else:
        lines.append(t("recover.usage_no_age", **parts))
    return lines


def candidate_detail(c: Candidate) -> str:
    """نص شرح مرشّح واحد (ما يعنيه إغلاقه) من مفتاح نوعه."""
    return rtl_line(t(f"recover.item.{c.kind}", name=c.name, size=fmt_bytes(c.private), count=str(c.count)))


def recover_lines(rec: Recoverable, items: bool = True) -> list[str]:
    """أسطر قسم «ما الذي يمكن استرجاعه؟»: الجواب (نعم/لا) ثم التفصيل بأرقامه.

    `items=False` يحذف أسطر المرشّحين (تعرضها الواجهة كمربعات اختيار بأهميتها).
    """
    lines = [t("recover.yes", extra=fmt_bytes(rec.extra)) if rec.has_extra else t("recover.no")]
    lines.append(t("recover.now", available=fmt_bytes(rec.available)))
    if rec.free is not None and rec.standby is not None:
        lines.append(t("recover.now_detail", free=fmt_bytes(rec.free), standby=fmt_bytes(rec.standby)))
    if rec.modified:
        lines.append(t("recover.modified", modified=fmt_bytes(rec.modified)))
    for c in rec.candidates if items else []:
        lines.append(candidate_detail(c))
        lines += ["   " + ln for ln in candidate_usage_lines(c, rec)]
    lines.append(t("recover.locked", kernel=fmt_bytes(rec.kernel), system=fmt_bytes(rec.system)))
    return [rtl_line(ln) for ln in lines]


def snapshot_report(snap: Snapshot, findings: list[Finding], top_n: int,
                    rec: Recoverable | None = None) -> str:
    """تقرير نصّي كامل للقطة: ملخّص، ما يمكن استرجاعه، احتمالات بأدلتها، أكبر العمليات."""
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(snap.taken or time.time()))
    lines = [t("report.snapshot_title", when=when), ""]
    lines += summary_lines(snap)
    if rec is not None:
        lines += ["", t("report.recover")] + ["  " + ln for ln in recover_lines(rec)]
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
