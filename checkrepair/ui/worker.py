"""تشغيل عمل ثقيل في خيط خلفي كي لا تتجمّد الواجهة، مع إعادة النتيجة أو الخطأ إلى خيط الواجهة."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QThread, Signal


class Worker(QThread):
    """ينفّذ `fn(*args)` في خيط خلفي ويبثّ `done(result)` أو `failed(message)`.

    الدالة المنفَّذة يجب ألّا تلمس عناصر الواجهة؛ والتقدّم يُرسل بـ `progress.emit(...)` من داخلها
    إن مُرّر `emit` كمعامل أول (`wants_emit=True`).
    """

    done = Signal(object)
    failed = Signal(str)
    progress = Signal(str, int)

    def __init__(self, fn: Callable, *args: object, wants_emit: bool = False,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn
        self._args = args
        self._wants_emit = wants_emit

    def run(self) -> None:
        """جسم الخيط: استثناء الدالة لا يُسقط البرنامج بل يصير إشارة `failed`."""
        try:
            if self._wants_emit:
                result = self._fn(self.progress.emit, *self._args)
            else:
                result = self._fn(*self._args)
        except Exception as exc:  # noqa: BLE001 - تُعرض الرسالة للمستخدم
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.done.emit(result)


def start(worker: Worker, on_done: Callable, on_failed: Callable[[str], None] | None = None) -> Worker:
    """يربط الإشارات ويبدأ الخيط ويعيده (يحتفظ المستدعي به كي لا يُجمَّع قبل انتهائه)."""
    worker.done.connect(on_done)
    if on_failed is not None:
        worker.failed.connect(on_failed)
    worker.start()
    return worker
