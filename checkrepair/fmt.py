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


def _unit(n: int, unit: str) -> str:
    """`4 ساعات`: الرقم (0-9، معزول اتجاهيًّا) ثم الوحدة (والمثنى كلمة واحدة: ساعتان) بصيغتها العربية الصحيحة (مفرد/مثنى/جمع/تمييز)."""
    from .strings import t  # استيراد متأخّر: strings يستورد fmt
    form = "one" if n == 1 else "two" if n == 2 else "few" if 3 <= n <= 10 else "many"
    word = t(f'age.{unit}.{form}')
    return word if n == 2 else f"{ltr(str(n))} {word}"


def fmt_age(seconds: float) -> str:
    """مدّة مقروءة بالعربية، الرقم قبل الوحدة: `4 ساعات 5 دقائق`، الوحدة ذات الصفر تُحذف.

    أيام فساعات حين تبلغ يومًا، وساعات فدقائق دون ذلك، ودقائق فقط تحت الساعة.
    """
    minutes = int(max(seconds, 0) // 60)
    days, rest = divmod(minutes, 1440)
    hours, mins = divmod(rest, 60)
    if days:
        parts = [_unit(days, "day")] + ([_unit(hours, "hour")] if hours else [])
    elif hours:
        parts = [_unit(hours, "hour")] + ([_unit(mins, "minute")] if mins else [])
    else:
        parts = [_unit(max(mins, 1), "minute")]
    return " ".join(parts)
