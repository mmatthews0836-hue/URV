"""PDF text extraction and read-only version comparison."""

from dataclasses import dataclass
from html import escape
import json
from pathlib import Path
import re
import sys
from typing import Iterable

import pypdfium2 as pdfium
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from document_comparison import TextChange, TextSection, changed_lines, compare_sections, normalize_text
from file_security import atomic_export, local_path
from input_limits import MAX_FILE_BYTES, MAX_PDF_PAGES, checked_file
from pdf_search import _PDFIUM_LOCK

MAX_EXTRACTED_BYTES = 4 * 1024 * 1024
MAX_SECTIONS = 10000
NO_TEXT = "Text comparison unavailable because one or more PDFs contain no extractable text."


@dataclass(frozen=True)
class PdfText:
    pages: int
    sections: list[TextSection]
    empty_pages: tuple[int, ...]


@dataclass(frozen=True)
class PdfComparison:
    older: str
    newer: str
    old_pages: int
    new_pages: int
    changes: tuple[TextChange, ...]
    unchanged: int
    warnings: tuple[str, ...]



def _bookmark_headings(path: Path) -> dict[int, str | None]:
    """Map zero-based page indices to a single unambiguous bookmark label."""
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            return {}
        labels: dict[int, list[str]] = {}

        def visit(items) -> None:
            for item in items:
                if isinstance(item, list):
                    visit(item)
                    continue
                title = " ".join(str(getattr(item, "title", "") or "").split())
                try:
                    page_index = reader.get_destination_page_number(item)
                except (KeyError, TypeError, ValueError, PyPdfError):
                    continue
                if not title or not isinstance(page_index, int) or page_index < 0:
                    continue
                labels.setdefault(page_index, [])
                if title.casefold() not in {value.casefold() for value in labels[page_index]}:
                    labels[page_index].append(title)

        visit(reader.outline)
    except (OSError, ValueError, KeyError, IndexError, TypeError, PyPdfError):
        return {}
    return {index: values[0] if len(values) == 1 else None for index, values in labels.items()}


def extract_pdf(path: Path) -> PdfText:
    """Extract bounded page paragraphs for read-only comparison."""
    target = checked_file(Path(path), MAX_FILE_BYTES)
    headings = _bookmark_headings(target)
    sections: list[TextSection] = []
    empty_pages: list[int] = []
    total = 0
    with _PDFIUM_LOCK:
        with pdfium.PdfDocument(str(target)) as document:
            pages = len(document)
            if pages > MAX_PDF_PAGES:
                raise ValueError("PDF exceeds the safe page-count limit.")
            for index in range(pages):
                page = document[index]
                try:
                    text_page = page.get_textpage()
                    try:
                        text = text_page.get_text_range()
                    finally:
                        text_page.close()
                finally:
                    page.close()
                total += len(text)
                if total > MAX_EXTRACTED_BYTES:
                    raise ValueError("PDF text exceeds the safe comparison size limit.")
                normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")
                paragraphs = re.split(r"\n[ \t]*\n+", normalized_text)
                found = False
                for paragraph in paragraphs:
                    normalized = normalize_text(paragraph)
                    if not normalized:
                        continue
                    found = True
                    lines = tuple(line.strip() for line in paragraph.splitlines() if line.strip())
                    sections.append(TextSection(normalized, index + 1, headings.get(index), lines))
                    if len(sections) > MAX_SECTIONS:
                        raise ValueError("PDF contains too many text sections to compare safely.")
                if not found:
                    empty_pages.append(index + 1)
    return PdfText(pages, sections, tuple(empty_pages))


def compare_pdfs(older: Path, newer: Path) -> PdfComparison:
    old_path, new_path = local_path(older), local_path(newer)
    old = extract_pdf(old_path)
    new = extract_pdf(new_path)
    if not old.sections or not new.sections:
        raise ValueError(NO_TEXT)
    result = compare_sections(old.sections, new.sections)
    warnings = []
    for name, extracted in (("Older", old), ("Newer", new)):
        if extracted.empty_pages:
            warnings.append("{} document: no extractable text on page(s) {}; "
                            "those pages were not compared. Added or removed text may be misleading "
                            "where the other version has text on those pages.".format(
                                name, ", ".join(map(str, extracted.empty_pages))))
    return PdfComparison(str(old_path), str(new_path), old.pages, new.pages,
                         result.changes, result.unchanged, tuple(warnings))


def format_pdf_comparison(report: PdfComparison) -> str:
    counts = {kind: sum(change.kind == kind for change in report.changes)
              for kind in ("added", "removed", "modified")}
    lines = [
        "Document Comparison", "", "Older Document:", report.older, "",
        "Newer Document:", report.newer, "", "SUMMARY",
        "Total Pages (Old): {}".format(report.old_pages),
        "Total Pages (New): {}".format(report.new_pages),
        "Added Sections: {}".format(counts["added"]),
        "Modified Sections: {}".format(counts["modified"]),
        "Removed Sections: {}".format(counts["removed"]),
        "Unchanged Sections: {}".format(report.unchanged), "",
        "Text is compared by extracted paragraphs; bookmark headings are approximate. "
        "Formatting, images and scanned text are not compared.",
    ]
    if report.warnings:
        lines.extend(("", "WARNINGS", *report.warnings))
    lines.extend(("", "DETAILED CHANGES"))
    if not report.changes:
        lines.append("No text changes detected.")
    for change in report.changes:
        old, new = change.old, change.new
        section = (new.heading if new and new.heading else old.heading if old else None)
        lines.extend((
            "", "[{}]".format(change.kind.upper()),
            "Section: " + (section or "Not available"),
            "Old Page: " + (str(old.page) if old and old.page else "Not available"),
            "New Page: " + (str(new.page) if new and new.page else "Not available"),
            "", "OLD TEXT", old.text if old else "(none)", "",
            "NEW TEXT", new.text if new else "(none)",
        ))
        if old is not None and new is not None and (len(old.lines) > 1 or len(new.lines) > 1):
            removed_lines, added_lines = changed_lines(old, new)
            lines.extend(("", "CHANGED EXTRACTED LINES (wrapping may differ)",
                          *("- " + line for line in removed_lines),
                          *("+ " + line for line in added_lines)))
    return "\n".join(lines) + "\n"


def export_pdf_comparison(report_text: str, path: Path, file_format: str,
                          protected_roots: Iterable[Path] = ()) -> None:
    if file_format == "html":
        content = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
                   '<title>Document Comparison</title></head><body><pre>'
                   + escape(report_text) + "</pre></body></html>\n")
    elif file_format == "txt":
        content = report_text
    else:
        raise ValueError("Unsupported comparison report format.")
    with atomic_export(path, protected_roots) as temporary:
        temporary.write_text(content, encoding="utf-8")


def pdf_comparison_worker() -> int:
    try:
        request = json.load(sys.stdin)
        report = compare_pdfs(Path(request["older"]), Path(request["newer"]))
        response = {"report": format_pdf_comparison(report)}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
        response = {"error": str(error)}
    print(json.dumps(response, ensure_ascii=True), flush=True)
    return 0
