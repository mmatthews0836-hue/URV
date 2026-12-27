"""Reusable read-only table of contents widget for XML backbones.

Presentation is independent of any specific XML format. Parsers supply
parser-independent Section and Leaf nodes; document links resolve inside a
configured directory boundary and open through the existing document viewer.
"""

from html import escape
import logging
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import QMessageBox, QTabWidget, QTextBrowser, QWidget

from ectd_index import Leaf, Section
from file_security import local_path, relative_reference
from xml_source_view import XmlSourceEdit

logger = logging.getLogger(__name__)

SectionLabelFormatter = Callable[[str, Optional[str]], str]


class TocPreview(QTabWidget):
    """Hierarchical table of contents with a raw source tab."""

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
        self._boundary: Optional[Path] = None
        self._links: List[Tuple[str, Optional[Path], str]] = []
        self._label_formatter: Optional[SectionLabelFormatter] = None

    def clear_preview(self) -> None:
        self._path = None
        self._directory = None
        self._boundary = None
        self._links = []
        self._label_formatter = None
        self.overview.clear()
        self.source.clear()
        self.setCurrentIndex(0)

    def render_toc(
        self,
        *,
        title: str,
        source_path: Path,
        nodes: List[object],
        directory: Optional[Path],
        boundary: Optional[Path] = None,
        label_formatter: Optional[SectionLabelFormatter] = None,
        empty_message: Optional[str] = None,
        metadata: Sequence[Tuple[str, str]] = (),
        warnings: Sequence[str] = (),
    ) -> None:
        """Render a TOC from parser-independent Section/Leaf nodes."""
        self._path = source_path
        self._directory = directory
        self._boundary = boundary if boundary is not None else directory
        self._links = []
        self._label_formatter = label_formatter
        parts = [
            "<html><head><style>"
            "body { font-family: sans-serif; }"
            "ul { margin-top: 2px; margin-bottom: 2px; }"
            "li { margin: 3px 0; }"
            "</style></head><body>",
            "<h2>{}</h2>".format(escape(title)),
            "<p>Source: {}</p>".format(escape(str(source_path))),
        ]
        if metadata:
            parts.append("<ul>")
            for label, value in metadata:
                parts.append("<li><b>{}</b>: {}</li>".format(
                    escape(str(label)), escape(str(value)),
                ))
            parts.append("</ul>")
        if warnings:
            parts.append("<p><b>Warnings:</b></p><ul>")
            for warning in warnings:
                parts.append("<li>{}</li>".format(escape(str(warning))))
            parts.append("</ul>")
        if not nodes:
            parts.append("<p>{}</p>".format(escape(
                empty_message or "This document contains no sections or documents."
            )))
        else:
            self._render_nodes(nodes, parts, 0)
        parts.append("</body></html>")
        self.overview.setHtml("".join(parts))

    def _show_error(self, title: str, message: str) -> None:
        self._links = []
        self.overview.setHtml(
            "<html><body><h2>{}</h2><p>{}</p></body></html>".format(
                escape(title), escape(message),
            )
        )

    def _format_label(self, node: Section) -> str:
        if self._label_formatter is not None:
            return self._label_formatter(node.name, node.title)
        return (node.title or "").strip() or node.name

    def _render_nodes(self, nodes: List[object], out: List[str], depth: int) -> None:
        out.append("<ul>")
        for node in nodes:
            if isinstance(node, Section):
                label = self._format_label(node)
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
        boundary = self._boundary if self._boundary is not None else self._directory
        try:
            target = relative_reference(self._directory, href, boundary)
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
            boundary = self._boundary if self._boundary is not None else self._directory
            if boundary is None or not resolved.is_relative_to(local_path(boundary)):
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
