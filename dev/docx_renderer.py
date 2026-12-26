"""Isolated DOCX rendering with a bounded, in-memory session cache."""

from collections import OrderedDict
import hashlib
import logging
import subprocess
import sys
from pathlib import Path
from threading import Lock

from input_limits import MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT_BYTES, InputLimitError
from pdf_processing import PdfDocument


_cache: OrderedDict[bytes, bytes] = OrderedDict()
_cache_bytes = 0
_cache_lock = Lock()
_CACHE_LIMIT = 128 * 1024 * 1024
_CACHE_ENTRIES = 16
_TIMEOUT_SECONDS = 90
_RENDERER_UNAVAILABLE_EXIT = 2
logger = logging.getLogger(__name__)


def render_docx(data: bytes) -> bytes:
    if len(data) > MAX_TEXT_BYTES:
        raise InputLimitError("Word document exceeds the supported viewing size.")
    digest = hashlib.sha256(data).digest()
    with _cache_lock:
        cached = _cache.get(digest)
        if cached is not None:
            _cache.move_to_end(digest)
            return cached
    arguments = [sys.executable]
    if not getattr(sys, "frozen", False):
        arguments.append(str(Path(__file__).with_name("desktop_app.py")))
    arguments.append("--docx-render-worker")
    try:
        result = subprocess.run(
            arguments, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=_TIMEOUT_SECONDS, check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("Word rendering timed out.") from error
    if result.returncode == _RENDERER_UNAVAILABLE_EXIT:
        raise ValueError("Advanced Word rendering is unavailable.")
    if result.returncode:
        raise ValueError("The Word renderer could not convert this document.")
    pdf = result.stdout
    if not pdf or len(pdf) > MAX_FILE_BYTES:
        raise ValueError("The rendered PDF is empty or exceeds the viewing limit.")
    try:
        with PdfDocument(pdf) as document:
            if not 0 < document.page_count <= MAX_PDF_PAGES:
                raise ValueError("The rendered PDF has an unsupported page count.")
    except (RuntimeError, ValueError) as error:
        raise ValueError("The Word renderer produced an invalid PDF.") from error
    global _cache_bytes
    if len(pdf) <= _CACHE_LIMIT:
        with _cache_lock:
            previous = _cache.pop(digest, None)
            if previous is not None:
                _cache_bytes -= len(previous)
            while _cache and (_cache_bytes + len(pdf) > _CACHE_LIMIT or len(_cache) >= _CACHE_ENTRIES):
                _, removed = _cache.popitem(last=False)
                _cache_bytes -= len(removed)
            _cache[digest] = pdf
            _cache_bytes += len(pdf)
    return pdf


def docx_render_worker() -> int:
    try:
        import dxpdf
    except ImportError as error:
        logger.warning("Advanced Word rendering is unavailable: %s", error)
        return _RENDERER_UNAVAILABLE_EXIT
    try:
        data = sys.stdin.buffer.read(MAX_TEXT_BYTES + 1)
        if len(data) > MAX_TEXT_BYTES:
            raise InputLimitError("Word document exceeds the supported viewing size.")
        pdf = dxpdf.convert(data)
        if len(pdf) > MAX_FILE_BYTES:
            raise InputLimitError("Rendered PDF exceeds the supported viewing size.")
        sys.stdout.buffer.write(pdf)
        sys.stdout.buffer.flush()
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        logger.warning("Word rendering failed: %s", error)
        return 1
