"""استدعاءات ويندوز للذاكرة عبر ctypes: الأداء، قوائم الذاكرة، وسوم التجمّعات، التفريغ، الصلاحيات.

كل دالة قراءة تعيد `None` عند العجز (ليس ويندوز، أو يحتاج مدير) ولا ترمي استثناءً، لتعرض الواجهة
«غير متاح» بدل أن تنهار. الكتابة الوحيدة هي `purge_standby` ولا تُستدعى إلا بطلب صريح.
"""
from __future__ import annotations

import ctypes
import struct
import sys
from ctypes import wintypes

IS_WINDOWS = sys.platform == "win32"

# أصناف NtQuerySystemInformation المستعملة.
_SYSTEM_POOL_TAG_INFORMATION = 22
_SYSTEM_MEMORY_LIST_INFORMATION = 80
_MEMORY_PURGE_STANDBY_LIST = 4
_STATUS_LENGTH_MISMATCH = (0xC0000004, 0x80000005)

if IS_WINDOWS:
    _ntdll = ctypes.WinDLL("ntdll")
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _psapi = ctypes.WinDLL("psapi")
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32")

    _ntdll.NtQuerySystemInformation.argtypes = [
        wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
    _ntdll.NtQuerySystemInformation.restype = ctypes.c_long
    _ntdll.NtSetSystemInformation.argtypes = [wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG]
    _ntdll.NtSetSystemInformation.restype = ctypes.c_long
    _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                           ctypes.POINTER(wintypes.HANDLE)]
    _shell32.ShellExecuteW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                       wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int]
    _shell32.ShellExecuteW.restype = ctypes.c_void_p


class _PerformanceInformation(ctypes.Structure):
    """PERFORMANCE_INFORMATION من psapi.h (الأعداد بالصفحات)."""

    _fields_ = [
        ("cb", wintypes.DWORD),
        ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t),
        ("CommitPeak", ctypes.c_size_t), ("PhysicalTotal", ctypes.c_size_t),
        ("PhysicalAvailable", ctypes.c_size_t), ("SystemCache", ctypes.c_size_t),
        ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t),
        ("KernelNonpaged", ctypes.c_size_t), ("PageSize", ctypes.c_size_t),
        ("HandleCount", wintypes.DWORD), ("ProcessCount", wintypes.DWORD),
        ("ThreadCount", wintypes.DWORD),
    ]


class _LuidAndAttributes(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG),
                ("Attributes", wintypes.DWORD)]


class _TokenPrivileges(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wintypes.DWORD), ("Privileges", _LuidAndAttributes * 1)]


def is_admin() -> bool:
    """هل تعمل العملية بصلاحيات مدير."""
    if not IS_WINDOWS:
        return False
    try:
        return bool(_shell32.IsUserAnAdmin())
    except OSError:
        return False


def enable_privilege(name: str) -> bool:
    """يفعّل امتيازًا في رمز العملية (مثل SeProfileSingleProcessPrivilege). `False` إن لم يُمنح."""
    if not IS_WINDOWS:
        return False
    token = wintypes.HANDLE()
    # 0x20 = TOKEN_ADJUST_PRIVILEGES، 0x8 = TOKEN_QUERY
    if not _advapi32.OpenProcessToken(_kernel32.GetCurrentProcess(), 0x28, ctypes.byref(token)):
        return False
    try:
        luid = _LuidAndAttributes()
        if not _advapi32.LookupPrivilegeValueW(None, name, ctypes.byref(luid)):
            return False
        tp = _TokenPrivileges()
        tp.PrivilegeCount = 1
        tp.Privileges[0].LowPart = luid.LowPart
        tp.Privileges[0].HighPart = luid.HighPart
        tp.Privileges[0].Attributes = 2  # SE_PRIVILEGE_ENABLED
        ctypes.set_last_error(0)
        if not _advapi32.AdjustTokenPrivileges(token, False, ctypes.byref(tp), 0, None, None):
            return False
        return ctypes.get_last_error() == 0  # 1300 = لم تُمنح كل الامتيازات
    finally:
        _kernel32.CloseHandle(token)


def performance_info() -> dict[str, int] | None:
    """أرقام الأداء بالبايت: الالتزام، كاش النظام، تجمّعا النواة، العدّادات. `None` إن فشل."""
    if not IS_WINDOWS:
        return None
    info = _PerformanceInformation()
    info.cb = ctypes.sizeof(info)
    if not _psapi.GetPerformanceInfo(ctypes.byref(info), info.cb):
        return None
    page = int(info.PageSize)
    return {
        "page_size": page,
        "commit_total": int(info.CommitTotal) * page,
        "commit_limit": int(info.CommitLimit) * page,
        "total_phys": int(info.PhysicalTotal) * page,
        "avail_phys": int(info.PhysicalAvailable) * page,
        "system_cache": int(info.SystemCache) * page,
        "kernel_paged": int(info.KernelPaged) * page,
        "kernel_nonpaged": int(info.KernelNonpaged) * page,
        "handle_count": int(info.HandleCount),
        "process_count": int(info.ProcessCount),
        "thread_count": int(info.ThreadCount),
    }


def _query_system_information(info_class: int, first_size: int) -> bytes | None:
    """يستعلم NtQuerySystemInformation ويكبّر المخزن عند طلب النظام؛ `None` عند أي فشل آخر."""
    size = first_size
    for _ in range(6):
        buf = ctypes.create_string_buffer(size)
        needed = wintypes.ULONG(0)
        status = _ntdll.NtQuerySystemInformation(info_class, buf, size, ctypes.byref(needed))
        if status >= 0:
            return buf.raw[: needed.value] if 0 < needed.value <= size else buf.raw
        if (status & 0xFFFFFFFF) in _STATUS_LENGTH_MISMATCH:
            size = max(int(needed.value), size) + 8192 if needed.value > size else size * 2
            continue
        return None
    return None


def memory_lists(page_size: int) -> dict[str, int] | None:
    """قوائم الصفحات بالبايت: zero وfree وmodified وstandby (مجموع الأولويات 0-7). تحتاج مدير."""
    if not IS_WINDOWS:
        return None
    enable_privilege("SeProfileSingleProcessPrivilege")
    raw = _query_system_information(_SYSTEM_MEMORY_LIST_INFORMATION, 22 * ctypes.sizeof(ctypes.c_size_t))
    if raw is None or len(raw) < 13 * 8:
        return None
    values = struct.unpack_from("<13Q", raw)
    return {
        "zero": values[0] * page_size,
        "free": values[1] * page_size,
        "modified": values[2] * page_size,
        "standby": sum(values[5:13]) * page_size,
    }


def pool_tag_bytes() -> bytes | None:
    """مخرج وسوم التجمّعات الخام (للتحليل في pooltags.parse_pool_tags). يحتاج مدير."""
    if not IS_WINDOWS:
        return None
    enable_privilege("SeDebugPrivilege")
    return _query_system_information(_SYSTEM_POOL_TAG_INFORMATION, 1 << 20)


def purge_standby() -> bool:
    """يفرّغ قائمة Standby (يمحو كاش الملفات). يحتاج مدير. الاستدعاء الوحيد الذي يغيّر حال النظام."""
    if not IS_WINDOWS or not enable_privilege("SeProfileSingleProcessPrivilege"):
        return False
    command = ctypes.c_int(_MEMORY_PURGE_STANDBY_LIST)
    status = _ntdll.NtSetSystemInformation(
        _SYSTEM_MEMORY_LIST_INFORMATION, ctypes.byref(command), ctypes.sizeof(command))
    return status >= 0


def relaunch_as_admin(arguments: str = "") -> bool:
    """يعيد تشغيل البرنامج بطلب رفع الصلاحيات (UAC). `True` إن قبل النظام الطلب."""
    if not IS_WINDOWS:
        return False
    frozen = getattr(sys, "frozen", False)
    params = arguments if frozen else f"-m checkrepair {arguments}".strip()
    result = _shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
    return (result or 0) > 32


def visible_window_pids() -> set[int]:
    """معرّفات العمليات التي لها نافذة علوية ظاهرة بعنوان (أي برنامج يراه المستخدم). فارغة إن تعذّر."""
    if not IS_WINDOWS:
        return set()
    user32 = ctypes.WinDLL("user32")
    pids: set[int] = set()
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _visit(hwnd, _lparam):  # noqa: ANN001 - توقيع ويندوز
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pids.add(int(pid.value))
        return True

    try:
        user32.EnumWindows(proc_type(_visit), 0)
    except Exception:  # noqa: BLE001
        return set()
    return pids
