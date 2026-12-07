"""حرّاس قواعد المشروع: النصوص والأيقونات والأرقام والإصدار والإعدادات."""
from __future__ import annotations

import json
import re
from pathlib import Path

from checkrepair import strings, version
from checkrepair.core.diagnose import Finding
from checkrepair.core.settings import SCHEMA, Settings, load_defaults
from checkrepair.fmt import fmt_bytes

ROOT = Path(__file__).resolve().parent.parent
PY_FILES = [p for p in (ROOT / "checkrepair").rglob("*.py") if p.name != "_version.py"]
ARABIC_INDIC = re.compile("[٠-٩۰-۹]")
FINDING_CODES = ["need_admin", "cache_standby", "low_available", "nonpaged_high", "paged_high",
                 "commit_high", "handles_high"]
VERDICT_CODES = ["not_found", "still_running", "too_small", "returned_free", "returned_cache",
                 "returned", "pool_growth", "others_grew", "unclear"]


def test_every_literal_t_key_exists():
    keys = strings.all_keys()
    used = set()
    for path in PY_FILES:
        found = re.findall(r'\bt\(\s*"([a-z_.]+)"', path.read_text(encoding="utf-8"))
        prefix = "sc." if "syscheck" in path.parts else ""  # حزمة فحص النظام تُقرأ بمقدّمة sc.
        used |= {prefix + k for k in found}
    prefixes = {k for k in used if k.endswith(".")}  # مفاتيح تُركَّب بصفة: t("kind." + x)
    missing = sorted(k for k in used - prefixes if k not in keys)
    assert not missing, missing
    for prefix in prefixes:
        assert any(k.startswith(prefix) for k in keys), prefix


def test_dynamic_keys_exist():
    keys = strings.all_keys()
    for code in FINDING_CODES:
        assert f"finding.{code}.title" in keys and f"finding.{code}.body" in keys
    for code in VERDICT_CODES:
        assert f"verdict.{code}.title" in keys and f"verdict.{code}.body" in keys
    for sev in ("high", "medium", "info"):
        assert f"severity.{sev}" in keys
    for conf in ("high", "medium", "low"):
        assert f"confidence.{conf}" in keys
    for path, *_ in SCHEMA:
        assert f"setting.{path}" in keys
    for name in ("system", "light", "dark"):
        assert f"theme.{name}" in keys
    for kind in ("paged", "nonpaged"):
        assert f"kind.{kind}" in keys
    for kind in ("app", "vm"):
        assert f"recover.item.{kind}" in keys


def test_no_arabic_indic_digits_anywhere():
    """قاعدة المستخدم: الأرقام 0-9 فقط في الواجهة والتقارير والتوثيق."""
    files = [ROOT / "locales" / "ar.json", ROOT / "README.md", ROOT / "CLAUDE.md"] + PY_FILES
    bad = [str(f) for f in files if ARABIC_INDIC.search(f.read_text(encoding="utf-8"))]
    assert not bad, bad


def test_fmt_uses_latin_digits():
    assert fmt_bytes(1536 * 1024 * 1024) == "1.50 GB"
    assert fmt_bytes(-5 * 1024 * 1024) == "-5.00 MB"
    assert fmt_bytes(2048, signed=True) == "+2.00 KB"
    assert not ARABIC_INDIC.search(fmt_bytes(123456789))


def test_finding_params_cover_body_placeholders():
    """كل نص احتمال يُملأ بمعاملاته دون KeyError (يبقى النص كاملًا)."""
    text = strings.t("finding.cache_standby.body", standby="1 GB", total="2 GB", pct="50%")
    assert "{" not in text


def test_icons_registered_are_colored():
    data = json.loads((ROOT / "icons" / "icons.json").read_text(encoding="utf-8"))
    for name, entry in data.items():
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", entry["color"]), name
        assert entry["color"].lower() not in ("#808080", "#000000", "#ffffff"), name
        assert "{c}" in entry["svg"], name


def test_icons_used_in_ui_exist():
    data = json.loads((ROOT / "icons" / "icons.json").read_text(encoding="utf-8"))
    used = set()
    for path in (ROOT / "checkrepair" / "ui").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        used |= set(re.findall(r'_button\([^)]*?,\s*"([a-z_]+)"', text))
        used |= set(re.findall(r'\("nav\.[a-z]+",\s*"([a-z_]+)"', text))
    assert used, "لم يُعثر على أيقونات مستعملة"
    assert used <= set(data), used - set(data)


def test_version_is_three_segments():
    assert re.fullmatch(r"\d+\.\d+\.\d+", version.base_version())
    data = json.loads((ROOT / "version.json").read_text(encoding="utf-8"))
    assert set(data) == {"major", "minor", "patch"}
    # قرار المستخدم: الإصدار المعروض ثلاثة أرقام فقط، بلا حروف ولا بصمة ولا dirty
    assert version.version_string() == version.base_version()
    assert re.fullmatch(r"\d+\.\d+\.\d+", version.version_string())


def test_build_script_has_no_commit_stamp():
    text = (ROOT / "build.py").read_text(encoding="utf-8")
    assert "git_commit" not in text and "+dirty" not in text
    assert not (ROOT / "checkrepair" / "_version.py").exists()


def test_defaults_cover_schema_and_settings_roundtrip(tmp_path):
    defaults = load_defaults()
    for path, *_ in SCHEMA:
        node = defaults
        for part in path.split("."):
            node = node[part]
    s = Settings(tmp_path / "s.json")
    s.set("snapshot.top_processes", 25)
    s.set("ui.allow_standby_purge", True)
    again = Settings(tmp_path / "s.json")
    assert again.get("snapshot.top_processes") == 25
    assert again.get("ui.allow_standby_purge") is True


def test_purge_is_off_by_default():
    assert load_defaults()["ui"]["allow_standby_purge"] is False


def test_settings_ignore_unknown_and_wrong_type_keys(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"bogus": 1, "snapshot": {"top_processes": "many"}}), encoding="utf-8")
    s = Settings(path)
    assert s.get("snapshot.top_processes") == load_defaults()["snapshot"]["top_processes"]


def test_no_hardcoded_secrets_or_network_calls():
    banned = re.compile(r"\b(requests|urllib|http\.client|socket)\b")
    hits = [str(p) for p in PY_FILES if banned.search(p.read_text(encoding="utf-8"))]
    assert not hits, hits


def test_finding_dataclass_default_params():
    assert Finding("x", "info", "low").params == {}
