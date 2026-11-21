"""قراءة سجلات الأحداث (System وApplication) عبر PowerShell ومطابقتها مع قواعد rules.py.

يعتمد على Get-WinEvent لأنه يقرأ السجلات بلا إذن مدير في الغالب. الدوال النقية
(parse_events وmatch_rules) مستقلة عن النظام لتسهيل الاختبار.
"""
from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import dataclass
from typing import Callable, Iterable

from .rules import EVENT_RULES, EventRule

MESSAGE_PREVIEW_CHARS = 300


@dataclass(frozen=True)
class Event:
    """حدث واحد من سجلّ ويندوز. الرسالة تُحفظ كاملة للمطابقة، وتُعرض مقتطعة."""

    log: str
    provider: str
    event_id: int
    level: str
    time: str
    message: str


def build_query_script(days: int, max_events: int) -> str:
    """يبني سكربت PowerShell يُرجع الأحداث الحرجة والأخطاء والتحذيرات كـ JSON.

    المدخلات: عدد الأيام الماضية، والحدّ الأقصى للأحداث المقروءة.
    المخرجات: نص السكربت. يُرجع مصفوفة فارغة إن لم توجد أحداث أو تعذّرت القراءة.
    """
    return f"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
$start = (Get-Date).AddDays(-{int(days)})
try {{
    $ev = Get-WinEvent -FilterHashtable @{{ LogName = 'System','Application'; StartTime = $start; Level = 1,2,3 }} -MaxEvents {int(max_events)}
}} catch {{ $ev = @() }}
$out = @($ev | ForEach-Object {{
    [pscustomobject]@{{
        log = $_.LogName
        provider = $_.ProviderName
        id = [int]$_.Id
        level = $_.LevelDisplayName
        time = $_.TimeCreated.ToString('yyyy-MM-ddTHH:mm:ss')
        message = [string]$_.Message
    }}
}})
ConvertTo-Json -InputObject $out -Compress -Depth 3
"""


def parse_events(text: str) -> list[Event]:
    """يحوّل مخرجات JSON لسكربت الاستعلام إلى قائمة أحداث.

    المدخلات: نص JSON (قد يكون فارغًا). المخرجات: قائمة Event، فارغة إن لم يوجد شيء.
    يتجاهل السجلات التالفة بدل أن يوقف الفحص كله.
    """
    text = (text or "").strip()
    if not text:
        return []
    data = json.loads(text)
    if isinstance(data, dict):  # ConvertTo-Json يُرجع كائنًا واحدًا إن كان الناتج عنصرًا واحدًا
        data = [data]
    events: list[Event] = []
    for item in data:
        try:
            events.append(
                Event(
                    log=str(item.get("log", "")),
                    provider=str(item.get("provider", "")),
                    event_id=int(item.get("id", 0)),
                    level=str(item.get("level", "")),
                    time=str(item.get("time", "")),
                    message=str(item.get("message", "")),
                )
            )
        except (TypeError, ValueError):
            continue
    return events


def run_event_query(
    days: int,
    max_events: int,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> list[Event]:
    """ينفّذ الاستعلام عبر powershell.exe ويُرجع الأحداث.

    المدخلات: عدد الأيام، والحدّ الأقصى، ومنفّذ اختياري للاختبار.
    يرمي RuntimeError إن فشل PowerShell، لتسجيل الخطأ كنتيجة فحص لا كانهيار.
    """
    script = build_query_script(days, max_events)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    proc = runner(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"فشل استعلام السجلات (رمز الخروج {proc.returncode}): {proc.stderr.strip()[:200]}")
    return parse_events(proc.stdout)


def _rule_matches(rule: EventRule, event: Event) -> bool:
    """هل يطابق الحدث القاعدة؟ يشترط المعرّف إن حُدّد، ثم المزوّد أو نص الرسالة."""
    if rule.event_ids and event.event_id not in rule.event_ids:
        return False
    provider_hit = any(p.lower() in event.provider.lower() for p in rule.providers)
    message_hit = any(term.lower() in event.message.lower() for term in rule.message_terms)
    return provider_hit or message_hit


def match_rules(events: Iterable[Event], rules: tuple[EventRule, ...] = EVENT_RULES) -> dict[str, list[Event]]:
    """يُرجع لكل قاعدة مطابقة قائمة أحداثها، والقواعد بلا مطابقة لا تظهر.

    المدخلات: أحداث وقواعد. المخرجات: قاموس من معرّف القاعدة إلى أحداثها.
    """
    matched: dict[str, list[Event]] = {}
    for event in events:
        for rule in rules:
            if _rule_matches(rule, event):
                matched.setdefault(rule.rule_id, []).append(event)
    return matched


def preview(message: str) -> str:
    """يقتطع نص الرسالة لعرضه كدليل، ويحذف الأسطر الفارغة المتكررة."""
    collapsed = " ".join(message.split())
    if len(collapsed) <= MESSAGE_PREVIEW_CHARS:
        return collapsed
    return collapsed[:MESSAGE_PREVIEW_CHARS] + "…"
