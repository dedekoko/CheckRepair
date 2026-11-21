"""نقطة الدخول: python -m pcheck. يشغّل الفحص، ويكتب تقرير TXT وHTML، ويطبع الملخّص العربي.

البرنامج للقراءة فقط: لا يصلح ولا يحذف ولا يعدّل شيئًا. كل إصلاح يقترحه يحتاج موافقتك.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime

from .defaults import DEFAULT_DAYS, MAX_EVENTS, REPORT_DIR_NAME
from .report import render_html, render_text
from .runner import run_all
from .version import display_version


def main(argv: list[str] | None = None) -> int:
    """يحلّل الوسائط ويشغّل الفحص. يُرجع رمز الخروج: 0 عند الإتمام.

    المدخلات: وسائط سطر الأوامر (اختياري للاختبار). المخرجات: رمز خروج صحيح دائمًا.
    """
    parser = argparse.ArgumentParser(prog="pcheck", description="تشيك ماي بي سي: فحص أخطاء ويندوز وتنبيه عليها (للقراءة فقط).")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help="عدد الأيام الماضية للفحص")
    parser.add_argument("--max-events", type=int, default=MAX_EVENTS, help="أقصى عدد أحداث يُقرأ")
    parser.add_argument("--out", default=REPORT_DIR_NAME, help="مجلد حفظ التقرير")
    args = parser.parse_args(argv)

    sys.stdout.reconfigure(encoding="utf-8")
    version = display_version()
    print(f"تشيك ماي بي سي {version}: جارٍ الفحص (آخر {args.days} أيام)…")
    result = run_all(days=args.days, max_events=args.max_events)

    os.makedirs(args.out, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    txt_path = os.path.join(args.out, f"report-{stamp}.txt")
    html_path = os.path.join(args.out, f"report-{stamp}.html")
    text = render_text(result.findings, result.facts, version, result.errors)
    with open(txt_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(render_html(result.findings, result.facts, version, result.errors))

    print(text)
    print(f"\nحُفظ التقرير: {os.path.abspath(html_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
