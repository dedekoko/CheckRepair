from checkrepair.core import recover, report
from checkrepair.fmt import ltr
from checkrepair.strings import t

from .helpers import GIB, MIB, cfg, proc, snap


def lists(free=GIB, standby=4 * GIB, modified=100 * MIB):
    return {"zero": 0, "free": free, "modified": modified, "standby": standby}


def test_vm_and_big_app_are_candidates_system_is_locked():
    s = snap(lists=lists(), procs=[
        proc(1, "vmmemWSL", 17000), proc(2, "chrome.exe", 400), proc(3, "chrome.exe", 300),
        proc(4, "MsMpEng.exe", 900), proc(5, "tiny.exe", 20)])
    r = recover.analyze(s, cfg())
    names = [(c.name.lower(), c.kind, c.count) for c in r.candidates]
    assert names == [("vmmemwsl", "vm", 1), ("chrome.exe", "app", 2)]  # chrome مجموعه 700 فوق العتبة
    assert r.extra == (17000 + 700) * MIB
    assert r.system == 900 * MIB
    assert r.kernel == s.kernel_paged + s.kernel_nonpaged


def test_no_candidates_below_threshold_says_no():
    s = snap(lists=lists(), procs=[proc(1, "a.exe", 100), proc(2, "b.exe", 200)])
    r = recover.analyze(s, cfg())
    assert not r.has_extra
    assert report.recover_lines(r)[0].lstrip("‏") == t("recover.no")


def test_lines_without_lists_skip_standby_detail():
    s = snap(lists=None, procs=[proc(1, "big.exe", 2000)])
    text = "\n".join(report.recover_lines(recover.analyze(s, cfg())))
    assert "Standby" not in text.split("\n")[1]
    assert "big.exe" in text and "recover." not in text


def test_yes_line_names_the_extra_amount():
    s = snap(lists=lists(), procs=[proc(1, "big.exe", 2048)])
    first = report.recover_lines(recover.analyze(s, cfg()))[0]
    assert "2.00 GB" in first


def test_numbers_with_units_are_bidi_isolated():
    text = t("recover.now", available="35.89 GB")
    assert ltr("35.89 GB") in text
    assert ltr("x").startswith("⁦") and ltr("x").endswith("⁩")
