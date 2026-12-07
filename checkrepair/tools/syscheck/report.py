"""بناء التقرير: نص عربي للطرفية، وHTML بمظهر Fluent بأكورديونات مغلقة وأسهم.

كل احتمال يعرض عنوانه وخطورته وثقته، ويُطوى تفاصيله (الشرح والأدلة والاقتراح) تحته.
التقرير لا يغيّر أي شيء في النظام.
"""
from __future__ import annotations

import html
from datetime import datetime

from .i18n import t
from .models import CONFIDENCE_RANK, SEVERITY_LABEL, Finding

HTML_STYLE = """
:root { --bg:#f3f3f3; --card:#ffffff; --text:#1b1b1b; --muted:#5f5f5f; --line:#d1d1d1; --accent:#0f6cbd; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) { --bg:#202020; --card:#2b2b2b; --text:#f3f3f3; --muted:#c2c2c2; --line:#3d3d3d; --accent:#4cc2ff; }
}
:root[data-theme="dark"] { --bg:#202020; --card:#2b2b2b; --text:#f3f3f3; --muted:#c2c2c2; --line:#3d3d3d; --accent:#4cc2ff; }
body { background:var(--bg); color:var(--text); font-family:"Segoe UI Variable","Segoe UI",Tahoma,sans-serif; margin:0; padding:16px; direction:rtl; }
h1 { font-size:22px; margin:8px 0 12px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px 16px; margin-bottom:12px; }
.meta { color:var(--muted); font-size:13px; }
details { border:1px solid var(--line); border-radius:6px; margin:8px 0; background:var(--card); }
summary { cursor:pointer; padding:10px 12px; list-style:none; display:flex; align-items:center; gap:8px; }
summary::-webkit-details-marker { display:none; }
summary::before { content:"\\25B6"; font-size:11px; color:var(--accent); transition:transform .15s; }
details[open] > summary::before { transform:rotate(-90deg); }
.body { padding:4px 14px 12px; font-size:14px; line-height:1.7; }
.dot { width:10px; height:10px; border-radius:50%; display:inline-block; flex:0 0 auto; }
.critical { background:#c42b1c; } .high { background:#f7630c; } .medium { background:#fdb900; } .info { background:#0f6cbd; }
.tools { margin:8px 0; }
button { font-family:inherit; border:1px solid var(--line); background:var(--card); color:var(--text); border-radius:4px; padding:6px 12px; cursor:pointer; }
button:focus-visible { outline:2px solid var(--accent); }
code { direction:ltr; display:inline-block; background:var(--bg); padding:1px 4px; border-radius:3px; word-break:break-all; }
"""

HTML_SCRIPT = """
function toggleAll(open){ document.querySelectorAll('details').forEach(d => d.open = open); }
"""


def render_text(findings: list[Finding], facts: dict[str, object], version: str, errors: list[str]) -> str:
    """يبني التقرير النصي العربي: الملخّص أولًا ثم الاحتمالات مرتبةً بالدليل.

    المدخلات: الاحتمالات مرتبة، والحقائق، ونص الإصدار، وأخطاء الفحوص إن وُجدت.
    """
    lines = [
        t("report.title"),
        t("report.version", version=version),
        t("report.date", date=f"{datetime.now():%Y-%m-%d %H:%M}"),
        "",
        t("report.facts_heading"),
    ]
    lines += [f"  - {k}: {v}" for k, v in facts.items()]
    lines += ["", t("report.count", count=len(findings)), ""]
    if not findings:
        lines.append(t("report.none_found"))
    for index, f in enumerate(findings, 1):
        lines += [
            f"{index}. [{SEVERITY_LABEL.get(f.severity, f.severity)}] {f.title}",
            "   " + t("report.confidence_category", confidence=f.confidence, category=f.category),
            "   " + t("report.explanation", text=f.explanation),
        ]
        lines += ["   " + t("report.evidence_line", text=e) for e in f.evidence]
        lines.append("   " + t("report.suggestion", text=f.suggestion))
        lines.append("")
    if errors:
        lines += [t("report.errors_heading")] + [f"  - {e}" for e in errors]
    lines.append(t("report.no_fix"))
    return "\n".join(lines)


def render_html(findings: list[Finding], facts: dict[str, object], version: str, errors: list[str]) -> str:
    """يبني صفحة HTML مستقلة: الاحتمالات أكورديونات مغلقة، مع زرّي فتح الكل وطيّ الكل.

    كل عنصر نصي يمرّ بـ html.escape لمنع أي حقن من أسماء الأحداث أو المسارات.
    """
    esc = html.escape
    parts = [
        "<!doctype html><html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\">",
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
        f"<title>{esc(t('report.title'))}</title><style>{HTML_STYLE}</style></head><body>",
        f"<h1>{esc(t('report.title'))}</h1>",
        f"<div class=\"meta\">{esc(t('report.html_version', version=version, date=f'{datetime.now():%Y-%m-%d %H:%M}'))}</div>",
        f"<div class=\"card\"><h3 style=\"margin:0 0 8px\">{esc(t('report.facts_title'))}</h3><ul>",
    ]
    parts += [f"<li>{esc(str(k))}: {esc(str(v))}</li>" for k, v in facts.items()]
    parts += [
        "</ul></div>",
        f"<div class=\"tools\"><button onclick=\"toggleAll(true)\">{esc(t('report.open_all'))}</button> "
        f"<button onclick=\"toggleAll(false)\">{esc(t('report.close_all'))}</button></div>",
        f"<div class=\"card\"><b>{esc(t('report.count', count=len(findings)))}</b></div>",
    ]
    if not findings:
        parts.append(f"<div class=\"card\">{esc(t('report.none_found'))}</div>")
    for f in findings:
        parts += [
            f"<details><summary><span class=\"dot {esc(f.severity)}\"></span>"
            f"<span>{esc(f.title)}</span><span class=\"meta\">· {esc(SEVERITY_LABEL.get(f.severity, f.severity))}"
            f" · {esc(t('report.html_confidence', confidence=f.confidence))}</span></summary><div class=\"body\">",
            f"<p>{esc(f.explanation)}</p>",
            f"<p><b>{esc(t('report.evidence_heading'))}</b></p><ul>",
        ]
        parts += [f"<li><code>{esc(e)}</code></li>" for e in f.evidence]
        parts += [f"</ul><p><b>{esc(t('report.suggestion_heading'))}</b> {esc(f.suggestion)}</p></div></details>"]
    if errors:
        parts.append(f"<div class=\"card\"><b>{esc(t('report.errors_heading'))}</b><ul>")
        parts += [f"<li>{esc(e)}</li>" for e in errors]
        parts.append("</ul></div>")
    parts.append(f"<p class=\"meta\">{esc(t('report.no_fix'))}</p>")
    parts.append(f"<script>{HTML_SCRIPT}</script></body></html>")
    return "".join(parts)


def sort_findings(findings: list[Finding]) -> list[Finding]:
    """يرتّب الاحتمالات حسب الخطورة ثم الثقة. يعيد قائمة جديدة."""
    return sorted(findings, key=lambda f: f.sort_key())
