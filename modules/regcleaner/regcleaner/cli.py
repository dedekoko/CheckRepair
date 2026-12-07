"""Command-line scan (read-only), handy for diagnostics:

    python -m regcleaner.cli            # scan all categories, print report
    python -m regcleaner.cli --json     # machine readable
"""

from __future__ import annotations

import json
import sys

from .core.scanners import CATEGORIES, run_scan


def main(argv: list[str]) -> int:
    """Scan every category and print the issues; never modifies anything."""
    errors: list[tuple[str, str]] = []
    issues = run_scan([c.id for c in CATEGORIES], errors=errors)
    for cid, msg in errors:
        print(f"warning: category '{cid}' was not scanned: {msg}", file=sys.stderr)
    if "--json" in argv:
        print(json.dumps([{"category": i.category, "location": i.location,
                           "title": i.title, "evidence": i.evidence, "risk": i.risk}
                          for i in issues], ensure_ascii=False, indent=2))
    else:
        for i in issues:
            print(f"[{i.category}] {i.title}\n    {i.location}\n    missing: {i.evidence}")
        print(f"\n{len(issues)} issue(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
