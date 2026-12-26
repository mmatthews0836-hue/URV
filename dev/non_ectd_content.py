"""Text extraction for supported non-eCTD files."""

from dataclasses import dataclass
from html.parser import HTMLParser
import io
import os
from pathlib import Path
from typing import Callable, Iterator
import xml.etree.ElementTree as ET
from xml.parsers import expat
import zipfile
from file_security import local_path
from input_limits import checked_file, fromstring_xml, read_bytes, MAX_TEXT_BYTES
from email_records import read_email
from performance_metrics import metrics_manager


TEXT_SUFFIXES = {".txt", ".xml", ".csv", ".json", ".html", ".htm", ".xsl", ".xsd", ".dtd", ".log", ".md"}
EXTRACTABLE_SUFFIXES = TEXT_SUFFIXES | {".pdf", ".docx", ".eml", ".msg"}

_RECORD_FORMATS = {
    ".pdf": "PDF",
    ".doc": "Microsoft Word", ".docx": "Microsoft Word", ".docm": "Microsoft Word",
    ".dot": "Microsoft Word", ".dotx": "Microsoft Word", ".dotm": "Microsoft Word",
    ".xls": "Microsoft Excel", ".xlsx": "Microsoft Excel", ".xlsm": "Microsoft Excel",
    ".xlsb": "Microsoft Excel", ".xlt": "Microsoft Excel", ".xltx": "Microsoft Excel",
    ".xltm": "Microsoft Excel",
    ".ppt": "PowerPoint", ".pptx": "PowerPoint", ".pptm": "PowerPoint",
    ".pps": "PowerPoint", ".ppsx": "PowerPoint", ".ppsm": "PowerPoint",
    ".pot": "PowerPoint", ".potx": "PowerPoint", ".potm": "PowerPoint",
    ".xml": "XML", ".html": "HTML", ".htm": "HTML",
    ".txt": "Text File", ".log": "Text File", ".md": "Text File",
    ".zip": "ZIP Archive",
    ".msg": "MSG Email", ".eml": "EML Email",
    ".png": "Image", ".jpg": "Image", ".jpeg": "Image", ".gif": "Image",
    ".bmp": "Image", ".tif": "Image", ".tiff": "Image", ".webp": "Image",
    ".ico": "Image", ".svg": "Image",
    ".csv": "CSV", ".json": "JSON", ".xpt": "SAS Transport File",
    ".xsl": "XSL", ".xslt": "XSL", ".xsd": "XML Schema", ".dtd": "DTD",
}


def record_format(path: Path, *, is_folder: bool = False) -> str:
    if is_folder:
        return "Non-eCTD Structure Folder"
    suffix = path.suffix.casefold()
    return _RECORD_FORMATS.get(suffix, "Unknown ({})".format(suffix) if suffix else "Unknown")


def walk_content(
    root: Path, onerror: Callable[[OSError], None], *,
    excluded_roots: tuple[Path, ...] = (),
) -> Iterator[tuple[str, list[str], list[str]]]:
    try:
        root = local_path(root)
    except (OSError, ValueError) as error:
        onerror(OSError("Unsafe content root: {}".format(error)))
        return
    excluded = tuple(local_path(path) for path in excluded_roots)
    def is_excluded(path: Path) -> bool:
        resolved = local_path(path)
        return (not resolved.is_relative_to(root)
                or any(resolved.is_relative_to(other) for other in excluded))
    if is_excluded(root):
        return
    for directory, folders, files in os.walk(root, onerror=onerror, followlinks=True):
        current = Path(directory)
        visible_folders = list(folders)
        ancestors = {path.resolve() for path in (current, *current.parents)
                     if path == root or root in path.parents}
        retained = []
        hidden = set()
        for name in folders:
            path = current / name
            try:
                if is_excluded(path):
                    hidden.add(name)
                elif path.resolve() in ancestors:
                    onerror(OSError("Folder link would create a cycle: {}".format(path)))
                else:
                    retained.append(name)
            except (OSError, RuntimeError, ValueError) as error:
                onerror(OSError("Unable to resolve folder {}: {}".format(path, error)))
        folders[:] = retained
        visible_files = []
        for name in files:
            try:
                if not is_excluded(current / name):
                    visible_files.append(name)
            except (OSError, RuntimeError, ValueError) as error:
                onerror(OSError("Unable to resolve file {}: {}".format(current / name, error)))
        metrics_manager.count_files(len(visible_files))
        yield directory, [name for name in visible_folders if name not in hidden], visible_files


class _HtmlText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.hidden_elements: list[str] = []
        self.has_media = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"head", "script", "style", "template"}:
            self.hidden_elements.append(tag)
        elif not self.hidden_elements and tag in {"img", "svg", "video", "audio", "object", "iframe"}:
            self.has_media = True

    def handle_endtag(self, tag: str) -> None:
        if tag in self.hidden_elements:
            del self.hidden_elements[self.hidden_elements.index(tag):]

    def handle_data(self, data: str) -> None:
        if not self.hidden_elements:
            self.parts.append(data)


def has_displayable_html(content: str) -> bool:
    parser = _HtmlText()
    parser.feed(content)
    parser.close()
    return parser.has_media or bool(" ".join(parser.parts).strip())


@dataclass(frozen=True)
class PreviewBookmark:
    title: str
    position: int
    level: int


def extract_word_preview(path: Path | bytes) -> tuple[str, tuple[PreviewBookmark, ...]]:
    if isinstance(path, bytes):
        if len(path) > MAX_TEXT_BYTES:
            raise ValueError("Word document exceeds the preview limit.")
        source = io.BytesIO(path)
    else:
        source = checked_file(path, MAX_TEXT_BYTES)
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(source) as archive:
            def read_part(name: str) -> ET.Element:
                info = archive.getinfo(name)
                if info.file_size > MAX_TEXT_BYTES:
                    raise ValueError("Word document text exceeds the preview limit.")
                return fromstring_xml(archive.read(info))
            root = read_part("word/document.xml")
            styles = read_part("word/styles.xml") if "word/styles.xml" in archive.namelist() else None
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as error:
        raise ValueError("Unable to read Word document: {}".format(error)) from error

    style_nodes = {
        node.get(namespace + "styleId", ""): node
        for node in styles.findall(namespace + "style")
    } if styles is not None else {}

    def heading_level(properties: ET.Element | None, style_id: str = "",
                      seen: frozenset[str] = frozenset()) -> int | None:
        if properties is not None:
            outline = properties.find(namespace + "outlineLvl")
            value = outline.get(namespace + "val", "") if outline is not None else ""
            if value.isdigit():
                return int(value) + 1 if int(value) < 9 else None
        if not style_id or style_id in seen:
            return None
        if style_id.casefold().startswith("heading") and style_id[7:].isdigit():
            return max(1, int(style_id[7:]))
        style = style_nodes.get(style_id)
        if style is None:
            return None
        based_on = style.find(namespace + "basedOn")
        return heading_level(
            style.find(namespace + "pPr"),
            based_on.get(namespace + "val", "") if based_on is not None else "",
            seen | {style_id},
        )

    paragraphs = []
    bookmarks = []
    position = 0
    for paragraph in root.iter(namespace + "p"):
        text = "".join(node.text or "" for node in paragraph.iter(namespace + "t"))
        properties = paragraph.find(namespace + "pPr")
        style = properties.find(namespace + "pStyle") if properties is not None else None
        level = heading_level(properties, style.get(namespace + "val", "") if style is not None else "")
        if level is not None and text.strip():
            bookmarks.append(PreviewBookmark(text.strip(), position, level))
        offset = position
        for node in paragraph.iter():
            if node.tag == namespace + "bookmarkStart":
                name = node.get(namespace + "name", "")
                if name and not name.startswith("_") and text.strip():
                    bookmarks.append(PreviewBookmark(name, offset, level or 1))
            elif node.tag == namespace + "t":
                offset += len((node.text or "").encode("utf-16-le")) // 2
        paragraphs.append(text)
        position += len(text.encode("utf-16-le")) // 2 + 1
    return "\n".join(paragraphs), tuple(bookmarks)


def xml_preview_bookmarks(content: str) -> tuple[PreviewBookmark, ...]:
    """Map XML element starts to QTextCursor's UTF-16 positions."""
    fromstring_xml(content)
    parser = expat.ParserCreate(encoding="utf-8", namespace_separator="}")
    entries: list[tuple[str, int, int]] = []
    level = 0
    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal level
        label = name.rsplit("}", 1)[-1]
        identity = attributes.get("name") or attributes.get("id")
        entries.append((label + (" - " + identity if identity else ""), parser.CurrentByteIndex, level + 1))
        level += 1
    def end(_name: str) -> None:
        nonlocal level
        level -= 1
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(content.encode("utf-8"), True)
    if len(entries) < 2:
        return ()
    encoded = content.encode("utf-8")
    bookmarks = []
    previous = 0
    position = 0
    for title, offset, depth in entries:
        position += len(encoded[previous:offset].decode("utf-8").encode("utf-16-le")) // 2
        bookmarks.append(PreviewBookmark(title, position, depth))
        previous = offset
    return tuple(bookmarks)


def extract_non_pdf_text(path: Path) -> str:
    path = checked_file(path, MAX_TEXT_BYTES)
    suffix = path.suffix.casefold()
    if suffix in TEXT_SUFFIXES:
        return read_bytes(path).decode("utf-8-sig")
    if suffix == ".docx":
        return extract_word_preview(path)[0]
    if suffix in {".eml", ".msg"}:
        return read_email(path).preview()
    raise ValueError("Preview and text search are not supported for this file type.")
