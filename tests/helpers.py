"""لقطات مصطنعة للاختبارات."""
from __future__ import annotations

import struct

from checkrepair.core.settings import load_defaults
from checkrepair.core.snapshot import ProcInfo, Snapshot

GIB = 1024 ** 3
MIB = 1024 ** 2


def cfg() -> dict:
    """قسم التشخيص من الافتراضيات الحقيقية."""
    return dict(load_defaults()["diagnose"])


def snap(**kw) -> Snapshot:
    """لقطة سليمة بـ 16GB وافية، تُعدَّل بالمعاملات."""
    base = dict(is_admin=True, total_phys=16 * GIB, avail_phys=8 * GIB, commit_total=8 * GIB,
                commit_limit=32 * GIB, kernel_paged=300 * MIB, kernel_nonpaged=200 * MIB,
                handle_count=80000, process_count=200,
                lists={"zero": GIB, "free": 2 * GIB, "modified": 0, "standby": 5 * GIB},
                pool_tags=[])
    base.update(kw)
    return Snapshot(**base)


def proc(pid: int, name: str, private_mib: int, handles: int = 100) -> ProcInfo:
    """عملية بحجم خاص بالـ MiB."""
    return ProcInfo(pid=pid, name=name, private=private_mib * MIB, rss=private_mib * MIB,
                    handles=handles)


def pool_blob(entries: list[tuple[str, int, int, int, int, int, int]]) -> bytes:
    """يبني مخرج SystemPoolTagInformation: ترويسة 8 بايت ثم عناصر بـ 40 بايت."""
    blob = struct.pack("<I4x", len(entries))
    for tag, pa, pf, pu, na, nf, nu in entries:
        blob += struct.pack("<4sII4xQIIQ", tag.encode("latin-1"), pa, pf, pu, na, nf, nu)
    return blob
