"""Bounded read-only access to stored PDF form packets and attachments."""

import ctypes
from contextlib import contextmanager
from dataclasses import dataclass
import io
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader, apply_configuration
from pypdf.errors import LimitReachedError, PyPdfError
from pypdf.generic import BooleanObject, DictionaryObject, EmbeddedFile, NullObject

from input_limits import MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT_BYTES, InputLimitError, checked_file
from pdf_search import _PDFIUM_LOCK, _PdfiumStructureBackend, _PdfiumStructureFailure


@dataclass(frozen=True)
class PdfAttachment:
    key: str
    name: str
    description: str
    size: int | None


@contextmanager
def _pdf_structure_errors():
    try:
        yield
    except LimitReachedError as error:
        raise InputLimitError("The PDF structure exceeds a safe processing limit.") from error
    except PyPdfError as error:
        raise ValueError("The PDF structure is invalid or unreadable.") from error


class PdfStructuralData:
    """Keep PDFium handles private and release them when the context exits."""

    def __init__(self, source: Path | bytes) -> None:
        self._source = source
        self._document: pdfium.PdfDocument | None = None
        self._reader: PdfReader | None = None
        self._reader_stream = None

    def __enter__(self) -> "PdfStructuralData":
        if self._document is not None:
            raise RuntimeError("PDF document is already open.")
        if isinstance(self._source, bytes):
            if len(self._source) > MAX_FILE_BYTES:
                raise InputLimitError("The PDF exceeds the supported size limit.")
            source = self._source
        else:
            source = checked_file(Path(self._source))
        _PDFIUM_LOCK.acquire()
        try:
            try:
                self._document = _PdfiumStructureBackend._open_document(source)
            except _PdfiumStructureFailure as error:
                if error.reason == "pdfium_password_required":
                    raise ValueError("The PDF is password-protected.") from error
                raise ValueError("The PDF is invalid or unreadable.") from error
            if len(self._document) > MAX_PDF_PAGES:
                raise InputLimitError("The PDF exceeds the supported page-count limit.")
        except BaseException:
            if self._document is not None:
                self._document.close()
                self._document = None
            _PDFIUM_LOCK.release()
            raise
        return self

    def __exit__(self, _exc_type, _exc_value, _traceback) -> None:
        if self._document is not None:
            try:
                try:
                    if self._reader_stream is not None:
                        self._reader_stream.close()
                finally:
                    self._reader = None
                    self._reader_stream = None
                    self._document.close()
            finally:
                self._document = None
                _PDFIUM_LOCK.release()

    def _open_document(self) -> pdfium.PdfDocument:
        if self._document is None:
            raise RuntimeError("PDF document is not open.")
        return self._document

    @property
    def title(self) -> str:
        return self._open_document().get_metadata_value("Title")

    @property
    def is_xfa(self) -> bool:
        document = self._open_document()
        if document.get_formtype() in (
            pdfium.raw.FORMTYPE_XFA_FULL, pdfium.raw.FORMTYPE_XFA_FOREGROUND,
        ) or pdfium.raw.FPDF_GetXFAPacketCount(document.raw) > 0:
            return True
        with _pdf_structure_errors():
            catalog = self._pypdf_reader().root_object
            rendering = catalog.get("/NeedsRendering")
            if rendering is not None:
                rendering = rendering.get_object()
            form = catalog.get("/AcroForm")
            if form is not None:
                form = form.get_object()
            return ((isinstance(rendering, BooleanObject) and rendering.value)
                    or (isinstance(form, DictionaryObject)
                        and "/XFA" in form and not isinstance(form["/XFA"], NullObject)))

    def xfa_packet(self, name: str) -> bytes | None:
        document = self._open_document()
        raw = pdfium.raw
        count = raw.FPDF_GetXFAPacketCount(document.raw)
        if count < 0:
            raise ValueError("The XFA packet list is unreadable.")
        for index in range(count):
            length = raw.FPDF_GetXFAPacketName(document.raw, index, None, 0)
            if not length or length > MAX_TEXT_BYTES:
                raise ValueError("The XFA packet name is invalid.")
            buffer = ctypes.create_string_buffer(length)
            if raw.FPDF_GetXFAPacketName(document.raw, index, buffer, length) != length:
                raise ValueError("The XFA packet name changed while reading.")
            try:
                packet_name = buffer.value.decode("utf-8")
            except UnicodeDecodeError as error:
                raise ValueError("The XFA packet name is invalid.") from error
            if packet_name != name and not (count == 1 and not packet_name):
                continue
            size = ctypes.c_ulong()
            if not raw.FPDF_GetXFAPacketContent(document.raw, index, None, 0, ctypes.byref(size)):
                raise ValueError(f"The XFA {name} packet is unreadable.")
            if size.value > MAX_TEXT_BYTES:
                raise InputLimitError(f"The XFA {name} packet exceeds the supported size limit.")
            if not size.value:
                raise ValueError(f"The XFA {name} packet is empty or unreadable.")
            data = ctypes.create_string_buffer(size.value)
            received = ctypes.c_ulong()
            if not raw.FPDF_GetXFAPacketContent(
                document.raw, index, data, size.value, ctypes.byref(received)
            ) or received.value != size.value:
                raise ValueError(f"The XFA {name} packet changed while reading.")
            return data.raw
        return None

    def attachments(self) -> tuple[PdfAttachment, ...]:
        with _pdf_structure_errors():
            result = []
            for attachment in self._attachments():
                size = attachment.size
                result.append(PdfAttachment(
                    attachment.name, attachment.alternative_name or attachment.name,
                    attachment.description or "",
                    size if isinstance(size, int) and size >= 0 else None,
                ))
            return tuple(result)

    def read_attachment(self, key: str) -> bytes:
        with _pdf_structure_errors():
            return self._read_attachment(key)

    def _read_attachment(self, key: str) -> bytes:
        matches = [item for item in self._attachments() if item.name == key]
        if len(matches) != 1:
            raise ValueError("The attachment reference has changed. Reopen the source document.")
        attachment = matches[0]
        size = attachment.size
        if not isinstance(size, int) or size < 0:
            raise ValueError("The attachment size is unavailable or invalid.")
        if size > MAX_FILE_BYTES:
            raise InputLimitError("The attachment exceeds the supported size limit.")
        limit = min(MAX_FILE_BYTES, size + 1)
        with apply_configuration(
            array_based_stream_maximum_output_length=limit,
            jbig2_maximum_output_length=limit,
            lzw_maximum_output_length=limit,
            run_length_maximum_output_length=limit,
            zlib_maximum_output_length=limit,
            brotli_maximum_output_length=limit,
        ):
            data = attachment.content
        if len(data) > MAX_FILE_BYTES:
            raise InputLimitError("The attachment exceeds the supported size limit.")
        if len(data) != size:
            raise ValueError("The attachment size does not match the PDF metadata.")
        return data

    def _attachments(self) -> list[EmbeddedFile]:
        return list(self._pypdf_reader().attachment_list)

    def _pypdf_reader(self) -> PdfReader:
        self._open_document()
        if self._reader is None:
            stream = (io.BytesIO(self._source) if isinstance(self._source, bytes)
                      else checked_file(Path(self._source)).open("rb"))
            try:
                reader = PdfReader(stream)
                if reader.is_encrypted and not reader.decrypt(""):
                    raise ValueError("The PDF is password-protected.")
            except BaseException:
                stream.close()
                raise
            self._reader_stream = stream
            self._reader = reader
        return self._reader
