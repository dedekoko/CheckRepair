"""`py -m checkrepair`: واجهة بلا معاملات، وسطر أوامر مع أمر فرعي."""
from __future__ import annotations

import sys


def main() -> int:
    """يوزّع بين الواجهة وسطر الأوامر."""
    from .core.logbook import setup_logging
    setup_logging()
    if len(sys.argv) > 1:
        from .cli import main as cli_main
        return cli_main(sys.argv[1:])
    from .ui.main_window import run
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
