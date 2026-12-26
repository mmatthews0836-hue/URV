"""Preserve QProcess IPC when PyInstaller's windowed Python has no stdio."""

import os
import sys
from typing import TextIO


def _inherited_pipe(identifier: int, mode: str) -> TextIO:
    import ctypes
    from ctypes import wintypes
    import msvcrt

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel.GetStdHandle.restype = wintypes.HANDLE
    kernel.GetFileType.argtypes = [wintypes.HANDLE]
    kernel.GetFileType.restype = wintypes.DWORD
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.DuplicateHandle.argtypes = [
        wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE,
        ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL, wintypes.DWORD,
    ]
    kernel.DuplicateHandle.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.GetStdHandle(wintypes.DWORD(identifier))
    if not handle or kernel.GetFileType(handle) != 3:  # FILE_TYPE_PIPE
        raise OSError("The background worker requires inherited IPC pipes.")
    process = kernel.GetCurrentProcess()
    duplicate = wintypes.HANDLE()
    if not kernel.DuplicateHandle(process, handle, process, ctypes.byref(duplicate), 0, False, 2):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        flags = os.O_RDONLY if mode == "r" else os.O_WRONLY
        descriptor = msvcrt.open_osfhandle(duplicate.value, flags | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(duplicate)
        raise
    try:
        return os.fdopen(descriptor, mode, buffering=1, encoding="utf-8", newline="\n")
    except (OSError, ValueError):
        os.close(descriptor)
        raise


def configure_windowed_stdio() -> None:
    worker = sys.argv[1:2] in (
        ["--search-worker"], ["--summary-worker"],
        ["--pdf-comparison-worker"], ["--combined-pdf-worker"],
        ["--product-relevance-worker"],
        ["--docx-render-worker"],
        ["--published-output-worker"],
        ["--indexed-pdf-inspection-worker"],
    )
    if worker and os.name == "nt":
        for name, identifier, mode in (
            ("stdin", -10, "r"), ("stdout", -11, "w"), ("stderr", -12, "w"),
        ):
            if getattr(sys, name) is None:
                setattr(sys, name, _inherited_pipe(identifier, mode))
    else:
        for name in ("stdout", "stderr"):
            if getattr(sys, name) is None:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
