"""إغلاق المحدد (بمشغّل مزيَّف: لا يلمس النظام) وأهمية الاستعمال."""
from checkrepair.core import actions, recover, report
from checkrepair.fmt import fmt_age

from .helpers import cfg, proc, snap


def cand(name="chrome.exe", kind="app", **kw):
    return recover.Candidate(name, 1 << 30, 3, kind, **kw)


def test_app_closes_gently_without_force():
    seen = []
    res = actions.close_candidate(cand(), lambda cmd: seen.append(cmd) or 0)
    assert res.ok and seen == [["taskkill", "/IM", "chrome.exe"]]
    assert "/F" not in seen[0]


def test_wsl_vm_uses_shutdown_and_other_vm_refused():
    seen = []
    assert actions.close_candidate(cand("vmmemWSL", "vm"), lambda c: seen.append(c) or 0).ok
    assert seen == [["wsl.exe", "--shutdown"]]
    res = actions.close_candidate(cand("vmmem", "vm"), lambda c: 0)
    assert not res.ok and res.reason == "action.reason.vm_other"


def test_system_and_self_are_refused_and_runner_not_called():
    called = []
    for name in ("svchost.exe", "CheckRepair.exe", "CheckRepair-1.0.2.exe"):
        r = actions.close_candidate(cand(name), lambda c: called.append(c) or 0)
        assert not r.ok
    assert not called


def test_failed_command_reports_reason():
    r = actions.close_candidate(cand(), lambda c: 128)
    assert not r.ok and r.reason == "action.reason.failed"


def test_level_from_activity_window_and_cold_share():
    assert cand(cpu_pct=5.0, has_window=True).level(1.0) == "active"
    assert cand(cpu_pct=0.1, has_window=True, rss=1 << 30).level(1.0) == "open"
    assert cand(cpu_pct=0.1).level(1.0) == "background"
    assert cand().level(1.0) == "unknown"
    c = recover.Candidate("x", 1000, 1, "app", rss=300)
    assert c.cold == 700


def test_analyze_aggregates_usage_and_report_shows_importance():
    p1, p2 = proc(1, "big.exe", 800), proc(2, "big.exe", 400)
    p1.rss, p2.rss = 100 * 1024 * 1024, 100 * 1024 * 1024
    p1.cpu_pct, p2.cpu_pct, p1.has_window, p1.create_time = 0.2, 0.3, True, 1000.0
    rec = recover.analyze(snap(procs=[p1, p2]), cfg())
    c = rec.candidates[0]
    assert c.has_window and c.oldest == 1000.0 and abs(c.cpu_pct - 0.5) < 1e-9
    text = "\n".join(report.candidate_usage_lines(c, rec, now=1000.0 + 3 * 3600 + 20 * 60))
    assert "recover." not in text and "منذ" in text and "0.5%" in text
    full = "\n".join(report.recover_lines(rec))
    assert "الأهمية" in full


def test_fmt_age_number_before_unit_with_arabic_plurals():
    plain = lambda s: s.replace("\u2066", "").replace("\u2069", "")  # noqa: E731
    assert plain(fmt_age(4 * 3600 + 5 * 60)) == "4 ساعات 5 دقائق"
    assert plain(fmt_age(3600 + 60)) == "1 ساعة 1 دقيقة"
    assert plain(fmt_age(2 * 3600)) == "ساعتان"
    assert plain(fmt_age(11 * 3600 + 30 * 60)) == "11 ساعة 30 دقيقة"
    assert plain(fmt_age(2 * 86400 + 3 * 3600 + 5)) == "يومان 3 ساعات"
    assert plain(fmt_age(20)) == "1 دقيقة"


def test_stale_level_when_idle_window_mostly_paged_out():
    c = recover.Candidate("x", 1000, 1, "app", rss=300, cpu_pct=0.0, has_window=True)
    assert c.level(1.0, 0.5) == "stale"
    assert recover.Candidate("x", 1000, 1, "app", rss=900, cpu_pct=0.0, has_window=True).level(1.0, 0.5) == "open"


def test_every_level_has_color_text_and_bar_rule():
    from checkrepair.strings import all_keys
    from checkrepair.ui import theme
    for level in ("active", "open", "stale", "background", "unknown"):
        assert level in theme.LEVEL_COLOR
        assert f"recover.level.{level}" in all_keys() and f"recover.bar.{level}" in all_keys()


def test_mixed_arabic_param_is_not_wrapped_as_ltr():
    """المدّة نص عربي برقم: لو لُفّت كلها LTR لانعكس ترتيبها (الوحدة قبل الرقم)."""
    from checkrepair.strings import t
    age = fmt_age(4 * 3600 + 5 * 60)
    text = t("recover.usage_no_age", resident="1 GB", size="2 GB", cold="1 GB")
    assert "recover." not in text
    out = t("recover.usage", age=age, resident="1 GB", size="2 GB", cold="1 GB")
    assert ("منذ " + age) in out  # المدّة كما هي، بلا LRI حولها
