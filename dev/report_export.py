"""Export an already generated Regulatory Submissions Report."""

import csv
import ctypes
import os
from datetime import date
from html import escape
from pathlib import Path
import re
import textwrap
from typing import Iterable, Iterator
import unicodedata

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.formatting.rule import Rule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.styles.differential import DifferentialStyle
from openpyxl.styles.numbers import NumberFormat
from openpyxl.utils import get_column_letter

from date_display import MONTHS, format_display_date
from pdf_search import _PDFIUM_LOCK
from reports import Report
from file_security import atomic_export
from spreadsheet_safety import spreadsheet_safe_text


_INVALID_XML = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]")
_EXCEL_MAX_ROWS = 1_048_576
_EXCEL_MAX_TEXT = 32_767


def _export_values(report: Report) -> Iterator[tuple[str, ...]]:
    for row in report.rows:
        yield (row.application_name, *row.values)


def _write_csv(report: Report, path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(("Product ID", *report.columns))
        for values in _export_values(report):
            if len(values) != len(report.columns) + 1:
                raise ValueError("A report row does not match the report columns.")
            writer.writerow([spreadsheet_safe_text(value) for value in values])


def _write_xlsx(report: Report, path: Path) -> None:
    if len(report.rows) + 1 > _EXCEL_MAX_ROWS:
        raise ValueError("The report exceeds Excel's row limit.")
    headers = ("Product ID", *report.columns)
    widths = [len(header) for header in headers]
    for values in _export_values(report):
        if len(values) != len(headers):
            raise ValueError("A report row does not match the report columns.")
        for index, value in enumerate(values):
            if len(value) > _EXCEL_MAX_TEXT or _INVALID_XML.search(value):
                raise ValueError("A report value cannot be represented in an Excel cell.")
            widths[index] = max(widths[index], max(len(line) for line in value.split("\n")))

    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(
        "Study Inventory" if report.title == "Study Inventory Report" else
        "Record Dates" if report.title == "Record Date Report" else "Regulatory Submissions"
    )
    sheet.freeze_panes = "A2"
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = min(60, max(12, width + 2))
    if report.rows and report.has_record_dates:
        # Literal English months keep the display uppercase; rules follow date edits.
        for month, abbreviation in enumerate(MONTHS, 1):
            style = DifferentialStyle(numFmt=NumberFormat(
                numFmtId=163 + month, formatCode='yyyy "{}" dd'.format(abbreviation)
            ))
            sheet.conditional_formatting.add(
                "B2:B{}".format(len(report.rows) + 1),
                Rule(type="expression", dxf=style, stopIfTrue=True,
                     formula=["AND(ISNUMBER(B2),MONTH(B2)={})".format(month)]),
            )
    header_cells = []
    for header in headers:
        cell = WriteOnlyCell(sheet, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        header_cells.append(cell)
    sheet.append(header_cells)
    notes_index = headers.index("User Notes") if "User Notes" in headers else None
    for row_index, row in enumerate(report.rows, 2):
        cells = []
        for index, value in enumerate((row.application_name, *row.values)):
            if report.has_record_dates and index == 1 and row.record_date is not None and row.record_date >= date(1900, 1, 1):
                cell = WriteOnlyCell(sheet, value=row.record_date)
                cell.number_format = 'yyyy "{}" dd'.format(MONTHS[row.record_date.month - 1])
            else:
                cell = WriteOnlyCell(sheet, value=value)
                cell.data_type = "s"
            if index == notes_index:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                line_count = sum(
                    max(1, len(textwrap.wrap(
                        line, width=58, replace_whitespace=False, drop_whitespace=False,
                    )))
                    for line in value.split("\n")
                )
                if line_count > 1:
                    sheet.row_dimensions[row_index].height = min(409, 15 * line_count)
            cells.append(cell)
        sheet.append(cells)
    workbook.save(path)




def _pdf_lines(report: Report) -> list[str]:
    lines = [report.title, "", "Applications: {}".format(", ".join(report.applications)),
             "Report Date: {}".format(format_display_date(report.generated_date))]
    if report.notice:
        lines.extend(("", report.notice))
    if report.warnings:
        lines.append("")
        lines.extend("Warning: {}".format(warning) for warning in report.warnings)
    lines.extend(("", " | ".join(("Product ID", *report.columns))))
    for row in report.rows:
        values = (row.application_name, *row.values)
        if len(values) != len(report.columns) + 1:
            raise ValueError("A report row does not match the report columns.")
        text = " | ".join(" ".join(str(value).splitlines()) for value in values)
        lines.append(text.replace("\n", " "))
    return lines


def _pdf_cjk(character: str) -> bool:
    code = ord(character)
    return (0x2E80 <= code <= 0x9FFF or 0xAC00 <= code <= 0xD7AF
            or 0xF900 <= code <= 0xFAFF or 0x3040 <= code <= 0x30FF
            or 0x31F0 <= code <= 0x31FF or 0xFF66 <= code <= 0xFF9F
            or 0x20000 <= code <= 0x2FA1F)


def _pdf_unicode_font_path(lines: list[str]) -> Path | None:
    text = "\n".join(lines)
    try:
        text.encode("cp1252")
        return None
    except UnicodeEncodeError:
        pass
    if any(_pdf_cjk(character) for character in text):
        names = ("simsun.ttc", "msyh.ttc", "msjh.ttc", "msgothic.ttc", "malgun.ttf",
                 "Arial Unicode.ttf", "NotoSansCJK-Regular.ttc")
    elif any(0x0590 <= ord(character) < 0x0900 for character in text):
        names = ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf")
    elif any(ord(character) >= 0x2600 for character in text):
        names = ("seguisym.ttf", "seguiemj.ttf", "arial.ttf", "l_10646.ttf",
                 "DejaVuSans.ttf", "LiberationSans-Regular.ttf")
    else:
        names = ("l_10646.ttf", "arial.ttf", "segoeui.ttf", "DejaVuSans.ttf",
                 "LiberationSans-Regular.ttf")
    directories = (
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
        Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"),
        Path("/Library/Fonts"), Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/truetype/liberation"), Path("/usr/share/fonts/opentype/noto"),
    )
    for directory in directories:
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


def _wrap_pdf_line(text: str, character_width, max_width: float) -> list[str]:
    if not text:
        return [""]
    lines: list[str] = []
    current: list[str] = []
    current_width = 0.0
    for character in text:
        width = character_width(character)
        if current and current_width + width > max_width:
            space = len(current) - 1
            while space >= 0 and current[space] != " ":
                space -= 1
            if space > 0:
                lines.append("".join(current[:space]))
                current = current[space + 1:] + [character]
                current_width = sum(character_width(item) for item in current)
                continue
            lines.append("".join(current))
            current = []
            current_width = 0.0
        current.append(character)
        current_width += width
    lines.append("".join(current))
    return lines


def _write_pdf(report: Report, path: Path) -> None:
    """Write a simple text report with PDFium and a Unicode font when needed."""
    width, height = 595.0, 842.0
    margin, font_size, line_height = 36.0, 8.0, 10.5
    max_width = width - margin * 2
    cleaned_lines = []
    for line in _pdf_lines(report):
        cleaned_lines.append("".join(
            " " if character in "\t\n\r" else character
            for character in line
            if character >= " " or character in "\t\n\r"
        ))
    font_path = _pdf_unicode_font_path(cleaned_lines)
    max_lines = max(1, int((height - margin * 2) // line_height))
    with _PDFIUM_LOCK:
        with pdfium.PdfDocument.new() as document:
            font_buffer = None
            if font_path is None:
                font = pdfium_raw.FPDFText_LoadStandardFont(document.raw, b"Helvetica")
                if not font:
                    raise ValueError("Unable to load PDF Helvetica font.")
            else:
                data = font_path.read_bytes()
                font_buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
                font = pdfium_raw.FPDFText_LoadFont(
                    document.raw, font_buffer, len(data), pdfium_raw.FPDF_FONT_TRUETYPE, 1
                )
                if not font:
                    raise ValueError("Unable to load Unicode font for PDF export.")
            widths: dict[str, float] = {}

            def character_width(character: str) -> float:
                if character not in widths:
                    result = ctypes.c_float()
                    if not pdfium_raw.FPDFFont_GetGlyphWidth(
                        font, ord(character), font_size, ctypes.byref(result)
                    ) or result.value <= 0:
                        result = ctypes.c_float(font_size * 0.5)
                    widths[character] = result.value
                return widths[character]

            wrapped: list[str] = []
            for line in cleaned_lines:
                if not line:
                    wrapped.append("")
                    continue
                wrapped.extend(_wrap_pdf_line(line, character_width, max_width))
            for start in range(0, max(1, len(wrapped)), max_lines):
                page = document.new_page(width, height)
                try:
                    for position, line in enumerate(wrapped[start:start + max_lines]):
                        if not line:
                            continue
                        obj = pdfium_raw.FPDFPageObj_CreateTextObj(
                            document.raw, font, font_size
                        )
                        if not obj:
                            raise ValueError("Unable to create PDF text object.")
                        encoded = ctypes.create_string_buffer(
                            line.encode("utf-16-le", errors="replace") + b"\0\0"
                        )
                        if not pdfium_raw.FPDFText_SetText(
                            obj, ctypes.cast(encoded, ctypes.POINTER(ctypes.c_ushort))
                        ):
                            pdfium_raw.FPDFPageObj_Destroy(obj)
                            raise ValueError("Unable to set PDF text.")
                        y = height - margin - font_size - position * line_height
                        pdfium_raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, margin, y)
                        if not pdfium_raw.FPDFPage_InsertObject(page.raw, obj):
                            pdfium_raw.FPDFPageObj_Destroy(obj)
                            raise ValueError("Unable to insert PDF text.")
                    if not pdfium_raw.FPDFPage_GenerateContent(page.raw):
                        raise ValueError("Unable to generate PDF page.")
                finally:
                    page.close()
            document.save(str(path))


def export_report(
    report: Report, path: Path, file_format: str, *, protected_roots: Iterable[Path] = (),
) -> None:
    if file_format not in {"csv", "xlsx", "pdf"}:
        raise ValueError("Unsupported report export format: {}".format(file_format))
    if not report.columns:
        raise ValueError("The report must contain columns.")
    if report.has_record_dates and report.columns[0] != "Date":
        raise ValueError("The report must start with a Date column.")
    with atomic_export(path, protected_roots) as temporary_path:
        if file_format == "csv":
            _write_csv(report, temporary_path)
        elif file_format == "xlsx":
            _write_xlsx(report, temporary_path)
        else:
            _write_pdf(report, temporary_path)
