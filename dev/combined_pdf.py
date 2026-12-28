"""Generate a read-only, bookmarked review package from selected records."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import escape
from html.parser import HTMLParser
import io
import math
from pathlib import Path
import textwrap
from typing import Callable, Optional
import xml.etree.ElementTree as ET

from defusedxml.common import DefusedXmlException
from openpyxl.utils.exceptions import InvalidFileException
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    Fit,
    FloatObject,
    IndirectObject,
    NameObject,
    NullObject,
    NumberObject,
)

from define_metadata import read_define_metadata
from estar import inspect_estar
from excel_viewer import read_workbook
from file_security import local_path
from icsr_reader import is_icsr, parse_icsr, read_xml_source
from input_limits import MAX_FILE_BYTES, MAX_PDF_PAGES, checked_file
from non_ectd_content import TEXT_SUFFIXES, extract_non_pdf_text
from spl_reader import is_spl, parse_spl
from study_tagging import is_stf, read_stf


URV_VERSION = "0.4.1"
PREVIEW_NOTICE = (
    "Converted from URV's preview. Formatting, images, charts, and email attachments "
    "may be omitted; consult the original record."
)

PREVIEW_SUFFIXES = (TEXT_SUFFIXES - {".xml"}) | {".docx", ".eml"}
WORKBOOK_SUFFIXES = {".xlsx", ".xlsm"}

_PAGE_WIDTH = 612
_PAGE_HEIGHT = 792
_LEFT = 48
_TOP = _PAGE_HEIGHT - 48
_BOTTOM = 48


@dataclass(frozen=True)
class PackageRecord:
    path: Path
    title: str
    parents: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class PackageOptions:
    product_ids: tuple[str, ...]
    product_names: tuple[str, ...]
    application_numbers: tuple[str, ...]
    include_cover: bool = False
    include_toc: bool = False


@dataclass(frozen=True)
class _Destination:
    page: int
    kind: str = "/Fit"
    args: tuple[Optional[float], ...] = ()


@dataclass
class _OutlineNode:
    title: str
    destination: _Destination
    children: list["_OutlineNode"] = field(default_factory=list)


@dataclass(frozen=True)
class _TocEntry:
    level: int
    title: str
    destination: _Destination


@dataclass(frozen=True)
class _LinkSpec:
    page: int
    rect: tuple[float, float, float, float]
    destination: _Destination


@dataclass(frozen=True)
class _TextLine:
    text: str
    size: float = 9.5
    link: Optional[_Destination] = None


@dataclass(frozen=True)
class _TextBox:
    page: int
    rect: tuple[float, float, float, float]
    destination: _Destination


@dataclass
class _ProcessedRecord:
    pages: int
    bookmarks: list[_OutlineNode]
    links: list[_LinkSpec]


class _HtmlText(HTMLParser):
    """Convert URV's safe XML preview HTML into readable text blocks."""

    _BLOCKS = {
        "p", "div", "section", "article", "li", "tr", "pre", "blockquote",
        "h1", "h2", "h3", "h4", "h5", "h6",
    }

    def __init__(self) -> None:
        super().__init__()
        self.blocks: list[tuple[str, str]] = []
        self.parts: list[str] = []
        self.kind = "body"
        self.hidden = 0

    def _flush(self) -> None:
        text = "".join(self.parts).strip()
        self.parts = []
        if text:
            self.blocks.append((text, self.kind))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        del attrs
        tag = tag.casefold()
        if tag in {"script", "style", "template", "head"}:
            self.hidden += 1
            return
        if self.hidden:
            return
        if tag in self._BLOCKS:
            self._flush()
            self.kind = tag if tag.startswith("h") and len(tag) == 2 else "body"
        elif tag in {"td", "th"}:
            self.parts.append(" | ")
        elif tag == "br":
            self._flush()
        elif tag == "li":
            self.parts.append("- ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.casefold()
        if tag in {"script", "style", "template", "head"}:
            if self.hidden:
                self.hidden -= 1
            return
        if self.hidden:
            return
        if tag in self._BLOCKS:
            self._flush()
            self.kind = "body"

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def _xml_preview(path: Path) -> str:
    if path.name.casefold() == "define.xml":
        metadata = read_define_metadata(path)
        parts = ["<h2>Dataset Inventory</h2>"]
        for dataset in metadata.datasets:
            parts.append("<h3>{} - {}</h3>".format(escape(dataset.name), escape(dataset.label)))
            parts.append("<p>{}</p>".format(escape(", ".join(dataset.variables))))
        return "".join(parts)
    if is_stf(path):
        study = read_stf(path)
        parts = ["<h2>{}</h2><p>Study ID: {}</p>".format(escape(study.title), escape(study.study_id))]
        for reference in study.references:
            parts.append("<p>{} - {}</p>".format(
                escape(reference.title or reference.href),
                escape("; ".join(tag.display for tag in reference.tags))))
        return "".join(parts)
    if is_spl(path):
        document = parse_spl(path, include_images=False)
        parts = []
        def append(sections) -> None:
            for section in sections:
                parts.append("<h2>" + escape(section.title) + "</h2>" + section.html)
                append(section.children)
        append(document.sections)
        if not parts:
            raise ValueError("The SPL has no rendered sections.")
        return "".join(parts)
    if is_icsr(path):
        cases = parse_icsr(path)
        parts = []
        for case in cases:
            for heading, fields in case.sections:
                parts.append("<h2>" + escape(heading) + "</h2>")
                parts.extend("<p><b>{}:</b> {}</p>".format(escape(label), escape(value))
                             for label, value in fields)
        if not parts:
            raise ValueError("The safety report contains no rendered cases.")
        return "".join(parts)
    return "<pre>" + escape(read_xml_source(path)) + "</pre>"


def _xml_preview_blocks(path: Path) -> list[tuple[str, str]]:
    try:
        html = _xml_preview(path)
    except (OSError, ValueError, KeyError, ET.ParseError, DefusedXmlException, InvalidFileException):
        html = "<pre>" + escape(read_xml_source(path)) + "</pre>"
    parser = _HtmlText()
    parser.feed(html)
    parser.close()
    return parser.blocks


def _pdf_clean(value: object) -> str:
    text = str(value).replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    cleaned = text.encode("cp1252", errors="replace").decode("cp1252")
    return "".join(character for character in cleaned if character >= " " or character == "\n")


def _pdf_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrapped_lines(text: object, *, size: float = 9.5, width: int = 100) -> list[_TextLine]:
    lines: list[_TextLine] = []
    for raw in _pdf_clean(text).split("\n"):
        raw = raw.rstrip()
        if not raw.strip():
            lines.append(_TextLine("", size))
            continue
        wrapped = textwrap.wrap(raw, width=width, replace_whitespace=False, drop_whitespace=True)
        lines.extend(_TextLine(part, size) for part in (wrapped or [""]))
    return lines


def _layout_lines(lines: list[_TextLine]) -> list[list[tuple[_TextLine, float]]]:
    pages: list[list[tuple[_TextLine, float]]] = []
    current: list[tuple[_TextLine, float]] = []
    y = float(_TOP)
    for line in lines:
        step = line.size + 4
        if current and y - step < _BOTTOM:
            pages.append(current)
            current = []
            y = float(_TOP)
        baseline = y - line.size
        current.append((line, baseline))
        y -= step
    if current or not pages:
        pages.append(current)
    return pages


class _TextPdf:
    """Add simple paginated text pages to an existing pypdf writer."""

    def __init__(self, writer: PdfWriter) -> None:
        self.writer = writer
        self.font = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }))

    def add_lines(self, lines: list[_TextLine]) -> tuple[list[_TextBox], int]:
        pages = _layout_lines(lines)
        start = len(self.writer.pages)
        boxes: list[_TextBox] = []
        for page_offset, placed in enumerate(pages):
            page = self.writer.add_blank_page(width=_PAGE_WIDTH, height=_PAGE_HEIGHT)
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): self.font}),
            })
            operators = ["BT"]
            for line, baseline in placed:
                text = _pdf_clean(line.text)
                if text:
                    operators.append("/F1 {} Tf 1 0 0 1 {:.2f} {:.2f} Tm ({}) Tj".format(
                        line.size, _LEFT, baseline, _pdf_escape(text)))
                if line.link is not None:
                    boxes.append(_TextBox(
                        start + page_offset,
                        (float(_LEFT - 4), float(baseline - 3),
                         float(_PAGE_WIDTH - _LEFT + 4), float(baseline + line.size + 3)),
                        line.link,
                    ))
            operators.append("ET")
            stream = DecodedStreamObject()
            stream.set_data(("\n".join(operators) + "\n").encode("cp1252", errors="replace"))
            page[NameObject("/Contents")] = self.writer._add_object(stream)
        return boxes, len(pages)


def _resolve(value: object) -> object:
    if isinstance(value, IndirectObject):
        try:
            return value.get_object()
        except Exception:
            return None
    return value


def _number_or_none(value: object) -> Optional[float]:
    value = _resolve(value)
    if value is None or isinstance(value, NullObject):
        return None
    if isinstance(value, (int, float, NumberObject, FloatObject)):
        number = float(value)
        return number if math.isfinite(number) else None
    return None


def _normalize_fit(kind: str, values: list[Optional[float]]) -> tuple[str, tuple[Optional[float], ...]]:
    kind = kind if kind in {
        "/XYZ", "/Fit", "/FitH", "/FitV", "/FitR", "/FitB", "/FitBH", "/FitBV",
    } else "/Fit"
    expected = {
        "/XYZ": 3, "/Fit": 0, "/FitH": 1, "/FitV": 1,
        "/FitR": 4, "/FitB": 0, "/FitBH": 1, "/FitBV": 1,
    }[kind]
    padded = (values + [None] * expected)[:expected]
    return kind, tuple(padded)


def _destination_from_fit_attributes(page: int, attributes) -> _Destination:
    kind = str(getattr(attributes, "typ", "") or "/Fit")
    if kind == "/XYZ":
        values = [attributes.left, attributes.top, attributes.zoom]
    elif kind in {"/FitH", "/FitBH"}:
        values = [attributes.top]
    elif kind in {"/FitV", "/FitBV"}:
        values = [attributes.left]
    elif kind == "/FitR":
        values = [attributes.left, attributes.bottom, attributes.right, attributes.top]
    else:
        values = []
    normalized_kind, normalized = _normalize_fit(kind, [_number_or_none(value) for value in values])
    return _Destination(page, normalized_kind, normalized)


def _page_index_from_reference(
    reader: PdfReader, value: object, page_map: dict[tuple[int, int], int],
) -> Optional[int]:
    if isinstance(value, IndirectObject):
        return page_map.get((value.idnum, value.generation))
    resolved = _resolve(value)
    reference = getattr(resolved, "indirect_reference", None)
    if isinstance(reference, IndirectObject):
        return page_map.get((reference.idnum, reference.generation))
    for index, page in enumerate(reader.pages):
        if page is resolved:
            return index
    return None


def _destination_from_array(
    reader: PdfReader, array: object, page_map: dict[tuple[int, int], int],
) -> Optional[_Destination]:
    resolved = _resolve(array)
    if not isinstance(resolved, (list, ArrayObject)) or not resolved:
        return None
    page = _page_index_from_reference(reader, resolved[0], page_map)
    if page is None or not 0 <= page < len(reader.pages):
        return None
    kind = "/Fit"
    values: list[Optional[float]] = []
    if len(resolved) > 1:
        second = _resolve(resolved[1])
        if second is not None:
            kind = str(second)
        values = [_number_or_none(item) for item in resolved[2:]]
    normalized_kind, normalized = _normalize_fit(kind, values)
    return _Destination(page, normalized_kind, normalized)


def _destination_from_value(
    reader: PdfReader, value: object, page_map: dict[tuple[int, int], int],
) -> Optional[_Destination]:
    resolved = _resolve(value)
    if isinstance(resolved, (list, ArrayObject)):
        return _destination_from_array(reader, resolved, page_map)
    if resolved is None:
        return None
    if hasattr(resolved, "typ") and hasattr(resolved, "page"):
        try:
            page = reader.get_destination_page_number(resolved)
        except Exception:
            page = None
        if page is not None and 0 <= page < len(reader.pages):
            return _destination_from_fit_attributes(page, resolved)
    if isinstance(resolved, dict):
        page = _page_index_from_reference(reader, resolved.get("/Page"), page_map)
        if page is not None and 0 <= page < len(reader.pages):
            return _destination_from_fit_attributes(page, resolved)
    return None


def _named_destination(
    reader: PdfReader, value: object, page_map: dict[tuple[int, int], int],
) -> Optional[_Destination]:
    try:
        destinations = reader.named_destinations
    except Exception:
        return None
    if not isinstance(destinations, dict):
        return None
    name = str(_resolve(value))
    candidates = [name, name.lstrip("/")]
    found = None
    for candidate in candidates:
        if candidate in destinations:
            found = destinations[candidate]
            break
    if found is None:
        for key, destination in destinations.items():
            if str(key).lstrip("/") == name.lstrip("/"):
                found = destination
                break
    if found is None:
        return None
    return _destination_from_value(reader, found, page_map)


def _destination_from_raw(
    reader: PdfReader, value: object, page_map: dict[tuple[int, int], int],
) -> Optional[_Destination]:
    raw = _resolve(value)
    if isinstance(raw, (str, bytes, NameObject)):
        return _named_destination(reader, raw, page_map)
    return _destination_from_value(reader, raw, page_map)


def _link_destination(
    reader: PdfReader, annotation: dict, page_map: dict[tuple[int, int], int],
) -> Optional[_Destination]:
    destination = annotation.get("/Dest")
    if destination is None:
        action = _resolve(annotation.get("/A"))
        if not isinstance(action, dict):
            return None
        action_type = str(_resolve(action.get("/S")) or "")
        if action_type != "/GoTo":
            return None
        destination = action.get("/D")
        if destination is None:
            return None
    return _destination_from_raw(reader, destination, page_map)


def _annotation_rect(value: object) -> Optional[tuple[float, float, float, float]]:
    raw = _resolve(value)
    if not isinstance(raw, (list, ArrayObject)) or len(raw) != 4:
        return None
    numbers = [_number_or_none(item) for item in raw]
    if any(number is None for number in numbers):
        return None
    x1, y1, x2, y2 = (float(number) for number in numbers)  # type: ignore[arg-type]
    if x1 == x2 or y1 == y2:
        return None
    return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))


def _outline_nodes(reader: PdfReader) -> tuple[list[_OutlineNode], bool]:
    nodes: list[_OutlineNode] = []
    omitted = False

    def visit(entries: list, parent_nodes: list[_OutlineNode]) -> None:
        nonlocal omitted
        last: Optional[_OutlineNode] = None
        for item in entries:
            if isinstance(item, list):
                visit(item, last.children if last is not None else parent_nodes)
                continue
            title = str(getattr(item, "title", "") or "").strip() or "Untitled bookmark"
            try:
                page = reader.get_destination_page_number(item)
            except Exception:
                page = None
            if page is None or not 0 <= page < len(reader.pages):
                omitted = True
                last = None
                continue
            node = _OutlineNode(title, _destination_from_fit_attributes(page, item))
            parent_nodes.append(node)
            last = node

    try:
        raw = reader.outline
    except Exception:
        return nodes, True
    visit(raw, nodes)
    return nodes, omitted


def _append_pdf(
    path: Path, title: str, writer: PdfWriter, warnings: list[str],
) -> Optional[_ProcessedRecord]:
    checked = checked_file(path, MAX_FILE_BYTES)
    with checked.open("rb") as stream:
        reader = PdfReader(stream)
        if reader.is_encrypted:
            warnings.append("{}: encrypted PDFs are not included.".format(title))
            return None
        page_count = len(reader.pages)
        if page_count == 0:
            warnings.append("{}: the PDF contains no pages.".format(title))
            return None
        if page_count > MAX_PDF_PAGES:
            raise ValueError("PDF exceeds the safe page-count limit.")
        root = _resolve(reader.root_object)
        acroform = _resolve(root.get("/AcroForm")) if isinstance(root, dict) else None
        if isinstance(acroform, dict) and "/XFA" in acroform:
            try:
                estar = inspect_estar(path) is not None
            except Exception:
                estar = False
            warnings.append("{}: dynamic XFA {}PDFs are not supported in combined PDFs; it was skipped.".format(
                title, "eSTAR " if estar else ""))
            return None

        page_map: dict[tuple[int, int], int] = {}
        for index, page in enumerate(reader.pages):
            reference = getattr(page, "indirect_reference", None)
            if isinstance(reference, IndirectObject):
                page_map[(reference.idnum, reference.generation)] = index

        annotations_by_page: list[list[dict]] = []
        redaction = False
        for page in reader.pages:
            raw_annotations = _resolve(page.get("/Annots"))
            annotations: list[dict] = []
            if isinstance(raw_annotations, (list, ArrayObject)):
                for item in raw_annotations:
                    annotation = _resolve(item)
                    if not isinstance(annotation, dict):
                        continue
                    if str(_resolve(annotation.get("/Subtype")) or "") == "/Redact":
                        redaction = True
                    annotations.append(annotation)
            annotations_by_page.append(annotations)
        if redaction:
            warnings.append(
                "{}: PDFs with unapplied redaction annotations are skipped.".format(title))
            return None

        fields = _resolve(acroform.get("/Fields")) if isinstance(acroform, dict) else None
        has_forms = isinstance(fields, (list, ArrayObject)) and len(fields) > 0
        omitted_annotations = False
        omitted_links = False
        links: list[_LinkSpec] = []
        for page_index, annotations in enumerate(annotations_by_page):
            for annotation in annotations:
                subtype = str(_resolve(annotation.get("/Subtype")) or "")
                if subtype == "/Widget":
                    has_forms = True
                    continue
                if subtype == "/Link":
                    destination = _link_destination(reader, annotation, page_map)
                    rect = _annotation_rect(annotation.get("/Rect"))
                    if destination is None or rect is None:
                        omitted_links = True
                        continue
                    links.append(_LinkSpec(page_index, rect, destination))
                    continue
                omitted_annotations = True

        bookmarks, omitted_bookmarks = _outline_nodes(reader)
        temporary = PdfWriter()
        for page in reader.pages:
            temporary.add_page(page, excluded_keys=("/Annots", "/AA"))
        output = io.BytesIO()
        temporary.write(output)
        temporary_bytes = output.getvalue()

    copied = PdfReader(io.BytesIO(temporary_bytes))
    added = 0
    try:
        for page in copied.pages:
            writer.add_page(page)
            added += 1
    except Exception:
        for _ in range(added):
            writer.remove_page(len(writer.pages) - 1)
        raise
    if has_forms:
        warnings.append("{}: PDF form fields were omitted from the combined PDF.".format(title))
    if omitted_annotations:
        warnings.append("{}: PDF annotations were omitted for security.".format(title))
    if omitted_links:
        warnings.append("{}: Non-local or unsupported PDF links were omitted for security.".format(title))
    if omitted_bookmarks:
        warnings.append("{}: External or invalid PDF bookmarks were omitted.".format(title))
    return _ProcessedRecord(added, bookmarks, links)


def _preview_lines(path: Path, title: str, suffix: str) -> list[_TextLine]:
    lines = [
        _TextLine(title, 15),
        _TextLine("Source: {}".format(path.name), 9),
        _TextLine(""),
    ]
    lines.extend(_wrapped_lines(PREVIEW_NOTICE, size=9, width=102))
    lines.append(_TextLine(""))
    if suffix == ".xml":
        for text, kind in _xml_preview_blocks(path):
            size = 13 if kind == "h2" else 11 if kind.startswith("h") else 9.5
            lines.extend(_wrapped_lines(text, size=size, width=100))
            lines.append(_TextLine(""))
    elif suffix in WORKBOOK_SUFFIXES:
        sheets = read_workbook(path)
        if not sheets:
            lines.append(_TextLine("The workbook contains no sheets.", 9.5))
        for sheet in sheets:
            lines.append(_TextLine("Sheet: {}".format(sheet.name), 13))
            if sheet.message:
                lines.extend(_wrapped_lines(sheet.message, size=9.5, width=100))
            if not sheet.rows:
                lines.append(_TextLine("(empty)", 9.5))
            for row in sheet.rows:
                text = " | ".join("" if value is None else str(value) for value in row)
                lines.extend(_wrapped_lines(text, size=9, width=102))
            lines.append(_TextLine(""))
    else:
        lines.extend(_wrapped_lines(extract_non_pdf_text(path), size=9.5, width=100))
    return lines


def _cover_lines(
    options: PackageOptions, included: int, total: int,
) -> list[_TextLine]:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        _TextLine("Combined Review Package", 19),
        _TextLine("URV version {}".format(URV_VERSION), 10),
        _TextLine("Generated: {}".format(generated), 10),
        _TextLine("Records included: {} of {}".format(included, total), 10),
        _TextLine(""),
    ]

    def add_values(label: str, values: tuple[str, ...]) -> None:
        text = ", ".join(str(value).strip() for value in values if str(value).strip())
        lines.extend(_wrapped_lines("{}: {}".format(label, text or "Not specified"),
                                    size=10.5, width=98))

    add_values("Product IDs", options.product_ids)
    add_values("Product Names", options.product_names)
    add_values("Application Numbers", options.application_numbers)
    lines.append(_TextLine(""))
    lines.append(_TextLine("Review Notice", 11))
    lines.extend(_wrapped_lines(PREVIEW_NOTICE, size=9, width=102))
    return lines


def _toc_lines(entries: list[_TocEntry], page_for: Callable[[int], int]) -> list[_TextLine]:
    lines = [_TextLine("Table of Contents", 17), _TextLine("")]
    if not entries:
        lines.append(_TextLine("No records were included.", 9.5))
        return lines
    for entry in entries:
        indent = "  " * entry.level
        title = entry.title.strip() or "Untitled record"
        width = max(24, 86 - len(indent))
        wrapped = textwrap.wrap(title, width=width, replace_whitespace=False,
                                drop_whitespace=True) or [""]
        destination = entry.destination
        for index, part in enumerate(wrapped):
            if index == len(wrapped) - 1:
                text = "{}{} .... {}".format(indent, part, page_for(destination.page))
            else:
                text = "{}{}".format(indent, part)
            lines.append(_TextLine(text, 9.5, link=destination))
    return lines


def _pypdf_fit(destination: _Destination) -> Fit:
    kind = destination.kind
    args = destination.args
    if kind == "/XYZ":
        return Fit.xyz(*args)
    if kind == "/FitH":
        return Fit.fit_horizontally(*args)
    if kind == "/FitV":
        return Fit.fit_vertically(*args)
    if kind == "/FitR":
        return Fit.fit_rectangle(*args)
    if kind == "/FitB":
        return Fit.fit_box()
    if kind == "/FitBH":
        return Fit.fit_box_horizontally(*args)
    if kind == "/FitBV":
        return Fit.fit_box_vertically(*args)
    return Fit.fit()


def _pdf_argument(value: Optional[float]):
    return NullObject() if value is None else FloatObject(float(value))


def _add_link_annotation(
    writer: PdfWriter, page_index: int, rect: tuple[float, float, float, float],
    destination: _Destination,
) -> None:
    target = writer.pages[destination.page]
    reference = target.indirect_reference
    if reference is None:
        reference = writer._add_object(target)
    destination_array = ArrayObject([
        reference, NameObject(destination.kind),
        *[_pdf_argument(value) for value in destination.args],
    ])
    action = DictionaryObject({
        NameObject("/S"): NameObject("/GoTo"),
        NameObject("/D"): destination_array,
    })
    annotation = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"),
        NameObject("/Subtype"): NameObject("/Link"),
        NameObject("/Rect"): ArrayObject([FloatObject(value) for value in rect]),
        NameObject("/Border"): ArrayObject([NumberObject(0), NumberObject(0), NumberObject(0)]),
        NameObject("/A"): action,
    })
    writer.add_annotation(page_index, annotation)


def _add_outline(
    writer: PdfWriter, nodes: list[_OutlineNode], offset: int, parent=None,
) -> None:
    for node in nodes:
        item = writer.add_outline_item(
            title=node.title,
            page_number=offset + node.destination.page,
            parent=parent,
            fit=_pypdf_fit(node.destination),
            is_open=True,
        )
        if node.children:
            _add_outline(writer, node.children, offset, item)


def _writer_bytes(writer: PdfWriter) -> bytes:
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


class CombinedPdfDocument:
    """A generated combined PDF with the save interface used by the worker."""

    def __init__(self, writer: PdfWriter) -> None:
        self._writer = writer
        self._compressed = False

    @property
    def page_count(self) -> int:
        return len(self._writer.pages)

    def _compress(self) -> None:
        if self._compressed:
            return
        for page in self._writer.pages:
            page.compress_content_streams()
        self._compressed = True

    def save(self, target, garbage: int = 3, deflate: bool = False) -> None:
        del garbage
        if deflate:
            self._compress()
        destination = Path(target) if isinstance(target, (str, Path)) else target
        self._writer.write(destination)

    def tobytes(self, garbage: int = 3, deflate: bool = False) -> bytes:
        output = io.BytesIO()
        self.save(output, garbage=garbage, deflate=deflate)
        return output.getvalue()

    def __enter__(self) -> "CombinedPdfDocument":
        return self

    def __exit__(self, _exc_type, _exc_value, _traceback) -> None:
        self.close()

    def close(self) -> None:
        self._writer.close()


def create_combined_pdf(
    records: list[PackageRecord], options: PackageOptions,
    progress: Optional[Callable[[int, int], None]] = None,
) -> tuple[CombinedPdfDocument, list[str], int]:
    """Build a combined PDF in the supplied record order.

    Returns the generated document, user-facing notices, and the number of
    included records. Source files are opened read-only and are not changed.
    """
    content_writer = PdfWriter()
    text_pdf = _TextPdf(content_writer)
    warnings: list[str] = []
    outline_roots: list[_OutlineNode] = []
    parent_nodes: dict[tuple[str, ...], _OutlineNode] = {}
    toc_entries: list[_TocEntry] = []
    toc_parents: set[tuple[str, ...]] = set()
    link_specs: list[_LinkSpec] = []
    included = 0
    total = len(records)

    for done, record in enumerate(records, 1):
        title = (str(record.title or "").strip()
                 or (Path(record.path).name if record.path else "") or "Untitled record")
        start_page = len(content_writer.pages)
        try:
            path = local_path(Path(record.path))
            suffix = path.suffix.casefold()
            if suffix == ".pdf":
                result = _append_pdf(path, title, content_writer, warnings)
            elif suffix == ".xml" or suffix in PREVIEW_SUFFIXES or suffix in WORKBOOK_SUFFIXES:
                lines = _preview_lines(path, title, suffix)
                _, pages = text_pdf.add_lines(lines)
                result = _ProcessedRecord(pages, [], []) if pages else None
            else:
                warnings.append(
                    "{}: unsupported record type{}; it was skipped.".format(
                        title, " " + suffix if suffix else ""))
                result = None
        except Exception as error:
            while len(content_writer.pages) > start_page:
                content_writer.remove_page(len(content_writer.pages) - 1)
            detail = str(error).strip() or type(error).__name__
            warnings.append("{}: {}; it was skipped.".format(title, detail))
            result = None
        if result is None or result.pages == 0:
            if result is not None:
                while len(content_writer.pages) > start_page:
                    content_writer.remove_page(len(content_writer.pages) - 1)
            if progress is not None:
                progress(done, total)
            continue

        included += 1
        record_destination = _Destination(start_page, "/Fit", ())
        container = outline_roots
        path_keys: list[str] = []
        for level, (key, parent_title) in enumerate(record.parents):
            path_keys.append(str(key))
            path_key = tuple(path_keys)
            node = parent_nodes.get(path_key)
            if node is None:
                label = (str(parent_title or "").strip() or str(key) or "Untitled section")
                node = _OutlineNode(label, record_destination)
                parent_nodes[path_key] = node
                container.append(node)
                if path_key not in toc_parents:
                    toc_parents.add(path_key)
                    toc_entries.append(_TocEntry(level, label, record_destination))
            container = node.children
        record_node = _OutlineNode(title, record_destination)
        container.append(record_node)
        toc_entries.append(_TocEntry(len(record.parents), title, record_destination))

        def offset_outline(nodes: list[_OutlineNode]) -> list[_OutlineNode]:
            return [
                _OutlineNode(
                    node.title,
                    _Destination(
                        start_page + node.destination.page,
                        node.destination.kind, node.destination.args,
                    ),
                    offset_outline(node.children),
                )
                for node in nodes
            ]
        record_node.children.extend(offset_outline(result.bookmarks))
        for link in result.links:
            link_specs.append(_LinkSpec(
                start_page + link.page,
                link.rect,
                _Destination(start_page + link.destination.page,
                             link.destination.kind, link.destination.args),
            ))
        if progress is not None:
            progress(done, total)

    if included == 0:
        notice = [
            _TextLine("Records Not Included", 16),
            _TextLine("No records could be included in this combined PDF.", 10),
            _TextLine(""),
        ]
        for warning in warnings:
            notice.extend(_wrapped_lines(warning, size=9.5, width=100))
        if not warnings:
            notice.append(_TextLine("No records were selected.", 9.5))
        text_pdf.add_lines(notice)

    front_writer = PdfWriter()
    front_pdf = _TextPdf(front_writer)
    if options.include_cover:
        front_pdf.add_lines(_cover_lines(options, included, total))
    cover_pages = len(front_writer.pages)
    toc_boxes: list[_TextBox] = []
    if options.include_toc:
        placeholder = _toc_lines(toc_entries, lambda _page: 0)
        toc_page_count = len(_layout_lines(placeholder))
        front_count = cover_pages + toc_page_count
        toc_boxes, _ = front_pdf.add_lines(
            _toc_lines(toc_entries, lambda page: front_count + page + 1))
    front_count = len(front_writer.pages)

    final_writer = PdfWriter()
    if front_count:
        front_reader = PdfReader(io.BytesIO(_writer_bytes(front_writer)))
        for page in front_reader.pages:
            final_writer.add_page(page)
    content_reader = PdfReader(io.BytesIO(_writer_bytes(content_writer)))
    for page in content_reader.pages:
        final_writer.add_page(page)
    for box in toc_boxes:
        _add_link_annotation(
            final_writer, box.page, box.rect,
            _Destination(front_count + box.destination.page,
                         box.destination.kind, box.destination.args),
        )
    for link in link_specs:
        _add_link_annotation(
            final_writer, front_count + link.page, link.rect,
            _Destination(front_count + link.destination.page,
                         link.destination.kind, link.destination.args),
        )
    _add_outline(final_writer, outline_roots, front_count)
    return CombinedPdfDocument(final_writer), warnings, included
