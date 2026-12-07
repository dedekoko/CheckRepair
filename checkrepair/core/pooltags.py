"""تحليل وسوم تجمّعات النواة (Paged / Non-paged Pool).

كل وسم أربعة أحرف تضعها وحدة النواة أو التعريف عند حجز الذاكرة؛ الوسم الذي يكبر باستمرار هو دليل
التسرّب، ومنه يُعرف التعريف المتّهم بالبحث عنه داخل ملفات `.sys` (الطريقة المعتمدة من Microsoft).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

# SYSTEM_POOLTAG_INFORMATION على x64: ترويسة 8 بايت (العدد + حشو) ثم عناصر بـ 40 بايت.
_HEADER = struct.Struct("<I4x")
_ENTRY = struct.Struct("<4sII4xQIIQ")

# أوصاف لوسوم أكيدة المعنى فقط؛ ما سواها يُعرض بلا وصف ويُبحث عن مصدره بأمر findstr.
KNOWN_TAGS: dict[str, str] = {
    "File": "File objects (nt!io): كائنات الملفات المفتوحة",
    "Thre": "Thread objects (nt!ps): كائنات الخيوط",
    "Proc": "Process objects (nt!ps): كائنات العمليات",
    "Toke": "Token objects (nt!se): رموز الأمان",
}


@dataclass(frozen=True)
class PoolTag:
    """سطر وسم واحد: عدد الحجوزات والتحرير والمستعمل حاليًّا بالبايت، لكل من Paged وNon-paged."""

    tag: str
    paged_allocs: int
    paged_frees: int
    paged_used: int
    nonpaged_allocs: int
    nonpaged_frees: int
    nonpaged_used: int

    def used(self, kind: str) -> int:
        """المستعمل بالبايت لنوع التجمّع `paged` أو `nonpaged`."""
        return self.paged_used if kind == "paged" else self.nonpaged_used

    def outstanding(self, kind: str) -> int:
        """حجوزات لم تُحرَّر بعد (allocs − frees)؛ نموّها المستمر علامة تسرّب."""
        if kind == "paged":
            return self.paged_allocs - self.paged_frees
        return self.nonpaged_allocs - self.nonpaged_frees


def _decode(raw: bytes) -> str:
    """يحوّل أربعة بايتات إلى وسم نصّي، والمحارف غير المطبوعة تصير نقطة."""
    return "".join(chr(b) if 32 <= b < 127 else "." for b in raw)


def parse_pool_tags(buf: bytes) -> list[PoolTag]:
    """يحلّل مخرج NtQuerySystemInformation(SystemPoolTagInformation). نقية وتتحمّل البيانات الناقصة.

    المدخلات: بايتات المخرج. المخرجات: قائمة وسوم (فارغة إن كانت الترويسة مقطوعة).
    """
    if len(buf) < _HEADER.size:
        return []
    (count,) = _HEADER.unpack_from(buf, 0)
    tags: list[PoolTag] = []
    offset = _HEADER.size
    for _ in range(count):
        if offset + _ENTRY.size > len(buf):
            break
        raw, p_alloc, p_free, p_used, n_alloc, n_free, n_used = _ENTRY.unpack_from(buf, offset)
        tags.append(PoolTag(_decode(raw), p_alloc, p_free, p_used, n_alloc, n_free, n_used))
        offset += _ENTRY.size
    return tags


def top_by(tags: list[PoolTag], kind: str, n: int) -> list[PoolTag]:
    """أكبر `n` وسمًا استعمالًا في نوع التجمّع (الصفر المستعمل يُستبعد)."""
    ranked = sorted((t for t in tags if t.used(kind) > 0), key=lambda t: t.used(kind), reverse=True)
    return ranked[:n]


def growth(before: list[PoolTag], after: list[PoolTag], kind: str, n: int = 3) -> list[tuple[str, int]]:
    """أكبر الوسوم نموًّا في المستعمل بين لقطتين: [(الوسم، الزيادة بالبايت)] للموجب فقط."""
    base = {t.tag: t.used(kind) for t in before}
    deltas = [(t.tag, t.used(kind) - base.get(t.tag, 0)) for t in after]
    positive = [d for d in deltas if d[1] > 0]
    positive.sort(key=lambda d: d[1], reverse=True)
    return positive[:n]


def describe(tag: str) -> str:
    """وصف الوسم إن كان معروفًا، وإلا نص فارغ."""
    return KNOWN_TAGS.get(tag, "")


def driver_search_command(tag: str) -> str:
    """أمر PowerShell يبحث عن الوسم داخل تعريفات النظام لمعرفة مصدره (طريقة Microsoft الموثّقة)."""
    safe = "".join(c for c in tag if c.isalnum())
    return f'findstr /s /m /l "{safe}" "$env:windir\\system32\\drivers\\*.sys"'
