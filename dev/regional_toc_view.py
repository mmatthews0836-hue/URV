"""Shared read-only interactive viewer for recognized regional XML files."""

import logging
from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET

from file_security import local_path
from icsr_reader import read_xml_source
from input_limits import InputLimitError, parse_xml
from regional_adapters import RegionalXmlAdapter, regional_toc_title
from regional_detection import RecognitionStatus, RegionalDetectionResult
from regional_xml_interpreter import ReferenceKind, interpret_xml_file, to_toc_payload
from toc_view import TocPreview

logger = logging.getLogger(__name__)

GENERIC_REGIONAL_TOC_TITLE = "Regional Table of Contents"


def _generic_warnings(document) -> tuple:
    warnings = list(document.warnings)
    cross_sequence = False
    unsafe = False
    ambiguous = False
    for reference in document.references:
        if reference.kind == ReferenceKind.AMBIGUOUS:
            ambiguous = True
        if reference.kind == ReferenceKind.EXTERNAL_URL and not reference.is_clickable:
            unsafe = True
        if (reference.kind == ReferenceKind.LOCAL_DOCUMENT
                and not reference.is_clickable):
            normalized = reference.value.replace("\\", "/")
            reasons = " ".join(reference.reasons).casefold()
            if ".." in normalized.split("/") or "boundary" in reasons or "outside" in reasons:
                cross_sequence = True
            else:
                unsafe = True
    if cross_sequence:
        warnings.append(
            "Some document references point outside the sequence folder. "
            "Cross-sequence references are not supported in this phase."
        )
    if unsafe:
        warnings.append(
            "Some references use remote URLs, absolute paths, or unsupported "
            "forms. They remain visible in the metadata but are not clickable."
        )
    if ambiguous:
        warnings.append(
            "Some reference attributes are ambiguous. They remain visible in "
            "the metadata but are not clickable."
        )
    return tuple(dict.fromkeys(warnings))


class RegionalTocPreview(TocPreview):
    """Regional XML table of contents using a registered region adapter."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.loaded_regional = False
        self.loaded_generic = False

    def clear_preview(self) -> None:
        super().clear_preview()
        self.loaded_regional = False
        self.loaded_generic = False

    def set_regional_document(
        self,
        path: Path,
        *,
        detection: Optional[RegionalDetectionResult],
        adapter: Optional[RegionalXmlAdapter],
        boundary: Path,
    ) -> None:
        """Load one recognized regional XML file without modifying it."""
        self.clear_preview()
        title = regional_toc_title(detection, adapter)
        try:
            source_path = local_path(Path(path))
        except (OSError, ValueError) as error:
            logger.warning("Unable to open regional XML: %s", error)
            self._show_error(title, "Unable to open regional XML: {}".format(error))
            return
        if (detection is None
                or detection.status != RecognitionStatus.RECOGNIZED
                or adapter is None):
            self._show_error(title, "This regional XML format is not supported.")
            return
        if adapter.format_id != detection.format_id:
            self._show_error(
                title, "The regional XML adapter does not match the detected format."
            )
            return
        source_error = ""
        try:
            self.source.setPlainText(read_xml_source(source_path))
        except (InputLimitError, OSError, UnicodeError, ValueError, LookupError) as error:
            source_error = str(error)
            logger.warning("Unable to read regional XML source %s: %s", source_path, error)
        try:
            root = parse_xml(source_path).getroot()
            document = adapter.build_document(
                root,
                source_path=source_path,
                boundary=boundary,
                version=detection.version,
            )
        except (ET.ParseError, InputLimitError, OSError, ValueError, RuntimeError) as error:
            logger.warning("Unable to parse regional XML %s: %s", source_path, error)
            self._show_error(
                title,
                "Unable to display the regional table of contents. {}: {}".format(
                    source_path.name, error or source_error,
                ),
            )
            return
        self.render_toc(
            title=title,
            source_path=source_path,
            nodes=list(document.nodes),
            directory=source_path.parent,
            boundary=boundary,
            label_formatter=adapter.format_section_label,
            empty_message="This regional XML contains no sections or documents.",
            metadata=document.metadata,
            warnings=document.warnings,
        )
        self.loaded_regional = True
        self.loaded_generic = False

    def set_generic_document(
        self,
        path: Path,
        *,
        boundary: Path,
        title: str = GENERIC_REGIONAL_TOC_TITLE,
    ) -> None:
        """Load any XML file through the generic regional interpreter."""
        self.clear_preview()
        title = title or GENERIC_REGIONAL_TOC_TITLE
        try:
            source_path = local_path(Path(path))
        except (OSError, ValueError) as error:
            logger.warning("Unable to open generic regional XML: %s", error)
            self._show_error(title, "Unable to open regional XML: {}".format(error))
            return
        source_error = ""
        try:
            self.source.setPlainText(read_xml_source(source_path))
        except (InputLimitError, OSError, UnicodeError, ValueError, LookupError) as error:
            source_error = str(error)
            logger.warning(
                "Unable to read generic regional XML source %s: %s",
                source_path, error,
            )
        document = interpret_xml_file(source_path, boundary=boundary)
        if not document.ok:
            detail = "; ".join(document.warnings) or source_error or "invalid XML"
            logger.warning(
                "Unable to interpret generic regional XML %s: %s",
                source_path, detail,
            )
            self._show_error(
                title,
                "Unable to display the regional table of contents. {}: {}".format(
                    source_path.name, detail,
                ),
            )
            return
        nodes, metadata, _warnings = to_toc_payload(document)
        self.render_toc(
            title=title,
            source_path=source_path,
            nodes=list(nodes),
            directory=source_path.parent,
            boundary=boundary,
            label_formatter=None,
            empty_message="This regional XML contains no sections or documents.",
            metadata=metadata,
            warnings=_generic_warnings(document),
        )
        self.loaded_regional = True
        self.loaded_generic = True

    def _show_error(self, title: str, message: str) -> None:
        super()._show_error(title, message)
        self.loaded_regional = False
        self.loaded_generic = False
