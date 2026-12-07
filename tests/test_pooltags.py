from checkrepair.core import pooltags

from .helpers import MIB, pool_blob


def test_entry_size_is_40_bytes():
    assert pooltags._ENTRY.size == 40
    assert pooltags._HEADER.size == 8


def test_parse_roundtrip():
    blob = pool_blob([("Ntff", 10, 4, 0, 100, 20, 5 * MIB), ("File", 0, 0, 2 * MIB, 7, 7, 0)])
    tags = pooltags.parse_pool_tags(blob)
    assert [t.tag for t in tags] == ["Ntff", "File"]
    assert tags[0].nonpaged_used == 5 * MIB
    assert tags[0].outstanding("nonpaged") == 80
    assert tags[1].paged_used == 2 * MIB


def test_parse_truncated_buffer_is_safe():
    blob = pool_blob([("Ntff", 1, 0, 0, 1, 0, 10)])
    assert pooltags.parse_pool_tags(blob[:30]) == []
    assert pooltags.parse_pool_tags(b"") == []


def test_non_printable_tag_becomes_dots():
    blob = pool_blob([("A\x01B ", 0, 0, 1, 0, 0, 0)])
    assert pooltags.parse_pool_tags(blob)[0].tag == "A.B "


def test_top_by_and_growth():
    before = pooltags.parse_pool_tags(pool_blob([("AAAA", 0, 0, 0, 1, 0, 10 * MIB), ("BBBB", 0, 0, 0, 1, 0, 5 * MIB)]))
    after = pooltags.parse_pool_tags(pool_blob([("AAAA", 0, 0, 0, 1, 0, 11 * MIB), ("BBBB", 0, 0, 0, 1, 0, 105 * MIB),
                                                ("CCCC", 0, 0, 0, 1, 0, 30 * MIB)]))
    assert pooltags.top_by(after, "nonpaged", 1)[0].tag == "BBBB"
    grown = pooltags.growth(before, after, "nonpaged")
    assert grown[0] == ("BBBB", 100 * MIB)
    assert ("CCCC", 30 * MIB) in grown


def test_driver_search_command_is_sanitized():
    cmd = pooltags.driver_search_command('Nt"f;&')
    assert 'findstr' in cmd and ";" not in cmd and "&" not in cmd and cmd.count('"') == 4
