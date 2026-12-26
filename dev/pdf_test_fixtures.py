"""Small PDF fixtures for tests, built with the existing PDFium dependency."""

import ctypes
import io
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw


def text_pdf(*pages: str, fontsize: float = 11, x: float = 72, y: float = 72) -> bytes:
    """Create one page for each string, using a standard PDF font."""
    buffer = io.BytesIO()
    with pdfium.PdfDocument.new() as document:
        for text in pages:
            page = document.new_page(595, 842)
            try:
                for index, line in enumerate(text.splitlines()):
                    if not line:
                        continue
                    obj = pdfium_raw.FPDFPageObj_NewTextObj(document.raw, b"Helvetica", fontsize)
                    if not obj:
                        raise RuntimeError("Unable to create fixture text object")
                    encoded = ctypes.create_string_buffer(line.encode("utf-16-le") + b"\0\0")
                    if not pdfium_raw.FPDFText_SetText(
                        obj, ctypes.cast(encoded, ctypes.POINTER(ctypes.c_ushort))
                    ):
                        pdfium_raw.FPDFPageObj_Destroy(obj)
                        raise RuntimeError("Unable to set fixture text")
                    pdfium_raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, x, 842 - y - index * fontsize * 1.2)
                    if not pdfium_raw.FPDFPage_InsertObject(page.raw, obj):
                        pdfium_raw.FPDFPageObj_Destroy(obj)
                        raise RuntimeError("Unable to insert fixture text")
                if not pdfium_raw.FPDFPage_GenerateContent(page.raw):
                    raise RuntimeError("Unable to generate fixture page")
            finally:
                page.close()
        document.save(buffer)
    return buffer.getvalue()


def pdf_page_texts(source: bytes | Path) -> list[str]:
    """Read each page's text without retaining document or file handles."""
    document = pdfium.PdfDocument(str(source) if isinstance(source, Path) else source)
    try:
        pages = []
        for index in range(len(document)):
            page = document[index]
            try:
                text_page = page.get_textpage()
                try:
                    pages.append(text_page.get_text_range())
                finally:
                    text_page.close()
            finally:
                page.close()
        return pages
    finally:
        document.close()
