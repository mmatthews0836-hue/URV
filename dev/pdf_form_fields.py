"""Read selected PDF widget values."""

import ctypes
from pathlib import Path
from typing import Callable

import pypdfium2 as pdfium

from input_limits import MAX_PDF_PAGES, MAX_TEXT_BYTES, InputLimitError, checked_file
from pdf_search import _PDFIUM_LOCK


class _FormFallback(Exception):
    pass


def _widget_text(function, form, annotation) -> str:
    size = int(function(form, annotation, None, 0))
    if size < 2 or size % 2 or size > MAX_TEXT_BYTES:
        raise _FormFallback("invalid widget string length")
    buffer = (ctypes.c_ushort * (size // 2))()
    if int(function(form, annotation, buffer, size)) != size:
        raise _FormFallback("widget string changed while reading")
    data = bytes(buffer)
    if data[-2:] != b"\0\0":
        raise _FormFallback("unterminated widget string")
    try:
        return data[:-2].decode("utf-16-le")
    except UnicodeDecodeError as error:
        raise _FormFallback("invalid widget string encoding") from error


def _pdfium_widget_values(path: Path, selected: Callable[[str], bool]) -> list[tuple[str, str]]:
    raw = pdfium.raw
    with pdfium.PdfDocument(str(path)) as document:
        if document.get_formtype() != raw.FORMTYPE_ACRO_FORM:
            raise _FormFallback("document is not a standard AcroForm")
        if len(document) > MAX_PDF_PAGES:
            raise InputLimitError("PDF exceeds the safe page-count limit.")
        if not document.init_forms() or document.formenv is None:
            raise _FormFallback("form environment is unavailable")
        fields = []
        seen_names = set()
        for index in range(len(document)):
            page = document[index]
            try:
                count = raw.FPDFPage_GetAnnotCount(page)
                if count < 0:
                    raise _FormFallback("unable to enumerate page annotations")
                for position in range(count):
                    annotation = raw.FPDFPage_GetAnnot(page, position)
                    if not annotation:
                        raise _FormFallback("unable to read page annotation")
                    try:
                        if raw.FPDFAnnot_GetSubtype(annotation) != raw.FPDF_ANNOT_WIDGET:
                            continue
                        name = _widget_text(raw.FPDFAnnot_GetFormFieldName, document.formenv, annotation)
                        if not selected(name):
                            continue
                        if name in seen_names:
                            # PDFium can return the first widget's value for all duplicates.
                            raise _FormFallback("duplicate selected widget name")
                        seen_names.add(name)
                        if raw.FPDFAnnot_GetFormFieldType(document.formenv, annotation) != raw.FPDF_FORMFIELD_TEXTFIELD:
                            raise _FormFallback("selected widget is not a text field")
                        value = _widget_text(raw.FPDFAnnot_GetFormFieldValue, document.formenv, annotation)
                        fields.append((name, value))
                    finally:
                        raw.FPDFPage_CloseAnnot(annotation)
            finally:
                page.close()
        return fields


def read_widget_values(path: Path, selected: Callable[[str], bool]) -> list[tuple[str, str]]:
    """Return selected widget names and values in page order."""
    target = checked_file(path)
    if _PDFIUM_LOCK.acquire(blocking=False):
        try:
            try:
                return _pdfium_widget_values(target, selected)
            except _FormFallback as error:
                raise RuntimeError("PDFium cannot inspect this form: {}".format(error)) from error
            except pdfium.PdfiumError as error:
                raise RuntimeError("PDFium could not inspect the form.") from error
        finally:
            _PDFIUM_LOCK.release()
    raise RuntimeError("PDFium is busy.")
