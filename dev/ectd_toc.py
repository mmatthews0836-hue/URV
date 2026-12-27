"""Read-only interactive table of contents for eCTD index.xml files.

The index.xml hierarchy is parsed with URV's bounded, defused XML parser.
Document links resolve relative to the sequence directory and open through
the existing document viewer; this module never modifies source files.
"""

from html import escape
import logging
from pathlib import Path
import re
from typing import List, Optional, Tuple
import xml.etree.ElementTree as ET

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import QMessageBox, QTabWidget, QTextBrowser, QVBoxLayout, QWidget

from ectd_index import Leaf, Section, parse_index_tree
from file_security import local_path, relative_reference
from icsr_reader import read_xml_source
from input_limits import InputLimitError, parse_xml
from xml_source_view import XmlSourceEdit

logger = logging.getLogger(__name__)

ECTD_INDEX_DOCUMENT_LABEL = "eCTD Table of Contents (index.xml)"

_MODULE_DISPLAY_NAMES = {
    "m1-regional": "Module 1: Administrative Information",
    "m1-administrative-information-and-prescribing-information":
        "Module 1: Administrative Information",
    "m2-common-technical-document-summaries": "Module 2: Summaries",
    "m3-quality": "Module 3: Quality",
    "m4-nonclinical-study-reports": "Module 4: Nonclinical",
    "m5-clinical-study-reports": "Module 5: Clinical",
}


def _local_name(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def format_section_label(name: str, title: Optional[str] = None) -> str:
    """Format an eCTD section tag as a readable heading."""
    if title and title.strip():
        return title.strip()
    module_title = _MODULE_DISPLAY_NAMES.get(name.casefold())
    if module_title is not None:
        return module_title
    match = re.fullmatch(
        r"m?(?P<section>\d+(?:-\d+)*)(?:-(?P<description>.+))?",
        name,
        re.IGNORECASE,
    )
    if match is None:
        return name
    section_number = match.group("section").replace("-", ".")
    description = match.group("description")
    if not description:
        return section_number
    words = [
        word.upper() if len(word) == 1 and word.isalpha() else word.capitalize()
        for word in description.split("-")
    ]
    if len(words[0]) == 1 and words[0].isalpha():
        section_number = "{}.{}".format(section_number, words.pop(0))
    if not words:
        return section_number
    return "{} {}".format(section_number, " ".join(words))


class EctdTocPreview(QTabWidget):
    """Hierarchical index.xml table of contents with a raw source tab."""

    document_requested = Signal(object, object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.overview = QTextBrowser()
        self.overview.setOpenLinks(False)
        self.overview.setOpenExternalLinks(False)
        self.overview.anchorClicked.connect(self._open_link)
        self.source = XmlSourceEdit()
        self.addTab(self.overview, "Table of Contents")
        self.addTab(self.source, "View Source")
        self._path: Optional[Path] = None
        self._directory: Optional[Path] = None
        self._links: List[Tuple[str, Optional[Path], str]] = []
        self.loaded_index = False

    def clear_preview(self) -> None:
        self._path = None
        self._directory = None
        self._links = []
        self.loaded_index = False
        self.overview.clear()
        self.source.clear()
        self.setCurrentIndex(0)

    def set_file(self, path: Path) -> None:
        """Load one index.xml file without modifying it."""
        self.clear_preview()
        try:
            index_path = local_path(Path(path))
        except (OSError, ValueError) as error:
            logger.warning("Unable to open eCTD index.xml: %s", error)
            self._show_error("Unable to open index.xml: {}".format(error))
            return
        self._path = index_path
        self._directory = index_path.parent
        source_error = ""
        try:
            self.source.setPlainText(read_xml_source(index_path))
        except (InputLimitError, OSError, UnicodeError, ValueError, LookupError) as error:
            source_error = str(error)
            logger.warning("Unable to read index.xml source %s: %s", index_path, error)
        try:
            root = parse_xml(index_path).getroot()
            if _local_name(root.tag).casefold() != "ectd":
                raise ValueError("The XML root element must be ectd.")
            nodes = parse_index_tree(root, index_path)
        except (ET.ParseError, OSError, ValueError, RuntimeError) as error:
            logger.warning("Unable to parse eCTD index.xml %s: %s", index_path, error)
            self._show_error("Unable to display the table of contents. {}: {}".format(
                index_path.name, error or source_error,
            ))
            return
        parts = [
            "<html><head><style>"
            "body { font-family: sans-serif; }"
            "ul { margin-top: 2px; margin-bottom: 2px; }"
            "li { margin: 3px 0; }"
            "</style></head><body>",
            "<h2>{}</h2>".format(escape(ECTD_INDEX_DOCUMENT_LABEL)),
            "<p>Source: {}</p>".format(escape(str(index_path))),
        ]
        if not nodes:
            parts.append("<p>This index.xml contains no sections or documents.</p>")
        else:
            self._render_nodes(nodes, parts, 0)
        parts.append("</body></html>")
        self.overview.setHtml("".join(parts))
        self.loaded_index = True

    def _show_error(self, message: str) -> None:
        self.overview.setHtml(
            "<html><body><h2>{}</h2><p>{}</p></body></html>".format(
                escape(ECTD_INDEX_DOCUMENT_LABEL), escape(message),
            )
        )
        self.loaded_index = False

    def _render_nodes(self, nodes: List[object], out: List[str], depth: int) -> None:
        out.append("<ul>")
        for node in nodes:
            if isinstance(node, Section):
                label = format_section_label(node.name, node.title)
                if depth == 0:
                    out.append("<li><b>{}</b>".format(escape(label)))
                else:
                    out.append("<li><span style='font-weight:600'>{}</span>".format(escape(label)))
                if node.children:
                    self._render_nodes(node.children, out, depth + 1)
                out.append("</li>")
                continue
            if not isinstance(node, Leaf):
                continue
            title = (node.title or "").strip() or (node.href or "(untitled)")
            target, error = self._resolve_reference(node.href)
            index = len(self._links)
            self._links.append((title, target, error))
            out.append(
                '<li><a href="toc-doc:{}">{}</a></li>'.format(index, escape(title))
            )
        out.append("</ul>")

    def _resolve_reference(self, href: Optional[str]) -> Tuple[Optional[Path], str]:
        if self._directory is None:
            return None, "The sequence directory is unavailable."
        if not href or not href.strip():
            return None, "This document entry has no file reference."
        try:
            target = relative_reference(self._directory, href, self._directory)
        except (OSError, RuntimeError, ValueError) as error:
            return None, "The document reference is invalid: {}".format(error)
        return target, ""

    def _open_link(self, url: QUrl) -> None:
        try:
            if url.scheme() != "toc-doc" or not url.path().isdigit():
                raise ValueError("This table of contents link is invalid.")
            index = int(url.path())
            if index >= len(self._links):
                raise ValueError("This table of contents link is no longer available.")
            title, target, error = self._links[index]
            if target is None:
                raise ValueError(error or "The document reference is invalid.")
            resolved = local_path(target)
            if self._directory is None or not resolved.is_relative_to(local_path(self._directory)):
                raise ValueError("The referenced document resolves outside the sequence folder.")
            if not resolved.is_file():
                QMessageBox.warning(
                    self,
                    "Document Not Found",
                    "The referenced document was not found:\n\n{}\n\nEntry: {}".format(
                        resolved, title,
                    ),
                )
                return
        except (OSError, RuntimeError, ValueError) as error:
            logger.warning("Unable to open eCTD table of contents link: %s", error)
            QMessageBox.warning(self, "Unable to Open Document", str(error))
            return
        self.document_requested.emit(resolved, None)
