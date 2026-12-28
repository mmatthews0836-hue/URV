"""Data and signal contracts shared by desktop task classes and the window.

These classes hold no window state, settings, or model objects that own a
workspace, and they do not import desktop_app.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, Signal

from content_sources import ContentSource
from correspondence import LifecycleEvent
from estar import EStarAttachment


@dataclass
class SearchHit:
    sequence_number: str
    sequence_title: str
    document_title: str
    document_path: Path
    page_number: int
    snippet: str
    match_index: int
    location: Optional[Tuple[float, float]] = None
    application_title: str = ""
    application_path: Optional[Path] = None
    record_type: str = ""
    location_label: str = ""
    match_source: str = "content"
    content_source: Optional[ContentSource] = None


@dataclass(frozen=True)
class SearchCandidate:
    application_title: str
    application_path: Path
    sequence_number: str
    sequence_title: str
    document_title: str
    document_path: Path
    record_type: str = ""
    location_label: str = ""
    metadata_text: str = ""
    metadata_only: bool = False
    event_date: Optional[date] = None
    event_date_source: str = ""
    event_application_id: str = ""


@dataclass(frozen=True)
class EStarFormSelection:
    event: LifecycleEvent


@dataclass(frozen=True)
class EStarAttachmentSelection:
    event: LifecycleEvent
    attachment: EStarAttachment


class RecordMetadataSignals(QObject):
    completed = Signal(object, object, str)


class SubmissionParseSignals(QObject):
    completed = Signal(object, str)


@dataclass
class UnindexedScanResult:
    content: Dict[Path, Tuple[Path, ...]]
    errors: List[str]
    files_discovered: int
    folders_discovered: int


@dataclass
class IndexedPdfInspectionRequest:
    paths: List[Tuple[Path, Optional[Tuple[Tuple[int, int], bool]]]]
    results: Optional[list] = None
    error: str = ""
    request_id: str = ""


class DefineTaskSignals(QObject):
    completed = Signal(object, object, object, object)


class IcsrTaskSignals(QObject):
    completed = Signal(object, object, object, object, object)


class SearchTaskSignals(QObject):
    progress = Signal(int, int, int)
    completed = Signal(int, str, object, object, object)


class ContentReadSignals(QObject):
    completed = Signal(object, object, object, str)


class ZipIndexSignals(QObject):
    completed = Signal(object, object, str)


class ImageTaskSignals(QObject):
    completed = Signal(object, object, str)


class DocxRenderSignals(QObject):
    completed = Signal(object, object, object, object, str)


class ExtractedFormSignals(QObject):
    completed = Signal(object, object, str)


class LibraryScanSignals(QObject):
    progress = Signal(str)
    completed = Signal(object, str)
