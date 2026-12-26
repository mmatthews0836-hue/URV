"""Local, in-memory performance measurements without document identifiers."""

import ctypes
from contextvars import ContextVar
from datetime import datetime
import math
import os
import threading
import time


_scan_epoch: ContextVar[int | None] = ContextVar("metrics_scan_epoch", default=None)


class MetricsManager:
    """Collect aggregate measurements; callers must never pass user content."""

    # Register new timings here and in the snapshot/UI with fixed, non-user-supplied
    # keys. Store only numeric aggregates or explicitly allowlisted categories.
    TIMINGS = frozenset({
        "startup", "settings loading", "application loading", "product loading",
        "navigator creation", "record scanning", "viewer initialization",
    })
    FILE_TYPES = frozenset({
        "pdf", "xml", "txt", "csv", "json", "html", "docx", "xlsx", "xlsm",
        "xpt", "eml", "msg", "png", "jpg", "jpeg", "gif", "bmp", "tif",
        "tiff", "webp", "svg", "zip",
    })

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._epoch = 0
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._epoch += 1
            self._start = time.perf_counter()
            self._started_at = datetime.now().astimezone().isoformat(timespec="seconds")
            self._timings: dict[str, float] = {}
            self._startup_complete = getattr(self, "_startup_complete", False)
            self._files_scanned = 0
            self._scanned_records = 0
            self._search_count = 0
            self._search_total_ms = 0.0
            self._last_search_ms: float | None = None
            self._last_search_count: int | None = None
            self._file_type: str | None = None
            self._file_load_ms: float | None = None
            self._file_serial = 0

    def token(self) -> int:
        with self._lock:
            return self._epoch

    def record_timing(self, operation: str, milliseconds: float) -> None:
        if operation not in self.TIMINGS:
            return
        if not math.isfinite(milliseconds) or milliseconds < 0:
            raise ValueError("Invalid metric duration")
        with self._lock:
            if operation in {"application loading", "product loading"}:
                if not self._startup_complete:
                    self._timings["application loading"] = self._timings.get("application loading", 0.0) + milliseconds
            elif operation == "record scanning":
                self._timings[operation] = self._timings.get(operation, 0.0) + milliseconds
            else:
                self._timings[operation] = milliseconds
            if operation == "startup":
                self._startup_complete = True

    def begin_scan(self):
        if _scan_epoch.get() is not None:
            return None
        return _scan_epoch.set(self.token())

    def end_scan(self, token, milliseconds: float) -> None:
        if token is not None:
            epoch = _scan_epoch.get()
            _scan_epoch.reset(token)
            with self._lock:
                if epoch == self._epoch:
                    self._timings["record scanning"] = self._timings.get("record scanning", 0.0) + milliseconds

    def count_files(self, count: int) -> None:
        epoch = _scan_epoch.get()
        if epoch is None:
            return
        with self._lock:
            if epoch == self._epoch:
                self._files_scanned += count

    def count_records(self, count: int) -> None:
        epoch = _scan_epoch.get()
        if epoch is None:
            return
        with self._lock:
            if epoch == self._epoch:
                self._scanned_records += count

    def record_search(self, epoch: int, elapsed_ms: float, count: int) -> None:
        with self._lock:
            if epoch != self._epoch:
                return
            self._last_search_ms = elapsed_ms
            self._last_search_count = count
            self._search_count += 1
            self._search_total_ms += elapsed_ms

    def begin_search(self) -> int:
        with self._lock:
            self._last_search_ms = None
            self._last_search_count = None
            return self._epoch

    def begin_file(self, suffix: str) -> tuple[int, int]:
        file_type = suffix.lstrip(".").casefold()
        with self._lock:
            self._file_type = file_type if file_type in self.FILE_TYPES else "other"
            self._file_load_ms = None
            self._file_serial += 1
            return self._epoch, self._file_serial

    def finish_file(self, token: tuple[int, int], elapsed_ms: float) -> None:
        with self._lock:
            if token == (self._epoch, self._file_serial):
                self._file_load_ms = elapsed_ms

    def snapshot(self) -> dict:
        with self._lock:
            scan_ms = self._timings.get("record scanning")
            return {
                "session_start": self._started_at,
                "session_duration_ms": (time.perf_counter() - self._start) * 1000,
                "startup_ms": self._timings.get("startup"),
                "settings_load_ms": self._timings.get("settings loading"),
                "application_load_ms": self._timings.get("application loading"),
                "navigator_build_ms": self._timings.get("navigator creation"),
                "scan_ms": scan_ms,
                "files_scanned": self._files_scanned,
                "scanned_records": self._scanned_records,
                "records_per_second": self._scanned_records * 1000 / scan_ms if scan_ms else None,
                "search_result_count": self._last_search_count,
                "search_ms": self._last_search_ms,
                "average_search_ms": (self._search_total_ms / self._search_count
                                      if self._search_count else None),
                "file_type": self._file_type,
                "file_load_ms": self._file_load_ms,
                "viewer_initialization_ms": self._timings.get("viewer initialization"),
            }


def process_memory() -> tuple[int | None, int | None]:
    """Return current and process-lifetime peak working-set bytes when available."""
    if os.name == "nt":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return counters.WorkingSetSize, counters.PeakWorkingSetSize
    if sys_platform_linux():
        with open("/proc/self/status", encoding="ascii") as status:
            values = {}
            for line in status:
                if line.startswith(("VmRSS:", "VmHWM:")):
                    key, value = line.split(":", 1)
                    values[key] = int(value.split()[0]) * 1024
        return values.get("VmRSS"), values.get("VmHWM")
    return None, None


def sys_platform_linux() -> bool:
    import sys
    return sys.platform.startswith("linux")


metrics_manager = MetricsManager()
