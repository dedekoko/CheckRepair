"""سطر الأوامر: لقطة، قبل/بعد إغلاق برنامج، تفريغ Standby (بتأكيد صريح)، الإصدار."""
from __future__ import annotations

import argparse
import sys
import time

from .core import diagnose, recover, report, snapshot, winmem
from .core.settings import Settings
from .strings import t
from .version import version_string


def _print_snapshot(args: argparse.Namespace, settings: Settings) -> int:
    """أمر `snapshot`: يطبع التقرير أو JSON، ويحفظ اللقطة اختياريًّا."""
    snap = snapshot.capture()
    if args.save:
        print(t("cli.saved", path=str(snapshot.save(snap))))
    if args.json:
        print(snap.to_json())
        return 0
    cfg = settings.diagnose_cfg()
    findings = diagnose.diagnose(snap, cfg)
    print(report.snapshot_report(snap, findings, settings.get("snapshot.top_processes"),
                                 recover.analyze(snap, cfg)))
    return 0


def _after_close(args: argparse.Namespace, settings: Settings) -> int:
    """أمر `after-close`: لقطة قبل، ينتظر المستخدم يغلق البرنامج، ثم لقطة بعد وحكم."""
    cfg = settings.diagnose_cfg()
    before = snapshot.capture()
    if not any(diagnose.matches_name(p, args.name) for p in before.procs):
        print(report.close_report(diagnose.analyze_close(before, before, args.name, cfg)))
        return 1
    input(t("cli.close_now", name=args.name))
    settle = args.settle if args.settle is not None else cfg["close_settle_seconds"]
    for left in range(settle, 0, -1):
        print(t("cli.countdown", seconds=str(left)), end="\r", flush=True)
        time.sleep(1)
    after = snapshot.capture()
    print(report.close_report(diagnose.analyze_close(before, after, args.name, cfg)))
    return 0


def _purge(args: argparse.Namespace) -> int:
    """أمر `purge-standby`: لا ينفّذ إلا مع `--yes`، ويحذّر أن الكاش سيُمحى."""
    if not args.yes:
        print(t("cli.purge_warning"))
        return 2
    ok = winmem.purge_standby()
    print(t("cli.purge_ok" if ok else "cli.purge_failed"))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    """نقطة الدخول: بلا أمر تُفتح الواجهة (من __main__)."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="checkrepair", description=t("cli.description"))
    sub = parser.add_subparsers(dest="cmd")
    snap = sub.add_parser("snapshot", help=t("cli.help_snapshot"))
    snap.add_argument("--json", action="store_true")
    snap.add_argument("--save", action="store_true")
    close = sub.add_parser("after-close", help=t("cli.help_close"))
    close.add_argument("name")
    close.add_argument("--settle", type=int, default=None)
    purge = sub.add_parser("purge-standby", help=t("cli.help_purge"))
    purge.add_argument("--yes", action="store_true")
    sub.add_parser("version", help=t("cli.help_version"))
    args = parser.parse_args(argv)

    settings = Settings()
    if args.cmd == "snapshot":
        return _print_snapshot(args, settings)
    if args.cmd == "after-close":
        return _after_close(args, settings)
    if args.cmd == "purge-standby":
        return _purge(args)
    if args.cmd == "version":
        print(version_string())
        return 0
    parser.print_help()
    return 0
