"""اختبارات سلوك قراءة الأحداث ومطابقة القواعد، بلا الاعتماد على سجلّ حقيقي."""
import json
import subprocess

import pytest

from checkrepair.tools.syscheck import events
from checkrepair.tools.syscheck.rules import EVENT_RULES
from checkrepair.tools.syscheck.runner import event_confidence, findings_from_events


def _event(provider, event_id, message="", time="2026-11-20T10:00:00"):
    return events.Event(log="System", provider=provider, event_id=event_id, level="Error", time=time, message=message)


def test_parse_events_handles_empty_and_single_object():
    assert events.parse_events("") == []
    single = json.dumps({"log": "System", "provider": "volsnap", "id": 36, "level": "Error", "time": "t", "message": "m"})
    parsed = events.parse_events(single)
    assert len(parsed) == 1 and parsed[0].event_id == 36


def test_parse_events_skips_bad_records_without_crashing():
    text = json.dumps([{"id": "not-a-number"}, {"log": "System", "provider": "disk", "id": 7}])
    parsed = events.parse_events(text)
    assert [e.event_id for e in parsed] == [7]


def test_nvidia_driver_event_matches_rule():
    matched = events.match_rules([_event("nvlddmkm", 153, "display driver stopped")])
    assert "nvlddmkm" in matched


def test_vboxnetlwf_matches_by_message_text_only():
    matched = events.match_rules([_event("Service Control Manager", 7034, "The VBoxNetLwf service terminated")])
    assert "vboxnetlwf" in matched


def test_kernel_power_requires_event_id_41():
    assert "kernel-power-41" in events.match_rules([_event("Microsoft-Windows-Kernel-Power", 41)])
    assert "kernel-power-41" not in events.match_rules([_event("Microsoft-Windows-Kernel-Power", 42)])


def test_unrelated_event_matches_nothing():
    assert events.match_rules([_event("Some-Random-App", 1000, "hello")]) == {}


def test_query_script_embeds_days_and_limit():
    script = events.build_query_script(days=3, max_events=250)
    assert "AddDays(-3)" in script and "-MaxEvents 250" in script


def test_run_event_query_raises_on_nonzero_exit():
    def fake_runner(*args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="denied")

    with pytest.raises(RuntimeError):
        events.run_event_query(7, 100, runner=fake_runner)


def test_run_event_query_parses_successful_output():
    payload = json.dumps([{"log": "System", "provider": "disk", "id": 51, "level": "Error", "time": "t", "message": "x"}])

    def fake_runner(*args, **kwargs):
        return subprocess.CompletedProcess(args, 0, stdout=payload, stderr="")

    found = events.run_event_query(7, 100, runner=fake_runner)
    assert found[0].event_id == 51


def test_preview_collapses_whitespace_and_truncates():
    text = "a   b\n\nc " * 200
    shown = events.preview(text)
    assert "\n" not in shown and len(shown) <= events.MESSAGE_PREVIEW_CHARS + 1


@pytest.mark.parametrize("count, providers, expected", [(5, True, "مرتفعة"), (1, True, "متوسطة"), (4, False, "منخفضة")])
def test_event_confidence_levels(count, providers, expected):
    assert event_confidence(providers, count) == expected


def test_findings_from_events_caps_evidence_and_sets_count():
    hits = [_event("nvlddmkm", 153, time=f"2026-11-{i:02d}T00:00:00") for i in range(1, 11)]
    findings = findings_from_events({"nvlddmkm": hits})
    assert len(findings) == 1
    assert findings[0].evidence[0].startswith("عدد الأحداث المطابقة: 10")
    assert any("حدثًا مشابهًا" in e for e in findings[0].evidence)


def test_every_rule_has_arabic_text_and_valid_severity():
    valid = {"critical", "high", "medium", "info"}
    for rule in EVENT_RULES:
        assert rule.severity in valid
        assert rule.title and rule.explanation and rule.suggestion
        assert rule.providers or rule.message_terms
