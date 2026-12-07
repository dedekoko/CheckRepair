from checkrepair.core import diagnose, pooltags

from .helpers import GIB, MIB, cfg, pool_blob, proc, snap


def codes(findings):
    return [f.code for f in findings]


def test_healthy_snapshot_has_only_standby_info():
    found = diagnose.diagnose(snap(), cfg())
    assert codes(found) == ["cache_standby"]
    assert found[0].severity == "info"


def test_not_admin_adds_need_admin():
    found = diagnose.diagnose(snap(is_admin=False, lists=None), cfg())
    assert codes(found) == ["need_admin"]


def test_low_available_names_top_process():
    s = snap(avail_phys=GIB, lists=None, procs=[proc(1, "big.exe", 9000), proc(2, "small.exe", 10)])
    f = [x for x in diagnose.diagnose(s, cfg()) if x.code == "low_available"][0]
    assert f.params["top_name"] == "big.exe"
    assert f.severity == "medium"


def test_nonpaged_high_with_tag_evidence_has_high_confidence():
    tags = pooltags.parse_pool_tags(pool_blob([("Leak", 0, 0, 0, 5, 0, 900 * MIB)]))
    s = snap(kernel_nonpaged=1500 * MIB, pool_tags=tags)
    f = [x for x in diagnose.diagnose(s, cfg()) if x.code == "nonpaged_high"][0]
    assert f.severity == "high" and f.confidence == "high"
    assert f.params["tag"] == "Leak"
    assert "Leak" in f.params["hint"]


def test_nonpaged_high_without_tags_is_medium_confidence():
    f = [x for x in diagnose.diagnose(snap(kernel_nonpaged=2 * GIB), cfg()) if x.code == "nonpaged_high"][0]
    assert f.confidence == "medium" and f.params["tag"] == "-"


def test_commit_and_handles():
    s = snap(commit_total=31 * GIB, procs=[proc(7, "leaky.exe", 50, handles=90000)])
    got = codes(diagnose.diagnose(s, cfg()))
    assert "commit_high" in got and "handles_high" in got


def test_findings_sorted_by_severity():
    s = snap(kernel_nonpaged=2 * GIB, avail_phys=GIB, is_admin=False, lists=None)
    sev = [f.severity for f in diagnose.diagnose(s, cfg())]
    assert sev == sorted(sev, key={"high": 0, "medium": 1, "info": 2}.get)
