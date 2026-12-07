"""اختبارات وضع الإصلاح: التخطيط النقي، وتعديل PATH، والموافقة قبل كل إجراء، والنسخة الاحتياطية."""
import re
import subprocess

from checkrepair.tools.syscheck import fixes, registry
from checkrepair.tools.syscheck.models import Finding


def make(key, **fix_data):
    return Finding(key, "registry", "high", "مرتفعة", "عنوان", "شرح", "اقتراح", [], dict(fix_data))


class FakeRunner:
    """منفّذ وهمي يسجّل الأوامر ويعيد رمز خروج محدّدًا لكل أمر أوّله معيّن."""

    def __init__(self, fail=()):
        self.calls = []
        self.fail = set(fail)

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        code = 1 if cmd[0] in self.fail or (len(cmd) > 1 and cmd[1] in self.fail) else 0
        return subprocess.CompletedProcess(cmd, code, stdout="", stderr="خطأ" if code else "")


class FakePathStore:
    def __init__(self, values):
        self.values = dict(values)

    def read(self, scope):
        return self.values[scope], 2

    def write(self, scope, value, value_type):
        self.values[scope] = value


def session(answers, runner=None, admin=True, store=None, tmp="b"):
    replies = iter(answers)
    out = []
    s = fixes.FixSession(
        backup_dir=str(tmp), ask=lambda _: next(replies), say=out.append,
        runner=runner or FakeRunner(), path_store=store, admin=admin,
    )
    return s, out


# ---------- التخطيط ----------

def test_ifeo_finding_plans_backup_and_delete_debugger_value_only():
    found = registry.analyze_ifeo([("cmd.exe", "C:\\hook.exe")])
    actions, manual = fixes.plan_fixes(found)
    assert not manual and len(actions) == 1
    a = actions[0]
    assert a.needs_admin and a.backup_key.endswith("Image File Execution Options\\cmd.exe")
    assert a.steps[0].command[:2] == ["reg", "delete"] and a.steps[0].command[-3:] == ["/v", "Debugger", "/f"]


def test_appinit_plan_sets_flag_to_zero_not_deleting_list():
    found = registry.analyze_appinit("1", "C:\\x.dll", file_exists=lambda p: True)
    (a,), _ = fixes.plan_fixes(found)
    cmd = a.steps[0].command
    assert cmd[:2] == ["reg", "add"] and "LoadAppInit_DLLs" in cmd and cmd[cmd.index("/d") + 1] == "0"


def test_run_entry_in_hkcu_needs_no_admin():
    entry = registry.RegistryValue("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "Up", '"C:\\gone\\u.exe"')
    (a,), _ = fixes.plan_fixes(registry.analyze_run_entries([entry], file_exists=lambda p: False))
    assert not a.needs_admin and a.steps[0].command[-3:] == ["/v", "Up", "/f"]


def test_binary_findings_share_one_dism_then_sfc_action():
    actions, _ = fixes.plan_fixes([make("binary-missing-cmd.exe"), make("binary-sig-powershell.exe")])
    assert len(actions) == 1
    assert [s.command[0] for s in actions[0].steps] == ["DISM", "sfc"]
    assert actions[0].finding_keys == ["binary-missing-cmd.exe", "binary-sig-powershell.exe"]


def test_disk_events_plan_online_chkdsk_on_system_drive():
    (a,), _ = fixes.plan_fixes([make("event-disk-io"), make("event-volsnap")], system_drive="D:")
    assert a.steps[0].command == ["chkdsk", "D:", "/scan"]


def test_findings_without_safe_fix_are_manual():
    actions, manual = fixes.plan_fixes([make("event-nvlddmkm"), make("path-shadow-cmd.exe-c:\\evil"), make("memory-low")])
    assert actions == [] and len(manual) == 3


# ---------- PATH ----------

def test_remove_path_entry_keeps_order_and_ignores_case_quotes_slash():
    new, removed = fixes.remove_path_entry('C:\\A;"C:\\Temp\\X\\";C:\\B;c:\\temp\\x', "C:\\Temp\\X")
    assert removed == 2 and new == "C:\\A;C:\\B"


def test_path_action_writes_new_value_after_backup(tmp_path):
    found = registry.analyze_path(
        # الفحص يتوقف عند System32، فالمجلد المريب يجب أن يسبقه ليُكتشف
        "", "C:\\Users\\me\\Downloads\\bin;C:\\Keep;C:\\Windows\\System32", "C:\\Windows",
        dir_exists=lambda d: False, file_in_dir=lambda d, f: False,
    )
    actions, _ = fixes.plan_fixes(found)
    (a,) = [x for x in actions if x.action_id.startswith("path-user")]
    store = FakePathStore({"user": "C:\\Users\\me\\Downloads\\bin;C:\\Keep;C:\\Windows\\System32"})
    runner = FakeRunner()
    s, _ = session(["ن"], runner=runner, store=store, admin=False, tmp=tmp_path)
    assert s.execute(a) == "done"
    assert store.values["user"] == "C:\\Keep;C:\\Windows\\System32"
    assert runner.calls[0][:2] == ["reg", "export"]


# ---------- الموافقة والتنفيذ ----------

def test_default_answer_is_no_and_nothing_runs(tmp_path):
    (a,), _ = fixes.plan_fixes(registry.analyze_ifeo([("cmd.exe", "C:\\h.exe")]))
    runner = FakeRunner()
    s, _ = session([""], runner=runner, tmp=tmp_path)
    assert s.execute(a) == "skipped" and runner.calls == []


def test_yes_runs_backup_before_change(tmp_path):
    (a,), _ = fixes.plan_fixes(registry.analyze_ifeo([("cmd.exe", "C:\\h.exe")]))
    runner = FakeRunner()
    s, _ = session(["نعم"], runner=runner, tmp=tmp_path)
    assert s.execute(a) == "done"
    assert [c[1] for c in runner.calls] == ["export", "delete"]


def test_failed_backup_blocks_the_change(tmp_path):
    (a,), _ = fixes.plan_fixes(registry.analyze_ifeo([("cmd.exe", "C:\\h.exe")]))
    runner = FakeRunner(fail={"export"})
    s, _ = session(["y"], runner=runner, tmp=tmp_path)
    assert s.execute(a) == "failed"
    assert all(c[1] != "delete" for c in runner.calls)


def test_admin_action_skipped_without_asking_when_not_admin(tmp_path):
    (a,), _ = fixes.plan_fixes([make("binary-missing-cmd.exe")])
    runner = FakeRunner()
    s, _ = session([], runner=runner, admin=False, tmp=tmp_path)  # ask يرمي لو سُئل
    assert s.execute(a) == "skipped" and runner.calls == []


def test_each_action_is_asked_separately_and_stop_ends(tmp_path):
    found = registry.analyze_ifeo([("cmd.exe", "C:\\h.exe"), ("a.exe", "x"), ("b.exe", "y")])
    actions, _ = fixes.plan_fixes(found)
    runner = FakeRunner()
    s, _ = session(["ن", "", "ق"], runner=runner, tmp=tmp_path)
    counts = s.run(actions, [])
    assert counts == {"done": 1, "failed": 0, "skipped": 2}
    assert sum(1 for c in runner.calls if c[1] == "delete") == 1
    assert s.log  # كل قرار مسجّل


def test_fix_texts_use_latin_digits_only():
    s, out = session([], admin=False)
    s.run([], [make("x")])
    assert not re.search(r"[\u0660-\u0669\u06F0-\u06F9]", "\n".join(out))
