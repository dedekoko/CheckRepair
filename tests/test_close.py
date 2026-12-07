from checkrepair.core import diagnose, pooltags

from .helpers import GIB, MIB, cfg, pool_blob, proc, snap


def lists(free, standby):
    return {"zero": 0, "free": free, "modified": 0, "standby": standby}


def before_snap(**kw):
    return snap(avail_phys=8 * GIB, lists=lists(2 * GIB, 3 * GIB),
                procs=[proc(10, "App.exe", 1000), proc(11, "App.exe", 500), proc(20, "other.exe", 300)], **kw)


def test_not_found():
    r = diagnose.analyze_close(before_snap(), before_snap(), "ghost.exe", cfg())
    assert r.verdict == "not_found"


def test_still_running():
    after = snap(procs=[proc(10, "app", 1000)])
    r = diagnose.analyze_close(before_snap(), after, "APP.EXE", cfg())
    assert r.verdict == "still_running" and r.alive == [10]


def test_too_small():
    b = snap(procs=[proc(1, "tiny.exe", 10)])
    a = snap(procs=[])
    assert diagnose.analyze_close(b, a, "tiny", cfg()).verdict == "too_small"


def test_returned_free():
    after = snap(avail_phys=8 * GIB + 1400 * MIB, lists=lists(2 * GIB + 1400 * MIB, 3 * GIB),
                 procs=[proc(20, "other.exe", 300)])
    r = diagnose.analyze_close(before_snap(), after, "app.exe", cfg())
    assert r.verdict == "returned_free"
    assert r.freed == 1500 * MIB


def test_returned_cache_when_standby_took_it():
    after = snap(avail_phys=8 * GIB + 1400 * MIB, lists=lists(2 * GIB + 100 * MIB, 3 * GIB + 1300 * MIB),
                 procs=[proc(20, "other.exe", 300)])
    assert diagnose.analyze_close(before_snap(), after, "app.exe", cfg()).verdict == "returned_cache"


def test_returned_without_lists():
    b = snap(lists=None, procs=[proc(10, "app.exe", 1000)])
    a = snap(lists=None, avail_phys=8 * GIB + 900 * MIB, procs=[])
    assert diagnose.analyze_close(b, a, "app.exe", cfg()).verdict == "returned"


def test_pool_growth_with_tag_evidence():
    tb = pooltags.parse_pool_tags(pool_blob([("Leak", 0, 0, 0, 1, 0, 10 * MIB)]))
    ta = pooltags.parse_pool_tags(pool_blob([("Leak", 0, 0, 0, 9, 0, 910 * MIB)]))
    b = snap(pool_tags=tb, procs=[proc(10, "app.exe", 1000)])
    a = snap(avail_phys=8 * GIB + 50 * MIB, kernel_nonpaged=200 * MIB + 900 * MIB, pool_tags=ta, procs=[])
    r = diagnose.analyze_close(b, a, "app.exe", cfg())
    assert r.verdict == "pool_growth"
    assert r.tags[0][0] == "Leak"


def test_others_grew():
    b = snap(procs=[proc(10, "app.exe", 1000), proc(20, "other.exe", 300)])
    a = snap(avail_phys=8 * GIB + 100 * MIB, procs=[proc(20, "other.exe", 1100)])
    assert diagnose.analyze_close(b, a, "app.exe", cfg()).verdict == "others_grew"


def test_unclear_when_nothing_explains():
    b = snap(procs=[proc(10, "app.exe", 1000)])
    a = snap(avail_phys=8 * GIB + 100 * MIB, procs=[])
    assert diagnose.analyze_close(b, a, "app.exe", cfg()).verdict == "unclear"
