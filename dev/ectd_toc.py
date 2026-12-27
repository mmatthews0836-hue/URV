"""Read-only interactive table of contents for eCTD index.xml files.

The index.xml hierarchy is parsed with URV's bounded, defused XML parser.
Presentation and secure document-link handling live in the shared TocPreview
widget; this module supplies index.xml-specific parsing, labels and errors.
"""

import logging
from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET

from ectd_index import parse_index_tree
from ectd_labels import format_section_label
from file_security import local_path
from icsr_reader import read_xml_source
from input_limits import InputLimitError, parse_xml
from toc_view import TocPreview

logger = logging.getLogger(__name__)

ECTD_INDEX_DOCUMENT_LABEL = "eCTD Table of Contents (index.xml)"


def _local_name(name: str) -> str:
    return name.rsplit("}", 1)[-1]


class EctdTocPreview(TocPreview):
    """Hierarchical index.xml table of contents with a raw source tab."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.loaded_index = False

    def clear_preview(self) -> None:
        super().clear_preview()
        self.loaded_index = False

    def set_file(self, path: Path) -> None:
        """Load one index.xml file without modifying it."""
        self.clear_preview()
        try:
            index_path = local_path(Path(path))
        except (OSError, ValueError) as error:
            logger.warning("Unable to open eCTD index.xml: %s", error)
            self._show_error("Unable to open index.xml: {}".format(error))
            return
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
        self.render_toc(
            title=ECTD_INDEX_DOCUMENT_LABEL,
            source_path=index_path,
            nodes=nodes,
            directory=index_path.parent,
            boundary=index_path.parent,
            label_formatter=format_section_label,
            empty_message="This index.xml contains no sections or documents.",
        )
        self.loaded_index = True

    def _show_error(self, message: str) -> None:
        super()._show_error(ECTD_INDEX_DOCUMENT_LABEL, message)
        self.loaded_index = False
