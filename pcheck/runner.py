"""تشغيل كل الفحوص وتجميع النتائج. كل فحص معزول: فشل أحدها لا يوقف البقية.

المخرجات: (الاحتمالات مرتبة، الحقائق، أخطاء الفحوص). لا يعدّل شيئًا في النظام.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from typing import Callable

from . import events, integrity, memory, registry
from .defaults import DEFAULT_DAYS, EVIDENCE_PER_FINDING, MAX_EVENTS
from .models import Finding
from .rules import EVENT_RULES

Runner = Callable[..., subprocess.CompletedProcess]


@dataclass
class ScanResult:
    """نتيجة الفحص الكاملة."""

    findings: list[Finding] = field(default_factory=list)
    facts: dict[str, object] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def event_confidence(rule_has_providers: bool, count: int) -> str:
    """الثقة في احتمال من الأحداث: مزوّد متكرر = مرتفعة، وإلا نصّي = منخفضة.

    المدخلات: هل للقاعدة مزوّد، وعدد الأحداث المطابقة.
    """
    if rule_has_providers and count >= 3:
        return "مرتفعة"
    if rule_has_providers:
        return "متوسطة"
    return "منخفضة"


def findings_from_events(matched: dict[str, list]) -> list[Finding]:
    """يحوّل الأحداث المطابقة لكل قاعدة إلى احتمال مع أدلة محدودة الطول."""
    out: list[Finding] = []
    for rule in EVENT_RULES:
        hits = matched.get(rule.rule_id)
        if not hits:
            continue
        hits = sorted(hits, key=lambda e: e.time, reverse=True)
        evidence = [
            f"{e.time} · {e.provider} · المعرّف {e.event_id} · {events.preview(e.message)}"
            for e in hits[:EVIDENCE_PER_FINDING]
        ]
        if len(hits) > EVIDENCE_PER_FINDING:
            evidence.append(f"… و{len(hits) - EVIDENCE_PER_FINDING} حدثًا مشابهًا")
        evidence.insert(0, f"عدد الأحداث المطابقة: {len(hits)}")
        out.append(
            Finding(
                key=f"event-{rule.rule_id}",
                category=rule.category,
                severity=rule.severity,
                confidence=event_confidence(bool(rule.providers), len(hits)),
                title=rule.title,
                explanation=rule.explanation,
                suggestion=rule.suggestion,
                evidence=evidence,
            )
        )
    return out


def run_all(
    days: int = DEFAULT_DAYS,
    max_events: int = MAX_EVENTS,
    system_root: str | None = None,
    runner: Runner = subprocess.run,
) -> ScanResult:
    """يشغّل فحوص الأحداث والسجلّ والسلامة والذاكرة بالترتيب، ويجمع النتائج.

    المدخلات: مدى الأيام، والحدّ الأقصى، ومجلد ويندوز، ومنفّذ الأوامر (للاختبار).
    كل فحص داخل try: الخطأ يُسجَّل في errors ويبقى الباقي يعمل.
    """
    result = ScanResult()
    root = system_root or os.environ.get("SystemRoot", r"C:\Windows")

    try:
        all_events = events.run_event_query(days, max_events, runner)
        matched = events.match_rules(all_events)
        result.findings += findings_from_events(matched)
        result.facts["الأحداث المقروءة"] = len(all_events)
    except Exception as exc:  # الفحص يسجّل الخطأ ولا ينهار
        result.errors.append(f"قراءة السجلات: {exc}")

    for name, check in (
        ("السجلّ", lambda: registry.run_registry_checks(root)),
        ("سلامة الملفات", lambda: integrity.run_integrity_checks(root, runner)),
    ):
        try:
            found, facts = check()
            result.findings += found
            result.facts.update(facts)
        except Exception as exc:
            result.errors.append(f"{name}: {exc}")

    try:
        stats = memory.read_memory_status()
        found, facts = memory.analyze_memory(stats)
        result.findings += found
        result.facts.update(facts)
    except Exception as exc:
        result.errors.append(f"الذاكرة: {exc}")

    result.findings = sorted(result.findings, key=lambda f: f.sort_key())
    return result
