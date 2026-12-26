"""Bounded, backend-neutral PDF text and search access."""

from array import array
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
import logging
import math
import os
from pathlib import Path
from threading import Event, Lock
from typing import Literal, Protocol
import unicodedata

import pypdfium2 as pdfium

from input_limits import (
    MAX_FILE_BYTES,
    MAX_PDF_PAGES,
    InputLimitError,
    checked_file,
)


logger = logging.getLogger(__name__)
_PDFIUM_LOCK = Lock()


@dataclass(frozen=True)
class PdfSearchPage:
    page_number: int
    text: str
    match_locations: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class PdfSearchResult:
    pages: tuple[PdfSearchPage, ...]
    extracted_form: bool = False


class PdfFormType(str, Enum):
    NONE = "none"
    ACRO_FORM = "acro_form"
    XFA = "xfa"
    UNKNOWN = "unknown"


class PdfDocumentStatus(str, Enum):
    READABLE = "readable"
    PASSWORD_REQUIRED = "password_required"


@dataclass(frozen=True)
class PdfDocumentMetadata:
    title: str | None = None
    author: str | None = None
    subject: str | None = None
    keywords: str | None = None
    creator: str | None = None
    producer: str | None = None
    creation_date: str | None = None
    modification_date: str | None = None


@dataclass(frozen=True)
class PdfPageGeometry:
    page_index: int
    width: float
    height: float
    rotation: int


@dataclass(frozen=True)
class PdfDocumentStructure:
    page_count: int
    metadata: PdfDocumentMetadata
    form_type: PdfFormType
    encrypted: bool
    status: PdfDocumentStatus
    pages: tuple[PdfPageGeometry, ...]
    repaired: bool | None
    backend: Literal["pdfium"]

    @property
    def readable(self) -> bool:
        return self.status is PdfDocumentStatus.READABLE


class PdfStructureError(ValueError):
    def __init__(self, message: str, *, reason: str, backend: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.backend = backend


class PdfDocumentUnreadableError(PdfStructureError):
    """The PDF backend could not read the document structure."""


class PdfDocumentProcessingError(PdfStructureError):
    """A backend failed while reading an otherwise openable document."""


class PdfSearchCancelled(RuntimeError):
    """Raised when PDF reading or search is cancelled."""


class PdfSearchBackend(Protocol):
    def search(
        self,
        source: Path | bytes,
        query: str,
        cancelled: Event | None = None,
    ) -> PdfSearchResult: ...


class PdfStructureBackend(Protocol):
    def inspect(
        self,
        source: Path | bytes,
        page_indices: tuple[int, ...] = (),
    ) -> PdfDocumentStructure: ...


def _check_cancelled(cancelled: Event | None) -> None:
    if cancelled is not None and cancelled.is_set():
        raise PdfSearchCancelled("PDF search was cancelled.")


def _validated_source(source: Path | bytes) -> Path | bytes:
    if isinstance(source, bytes):
        if len(source) > MAX_FILE_BYTES:
            raise InputLimitError("File exceeds the safe processing size limit.")
        return source
    return checked_file(Path(source))


def _metadata_value(values: dict, key: str) -> str | None:
    value = values.get(key)
    return value if isinstance(value, str) and value else None


def _pdfium_metadata(values: dict[str, str]) -> PdfDocumentMetadata:
    return PdfDocumentMetadata(
        title=_metadata_value(values, "Title"),
        author=_metadata_value(values, "Author"),
        subject=_metadata_value(values, "Subject"),
        keywords=_metadata_value(values, "Keywords"),
        creator=_metadata_value(values, "Creator"),
        producer=_metadata_value(values, "Producer"),
        creation_date=_metadata_value(values, "CreationDate"),
        modification_date=_metadata_value(values, "ModDate"),
    )




def _pdfium_form_type(form_type: int) -> PdfFormType:
    if form_type == pdfium.raw.FORMTYPE_NONE:
        return PdfFormType.NONE
    if form_type == pdfium.raw.FORMTYPE_ACRO_FORM:
        return PdfFormType.ACRO_FORM
    if form_type in (
        pdfium.raw.FORMTYPE_XFA_FULL,
        pdfium.raw.FORMTYPE_XFA_FOREGROUND,
    ):
        return PdfFormType.XFA
    return PdfFormType.UNKNOWN


class _PdfiumStructureFailure(Exception):
    def __init__(self, reason: str, error_type: str) -> None:
        self.reason = reason
        self.error_type = error_type


def _pdfium_failure_reason(error_code: int) -> str:
    return {
        pdfium.raw.FPDF_ERR_FILE: "pdfium_file_error",
        pdfium.raw.FPDF_ERR_FORMAT: "pdfium_format_error",
        pdfium.raw.FPDF_ERR_PASSWORD: "pdfium_password_required",
        pdfium.raw.FPDF_ERR_SECURITY: "pdfium_unsupported_security",
        pdfium.raw.FPDF_ERR_PAGE: "pdfium_page_error",
    }.get(error_code, "pdfium_processing_error")


class _PdfiumStructureBackend:
    @staticmethod
    def _open_document(source: Path | bytes) -> pdfium.PdfDocument:
        # The pinned high-level path loader leaks its handle when it rejects zero-page PDFs.
        if isinstance(source, bytes):
            handle = pdfium.raw.FPDF_LoadMemDocument64(
                source, len(source), None,
            )
        else:
            path = Path(source).expanduser().resolve()
            path_bytes = (str(path) + "\x00").encode(
                "utf-8",
                errors="strict" if os.name == "nt" else "surrogateescape",
            )
            handle = pdfium.raw.FPDF_LoadDocument(path_bytes, None)

        if not handle:
            error_code = int(pdfium.raw.FPDF_GetLastError())
            raise _PdfiumStructureFailure(
                _pdfium_failure_reason(error_code), "PdfiumError",
            )

        page_count = int(pdfium.raw.FPDF_GetPageCount(handle))
        error_code = int(pdfium.raw.FPDF_GetLastError())
        if page_count < 0 or (page_count == 0 and error_code != 0):
            pdfium.raw.FPDF_CloseDocument(handle)
            reason = (
                "pdfium_processing_error" if page_count < 0
                else _pdfium_failure_reason(error_code)
            )
            raise _PdfiumStructureFailure(reason, "PdfiumError")

        try:
            return pdfium.PdfDocument(handle)
        except BaseException:
            pdfium.raw.FPDF_CloseDocument(handle)
            raise

    def inspect(
        self,
        source: Path | bytes,
        page_indices: tuple[int, ...] = (),
    ) -> PdfDocumentStructure:
        if not _PDFIUM_LOCK.acquire(blocking=False):
            raise _PdfiumStructureFailure("pdfium_busy", "none")
        try:
            try:
                with self._open_document(source) as document:
                    page_count = len(document)
                    if page_count > MAX_PDF_PAGES:
                        raise InputLimitError("PDF exceeds the safe page-count limit.")
                    if any(index < 0 or index >= page_count for index in page_indices):
                        raise IndexError("PDF page index is outside the document.")

                    metadata = _pdfium_metadata(document.get_metadata_dict())
                    form_type = _pdfium_form_type(document.get_formtype())
                    encrypted = (
                        pdfium.raw.FPDF_GetSecurityHandlerRevision(document.raw) >= 0
                    )
                    pages = []
                    for page_index in page_indices:
                        page = document.get_page(page_index)
                        try:
                            width, height = map(float, page.get_size())
                            rotation = int(page.get_rotation()) % 360
                            if (
                                not math.isfinite(width)
                                or not math.isfinite(height)
                                or width <= 0
                                or height <= 0
                                or rotation not in (0, 90, 180, 270)
                            ):
                                raise ValueError("PDF page geometry is invalid.")
                            pages.append(PdfPageGeometry(
                                page_index, width, height, rotation,
                            ))
                        finally:
                            page.close()
                    return PdfDocumentStructure(
                        page_count,
                        metadata,
                        form_type,
                        encrypted,
                        PdfDocumentStatus.READABLE,
                        tuple(pages),
                        None,
                        "pdfium",
                    )
            except InputLimitError:
                raise
            except IndexError:
                raise
            except pdfium.PdfiumError as error:
                error_code = int(pdfium.raw.FPDF_GetLastError())
                raise _PdfiumStructureFailure(
                    _pdfium_failure_reason(error_code),
                    type(error).__name__,
                ) from None
            except (OSError, RuntimeError, ValueError) as error:
                raise _PdfiumStructureFailure(
                    "pdfium_processing_error",
                    type(error).__name__,
                ) from None
        finally:
            _PDFIUM_LOCK.release()




def inspect_pdf_structure(
    source: Path | bytes,
    *,
    page_indices: tuple[int, ...] = (),
) -> PdfDocumentStructure:
    """Read bounded PDF structure without exposing backend document objects."""
    source = _validated_source(source)
    indices = tuple(dict.fromkeys(page_indices))
    if any(type(index) is not int for index in indices):
        raise TypeError("PDF page indices must be integers.")
    try:
        return _PdfiumStructureBackend().inspect(source, indices)
    except _PdfiumStructureFailure as error:
        raise PdfDocumentProcessingError(
            "PDF structure could not be read.",
            reason=error.reason,
            backend="pdfium",
        ) from error


def _search_key(text: str) -> str:
    if text.isascii():
        return text.casefold()
    normalized = (
        text if unicodedata.is_normalized("NFC", text)
        else unicodedata.normalize("NFC", text)
    )
    return unicodedata.normalize("NFC", normalized.casefold())


def _hangul_composes(left: str, right: str) -> bool:
    codepoint = ord(right)
    if not (
        0x1100 <= codepoint <= 0x11FF
        or 0xA960 <= codepoint <= 0xA97F
        or 0xD7B0 <= codepoint <= 0xD7FF
    ):
        return False
    return len(unicodedata.normalize("NFC", left + right)) < (
        len(unicodedata.normalize("NFC", left))
        + len(unicodedata.normalize("NFC", right))
    )


def _normalized_text_and_positions(
    text: str,
    cancelled: Event | None = None,
) -> tuple[str, tuple[array, array] | None] | None:
    normalized = _search_key(text)
    _check_cancelled(cancelled)

    if text.isascii():
        return normalized, None
    if normalized == text.casefold() and len(normalized) == len(text):
        return normalized, None

    mapped_parts: list[str] = []
    source_starts = array("I")
    source_ends = array("I")
    cluster_start = 0
    for index in range(1, len(text)):
        if index % 1024 == 0:
            _check_cancelled(cancelled)
        character = text[index]
        if unicodedata.combining(character):
            continue
        cluster = text[cluster_start:index]
        if _hangul_composes(cluster, character):
            continue
        mapped = _search_key(cluster)
        mapped_parts.append(mapped)
        source_starts.extend([cluster_start] * len(mapped))
        source_ends.extend([index] * len(mapped))
        cluster_start = index

    mapped = _search_key(text[cluster_start:])
    mapped_parts.append(mapped)
    source_starts.extend([cluster_start] * len(mapped))
    source_ends.extend([len(text)] * len(mapped))
    if "".join(mapped_parts) != normalized:
        return None
    return normalized, (source_starts, source_ends)


def search_text_spans(
    text: str,
    query: str,
    cancelled: Event | None = None,
) -> tuple[tuple[int, int], ...] | None:
    """Return non-overlapping normalized matches as offsets into the source text."""
    _check_cancelled(cancelled)
    folded_query = _search_key(query)
    if not folded_query:
        return ()
    normalized_text = _normalized_text_and_positions(text, cancelled)
    if normalized_text is None:
        return None
    folded_text, positions = normalized_text
    _check_cancelled(cancelled)

    spans = []
    offset = 0
    while True:
        _check_cancelled(cancelled)
        match_start = folded_text.find(folded_query, offset)
        if match_start < 0:
            return tuple(spans)
        match_end = match_start + len(folded_query)
        if positions is None:
            spans.append((match_start, match_end))
        else:
            matched_starts = positions[0][match_start:match_end]
            matched_ends = positions[1][match_start:match_end]
            if not matched_starts or not matched_ends:
                return None
            spans.append((min(matched_starts), max(matched_ends)))
        offset = match_end


def _pdfium_character_indices(
    text_page,
    text: str,
    cancelled: Event | None,
) -> tuple[int, ...] | None:
    source_indices = []
    text_offset = 0
    for character_index in range(text_page.count_chars()):
        if character_index % 256 == 0:
            _check_cancelled(cancelled)
        character_text = text_page.get_text_range(
            index=character_index, count=1,
        )
        if not character_text:
            continue
        if not text.startswith(character_text, text_offset):
            return None
        source_indices.extend([character_index] * len(character_text))
        text_offset += len(character_text)
    if text_offset != len(text):
        return None
    return tuple(source_indices)


@contextmanager
def _serialized_pdfium(cancelled: Event | None):
    while not _PDFIUM_LOCK.acquire(timeout=0.05):
        _check_cancelled(cancelled)
    try:
        _check_cancelled(cancelled)
        yield
    finally:
        _PDFIUM_LOCK.release()




class PdfiumSearchBackend:
    """PDFium search with serialized native access."""

    def search(
        self,
        source: Path | bytes,
        query: str,
        cancelled: Event | None = None,
    ) -> PdfSearchResult:
        _check_cancelled(cancelled)
        source = _validated_source(source)
        fallback_reason = ""
        fallback_error_type = ""
        try:
            with _serialized_pdfium(cancelled):
                with pdfium.PdfDocument(source) as document:
                    _check_cancelled(cancelled)
                    if len(document) > MAX_PDF_PAGES:
                        raise InputLimitError("PDF exceeds the safe page-count limit.")
                    form_type = document.get_formtype()
                    if form_type in (
                        pdfium.raw.FORMTYPE_XFA_FULL,
                        pdfium.raw.FORMTYPE_XFA_FOREGROUND,
                    ):
                        fallback_reason = "xfa_form"
                    elif form_type == pdfium.raw.FORMTYPE_ACRO_FORM:
                        fallback_reason = "acro_form_compatibility"
                    else:
                        pages = []
                        for page_index in range(len(document)):
                            _check_cancelled(cancelled)
                            page = document.get_page(page_index)
                            try:
                                _check_cancelled(cancelled)
                                text_page = page.get_textpage()
                                try:
                                    text = text_page.get_text_range()
                                    _check_cancelled(cancelled)
                                    spans = search_text_spans(text, query, cancelled)
                                    locations = self._match_locations(
                                        page, text_page, text, query, spans, cancelled
                                    )
                                    _check_cancelled(cancelled)
                                finally:
                                    text_page.close()
                            finally:
                                page.close()
                            if spans is None or locations is None:
                                fallback_reason = "coordinate_mapping_unavailable"
                                break
                            if len(locations) != len(spans):
                                fallback_reason = "match_coordinate_count_mismatch"
                                break
                            pages.append(PdfSearchPage(page_index + 1, text, locations))
                        _check_cancelled(cancelled)
                        if not fallback_reason:
                            return PdfSearchResult(tuple(pages))
        except PdfSearchCancelled:
            raise
        except InputLimitError:
            raise
        except (pdfium.PdfiumError, OSError, ValueError) as error:
            fallback_reason = "pdfium_read_error"
            fallback_error_type = type(error).__name__

        if fallback_reason == "xfa_form":
            from form_extractors import extract_xfa

            _check_cancelled(cancelled)
            form = extract_xfa(source)
            _check_cancelled(cancelled)
            return PdfSearchResult((PdfSearchPage(0, form.search_text(), ()),), extracted_form=True)

        raise RuntimeError(
            "PDFium search could not complete (reason={}, error_type={}).".format(
                fallback_reason, fallback_error_type or "none",
            )
        )

    @staticmethod
    def _match_locations(
        page,
        text_page,
        text: str,
        query: str,
        spans: tuple[tuple[int, int], ...] | None,
        cancelled: Event | None,
    ) -> tuple[tuple[float, float], ...] | None:
        if not query:
            return ()
        if spans is None:
            return None
        if not spans:
            return ()
        pdfium_char_count = text_page.count_chars()

        rotation = page.get_rotation() % 360
        width, height = page.get_size()
        if rotation in (90, 270):
            height = width

        searcher = text_page.search(query, match_case=False)
        native_ranges = []
        try:
            while True:
                _check_cancelled(cancelled)
                match = searcher.get_next()
                if match is None:
                    break
                native_ranges.append((match[0], match[0] + match[1]))
        finally:
            searcher.close()

        native_ranges_aligned = tuple(native_ranges) == spans
        if (
            not native_ranges_aligned
            and pdfium_char_count != len(text)
            and len(native_ranges) == len(spans)
        ):
            native_ranges_match = True
            for start, end in native_ranges:
                _check_cancelled(cancelled)
                match_text = text_page.get_text_range(
                    index=start, count=end - start,
                )
                if _search_key(match_text) != _search_key(query):
                    native_ranges_match = False
                    break
            native_ranges_aligned = native_ranges_match

        character_indices = None
        if native_ranges_aligned:
            character_ranges = native_ranges
        else:
            if pdfium_char_count != len(text):
                character_indices = _pdfium_character_indices(
                    text_page, text, cancelled
                )
                if character_indices is None:
                    return None
            character_ranges = spans
            logger.debug(
                "PDFium search used normalized Unicode coordinate mapping."
            )

        locations = []
        for start, end in character_ranges:
            _check_cancelled(cancelled)
            boxes = []
            indices = (
                range(start, end)
                if character_indices is None
                else dict.fromkeys(character_indices[start:end])
            )
            for index in indices:
                _check_cancelled(cancelled)
                box = text_page.get_charbox(index)
                if box:
                    boxes.append(box)
            if not boxes:
                return None
            x0 = min(box[0] for box in boxes)
            y0 = min(box[1] for box in boxes)
            x1 = max(box[2] for box in boxes)
            y1 = max(box[3] for box in boxes)
            locations.append(((x0 + x1) / 2, height - (y0 + y1) / 2))
        return tuple(locations)


def search_pdf(
    source: Path | bytes,
    query: str,
    cancelled: Event | None = None,
    *,
    backend: Literal["pdfium"] = "pdfium",
) -> PdfSearchResult:
    """Extract page text and search locations without exposing library objects."""
    if backend == "pdfium":
        return PdfiumSearchBackend().search(source, query, cancelled)
    raise ValueError("Unsupported PDF search backend.")
