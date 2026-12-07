"""تنسيق الأرقام والأحجام. الأرقام دائمًا 0-9 (قاعدة المستخدم)، لا هندية ولا حسب لغة النظام."""
from __future__ import annotations

_UNITS = ("B", "KB", "MB", "GB", "TB")


def fmt_bytes(n: float, signed: bool = False) -> str:
    """حجم مقروء: `1.25 GB`. يضع `+` أمام الموجب إن `signed`، و`-` أمام السالب دائمًا.

    المدخلات: عدد بايتات (يقبل سالبًا). المخرجات: نص بأرقام لاتينية ووحدة لاتينية.
    """
    sign = ""
    value = float(n)
    if value < 0:
        sign, value = "-", -value
    elif signed and value > 0:
        sign = "+"
    idx = 0
    while value >= 1024 and idx < len(_UNITS) - 1:
        value /= 1024
        idx += 1
    body = f"{value:.0f}" if idx == 0 else f"{value:.2f}"
    return f"{sign}{body} {_UNITS[idx]}"


def fmt_pct(ratio: float) -> str:
    """نسبة مئوية من كسر: `0.253` ← `25%`."""
    return f"{ratio * 100:.0f}%"


_LRI, _PDI = "\u2066", "\u2069"


def ltr(text: str) -> str:
    """يعزل مقطعًا لاتينيًّا/رقميًّا (مثل `27.91 GB`) داخل نص عربي فلا يُعاد ترتيبه بصريًّا.

    يستعمل LRI/PDI (عزل اتجاه من اليسار إلى اليمين)، فيظهر الرقم قبل وحدته كما كُتب.
    """
    return f"{_LRI}{text}{_PDI}"


RLM = "‏"


def rtl_line(text: str) -> str:
    """يبدأ السطر بعلامة اتجاه من اليمين إلى اليسار (RLM) كي يُرسم السطر عربيًّا ولو بدأ باسم لاتيني."""
    return RLM + text


def fmt_age(seconds: float) -> str:
    """مدّة مقروءة بالعربية: `3 س 20 د` أو `2 يوم`. تُركَّب من مفاتيح `age.*` وبأرقام 0-9."""
    from .strings import t  # استيراد متأخّر: strings يستورد fmt
    minutes = int(max(seconds, 0) // 60)
    if minutes >= 2880:
        return t("age.days", n=str(minutes // 1440))
    if minutes >= 60:
        return t("age.hours", h=str(minutes // 60), m=str(minutes % 60))
    return t("age.minutes", m=str(max(minutes, 1)))
