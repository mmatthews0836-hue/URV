"""PySide6 desktop browser for parsed eCTD applications."""

import argparse
from contextlib import ExitStack, nullcontext
from copy import deepcopy
from html import escape
import json
from datetime import date, datetime, timedelta
from functools import wraps
import logging
import math
import re
import sys
import tempfile
import time
import zipfile
from threading import Event
from types import GeneratorType
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING, Callable, Dict, Generator, Iterable, List, Literal, Optional, Tuple
from urllib.parse import unquote, urlsplit

if TYPE_CHECKING:
    from combined_pdf import PackageRecord

if __name__ == "__main__":
    sys.modules.setdefault("desktop_app", sys.modules[__name__])

from file_security import atomic_export, local_path, private_temporary_directory, relative_reference
from privacy_logging import (
    NAVIGATOR_STEPS, SCAN_STEPS, collect_profile, configure_logging,
    log_timing, log_timing_ms, profile_elapsed, profile_step, profiled, timed, timing,
)
from performance_metrics import metrics_manager
from performance_metrics_ui import PerformanceMetricsDialog
from dataset_summary import human_size
from metadata_export import ExportRecord
from metadata_export_ui import MetadataExportDialog
from input_limits import InputLimitError, MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT_BYTES, checked_file
from pdf_search import (
    PdfDocumentProcessingError, PdfFormType, PdfSearchCancelled, PdfStructureError,
    inspect_pdf_structure, search_pdf, search_text_spans,
)
from fda_form_data import extract_fda_1571_xfa_fields
from application_snapshot import application_from_snapshot, snapshot_application
from application_summary import FIELD_GROUPS, FIELDS, build_request, extract_suggestions
from application_identifiers import (
    ApplicationIdConfidence, ApplicationIdEvidence, normalize_application_id, normalize_application_ids,
    structured_application_ids,
)
from product_identity import ProductIdentityStore, application_display_id, application_number, cover_letter, submission_type
from product_relevance import RelevanceSettings, is_application_number
from product_relevance_ui import ProductRelevanceDialog
from estar import EStarAttachment, inspect_estar
from extracted_form_viewer import ExtractedFormViewer, WARNING as EXTRACTED_FORM_WARNING
from form_extractors import ExtractedAttachment, ExtractedForm, extract_xfa, is_xfa
from hidden_records import (
    HiddenRecord, HiddenRecordStore, HiddenVisibility, new_hidden_record, section_key, unresolved_key,
)
from container_records import ContainedRecord
from content_sources import (
    ContentSource, DiskFileSource, EStarAttachmentSource, EmailAttachmentSource, ZipEntrySource, ZipFolderSource,
    ZipIndex, content_source, source_chain, source_from_data, source_to_data, zip_index,
)
from dms_integration_ui import (
    DmsBrowserDialog,
    DmsMemoryContentSource,
    DmsRetrievedDocument,
    format_dms_metadata,
)
from dms_sessions import DmsSessions
from dms_sources import DmsReference, DmsSource, DmsSourceStore, reference_from_metadata
from dms_connector import DocumentMetadata, SessionState
from email_records import read_email
from date_display import format_display_date, format_known_date, format_month_day, parse_date_input
from date_evidence import DateConfidence, DateEvidence, DateStatus, DATE_VERIFICATION_MESSAGE
from define_metadata import DefineDataset, DefineDocument, DefineMetadata, read_define_metadata
from dataset_ui import DatasetPreview
from excel_viewer import ExcelViewer
from icsr_reader import SafetyCase, is_icsr, parse_icsr, read_xml_source
from spl_reader import SplDocument, is_spl, parse_spl
from spl_viewer import SplViewer
from leafy_assistant import FREQUENCIES, LeafyAssistant, LeafyContext, LeafyKind
from xml_source_view import XmlSourceEdit
from ectd_toc import ECTD_INDEX_DOCUMENT_LABEL, EctdTocPreview
from regional_adapters import (
    RegionalAdapterRegistry, default_regional_adapter_registry,
    find_sequence_regional_xmls, regional_filename_looks_regional,
    regional_reference_boundary, regional_toc_title,
)
from regional_detection import RecognitionStatus
from regional_toc_view import (
    GENERIC_REGIONAL_TOC_TITLE, RegionalTocPreview,
)
from regional_xml_discovery import (
    find_generic_regional_xml_candidates, generic_regional_xml_candidate,
)
from unindexed_classification import indexed_document_paths, prune_unindexed_paths
from node_classification import NavigatorNode
from node_icons import getDmsDocumentIcon, getNodeIcon
from user_notes_editor import UserNotesEditor
from user_data_manager import UserDataLocationConflict, UserDataManager
from session_manager import SessionManager, SessionManagerError
from restore_transaction import RestoreTransactionError
from user_preferences import NAVIGATOR_HEADERS, PreferenceSettings, UI_ZOOM_LEVELS, parse_navigator_columns
from user_review_data import ReviewDataBridge
from user_entity_data import EntityDataBridge
from identity_registry import IdentityKind, IdentityRegistry, IdentityRegistryError
from study_tagging import Study, StudyCatalog, build_study_catalog, is_stf
from study_ui import StfPreview, StudyInventoryDialog, StudyTask
from record_links import RecordReference, TextLocation
from record_link_ui import RecordLinkController
from licensing import LicenseManager, LicenseRequiredError, LicenseTier
from licensing_ui import show_license_required
from submission_model import is_ectd_folder
from non_ectd_content import (
    EXTRACTABLE_SUFFIXES, TEXT_SUFFIXES, PreviewBookmark, extract_non_pdf_text,
    extract_word_preview, has_displayable_html, record_format, walk_content,
    xml_preview_bookmarks,
)
from xml.parsers.expat import ExpatError
from PySide6.QtCore import (
    QAbstractProxyModel,
    QByteArray,
    QBuffer,
    QCoreApplication,
    QEvent,
    QEventLoop,
    QFileSystemWatcher,
    QIODevice,
    QItemSelectionModel,
    QItemSelection,
    QSettings,
    Qt,
    QTimer,
    QModelIndex,
    QPersistentModelIndex,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    QProcess,
    QRunnable,
    QObject,
    QStandardPaths,
    Signal,
    QThreadPool,
    QUrl,
    QSignalBlocker,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QDesktopServices,
    QFont,
    QHelpEvent,
    QColor,
    QIcon,
    QImage,
    QImageReader,
    QKeySequence,
    QMouseEvent,
    QKeyEvent,
    QPainter,
    QPixmap,
    QPaintEvent,
    QShowEvent,
    QShortcut,
    QTextCursor,
    QWheelEvent,
)
from PySide6.QtPdf import (
    QPdfBookmarkModel,
    QPdfDocument,
    QPdfLink,
    QPdfLinkModel,
    QPdfSearchModel,
    QPdfSelection,
)
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel as QtLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QInputDialog,
    QPlainTextEdit,
    QTextBrowser,
    QTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QToolButton,
    QToolBar,
    QToolTip,
    QTreeView,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

if __name__ == "__main__" and sys.argv[1:] in (
    ["--pdf-comparison-worker"], ["--combined-pdf-worker"], ["--product-relevance-worker"],
    ["--docx-render-worker"],
):
    from worker_stdio import configure_windowed_stdio
    configure_windowed_stdio()

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
configure_logging()

URV_VERSION = "0.4"
COMBINED_PDF_ACTION_LABEL = "Create Combined PDF"


def _navigator_file_node(path: Optional[Path]) -> NavigatorNode:
    if path is None:
        return NavigatorNode()
    file_format = ""
    if path.suffix.casefold() == ".xml" and path.is_file():
        try:
            if is_spl(path):
                file_format = "SPL Document"
        except (OSError, ValueError) as error:
            logger.warning("Unable to identify XML document: %s", error)
    return NavigatorNode(str(path), file_format=file_format)


class QLabel(QtLabel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setTextFormat(Qt.TextFormat.PlainText)


def _limit_worker_lifetime(process: QProcess) -> None:
    timer = QTimer(process)
    timer.setSingleShot(True)
    timer.setInterval(120_000)
    def timeout() -> None:
        process.setProperty("urv_timed_out", True)
        process.kill()
    timer.timeout.connect(timeout)
    process.started.connect(timer.start)
    process.finished.connect(timer.stop)


def _plain_tooltip(text: str) -> str:
    return "<qt>{}</qt>".format(escape(text).replace("\n", "<br>"))


AUTO_SEARCH_COMMON_FOLDERS_SETTING = "library/auto_search_common_folders"
HIDDEN_RECORD_MESSAGE = "This record is hidden. Use Manage Hidden Records to restore it."
DISABLED_CONTENT_AREA_MESSAGE = "This content area is disabled in Display."


def format_sequence_display_name(
    sequence_number: str,
    submission_date: Optional[str] = None,
    description: Optional[str] = None,
) -> str:
    sequence_label = sequence_number
    if submission_date:
        try:
            display_date = format_display_date(date.fromisoformat(submission_date))
        except ValueError:
            logger.warning("Invalid submission date %r", submission_date)
            display_date = ""
        if display_date:
            sequence_label = "{}  {}".format(display_date, sequence_label)

    if description and description.strip():
        sequence_label = "{} {}".format(
            sequence_label, description.strip()
        )
    return sequence_label


def format_application_display_name(folder_name: str) -> str:
    match = re.fullmatch(
        r"(IND|NDA|ANDA|BLA|DMF)(\d+)", folder_name, re.IGNORECASE
    )
    if match is None:
        return folder_name
    return "{} {}".format(match.group(1).upper(), match.group(2))


_MODULE_DISPLAY_NAMES = {
    "m1-regional": "Module 1: Administrative Information",
    "m1-administrative-information-and-prescribing-information":
        "Module 1: Administrative Information",
    "m2-common-technical-document-summaries": "Module 2: Summaries",
    "m3-quality": "Module 3: Quality",
    "m4-nonclinical-study-reports": "Module 4: Nonclinical",
    "m5-clinical-study-reports": "Module 5: Clinical",
}


def format_navigator_display_name(
    name: str,
    xml_title: Optional[str] = None,
    document_count: Optional[int] = None,
) -> str:
    if document_count is not None:
        sequence_number = re.sub(r"^Sequence\s+", "", name, flags=re.IGNORECASE)
        noun = "document" if document_count == 1 else "documents"
        return "{} ({} {})".format(sequence_number, document_count, noun)

    if name.casefold() == "fda-regional":
        return "United States FDA"

    if xml_title and xml_title.strip():
        return xml_title.strip()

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
    words = []
    for word in description.split("-"):
        words.append(
            word.upper()
            if len(word) == 1 and word.isalpha()
            else word.capitalize()
        )
    if len(words[0]) == 1 and words[0].isalpha():
        section_number = "{}.{}".format(section_number, words.pop(0))
    if not words:
        return section_number
    return "{} {}".format(section_number, " ".join(words))


_REGIONAL_HIDDEN_ANCESTORS_ROLE = Qt.ItemDataRole.UserRole + 101
_DMS_UNDATED_GROUP_ROLE = Qt.ItemDataRole.UserRole + 102
_DMS_ICON_INFO_ROLE = Qt.ItemDataRole.UserRole + 103
_FDA_REGIONAL_WRAPPER_PATHS = {
    ("fda-regional", "admin"),
    ("fda-regional", "admin", "application-set"),
    ("fda-regional", "admin", "application-set", "application"),
    ("fda-regional", "admin", "application-set", "application", "submission-information"),
    ("fda-regional", "m1-regional"),
}


def _is_fda_regional_wrapper(context: List[Tuple[str, Dict[str, str]]]) -> bool:
    labels = tuple(name.casefold() for name, _ in context)
    return any(labels[-len(path):] == path for path in _FDA_REGIONAL_WRAPPER_PATHS)


from submission_model import (
    DocumentNode,
    NodeMetadata,
    SectionNode,
    SubmissionMetadata,
    SubmissionModel,
    SubmissionNode,
    SubmissionNodeSelection,
    SubmissionSequence,
    load_submission,
    refresh_submission,
)
from correspondence import (
    CorrespondenceError, CorrespondenceService, LifecycleEvent,
    RegulatoryMetadataStore,
    normalize_source_type,
)
from document_lifecycle import CurrentSection, LifecycleRecord, LifecycleResult, build_current_view, current_cmc_records
from sequence_comparison import previous_sequence
from sequence_comparison_ui import SequenceComparisonPane
from pdf_comparison_ui import PdfComparisonPane
from report_ui import RegulatorySubmissionsReportDialog
from feature_flags import FeatureFlags, parse_boolean_setting, read_boolean_setting
from progressive_loading import (
    ApplicationLoadingQueue, ApplicationLoadState, LoadPriority, checkpoint_timing_operation,
)
from display_preferences import CONTENT_AREAS, FOLDER_AREAS, DisplayPreferences
from non_ectd_folders import ContentFolder, InvalidNonEctdConfiguration, NonEctdFolders
from workspace_applications import WorkspaceApplications, read_session, save_session
from reports import ReportRecord

FDA_1571_FIELD_LABELS = {
    "db_center_CBER": "FDA center",
    "db_sponsor_name": "Sponsor organization",
    "db_sbmsn_date": "Submission date",
    "db_aplcnt_address_1": "Applicant address",
    "db_aplcnt_address_2": "Applicant address (continued)",
    "db_aplcnt_city": "Applicant city",
    "db_aplcnt_state": "Applicant state",
    "db_aplcnt_country": "Applicant country",
    "db_aplcnt_zipcode": "Applicant ZIP code",
    "db_aplcnt_phone": "Applicant phone",
    "db_drug_names": "Investigational product",
    "db_ind_id": "IND number",
    "db_purpose": "Submission purpose",
    "db_indication": "Proposed indication",
    "db_snomed": "SNOMED concept",
    "db_rare_disease_desg_y": "Rare disease designation (Yes)",
    "db_rare_disease_desg_n": "Rare disease designation (No)",
    "db_orphan_desg_y": "Orphan drug designation (Yes)",
    "db_orphan_desg_n": "Orphan drug designation (No)",
    "db_DHT_n": "Drug-human tissue product (No)",
    "db_comb_prod_n": "Combination product (No)",
    "db_clin_inves_phases_1": "Clinical investigation phase",
    "db_clin_inves_phases_2": "Clinical investigation phase",
    "db_clin_inves_phases_3": "Clinical investigation phase",
    "db_clin_inves_phases_4": "Clinical investigation phase",
    "db_serial_no": "Sequence/serial number",
    "db_sbmsn_contains_1": "Submission type",
    "db_sbmsn_contains_2": "Submission type",
    "db_sbmsn_contains_3": "Submission type",
    "db_sbmsn_contains_4": "Submission type",
    "db_sbmsn_contains_5": "Submission type",
    "db_sbmsn_contains_6": "Submission type",
    "db_sbmsn_contains_7": "Submission type",
    "db_sbmsn_contains_8": "Submission type",
    "db_sbmsn_contains_other": "Other submission type",
    "db_clin_study_contract_org_1_y": "Clinical study contract organization",
    "db_clin_study_contract_org_1": "Clinical study contract organization",
    "db_name_title1_clin_invest": "Clinical investigator contact",
    "db_name_title2_safety_info": "Safety information contact",
    "db_sponsor_salutation": "Sponsor contact salutation",
    "db_sponsor_firstname": "Sponsor contact first name",
    "db_sponsor_lastname": "Sponsor contact last name",
    "db_sponsor_title": "Sponsor contact title",
    "db_sponsor_phone": "Sponsor contact phone",
    "db_sponsor_fax": "Sponsor contact fax",
    "db_sponsor_address_1": "Sponsor contact address",
    "db_sponsor_address_2": "Sponsor contact address (continued)",
    "db_sponsor_city": "Sponsor contact city",
    "db_sponsor_state": "Sponsor contact state",
    "db_sponsor_country": "Sponsor contact country",
    "db_sponsor_zipcode": "Sponsor contact ZIP code",
    "db_sponsor_email": "Sponsor contact email",
    "db_sig_date": "Signature date",
    "db_form_name": "Form identifier",
    "db_form_version": "Form version",
    "db_alt_contact_country": "Alternate contact country",
    "db_contract_research_org_1": "Clinical research organization details",
}
FDA_1571_SUMMARY_FIELDS = (
    "db_center_CBER",
    "db_drug_names",
    "db_purpose",
    "db_indication",
    "db_clin_inves_phases_1",
    "db_clin_inves_phases_2",
    "db_clin_inves_phases_3",
    "db_clin_inves_phases_4",
    "db_sbmsn_contains_1",
    "db_sbmsn_contains_8",
    "db_sbmsn_contains_other",
)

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


@dataclass
class LoadedApplicationState:
    model: SubmissionModel
    application_id_source_model: Optional[SubmissionModel] = None
    application_id_fallback: ApplicationIdEvidence = field(default_factory=ApplicationIdEvidence)
    tree_item: Optional[QTreeWidgetItem] = None
    last_selected_item: Optional[QTreeWidgetItem] = None
    last_sequence_number: Optional[str] = None
    lifecycle_result: Optional[LifecycleResult] = None
    content_scan_errors: List[str] = field(default_factory=list)
    content_service: Optional[CorrespondenceService] = None
    indexed_estar_sources: Optional[List[Tuple[Path, SubmissionSequence]]] = None
    indexed_estar_errors: List[str] = field(default_factory=list)
    study_catalog: Optional[StudyCatalog] = None
    study_task: Optional[StudyTask] = None
    study_error: str = ""
    study_loading_item: Optional[QTreeWidgetItem] = None
    unindexed_content: Dict[Path, Tuple[Path, ...]] = field(default_factory=dict)
    unindexed_scan_errors: List[str] = field(default_factory=list)
    scan_ectd_physical: bool = False
    ectd_children: List[str] = field(default_factory=list)
    product_parent: str = ""


@dataclass(frozen=True)
class UnavailableWorkspaceApplication:
    model: SubmissionModel
    error: str
    parent_key: str = ""


@dataclass
class LoadingWorkspaceApplication:
    key: str
    name: str
    path: Path
    model: Optional[SubmissionModel] = None
    state: ApplicationLoadState = ApplicationLoadState.QUEUED
    error: str = ""


@dataclass(frozen=True)
class StudySelection:
    study: Study


@dataclass(frozen=True)
class LifecycleTreeItem:
    application_path: Path
    event: LifecycleEvent
    sequence: Optional[SubmissionSequence] = None


@dataclass(frozen=True)
class DmsNavigationSource:
    product_path: Path
    source: DmsSource


@dataclass(frozen=True)
class DmsNavigationDocument:
    product_path: Path
    source: DmsSource
    reference: DmsReference
    chronology: bool = False


_DMS_MIME_EXTENSIONS = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.ms-word.document.macroenabled.12": ".docm",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel.sheet.macroenabled.12": ".xlsm",
    "application/vnd.ms-powerpoint": ".ppt",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "application/xml": ".xml", "text/xml": ".xml",
    "application/zip": ".zip", "application/x-zip-compressed": ".zip",
    "text/plain": ".txt", "text/csv": ".csv", "application/json": ".json",
    "message/rfc822": ".eml", "application/vnd.ms-outlook": ".msg",
}


def _dms_reference_format(reference: DmsReference) -> str:
    metadata = {re.sub(r"[^a-z0-9]", "", key.casefold()): value
                for key, value in reference.metadata.items() if isinstance(value, str)}

    def from_value(value: str) -> str:
        normalized = value.strip().casefold().split(";", 1)[0].strip()
        if normalized.startswith("image/"):
            return "Image"
        suffix = _DMS_MIME_EXTENSIONS.get(normalized)
        if suffix is not None:
            return record_format(Path("document" + suffix))
        labels = {
            "pdf": "PDF", "word": "Microsoft Word", "microsoft word": "Microsoft Word",
            "excel": "Microsoft Excel", "microsoft excel": "Microsoft Excel",
            "xml": "XML", "zip": "ZIP Archive", "zip archive": "ZIP Archive",
            "powerpoint": "PowerPoint", "image": "Image", "text file": "Text File",
        }
        if normalized in labels:
            return labels[normalized]
        if re.fullmatch(r"\.?[a-z0-9]+", normalized):
            return record_format(Path("document." + normalized.lstrip(".")))
        return "Unknown"

    for key in ("mimetype", "contenttype", "filemimetype", "mediatype",
                "fileformat", "filetype", "fileextension", "extension", "format", "documenttype"):
        value = metadata.get(key)
        if isinstance(value, str):
            result = from_value(value)
            if not result.startswith("Unknown"):
                return result
    for value in (metadata.get("originalfilename"), metadata.get("filename"),
                  metadata.get("name"), reference.title):
        if isinstance(value, str):
            result = record_format(Path(PureWindowsPath(value).name))
            if not result.startswith("Unknown"):
                return result
    return "Unknown"


@dataclass(frozen=True)
class DmsHistoryEvent:
    event_title: str
    event_date: date
    date_evidence: DateEvidence
    application_id_evidence: ApplicationIdEvidence = field(default_factory=ApplicationIdEvidence)
    user_override_values: frozenset[str] = frozenset()


@dataclass(frozen=True)
class HistoryRow:
    event: LifecycleEvent | DmsHistoryEvent
    application_key: str
    application_id: str
    region: str
    sequence_number: str
    tree_index: QPersistentModelIndex
    is_sequence: bool = False


def _application_id_review_message(evidence: ApplicationIdEvidence) -> str:
    candidates = "; ".join(candidate.identifier for candidate in evidence.candidates)
    if len(evidence.candidates) > 1:
        return "Multiple application IDs found; review manually: " + candidates
    return "Application ID extraction was incomplete; review manually: " + candidates


@dataclass(frozen=True)
class HistoryFilters:
    date_mode: str = "all"
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    low_confidence: bool = False
    sn: str = ""
    title: str = ""
    title_mode: str = "contains"
    application_ids: Tuple[str, ...] = ()
    regions: Tuple[str, ...] = ()

    def active_fields(self) -> set[str]:
        fields = set()
        if self.date_mode != "all" or self.low_confidence:
            fields.add("date")
        if self.sn:
            fields.add("sn")
        if self.title:
            fields.add("title")
        if self.application_ids:
            fields.add("application_id")
        if self.regions:
            fields.add("region")
        return fields


@dataclass(frozen=True)
class NavigatorOccurrence:
    source: QPersistentModelIndex
    product: QPersistentModelIndex


class ProductNavigatorModel(QAbstractProxyModel):
    """Project record metadata and linked application children onto one tree."""

    HEADERS = NAVIGATOR_HEADERS

    def __init__(self, tree: QTreeWidget, order_key: Callable, schedule_refresh: Callable,
                 application_label: Callable[[SubmissionModel], str],
                 product_suffix: Callable[[SubmissionModel, List[HistoryRow]], str], parent: QObject,
                 application_items: Optional[Callable[[SubmissionModel], List[QTreeWidgetItem]]] = None,
                 product_appearance: Optional[Callable[[QModelIndex, QModelIndex, int], Tuple[bool, object]]] = None) -> None:
        super().__init__(parent)
        self.tree = tree
        self.order_key = order_key
        self.schedule_refresh = schedule_refresh
        self.application_label = application_label
        self.product_suffix = product_suffix
        self.application_items = application_items
        self.product_appearance = product_appearance
        self.preferred_product = QPersistentModelIndex()
        self.columns = list(self.HEADERS)
        self.sn_visible = True
        self.current_view = False
        self.filters = HistoryFilters()
        self._filtered_records: set[QPersistentModelIndex] = set()
        self.sort_column = 0
        self.sort_order = Qt.SortOrder.AscendingOrder
        self._nodes: Dict[NavigatorOccurrence, NavigatorOccurrence] = {}
        self._product_children: Dict[NavigatorOccurrence, List[QPersistentModelIndex]] = {}
        self._flattened: Dict[NavigatorOccurrence, Tuple[QPersistentModelIndex, int]] = {}
        self._containers: set[QPersistentModelIndex] = set()
        self._application_labels: Dict[QPersistentModelIndex, str] = {}
        self._product_suffixes: Dict[QPersistentModelIndex, str] = {}
        self._records: Dict[QPersistentModelIndex, HistoryRow] = {}
        self._record_displays: Dict[Tuple[QPersistentModelIndex, str, bool, bool], str] = {}
        self._roots: List[QPersistentModelIndex] = []
        self._root_rows: Dict[QPersistentModelIndex, int] = {}
        self.setSourceModel(tree.model())

    def rebuild(self, rows: List[HistoryRow], timeline: bool, group_applications: bool,
                product_ranks: Dict[str, int]) -> None:
        self.beginResetModel()
        self.current_view = group_applications
        old_nodes = self._nodes
        self._nodes = {}
        self._product_children = {}
        self._flattened = {}
        self._containers = set()
        self._application_labels = {}
        self._product_suffixes = {}
        self._records = {row.tree_index: row for row in rows if row.tree_index.isValid()}
        self._record_displays = {}
        roots = [self.tree.topLevelItem(index) for index in range(self.tree.topLevelItemCount())]
        def rank(item: QTreeWidgetItem) -> float:
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            model = payload.model if isinstance(payload, UnavailableWorkspaceApplication) else payload
            return product_ranks.get(_identity_path_key(model.folder_path), float("inf")) \
                if isinstance(model, SubmissionModel) else float("inf")
        roots.sort(key=rank)
        self._roots = [QPersistentModelIndex(self.tree.indexFromItem(item)) for item in roots]
        self._root_rows = {index: row for row, index in enumerate(self._roots)}
        today = date.today()
        filtering = timeline and bool(self.filters.active_fields())
        with profile_step("navigator filtering"):
            self._filtered_records = {
                source for source, record in self._records.items()
                if filtering and not self.matches_filters(record, today)
            }
        tree_started = time.perf_counter()
        records_by_application: Dict[str, List[QPersistentModelIndex]] = {}
        records_by_root: Dict[QPersistentModelIndex, List[QPersistentModelIndex]] = {}
        for source, record in self._records.items():
            records_by_application.setdefault(record.application_key, []).append(source)
            root = QModelIndex(source)
            while root.parent().isValid():
                root = root.parent()
            records_by_root.setdefault(QPersistentModelIndex(root), []).append(source)
        for root_index in range(self.tree.topLevelItemCount()):
            product_item = self.tree.topLevelItem(root_index)
            product = product_item.data(0, Qt.ItemDataRole.UserRole)
            if not isinstance(product, SubmissionModel):
                continue
            parent_index = QPersistentModelIndex(self.tree.indexFromItem(product_item))
            applications = (self.application_items(product) if product.workspace_product and self.application_items
                            else [product_item.child(i) for i in range(product_item.childCount())
                                  if isinstance(product_item.child(i).data(0, Qt.ItemDataRole.UserRole), SubmissionModel)])
            applications = list(dict.fromkeys(applications)) if product.workspace_product else []
            owners = [product] + [item.data(0, Qt.ItemDataRole.UserRole) for item in applications]
            sources = [source for owner in owners for source in
                       records_by_application.get(str(owner.folder_path.resolve()).casefold(), [])]
            if not product.workspace_product:
                sources = records_by_root.get(parent_index, [])
            self._product_suffixes[parent_index] = self.product_suffix(
                product, [self._records[source] for source in sources]
            )
            entries: List[QPersistentModelIndex] = []
            for i in range(product_item.childCount()):
                item = product_item.child(i)
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if product.workspace_product and isinstance(payload, SubmissionModel):
                    continue
                entries.append(QPersistentModelIndex(self.tree.indexFromItem(item)))
            for item in applications:
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if not group_applications:
                    self._containers.add(QPersistentModelIndex(self.tree.indexFromItem(item)))
                    for j in range(item.childCount()):
                        entries.append(QPersistentModelIndex(self.tree.indexFromItem(item.child(j))))
                else:
                    source = QPersistentModelIndex(self.tree.indexFromItem(item))
                    entries.append(source)
                    self._application_labels[source] = self.application_label(payload)
            entries = list(dict.fromkeys(entries))
            if timeline:
                entry_set = set(entries)
                removed: Dict[QPersistentModelIndex, set[QPersistentModelIndex]] = {}
                for source in sources:
                    if source in entry_set or self._source_nested_in_folder(source, parent_index):
                        continue
                    entries.append(source)
                    source_parent = QPersistentModelIndex(QModelIndex(source).parent())
                    removed.setdefault(source_parent, set()).add(source)
                for source_parent, removed_children in removed.items():
                    parent_item = self.tree.itemFromIndex(QModelIndex(source_parent))
                    if parent_item is not None:
                        self._product_children[NavigatorOccurrence(source_parent, parent_index)] = [
                            child for i in range(parent_item.childCount())
                            if (child := QPersistentModelIndex(self.tree.indexFromItem(parent_item.child(i))))
                            not in removed_children
                        ]
                with profile_step("navigator filtering"):
                    entries = [entry for entry in entries if entry not in self._filtered_records]
                def key(source: QPersistentModelIndex):
                    record = self._records.get(source)
                    if record is None:
                        return None
                    field = self.columns[self.sort_column]
                    if field == "date":
                        return record.event.event_date.toordinal() if record.event.event_date else None
                    value = self._display_title(record) if field == "title" else self._record_value(record, field)
                    return value.casefold() if value else None
                with profile_step("navigator sorting"):
                    present = [entry for entry in entries if key(entry) is not None]
                    missing = [entry for entry in entries if key(entry) is None]
                    present.sort(key=key, reverse=self.sort_order == Qt.SortOrder.DescendingOrder)
                    entries = present + missing
            elif product.workspace_product:
                with profile_step("navigator sorting"):
                    entries.sort(key=lambda source: self.order_key(
                        self.tree.itemFromIndex(QModelIndex(source)),
                        (self.tree.itemFromIndex(QModelIndex(source).parent()).data(0, Qt.ItemDataRole.UserRole)
                         if QPersistentModelIndex(QModelIndex(source).parent()) in self._containers else product),
                    ))
            self._product_children[NavigatorOccurrence(parent_index, parent_index)] = entries
        for occurrence, children in self._product_children.items():
            for row, child_index in enumerate(children):
                self._flattened[NavigatorOccurrence(child_index, occurrence.product)] = (occurrence.source, row)
        profile_elapsed("navigator tree creation", tree_started)
        self.endResetModel()
        del old_nodes

    def _source_nested_in_folder(
        self, source: QPersistentModelIndex, application_index: QPersistentModelIndex,
    ) -> bool:
        """Keep content below a folder node attached to that folder in the tree."""
        parent = QPersistentModelIndex(QModelIndex(source).parent())
        while parent.isValid() and parent != application_index:
            item = self.tree.itemFromIndex(QModelIndex(parent))
            if item is not None and isinstance(
                item.data(0, Qt.ItemDataRole.UserRole), NonEctdFolder,
            ):
                return True
            parent = QPersistentModelIndex(QModelIndex(parent).parent())
        return False

    def _proxy_index(self, source: QModelIndex, row: int, column: int = 0,
                     product: Optional[QPersistentModelIndex] = None) -> QModelIndex:
        if not source.isValid():
            return QModelIndex()
        persistent = QPersistentModelIndex(source)
        occurrence = NavigatorOccurrence(persistent, product if product is not None else persistent)
        node = self._nodes.setdefault(occurrence, occurrence)
        return self.createIndex(row, column, node)

    def mapToSource(self, proxy_index: QModelIndex) -> QModelIndex:
        if not proxy_index.isValid():
            return QModelIndex()
        return QModelIndex(proxy_index.internalPointer().source)

    def productIndex(self, index: QModelIndex) -> QModelIndex:
        return QModelIndex(index.internalPointer().product) if index.isValid() else QModelIndex()

    def mapFromSource(self, source_index: QModelIndex) -> QModelIndex:
        if not source_index.isValid():
            return QModelIndex()
        source = QPersistentModelIndex(source_index)
        if source in self._root_rows:
            return self.mapFromSourceInProduct(source_index, source_index)
        candidates = [self.preferred_product] + self._roots
        for product in dict.fromkeys(candidates):
            if product.isValid():
                index = self.mapFromSourceInProduct(source_index, QModelIndex(product))
                if index.isValid():
                    return index
        return QModelIndex()

    def mapFromSourceInProduct(self, source_index: QModelIndex, product_index: QModelIndex) -> QModelIndex:
        if not source_index.isValid():
            return QModelIndex()
        persistent = QPersistentModelIndex(source_index)
        product = QPersistentModelIndex(product_index)
        if product not in self._root_rows:
            return QModelIndex()
        if persistent in self._containers:
            return QModelIndex()
        ancestor = source_index
        belongs = False
        while ancestor.isValid():
            candidate = QPersistentModelIndex(ancestor)
            if candidate in self._filtered_records:
                return QModelIndex()
            if candidate == product:
                belongs = True
                break
            projected_parent = self._flattened.get(NavigatorOccurrence(candidate, product))
            ancestor = QModelIndex(projected_parent[0]) if projected_parent is not None else ancestor.parent()
        if not belongs:
            return QModelIndex()
        entry = self._flattened.get(NavigatorOccurrence(persistent, product))
        if entry is None and QPersistentModelIndex(source_index.parent()) in self._containers:
            return QModelIndex()
        row = (self._root_rows[persistent] if persistent == product
               else entry[1] if entry is not None else source_index.row())
        return self._proxy_index(source_index, row, product=product)

    def index(self, row: int, column: int, parent: QModelIndex = QModelIndex()) -> QModelIndex:
        if row < 0 or not 0 <= column < len(self.HEADERS) or (parent.isValid() and parent.column() != 0):
            return QModelIndex()
        if not parent.isValid():
            return self._proxy_index(QModelIndex(self._roots[row]), row, column) if row < len(self._roots) else QModelIndex()
        source_parent = self.mapToSource(parent)
        product = parent.internalPointer().product
        children = self._product_children.get(NavigatorOccurrence(QPersistentModelIndex(source_parent), product))
        if children is not None:
            return self._proxy_index(QModelIndex(children[row]), row, column, product) if row < len(children) else QModelIndex()
        return self._proxy_index(self.sourceModel().index(row, 0, source_parent), row, column, product)

    def parent(self, index: QModelIndex) -> QModelIndex:
        if not index.isValid():
            return QModelIndex()
        source = self.mapToSource(index)
        product = index.internalPointer().product
        if QPersistentModelIndex(source) == product:
            return QModelIndex()
        entry = self._flattened.get(NavigatorOccurrence(QPersistentModelIndex(source), product))
        source_parent = QModelIndex(entry[0]) if entry is not None else source.parent()
        return self.mapFromSourceInProduct(source_parent, QModelIndex(product))

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid() and parent.column() != 0:
            return 0
        if not parent.isValid():
            return len(self._roots)
        source_parent = self.mapToSource(parent)
        children = self._product_children.get(NavigatorOccurrence(
            QPersistentModelIndex(source_parent), parent.internalPointer().product))
        return len(children) if children is not None else self.sourceModel().rowCount(source_parent)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.HEADERS)

    def hasChildren(self, parent: QModelIndex = QModelIndex()) -> bool:
        if parent.isValid() and parent.column() != 0:
            return False
        if not parent.isValid():
            return bool(self._roots)
        source_parent = self.mapToSource(parent)
        if NavigatorOccurrence(QPersistentModelIndex(source_parent), parent.internalPointer().product) in self._product_children:
            return self.rowCount(parent) > 0
        return self.sourceModel().hasChildren(source_parent)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        source = self.mapToSource(index)
        if self.product_appearance is not None and role in (
            Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole.FontRole,
        ):
            present, appearance = self.product_appearance(self.productIndex(index), source, role)
            if present:
                return appearance
        record = self._records.get(QPersistentModelIndex(source))
        field = self.columns[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            if record is not None:
                display_key = (QPersistentModelIndex(source), field, self.sn_visible, self.current_view)
                if display_key in self._record_displays:
                    return self._record_displays[display_key]
                if field == "date":
                    value = (format_display_date(record.event.event_date) + (
                        " \u26a0" if record.event.date_evidence.date_status == DateStatus.NEEDS_VERIFICATION else ""
                    )) if record.event.event_date is not None else ""
                elif field == "title":
                    value = self._display_file_name(source, self._display_title(record))
                elif field == "application_id" and "application_id" not in record.event.user_override_values and record.event.application_id_evidence.needs_review:
                    value = "\u26a0"
                else:
                    value = self._record_value(record, field)
                self._record_displays[display_key] = value
                return value
            if index.column() == 0:
                label = self._application_labels.get(QPersistentModelIndex(source))
                if label is not None:
                    return label
                label = self.sourceModel().data(source, role)
                return self._display_file_name(
                    source, str(label or "") + self._product_suffixes.get(QPersistentModelIndex(source), "")
                )
            return ""
        if role == Qt.ItemDataRole.ToolTipRole and field == "date" and record is not None:
            if record.event.date_evidence.date_status == DateStatus.NEEDS_VERIFICATION:
                return "Date confidence is low. Please verify manually."
        if (role == Qt.ItemDataRole.ToolTipRole and field == "application_id" and record is not None
                and "application_id" not in record.event.user_override_values
                and record.event.application_id_evidence.needs_review):
            return _application_id_review_message(record.event.application_id_evidence)
        if role in (Qt.ItemDataRole.DecorationRole, _DMS_ICON_INFO_ROLE) and (
            (record is not None and field != "title") or (record is None and index.column() != 0)
        ):
            return None
        value = self.sourceModel().data(source, role)
        if (role == Qt.ItemDataRole.ToolTipRole
                and QPersistentModelIndex(source.parent()) in self._containers):
            owner = self.tree.itemFromIndex(source.parent())
            application = owner.data(0, Qt.ItemDataRole.UserRole) if owner is not None else None
            if isinstance(application, SubmissionModel):
                number = application_display_id(application)
                details = "eCTD application source: {}".format(application.folder_path)
                if number:
                    details += "\nApplication ID: " + number
                if isinstance(value, str) and value.startswith("<qt>") and value.endswith("</qt>"):
                    return value[:-5] + "<br>" + escape(details).replace("\n", "<br>") + "</qt>"
                return _plain_tooltip((str(value) + "\n" if value else "") + details)
        return value

    def _display_file_name(self, source: QModelIndex, title: str) -> str:
        if not self.current_view:
            return title
        payload = self.sourceModel().data(source, Qt.ItemDataRole.UserRole)
        if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            sequence = payload.sequence_number
        elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)) and not payload.event.is_folder:
            sequence = (payload.sequence.number
                        if isinstance(payload, LifecycleTreeItem) and payload.sequence is not None
                        else payload.event.associated_sequence)
        else:
            return title
        if not sequence or not sequence.isdecimal():
            return title
        suffix = " (SN {})".format(sequence)
        return title if title.endswith(suffix) else title + suffix

    def flags(self, index: QModelIndex):
        return self.sourceModel().flags(self.mapToSource(index))

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.HEADERS):
            field = self.columns[section]
            return self.HEADERS[field] + (" *" if field in self.filters.active_fields() else "")
        return None

    @staticmethod
    def _record_value(record: HistoryRow, field: str) -> str:
        return {
            "sn": record.sequence_number,
            "title": record.event.event_title,
            "application_id": record.application_id,
            "region": record.region,
        }[field]

    @staticmethod
    def _sequence_title_without_number(record: HistoryRow) -> str:
        title = record.event.event_title
        number = record.sequence_number
        if record.is_sequence and number and (title == number or (
            title.startswith(number) and title[len(number):len(number) + 1].isspace()
        )):
            return title[len(number):].lstrip()
        return title

    def _display_title(self, record: HistoryRow) -> str:
        title = self._sequence_title_without_number(record)
        if record.is_sequence and record.sequence_number and not self.sn_visible:
            if title != record.event.event_title:
                return record.event.event_title
            return "{} {}".format(record.sequence_number, title).rstrip()
        return title

    def matches_filters(self, record: HistoryRow, today: date) -> bool:
        filters = self.filters
        value = record.event.event_date
        if filters.date_mode != "all":
            if value is None:
                return False
            if filters.date_mode == "exact" and value != filters.date_from:
                return False
            if filters.date_mode == "range" and (
                (filters.date_from is not None and value < filters.date_from)
                or (filters.date_to is not None and value > filters.date_to)
            ):
                return False
            if filters.date_mode == "last30" and not today - timedelta(days=30) <= value <= today:
                return False
            if filters.date_mode == "lastyear" and not today - timedelta(days=365) <= value <= today:
                return False
        if filters.low_confidence and record.event.date_evidence.date_status != DateStatus.NEEDS_VERIFICATION:
            return False
        if filters.sn and filters.sn.casefold() not in record.sequence_number.casefold():
            return False
        if filters.title:
            title, query = self._sequence_title_without_number(record).casefold(), filters.title.casefold()
            if filters.title_mode == "contains" and query not in title:
                return False
            if filters.title_mode == "starts" and not title.startswith(query):
                return False
            if filters.title_mode == "exact" and title != query:
                return False
        if filters.application_ids:
            values = {value.strip().casefold() for value in record.application_id.split(";")}
            queries = set()
            for value in filters.application_ids:
                try:
                    queries.add(normalize_application_id(value).casefold())
                except ValueError:
                    queries.add(value.strip().casefold())
            numbers = {value.rsplit(" ", 1)[-1] for value in values}
            if not values.intersection(queries) and not numbers.intersection(
                    query for query in queries if query.isdigit()):
                return False
        if filters.regions and record.region.casefold() not in {value.casefold() for value in filters.regions}:
            return False
        return True

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        if 0 <= column < len(self.HEADERS):
            self.sort_column, self.sort_order = column, order
            self.schedule_refresh()


class NavigatorItemDelegate(QStyledItemDelegate):
    def initStyleOption(self, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        size = option.decorationSize.height()
        super().initStyleOption(option, index)
        if index.data(_DMS_ICON_INFO_ROLE) is not None:
            if size <= 0:
                size = 16
            option.decorationSize = QSize(2 * size + max(1, round(size / 8)), size)

    def helpEvent(
        self, event: QHelpEvent, view: QAbstractItemView,
        option: QStyleOptionViewItem, index: QModelIndex,
    ) -> bool:
        info = index.data(_DMS_ICON_INFO_ROLE)
        if event.type() == QEvent.Type.ToolTip and isinstance(info, tuple) and len(info) == 3:
            styled = QStyleOptionViewItem(option)
            self.initStyleOption(styled, index)
            decoration = view.style().subElementRect(
                QStyle.SubElement.SE_ItemViewItemDecoration, styled, view,
            )
            if decoration.contains(event.pos()):
                offset = event.pos().x() - decoration.left()
                size = styled.decorationSize.height()
                gap = max(1, round(size / 8))
                if offset < size:
                    text = "DMS: {}\nRepository: {}".format(info[0], info[1])
                elif offset >= size + gap:
                    text = "Format: {}".format(info[2])
                else:
                    return super().helpEvent(event, view, option, index)
                QToolTip.showText(event.globalPos(), _plain_tooltip(text), view)
                return True
        return super().helpEvent(event, view, option, index)


class NavigatorHeader(QHeaderView):
    interactionFinished = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.interacting = False

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.interacting = True
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        self.interacting = False
        self.interactionFinished.emit()


class HistoryFilterDialog(QDialog):
    def __init__(self, field: str, filters: HistoryFilters, regions: set[str], parent: QWidget) -> None:
        super().__init__(parent)
        self.field = field
        self.filters = filters
        self.setWindowTitle("Filter " + ProductNavigatorModel.HEADERS[field])
        layout = QVBoxLayout(self)
        form = QFormLayout()
        if field == "date":
            self.date_mode = QComboBox()
            for label, value in (("All dates", "all"), ("Specific date", "exact"),
                                 ("Date range", "range"), ("Last 30 days", "last30"),
                                 ("Last year (365 days)", "lastyear")):
                self.date_mode.addItem(label, value)
            self.date_mode.setCurrentIndex(self.date_mode.findData(filters.date_mode))
            self.date_from = QLineEdit(filters.date_from.isoformat() if filters.date_from else "")
            self.date_to = QLineEdit(filters.date_to.isoformat() if filters.date_to else "")
            self.date_from.setPlaceholderText("YYYY-MM-DD")
            self.date_to.setPlaceholderText("YYYY-MM-DD")
            self.low_confidence = QCheckBox("Only dates needing verification")
            self.low_confidence.setChecked(filters.low_confidence)
            form.addRow("Period", self.date_mode)
            form.addRow("Date / From", self.date_from)
            form.addRow("To", self.date_to)
            form.addRow(self.low_confidence)
            self.date_mode.currentIndexChanged.connect(self._update_date_fields)
            self._update_date_fields()
        elif field == "region":
            self.regions = QListWidget()
            self.regions.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
            for region in sorted(regions | set(filters.regions), key=str.casefold):
                item = QListWidgetItem(region or "(Unknown region)")
                item.setData(Qt.ItemDataRole.UserRole, region)
                self.regions.addItem(item)
                item.setSelected(region in filters.regions)
            form.addRow("Regions (none means all)", self.regions)
        else:
            if field == "title":
                self.title_mode = QComboBox()
                for label, value in (("Contains", "contains"), ("Starts with", "starts"), ("Exact match", "exact")):
                    self.title_mode.addItem(label, value)
                self.title_mode.setCurrentIndex(self.title_mode.findData(filters.title_mode))
                form.addRow("Match", self.title_mode)
            value = (", ".join(filters.application_ids) if field == "application_id"
                     else filters.sn if field == "sn" else filters.title)
            self.value = QLineEdit(value)
            form.addRow("Application IDs (comma-separated)" if field == "application_id" else "Text", self.value)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_date_fields(self) -> None:
        mode = self.date_mode.currentData()
        self.date_from.setEnabled(mode in ("exact", "range"))
        self.date_to.setEnabled(mode == "range")

    def accept(self) -> None:
        try:
            if self.field == "date":
                mode = self.date_mode.currentData()
                start = date.fromisoformat(self.date_from.text().strip()) if mode in ("exact", "range") and self.date_from.text().strip() else None
                end = date.fromisoformat(self.date_to.text().strip()) if mode == "range" and self.date_to.text().strip() else None
                if mode == "exact" and start is None:
                    raise ValueError("Enter a date in YYYY-MM-DD format.")
                if mode == "range" and start is None and end is None:
                    raise ValueError("Enter at least one date for the range.")
                if start is not None and end is not None and start > end:
                    raise ValueError("The start date must not be after the end date.")
                self.filters = replace(self.filters, date_mode=mode, date_from=start, date_to=end,
                                       low_confidence=self.low_confidence.isChecked())
            elif self.field == "region":
                regions = tuple(item.data(Qt.ItemDataRole.UserRole) for item in self.regions.selectedItems())
                self.filters = replace(self.filters, regions=regions)
            elif self.field == "application_id":
                values = tuple(dict.fromkeys(value.strip() for value in self.value.text().split(",") if value.strip()))
                self.filters = replace(self.filters, application_ids=values)
            elif self.field == "sn":
                self.filters = replace(self.filters, sn=self.value.text().strip())
            else:
                self.filters = replace(self.filters, title=self.value.text().strip(), title_mode=self.title_mode.currentData())
        except ValueError as error:
            QMessageBox.warning(self, "Invalid Filter", str(error))
            return
        super().accept()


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


class SubmissionParseTask(QRunnable):
    def __init__(
        self, path: str | Path, include_records: bool, require_ectd: bool = False,
        existing_keys: frozenset[str] = frozenset(),
        refresh_model: Optional[SubmissionModel] = None,
    ) -> None:
        super().__init__()
        self.path = path
        self.include_records = include_records
        self.require_ectd = require_ectd
        self.existing_keys = existing_keys
        self.refresh_model = deepcopy(refresh_model)
        self.signals = SubmissionParseSignals()

    def run(self) -> None:
        try:
            if self.require_ectd:
                path = local_path(Path(self.path))
                if not is_ectd_folder(path):
                    self.signals.completed.emit(None, "__not_ectd__")
                    return
                if str(path).casefold() in self.existing_keys:
                    self.signals.completed.emit(None, "__existing_ectd__")
                    return
            with timing("application loading"), timing("regulatory parsing"):
                if self.refresh_model is not None:
                    application = (refresh_submission(self.refresh_model) if self.include_records
                                   else replace(self.refresh_model, records_loaded=False))
                else:
                    application = load_submission(self.path, include_records=self.include_records)
        except Exception as error:
            logger.exception("Unable to parse the selected submission")
            self.signals.completed.emit(None, str(error) or type(error).__name__)
            return
        self.signals.completed.emit(application, "")


@dataclass
class UnindexedScanResult:
    content: Dict[Path, Tuple[Path, ...]]
    errors: List[str]
    files_discovered: int
    folders_discovered: int


class UnindexedScanTask(QRunnable):
    def __init__(
        self, application_root: Path, sequence_roots: Tuple[Path, ...],
        indexed_paths: Tuple[Path, ...], linked_files: Tuple[Path, ...],
        excluded_roots: Tuple[Path, ...],
    ) -> None:
        super().__init__()
        self.application_root = application_root
        self.sequence_roots = sequence_roots
        self.indexed_paths = indexed_paths
        self.linked_files = linked_files
        self.excluded_roots = excluded_roots
        self.signals = SubmissionParseSignals()

    def run(self) -> None:
        try:
            with timing("scan directory enumeration"), timing("filesystem discovery"):
                result = self._scan()
        except Exception as error:
            logger.exception("Unable to discover unindexed application content")
            self.signals.completed.emit(None, str(error) or type(error).__name__)
            return
        logger.info("Application discovery counts", extra={
            "loading_file_count": result.files_discovered,
            "loading_folder_count": result.folders_discovered,
            "loading_sequence_count": len(self.sequence_roots),
        })
        self.signals.completed.emit(result, "")

    def _scan(self) -> UnindexedScanResult:
        indexed = set(self.linked_files)
        indexed.update(local_path(path) for path in self.indexed_paths)
        sequence_roots = tuple(local_path(path) for path in self.sequence_roots)
        application_root = local_path(self.application_root)
        content: Dict[Path, Tuple[Path, ...]] = {}
        errors: List[str] = []
        files_discovered = 0
        folders_discovered = 0
        for root in (*sequence_roots, application_root):
            paths = []
            def onerror(error: OSError) -> None:
                errors.append("{}: {}".format(root, error))
            root_exclusions = self.excluded_roots + (sequence_roots if root == application_root else ())
            for directory, folders, files in walk_content(root, onerror=onerror, excluded_roots=root_exclusions):
                files_discovered += len(files)
                folders_discovered += 1
                paths.extend(Path(directory) / name for name in folders)
                paths.extend(Path(directory) / name for name in files
                             if local_path(Path(directory) / name) not in indexed)
            if paths:
                content[root] = tuple(paths)
        return UnindexedScanResult(content, errors, files_discovered, folders_discovered)


@dataclass
class IndexedPdfInspectionRequest:
    paths: List[Tuple[Path, Optional[Tuple[Tuple[int, int], bool]]]]
    results: Optional[list] = None
    error: str = ""
    request_id: str = ""


def inspect_indexed_pdf_entries(entries: list, progress: Optional[Callable[[int], None]] = None) -> list:
    """Inspect indexed PDF paths for eSTAR metadata without modifying sources."""
    if not isinstance(entries, list):
        raise ValueError("Invalid indexed PDF inspection request.")
    results = []
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError("Invalid indexed PDF inspection entry.")
        try:
            path = local_path(Path(entry["path"]))
        except (OSError, ValueError) as error:
            results.append({"status": "error", "error": str(error)})
            if progress is not None:
                progress(index)
            continue
        try:
            stat = path.stat()
            if not path.is_file():
                raise FileNotFoundError(str(path))
        except FileNotFoundError:
            results.append({"status": "missing"})
            if progress is not None:
                progress(index)
            continue
        except OSError as error:
            results.append({"status": "error", "error": str(error)})
            if progress is not None:
                progress(index)
            continue
        stamp = (stat.st_mtime_ns, stat.st_size)
        detected: Optional[bool] = None
        cached = entry.get("cached")
        if (isinstance(cached, (list, tuple)) and len(cached) == 2
                and isinstance(cached[1], bool)
                and isinstance(cached[0], (list, tuple)) and len(cached[0]) == 2
                and all(isinstance(value, int) and not isinstance(value, bool)
                        for value in cached[0])
                and tuple(cached[0]) == stamp):
            detected = cached[1]
        if detected is None:
            try:
                detected = inspect_estar(path) is not None
            except (OSError, ValueError, RuntimeError) as error:
                results.append({"status": "error", "error": str(error)})
                if progress is not None:
                    progress(index)
                continue
        results.append({"status": "checked", "stamp": [stamp[0], stamp[1]],
                        "detected": bool(detected)})
        if progress is not None:
            progress(index)
    return results


INDEXED_PDF_INSPECTION_REQUEST_TIMEOUT_MS = 600_000
INDEXED_PDF_INSPECTION_MAX_MESSAGE_BYTES = MAX_TEXT_BYTES


def _indexed_pdf_inspection_arguments(persistent: bool = False) -> list[str]:
    arguments = ["--indexed-pdf-inspection-worker"]
    if persistent:
        arguments.append("--persistent")
    if not getattr(sys, "frozen", False):
        arguments.insert(0, str(Path(__file__).resolve()))
    return arguments


def _indexed_pdf_inspection_persistent_worker() -> int:
    """Serve sequential newline-delimited inspection requests until shutdown."""
    limit = INDEXED_PDF_INSPECTION_MAX_MESSAGE_BYTES
    stream = sys.stdin.buffer

    def send(message: dict) -> None:
        text = json.dumps(message, ensure_ascii=True)
        if len(text.encode("utf-8")) > limit:
            text = json.dumps({
                "id": message.get("id"),
                "error": "Inspection response exceeds the safe message size limit.",
            }, ensure_ascii=True)
        print(text, flush=True)

    while True:
        line = stream.readline(limit + 1)
        if not line:
            return 0
        if len(line) > limit:
            while not line.endswith(b"\n"):
                line = stream.readline(limit + 1)
                if not line:
                    break
            send({"error": "Inspection request exceeds the safe message size limit."})
            continue
        if not line.strip():
            send({"error": "Invalid protocol message."})
            continue
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            send({"error": "Invalid protocol message."})
            continue
        if not isinstance(message, dict):
            send({"error": "Invalid protocol message."})
            continue
        request_id = message.get("id")
        if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
            send({"error": "Invalid request ID."})
            continue
        message_type = message.get("type")
        if message_type == "shutdown":
            if set(message) != {"id", "type"}:
                send({"id": request_id, "error": "Invalid protocol message."})
                continue
            send({"id": request_id, "shutdown": True})
            return 0
        if message_type != "inspect":
            send({"id": request_id, "error": "Unsupported inspection request."})
            continue
        if set(message) != {"id", "type", "entries"}:
            send({"id": request_id, "error": "Invalid inspection request."})
            continue
        entries = message["entries"]
        if (not isinstance(entries, list)
                or any(not isinstance(entry, dict)
                       or not isinstance(entry.get("path"), str)
                       for entry in entries)):
            send({"id": request_id, "error": "Invalid indexed PDF inspection entry."})
            continue

        def progress(processed: int) -> None:
            send({"id": request_id, "processed": processed})

        try:
            results = inspect_indexed_pdf_entries(entries, progress)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
            send({"id": request_id, "error": str(error) or type(error).__name__})
            continue
        send({"id": request_id, "results": results})


def _indexed_pdf_inspection_worker(persistent: bool = False) -> int:
    if persistent:
        return _indexed_pdf_inspection_persistent_worker()
    try:
        entries = json.loads(sys.stdin.buffer.read(MAX_TEXT_BYTES + 1))
        def progress(processed: int) -> None:
            print(json.dumps({"processed": processed}), flush=True)
        results = inspect_indexed_pdf_entries(entries, progress)
        print(json.dumps({"results": results}, ensure_ascii=True), flush=True)
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=True), flush=True)
        return 1


class _IndexedPdfInspectionJob:
    def __init__(self, request: "IndexedPdfInspectionRequest", request_id: str,
                 on_progress: Callable[[str, int], None],
                 on_finished: Callable[[str, Optional[list], str], None]) -> None:
        self.request = request
        self.request_id = request_id
        self.on_progress = on_progress
        self.on_finished = on_finished
        self.processed = 0


class IndexedPdfInspectionWorker(QObject):
    """Own one persistent indexed PDF inspection subprocess for a URV window."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._process: Optional[QProcess] = None
        self._process_ready = False
        self._buffer = b""
        self._active: Optional[_IndexedPdfInspectionJob] = None
        self._queue: List[_IndexedPdfInspectionJob] = []
        self._timeout_timer = QTimer(self)
        self._timeout_timer.setSingleShot(True)
        self._timeout_timer.timeout.connect(self._request_timed_out)
        self._closed = False
        self._request_counter = 0
        self.worker_start_count = 0

    @property
    def active_request_id(self) -> str:
        return self._active.request_id if self._active is not None else ""

    def is_running(self) -> bool:
        return (self._process is not None
                and self._process.state() != QProcess.ProcessState.NotRunning)

    def inspect(self, request: "IndexedPdfInspectionRequest",
                on_progress: Callable[[str, int], None],
                on_finished: Callable[[str, Optional[list], str], None]) -> str:
        self._request_counter += 1
        request_id = "{}-{}".format(self._request_counter, time.monotonic_ns())
        request.request_id = request_id
        job = _IndexedPdfInspectionJob(request, request_id, on_progress, on_finished)
        if self._closed:
            QTimer.singleShot(0, lambda: on_finished(
                request_id, None, "The PDF inspection worker is closed."))
            return request_id
        self._queue.append(job)
        self._dispatch()
        return request_id

    def cancel(self, request_id: Optional[str] = None) -> None:
        if (self._active is not None
                and (request_id is None or self._active.request_id == request_id)):
            self._active = None
            self._timeout_timer.stop()
            self._discard_process()
        if request_id is None:
            self._queue.clear()
        else:
            self._queue = [job for job in self._queue if job.request_id != request_id]
        if not self._closed:
            self._dispatch()

    def shutdown(self) -> None:
        self._closed = True
        self._timeout_timer.stop()
        active = self._active
        self._active = None
        self._queue.clear()
        process = self._process
        self._process = None
        self._process_ready = False
        self._buffer = b""
        if process is None:
            return
        process.blockSignals(True)
        if process.state() != QProcess.ProcessState.NotRunning:
            if active is not None:
                process.kill()
                process.waitForFinished(1000)
            else:
                process.closeWriteChannel()
                if not process.waitForFinished(500):
                    process.kill()
                    process.waitForFinished(1000)
        process.deleteLater()

    def _dispatch(self) -> None:
        if self._closed or self._active is not None or not self._queue:
            return
        job = self._queue.pop(0)
        self._active = job
        if self._process is not None and self._process_ready:
            self._send_request(job)
            return
        if self._process is not None:
            self._discard_process()
        self._start_process()

    def _start_process(self) -> None:
        process = QProcess(self)
        self._process = process
        self._process_ready = False
        self._buffer = b""
        process.readyReadStandardOutput.connect(self._read_output)
        process.errorOccurred.connect(self._process_error)
        process.finished.connect(self._process_finished)
        process.started.connect(self._process_started)
        self.worker_start_count += 1
        process.start(sys.executable, _indexed_pdf_inspection_arguments(persistent=True))

    def _process_started(self) -> None:
        if self.sender() is not self._process:
            return
        self._process_ready = True
        if self._active is not None:
            self._send_request(self._active)

    def _send_request(self, job: _IndexedPdfInspectionJob) -> None:
        payload = (json.dumps({
            "id": job.request_id,
            "type": "inspect",
            "entries": [
                {"path": str(path), "cached": cached}
                for path, cached in job.request.paths
            ],
        }, ensure_ascii=True).encode("utf-8") + b"\n")
        if len(payload) - 1 > INDEXED_PDF_INSPECTION_MAX_MESSAGE_BYTES:
            self._complete(None, "Invalid indexed PDF inspection request.")
            return
        process = self._process
        if process is None or not self._process_ready:
            self._discard_process()
            self._complete(None, "The PDF inspection worker is unavailable.")
            return
        if process.write(payload) < 0:
            self._discard_process()
            self._complete(None, "The PDF inspection worker could not receive the request.")
            return
        self._buffer = b""
        self._timeout_timer.start(INDEXED_PDF_INSPECTION_REQUEST_TIMEOUT_MS)

    def _read_output(self) -> None:
        process = self.sender()
        if process is not self._process:
            return
        self._buffer += bytes(process.readAllStandardOutput())
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            if len(line) > INDEXED_PDF_INSPECTION_MAX_MESSAGE_BYTES:
                self._protocol_failure("The PDF inspection worker returned an invalid response.")
                return
            if not self._handle_message(line):
                return
        if len(self._buffer) > INDEXED_PDF_INSPECTION_MAX_MESSAGE_BYTES:
            self._protocol_failure("The PDF inspection worker returned an invalid response.")

    def _handle_message(self, line: bytes) -> bool:
        job = self._active
        if job is None:
            return True
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._protocol_failure("The PDF inspection worker returned an invalid response.")
            return False
        if not isinstance(message, dict):
            self._protocol_failure("The PDF inspection worker returned an invalid response.")
            return False
        request_id = message.get("id")
        if not isinstance(request_id, str) or request_id != job.request_id:
            self._protocol_failure("The PDF inspection worker returned an invalid response.")
            return False
        if "error" in message:
            if set(message) != {"id", "error"} or not isinstance(message["error"], str):
                self._protocol_failure("The PDF inspection worker returned an invalid response.")
                return False
            self._complete(None, message["error"]
                           or "The PDF inspection worker did not complete successfully.")
            return False
        if "processed" in message:
            if set(message) != {"id", "processed"}:
                self._protocol_failure("The PDF inspection worker returned an invalid response.")
                return False
            processed = message["processed"]
            total = len(job.request.paths)
            if (not isinstance(processed, int) or isinstance(processed, bool)
                    or not 0 <= processed <= total or processed < job.processed):
                self._protocol_failure("Invalid inspection progress.")
                return False
            job.processed = processed
            job.on_progress(job.request_id, processed)
            return True
        if "results" in message:
            if set(message) != {"id", "results"}:
                self._protocol_failure("The PDF inspection worker returned an invalid response.")
                return False
            results = message["results"]
            if not isinstance(results, list) or len(results) != len(job.request.paths):
                self._protocol_failure("The PDF inspection worker did not complete successfully.")
                return False
            self._complete(results, "")
            return False
        self._protocol_failure("The PDF inspection worker returned an invalid response.")
        return False

    def _protocol_failure(self, message: str) -> None:
        self._discard_process()
        self._complete(None, message)

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if self.sender() is not self._process:
            return
        if error == QProcess.ProcessError.FailedToStart:
            self._discard_process()
            self._complete(None, "Unable to start the PDF inspection worker.")
        elif error in (QProcess.ProcessError.Crashed, QProcess.ProcessError.Timedout):
            self._discard_process()
            self._complete(None, "The PDF inspection worker did not complete successfully.")
        elif self._active is not None:
            self._discard_process()
            self._complete(None, "The PDF inspection worker did not complete successfully.")

    def _process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        if self.sender() is not self._process:
            return
        process = self._process
        self._process = None
        self._process_ready = False
        self._buffer = b""
        if process is not None:
            process.deleteLater()
        if self._active is not None:
            self._complete(None, "The PDF inspection worker did not complete successfully.")
        elif not self._closed:
            self._dispatch()

    def _request_timed_out(self) -> None:
        if self._active is None:
            return
        self._discard_process()
        seconds = INDEXED_PDF_INSPECTION_REQUEST_TIMEOUT_MS / 1000
        self._complete(None, "The PDF inspection timed out after {:g} seconds.".format(seconds))

    def _complete(self, results: Optional[list], error: str) -> None:
        job = self._active
        if job is None:
            return
        self._active = None
        self._timeout_timer.stop()
        self._buffer = b""
        try:
            job.on_finished(job.request_id, results, error)
        finally:
            if not self._closed:
                self._dispatch()

    def _discard_process(self) -> None:
        process = self._process
        self._process = None
        self._process_ready = False
        self._buffer = b""
        if process is None:
            return
        process.blockSignals(True)
        if process.state() != QProcess.ProcessState.NotRunning:
            process.kill()
            process.waitForFinished(1000)
        process.deleteLater()



class SubmissionParseDialog(QDialog):
    loading_finished = Signal()

    def __init__(
        self, parent: QWidget, path: str, include_records: bool,
        prepare_discovery: Callable[[SubmissionModel], Optional[UnindexedScanTask]],
        finish_loading: Callable[
            [SubmissionModel, Optional[UnindexedScanResult]], Optional[Generator[object, None, None]]
        ],
        *,
        require_ectd: bool = False,
        existing_keys: frozenset[str] = frozenset(),
        resolve_existing: Optional[Callable[[Path], Optional[SubmissionModel]]] = None,
        refresh_model: Optional[SubmissionModel] = None,
        inspection_worker: Optional["IndexedPdfInspectionWorker"] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Loading Regulatory Records")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self._name = Path(path).name
        self._prepare_discovery = prepare_discovery
        self._finish_loading = finish_loading
        self._resolve_existing = resolve_existing
        self._started = time.perf_counter()
        self.application: Optional[SubmissionModel] = None
        self.error = ""
        self.exception: Optional[Exception] = None
        self.completed = False
        self.abandoned = False
        self.discovery_task: Optional[UnindexedScanTask] = None
        self.discovery_result: Optional[UnindexedScanResult] = None
        self._construction: Optional[Generator[object, None, None]] = None
        self._construction_active_ms = 0.0
        self._inspection: Optional[QProcess] = None
        self._inspection_worker = inspection_worker or getattr(
            parent, "_indexed_pdf_inspection_worker", None)
        self._owns_inspection_worker = False
        if self._inspection_worker is None:
            self._inspection_worker = IndexedPdfInspectionWorker(self)
            self._owns_inspection_worker = True
        self._inspection_request: Optional[IndexedPdfInspectionRequest] = None
        self._inspection_buffer = b""
        self._inspection_started = 0.0
        self._inspection_samples: List[Tuple[float, int]] = []
        self._inspection_processed = 0
        self._inspection_last_progress = 0.0
        self._inspection_eta_timer = QTimer(self)
        self._inspection_eta_timer.setInterval(1000)
        self._inspection_eta_timer.timeout.connect(self._expire_inspection_eta)
        layout = QVBoxLayout(self)
        stage = "Parsing regulatory records for" if include_records else "Checking application folder"
        self.label = QLabel("{} {}...".format(stage, self._name))
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        layout.addWidget(QLabel("Please wait while URV finishes loading your records."))
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        layout.addWidget(self.progress)
        self.eta_label = QLabel("Remaining time: unavailable.")
        layout.addWidget(self.eta_label)
        self.task = SubmissionParseTask(path, include_records, require_ectd, existing_keys, refresh_model)
        self.task.signals.completed.connect(self._parse_completed)

    def start(self) -> None:
        QThreadPool.globalInstance().start(self.task)

    def _parse_completed(self, application: Optional[SubmissionModel], error: str) -> None:
        if error == "__existing_ectd__" and self._resolve_existing is not None:
            try:
                application = self._resolve_existing(Path(self.task.path))
                error = "" if application is not None else "The application is no longer loaded."
            except (OSError, ValueError) as resolution_error:
                logger.exception("Unable to resolve the loaded application")
                application = None
                error = str(resolution_error) or type(resolution_error).__name__
        self.application = application
        self.error = error
        if self.abandoned:
            self._complete()
            return
        if application is not None:
            try:
                self.discovery_task = self._prepare_discovery(application)
            except Exception as discovery_error:
                logger.exception("Unable to prepare application file discovery")
                self.application = None
                self.error = str(discovery_error) or type(discovery_error).__name__
                self._complete()
                return
            if self.discovery_task is not None:
                self.label.setText("Discovering application files for {}...".format(self._name))
                self.discovery_task.signals.completed.connect(self._discovery_completed)
                QThreadPool.globalInstance().start(self.discovery_task)
            else:
                self._schedule_construction()
            return
        self._complete()

    def _discovery_completed(self, result: Optional[UnindexedScanResult], error: str) -> None:
        if self.abandoned:
            self._complete()
            return
        if result is None:
            self.application = None
            self.error = error or "Application file discovery failed."
            self._complete()
            return
        self.discovery_result = result
        self._schedule_construction()

    def _schedule_construction(self) -> None:
        self.label.setText("Building chronology and navigation for {}...".format(self._name))
        QTimer.singleShot(10, self._construct_application)

    def _construct_application(self) -> None:
        if self.abandoned:
            self._complete()
            return
        assert self.application is not None
        try:
            result = self._finish_loading(self.application, self.discovery_result)
            if isinstance(result, GeneratorType):
                self._construction = result
                self._continue_construction()
                return
        except Exception as error:
            logger.exception("Unable to finish loading the selected submission")
            self.application = None
            self.exception = error
            self.error = str(error) or type(error).__name__
        self._complete()

    def _continue_construction(self) -> None:
        assert self._construction is not None
        if self.abandoned:
            self._construction.close()
            self._construction = None
            self._complete()
            return
        started = time.perf_counter()
        try:
            for _ in range(25):
                step = next(self._construction)
                if isinstance(step, IndexedPdfInspectionRequest):
                    self._start_pdf_inspection(step)
                    return
                if time.perf_counter() - started >= 0.008:
                    break
        except StopIteration:
            self._construction = None
            log_timing_ms("application UI construction",
                          self._construction_active_ms + (time.perf_counter() - started) * 1000)
            self._complete()
            return
        except Exception as error:
            logger.exception("Unable to finish loading the selected submission")
            self._construction = None
            self.application = None
            self.exception = error
            self.error = str(error) or type(error).__name__
            self._complete()
            return
        finally:
            self._construction_active_ms += (time.perf_counter() - started) * 1000
        QTimer.singleShot(0, self._continue_construction)

    def _start_pdf_inspection(self, request: IndexedPdfInspectionRequest) -> None:
        self._inspection_request = request
        self._inspection_started = time.perf_counter()
        self._inspection_last_progress = time.monotonic()
        self._inspection_samples = [(self._inspection_last_progress, 0)]
        self._inspection_processed = 0
        self._inspection_eta_timer.start()
        self._inspection_buffer = b""
        self.label.setText("Inspecting indexed PDF records for {}: 0 of {}...".format(
            self._name, len(request.paths)))
        self.progress.setRange(0, len(request.paths))
        self.progress.setValue(0)
        self._inspection_worker.inspect(
            request, self._pdf_inspection_progress, self._pdf_inspection_complete)

    def _pdf_inspection_progress(self, request_id: str, processed: int) -> None:
        request = self._inspection_request
        if request is None or request.request_id != request_id or self.abandoned:
            return
        total = len(request.paths)
        if (not isinstance(processed, int) or isinstance(processed, bool)
                or not self._inspection_processed <= processed <= total):
            request.error = "Invalid inspection progress."
            self._inspection_worker.cancel(request_id)
            self._finish_pdf_inspection()
            return
        if processed > self._inspection_processed:
            self._inspection_last_progress = time.monotonic()
            self._inspection_processed = processed
        self.progress.setValue(processed)
        self.label.setText("Inspecting indexed PDF records for {}: {} of {}...".format(
            self._name, processed, total))
        self._update_inspection_eta(processed, total)

    def _pdf_inspection_complete(self, request_id: str, results: Optional[list], error: str) -> None:
        request = self._inspection_request
        if request is None or request.request_id != request_id:
            return
        if error:
            request.error = error
        else:
            request.results = results
        self._finish_pdf_inspection()

    def cancel_pdf_inspection(self) -> None:
        request = self._inspection_request
        self._inspection_request = None
        self._inspection_eta_timer.stop()
        if request is not None:
            self._inspection_worker.cancel(request.request_id)

    def _update_inspection_eta(self, processed: int, total: int) -> None:
        now = time.monotonic()
        if self._inspection_samples and now - self._inspection_samples[-1][0] >= 5:
            self._inspection_samples.append((now, processed))
            self._inspection_samples = self._inspection_samples[-4:]
        samples = self._inspection_samples
        if len(samples) < 4 or processed < 30 or processed >= total:
            self.eta_label.setText("Remaining time: unavailable.")
            return
        rates = [(end_count - start_count) / (end_time - start_time)
                 for (start_time, start_count), (end_time, end_count)
                 in zip(samples, samples[1:])]
        if min(rates) <= 0 or max(rates) > min(rates) * 1.25:
            self.eta_label.setText("Remaining time: unavailable.")
            return
        rate = (samples[-1][1] - samples[0][1]) / (samples[-1][0] - samples[0][0])
        seconds = (total - processed) / rate
        estimate = "less than 1 minute" if seconds < 60 else "{} minutes".format(math.ceil(seconds / 60))
        self.eta_label.setText("Estimated PDF inspection time remaining: {}.".format(estimate))

    def _expire_inspection_eta(self) -> None:
        if time.monotonic() - self._inspection_last_progress >= 10:
            self.eta_label.setText("Remaining time: unavailable.")

    def _finish_pdf_inspection(self) -> None:
        self._inspection = None
        self._inspection_request = None
        self._inspection_eta_timer.stop()
        log_timing("indexed PDF inspection", self._inspection_started)
        self.progress.setRange(0, 0)
        self.eta_label.setText("Remaining time: unavailable.")
        self.label.setText("Building chronology and navigation for {}...".format(self._name))
        QTimer.singleShot(0, self._continue_construction)

    def _complete(self) -> None:
        if self._owns_inspection_worker:
            self.cancel_pdf_inspection()
            self._inspection_worker.shutdown()
        log_timing("total application loading", self._started)
        self.completed = True
        self.loading_finished.emit()
        self.accept()

    def reject(self) -> None:
        if self.completed:
            super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.completed:
            super().closeEvent(event)
        else:
            event.ignore()


@dataclass(frozen=True)
class WorkspaceRestoreJob:
    path: Path
    model: Optional[SubmissionModel] = None
    parent_key: str = ""
    preparation_error: str = ""


@dataclass
class WorkspaceRestorePlan:
    jobs: List[WorkspaceRestoreJob]
    session: dict
    local_applications: dict
    errors: List[str]
    completed_job: Callable[[WorkspaceRestoreJob, str], None]
    finalize: Callable[[], None]


class WorkspaceRestoreDialog(SubmissionParseDialog):
    def __init__(
        self, parent: "EctdWindow", jobs: List[WorkspaceRestoreJob], include_records: bool,
        completed_job: Callable[[WorkspaceRestoreJob, str], None],
        finalize: Callable[[], None],
        on_job_started: Optional[Callable[[WorkspaceRestoreJob], None]] = None,
    ) -> None:
        first = jobs[0]
        super().__init__(
            parent, str(first.path), include_records, parent._prepare_open_submission_discovery,
            parent._finish_open_submission, refresh_model=first.model,
        )
        self.setWindowTitle("Restoring URV Workspace")
        self._window = parent
        self._jobs = jobs
        self._include_records = include_records
        self._completed_job = completed_job
        self._finalize = finalize
        self._job_index = -1
        self._workspace_started = time.perf_counter()
        self.fatal_error = ""
        self._failed_sources: Dict[str, str] = {}
        self._restored_applications: set[str] = set()
        self._tasks: List[SubmissionParseTask] = []
        self._on_job_started = on_job_started
        self._cancelled_keys: set[str] = set()
        self._current_job: Optional[WorkspaceRestoreJob] = None
        self.count_label = QLabel()
        layout = self.layout()
        assert isinstance(layout, QVBoxLayout)
        layout.insertWidget(1, self.count_label)

    def start(self) -> None:
        QTimer.singleShot(0, self._start_next)

    def promote_job(self, key: str) -> bool:
        """Move the queued job for key (and its linked sources) to be next."""
        for index in range(self._job_index + 1, len(self._jobs)):
            job = self._jobs[index]
            if job.parent_key:
                continue
            if self._window._document_key(job.path) != key:
                continue
            start = index
            while start - 1 > self._job_index and self._jobs[start - 1].parent_key == key:
                start -= 1
            if start == self._job_index + 1:
                return False
            group = self._jobs[start:index + 1]
            del self._jobs[start:index + 1]
            insert_at = self._job_index + 1
            self._jobs[insert_at:insert_at] = group
            return True
        return False

    def cancel_job(self, key: str) -> None:
        """Cancel a queued or running job for key without touching other jobs."""
        self._cancelled_keys.add(key)
        for index in range(len(self._jobs) - 1, self._job_index, -1):
            job = self._jobs[index]
            if (self._window._document_key(job.path) == key
                    or job.parent_key == key):
                del self._jobs[index]

    def _start_next(self) -> None:
        if self.abandoned:
            self._complete()
            return
        try:
            self._start_next_job()
        except Exception as error:
            self._abort_restoration(error)

    def _start_next_job(self) -> None:
        self._job_index += 1
        if self._job_index == len(self._jobs):
            self._current_job = None
            self.count_label.setText("Workspace items completed: {} of {}; applications restored: {}.".format(
                len(self._jobs), len(self._jobs), len(self._restored_applications)))
            self.label.setText("Finalizing workspace...")
            QTimer.singleShot(0, self._finish_workspace)
            return
        job = self._jobs[self._job_index]
        self._current_job = job
        key = self._window._document_key(job.path)
        if key in self._cancelled_keys or (job.parent_key and job.parent_key in self._cancelled_keys):
            self._completed_job(job, "__cancelled__")
            QTimer.singleShot(0, self._start_next)
            return
        try:
            if self._on_job_started is not None:
                self._on_job_started(job)
        except Exception:
            logger.exception("Unable to update application loading status")
        self._name = (job.model.display_name if job.model is not None
                      else job.path.name or str(job.path))
        self.count_label.setText("Workspace items completed: {} of {}; applications restored: {}.".format(
            self._job_index, len(self._jobs), len(self._restored_applications)))
        self.label.setText("Preparing {}...".format(self._name))
        self.progress.setRange(0, 0)
        self.eta_label.setText("Remaining time: unavailable.")
        self._started = time.perf_counter()
        self._construction_active_ms = 0.0
        self.application = None
        self.error = ""
        self.exception = None
        self.discovery_task = None
        self.discovery_result = None
        if job.preparation_error:
            self._record_completed_job(job, job.preparation_error)
            QTimer.singleShot(0, self._start_next)
            return
        if key in self._window._loaded_applications:
            if not self._window._loaded_applications[key].model.workspace_product:
                self._restored_applications.add(key)
            self._record_completed_job(job, "")
            QTimer.singleShot(0, self._start_next)
            return
        if job.parent_key and key in self._failed_sources:
            self._record_completed_job(job, self._failed_sources[key])
            QTimer.singleShot(0, self._start_next)
            return
        if job.parent_key:
            self._finish_loading = lambda model, scan: self._window._restore_linked_application_steps(
                job.parent_key, model, scan)
        else:
            self._finish_loading = self._window._finish_open_submission
        self.task = SubmissionParseTask(
            job.path, self._include_records, refresh_model=job.model,
        )
        self._tasks.append(self.task)
        self.task.signals.completed.connect(self._parse_completed)
        stage = ("Preparing product" if job.model is not None and job.model.workspace_product
                 else "Parsing regulatory records for" if self._include_records
                 else "Checking application folder")
        self.label.setText("{} {}...".format(stage, self._name))
        QThreadPool.globalInstance().start(self.task)

    def _complete(self) -> None:
        if self.abandoned:
            self.completed = True
            self.loading_finished.emit()
            return
        try:
            job = self._jobs[self._job_index]
            key = self._window._document_key(job.path)
            if key in self._cancelled_keys or (job.parent_key and job.parent_key in self._cancelled_keys):
                self._record_completed_job(job, "__cancelled__")
                QTimer.singleShot(0, self._start_next)
                return
            error = self.error
            if not error and self._window._document_key(job.path) not in self._window._loaded_applications:
                error = "Application settings or navigation could not be loaded."
            if error and job.parent_key:
                self._failed_sources[self._window._document_key(job.path)] = error
            if not error:
                state = self._window._loaded_applications[self._window._document_key(job.path)]
                if not state.model.workspace_product:
                    self._restored_applications.add(self._window._document_key(job.path))
                self._window._workspace_restore_issues.extend(
                    "{}: {}".format(job.path, issue) for issue in dict.fromkeys(state.content_scan_errors)
                )
            log_timing("workspace application restoration", self._started)
            self._record_completed_job(job, error)
            QTimer.singleShot(0, self._start_next)
        except Exception as error:
            self._abort_restoration(error)

    def _record_completed_job(self, job: WorkspaceRestoreJob, error: str) -> None:
        self._completed_job(job, error)
        self._restored_applications.intersection_update(self._window._loaded_applications)

    def _abort_restoration(self, error: Exception) -> None:
        logger.exception("Unable to continue workspace restoration")
        self.fatal_error = str(error) or type(error).__name__
        self._window._workspace_restore_error = True
        self._finish_workspace()

    def _finish_workspace(self) -> None:
        if self.abandoned:
            self._complete()
            return
        try:
            self._finalize()
        except Exception as error:
            logger.exception("Unable to finalize workspace restoration")
            if not self.fatal_error:
                self.fatal_error = str(error) or type(error).__name__
            self._window._workspace_restore_error = True
        log_timing("workspace restoration dialog", self._workspace_started)
        self.completed = True
        self.loading_finished.emit()
        self.accept()


class RecordMetadataTask(QRunnable):
    def __init__(self, path: Path, application_path: Path, stamp: Tuple[int, int]) -> None:
        super().__init__()
        self.path = path
        self.application_path = application_path
        self.stamp = stamp
        self.signals = RecordMetadataSignals()

    def run(self) -> None:
        event = None
        error = ""
        try:
            path = local_path(self.path)
            if not path.is_relative_to(local_path(self.application_path)):
                raise ValueError("The document is outside its application folder.")
            if not path.is_file():
                raise FileNotFoundError("The source file is not available.")
            event = CorrespondenceService._read_source_event(path, metadata_only=True)
        except (OSError, RuntimeError, ValueError) as exc:
            logger.warning("Unable to extract record metadata", exc_info=True)
            error = str(exc)
        self.signals.completed.emit(self, event, error)


class DefineTaskSignals(QObject):
    completed = Signal(object, object, object, object)


class DefineTask(QRunnable):
    def __init__(self, path: Path | bytes, read_source: bool = False) -> None:
        super().__init__()
        self.path = path
        self.read_source = read_source
        self.stamp: Tuple[int, int] = (0, 0)
        self.signals = DefineTaskSignals()

    def run(self) -> None:
        metadata = None
        error = ""
        source = None
        if self.read_source:
            try:
                source = read_xml_source(self.path)
            except (OSError, UnicodeError, ValueError, LookupError) as exc:
                logger.warning("Unable to preview XML source %s: %s",
                               self.path if isinstance(self.path, Path) else "(contained record)", exc)
                source = "Unable to preview XML source: {}".format(exc)
            else:
                if not source.strip().lstrip("\ufeff").strip():
                    self.signals.completed.emit(self, None, "", source)
                    return
        try:
            metadata = read_define_metadata(self.path)
        except (OSError, ET.ParseError, ValueError, LookupError) as exc:
            logger.warning("Unable to parse define.xml %s: %s",
                           self.path if isinstance(self.path, Path) else "(contained record)", exc)
            error = str(exc)
        self.signals.completed.emit(self, metadata, error, source)


class IcsrTaskSignals(QObject):
    completed = Signal(object, object, object, object, object)


class IcsrTask(QRunnable):
    def __init__(self, path: Path | bytes) -> None:
        super().__init__()
        self.path = path
        self.signals = IcsrTaskSignals()

    def run(self) -> None:
        cases = None
        source = None
        error = ""
        source_error = ""
        try:
            cases = parse_icsr(self.path)
        except (OSError, ET.ParseError, ValueError, UnicodeError, LookupError) as exc:
            logger.warning("Unable to read ICSR XML %s: %s",
                           self.path if isinstance(self.path, Path) else "(contained record)", exc)
            error = str(exc)
        try:
            source = read_xml_source(self.path)
        except (OSError, UnicodeError, ValueError, LookupError) as exc:
            logger.warning("Unable to read ICSR XML source %s: %s",
                           self.path if isinstance(self.path, Path) else "(contained record)", exc)
            source_error = str(exc)
        self.signals.completed.emit(self, cases, source, error, source_error)


@dataclass(frozen=True)
class NonEctdFolder:
    path: Path
    application_path: Path
    event: LifecycleEvent
    is_unindexed_group: bool = False


def _application_summary_tooltip(overridden: bool, source: str) -> str:
    if overridden:
        return "User-entered value; retained when suggestions are refreshed."
    return "Suggested from: " + source if source else "No suggested value identified."


def _identity_path_key(path: Path) -> str:
    return "path-sha256:" + RegulatoryMetadataStore._identity(path)


def _identity_record_path_key(application_path: Path, record_path: Path) -> str:
    return _identity_record_key(RegulatoryMetadataStore._identity(application_path), record_path)


def _identity_record_key(application_hash: str, record_path: Path) -> str:
    return "record-path-sha256:{}:{}".format(application_hash, RegulatoryMetadataStore._identity(record_path))


def _identity_model_keys(
    models: Iterable[SubmissionModel], *, include_products: bool,
) -> Dict[IdentityKind, List[str]]:
    models = list(models)
    linked = {str(local_path(path)).casefold() for model in models for path in model.ectd_sources}
    keys: Dict[IdentityKind, List[str]] = {"products": [], "applications": [], "records": []}
    for model in models:
        if include_products and (model.workspace_product or str(local_path(model.folder_path)).casefold() not in linked):
            keys["products"].append(_identity_path_key(model.folder_path))
        if not model.workspace_product:
            keys["applications"].append(_identity_path_key(model.folder_path))
        keys["applications"].extend(_identity_path_key(path) for path in model.ectd_sources)
        application_hash = RegulatoryMetadataStore._identity(model.folder_path)

        def visit(nodes: List[SubmissionNode]) -> None:
            for node in nodes:
                if isinstance(node, SectionNode):
                    visit(node.children)
                elif node.has_reference and node.document_path is not None and not node.path_error:
                    keys["records"].append(_identity_record_key(application_hash, node.document_path))

        for sequence in model.sequences:
            keys["records"].append("sequence:{}:{}".format(application_hash, sequence.number))
            visit(sequence.nodes)
    return keys


def _register_identity_keys(
    registry: Optional[IdentityRegistry], keys: Dict[IdentityKind, List[str]],
) -> None:
    if registry is None:
        return
    try:
        registry.ensure_identities(keys)
    except IdentityRegistryError:
        logger.error("Unable to persist stable identities; existing application behavior is unchanged.",
                     extra={"identity_event": "unavailable"})


LOCAL_METADATA_NOTICE = (
    "Changes affect URV's display only. Metadata overrides and notes are stored locally; "
    "source files are not changed."
)


def _confirm_high_confidence_application_id(parent: QWidget, value: str) -> bool:
    return QMessageBox.question(
        parent, "Application ID Detected with High Confidence",
        "This Application ID was obtained from structured submission metadata and is considered highly reliable.\n\n"
        "Current Value:\n{}\n\nChanging this value will create a user override and may affect "
        "filtering, grouping, chronology views, and application-based reports.\n\nContinue editing?".format(value),
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Cancel,
    ) == QMessageBox.StandardButton.Yes


class ApplicationRegulatoryEditor(QDialog):
    def __init__(
        self, application_name: str, values: dict, sources: dict,
        overridden: set[str], parent: Optional[QWidget] = None, *, high_confidence_id: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Application Regulatory Information")
        self.resize(600, 350)
        self.fields: Dict[str, QLineEdit] = {}
        self.original_values: Dict[str, str] = {}
        self.changes: Dict[str, str] = {}
        self.high_confidence_id = high_confidence_id
        self._application_id_edit_confirmed = False
        layout = QVBoxLayout(self)
        application_label = QLabel(application_name)
        application_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(application_label)
        note = QLabel("Suggested values should be reviewed. User edits take precedence.\n" + LOCAL_METADATA_NOTICE)
        note.setWordWrap(True)
        layout.addWidget(note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        form = QFormLayout(content)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        for heading, fields in FIELD_GROUPS:
            label = QLabel(heading)
            label.setStyleSheet("font-weight: bold;")
            form.addRow(label)
            for key, title in fields:
                value = values[key]
                field = QLineEdit(value)
                field.setObjectName("applicationSummary_" + key)
                field.setToolTip(_application_summary_tooltip(key in overridden, sources.get(key, "")))
                self.fields[key] = field
                self.original_values[key] = value
                if key == "application_id" and high_confidence_id and value:
                    field.setReadOnly(True)
                    row = QWidget()
                    row_layout = QHBoxLayout(row)
                    row_layout.setContentsMargins(0, 0, 0, 0)
                    row_layout.addWidget(field)
                    self.application_id_edit_button = QPushButton("Edit...")
                    self.application_id_edit_button.clicked.connect(self._unlock_application_id)
                    row_layout.addWidget(self.application_id_edit_button)
                    form.addRow(title + ":", row)
                else:
                    form.addRow(title + ":", field)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Save Local Overrides")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def _unlock_application_id(self) -> None:
        if _confirm_high_confidence_application_id(self, self.original_values["application_id"]):
            self._application_id_edit_confirmed = True
            self.fields["application_id"].setReadOnly(False)
            self.fields["application_id"].setFocus()
            self.application_id_edit_button.setEnabled(False)

    def update_suggestions(self, values: dict, sources: dict, overridden: set[str]) -> None:
        for key, field in self.fields.items():
            if field.text() != self.original_values[key]:
                continue
            value = values[key]
            field.setText(value)
            self.original_values[key] = value
            field.setToolTip(_application_summary_tooltip(key in overridden, sources.get(key, "")))

    def accept(self) -> None:
        changes: Dict[str, str] = {}
        for key, field in self.fields.items():
            value = field.text()
            if value == self.original_values[key]:
                continue
            if key == "application_id":
                try:
                    value = normalize_application_ids(value)
                except ValueError as error:
                    QMessageBox.warning(self, "Invalid Application ID", str(error))
                    field.setFocus()
                    return
                if (self.high_confidence_id and not self._application_id_edit_confirmed and self.original_values[key]
                        and value != self.original_values[key]
                        and not _confirm_high_confidence_application_id(self, self.original_values[key])):
                    return
            changes[key] = value
        self.changes = changes
        super().accept()


class RegulatorySummaryEditDialog(QDialog):
    def __init__(self, event: LifecycleEvent, parent: Optional[QWidget]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Record Details")
        self.resize(500, 400)
        self.event = event
        self._reset_requested = False
        self._application_id_edit_confirmed = False
        self.initial_values = {
            "title": event.event_title,
            "format": "Folder" if event.is_folder or event.format_override == "eCTD" else event.record_format,
            "date": event.event_date.isoformat() if event.event_date else "",
            "date_source": event.date_source,
            "application_id": event.application_id,
            "associated_sequence": event.associated_sequence or "",
            "user_notes": event.user_notes or "",
            "author": event.author or "",
            "description": event.description or "",
        }
        layout = QVBoxLayout(self)
        self.notice = QLabel(LOCAL_METADATA_NOTICE)
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        form = QFormLayout()
        self.fields: Dict[str, QLineEdit] = {}
        for key, label in (
            ("title", "Title"),
            ("format", "File Format"),
            ("date", "Record Date (YYYY MMM DD)"),
            ("application_id", "Application ID"),
            ("author", "Author"),
            ("description", "Description"),
            ("associated_sequence", "Associated sequence(s)"),
            ("date_source", "Date source"),
        ):
            value = self.initial_values[key]
            field = QLineEdit(format_known_date(value) if key == "date" else value)
            if key == "format":
                field.setReadOnly(True)
            self.fields[key] = field
            if (key == "application_id" and event.application_id
                    and event.application_id_confidence == ApplicationIdConfidence.HIGH):
                field.setReadOnly(True)
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.addWidget(field)
                self.application_id_edit_button = QPushButton("Edit...")
                self.application_id_edit_button.clicked.connect(self._unlock_application_id)
                row_layout.addWidget(self.application_id_edit_button)
                form.addRow(label + ":", row)
            else:
                form.addRow(label + ":", field)
        self.notes = QPlainTextEdit()
        self.notes.setPlainText(self.initial_values["user_notes"])
        form.addRow("User notes:", self.notes)
        layout.addLayout(form)
        show_original = QPushButton("Show Original Values")
        show_original.clicked.connect(self._show_original_values)
        layout.addWidget(show_original)
        reset = QPushButton("Reset Editable Fields to Extracted Values")
        reset.clicked.connect(self._reset_to_original)
        layout.addWidget(reset)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Save Local Overrides")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _show_original_values(self) -> None:
        original = self.event.original_extracted_values
        lines = []
        for key, label in (
            ("event_title", "Title"), ("date", "Record date"),
            ("application_id", "Application ID"), ("author", "Author"),
            ("description", "Description"), ("associated_sequence", "Associated sequence(s)"),
            ("date_source", "Date source"),
        ):
            value = original.get(key) or "Not provided"
            lines.append("{}: {}".format(label, value))
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Original Extracted Values")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText("\n".join(lines))
        dialog.exec()

    def _unlock_application_id(self) -> None:
        if _confirm_high_confidence_application_id(self, self.event.application_id):
            self._application_id_edit_confirmed = True
            self.fields["application_id"].setReadOnly(False)
            self.fields["application_id"].setFocus()
            self.application_id_edit_button.setEnabled(False)

    def _values(self) -> Dict[str, str]:
        values = {key: field.text().strip() for key, field in self.fields.items() if key != "format"}
        if values["date"]:
            values["date"] = parse_date_input(values["date"]).isoformat()
        values["application_id"] = normalize_application_ids(values["application_id"])
        values["user_notes"] = self.notes.toPlainText().strip()
        return values

    def _reset_to_original(self) -> None:
        original = self.event.original_extracted_values
        for key, original_key in (
            ("title", "event_title"), ("date", "date"),
            ("application_id", "application_id"),
            ("date_source", "date_source"),
            ("associated_sequence", "associated_sequence"),
            ("author", "author"), ("description", "description"),
        ):
            value = original.get(original_key) or ""
            self.fields[key].setText(format_known_date(value) if key == "date" else value)
        self.notes.setPlainText(original.get("user_notes") or "")
        self._reset_requested = True

    def overrides(self) -> Dict[str, Optional[str]]:
        values = self._values()
        original_keys = {
            "title": "event_title", "date": "date",
            "application_id": "application_id",
            "date_source": "date_source",
            "associated_sequence": "associated_sequence", "user_notes": "user_notes",
            "author": "author", "description": "description",
        }
        result: Dict[str, Optional[str]] = {}
        for key, value in values.items():
            if not self._reset_requested and value == self.initial_values[key]:
                continue
            original = self.event.original_extracted_values.get(original_keys[key]) or ""
            result[key] = None if self._reset_requested and value == original else value
        if "date_source" in result:
            if "date" in result:
                date_overridden = result["date"] is not None
            else:
                date_overridden = "date" in self.event.user_override_values
            automatic_source = (
                "user_override" if date_overridden
                else self.event.original_extracted_values.get("date_source") or ""
            )
            result["date_source"] = (
                None if values["date_source"] == automatic_source
                else values["date_source"]
            )
        return result

    def accept(self) -> None:
        value = self.fields["date"].text().strip()
        if value:
            try:
                parse_date_input(value)
            except ValueError:
                QMessageBox.warning(
                    self, "Invalid Record Date",
                    "Enter a valid date in YYYY MMM DD format, or leave it blank.",
                )
                return
        try:
            application_id = normalize_application_ids(self.fields["application_id"].text())
        except ValueError as error:
            QMessageBox.warning(self, "Invalid Application ID", str(error))
            return
        if (not self._application_id_edit_confirmed and application_id != self.event.application_id and self.event.application_id
                and self.event.application_id_confidence == ApplicationIdConfidence.HIGH):
            if not _confirm_high_confidence_application_id(self, self.event.application_id):
                return
        super().accept()


def _summary_worker(request_path: str, report_path: str) -> int:
    try:
        request = json.loads(Path(request_path).read_text(encoding="utf-8"))
        if any(any((Path(sequence["folder"]) / name).is_file()
                   for name in ("index.xml", "submissionunit.xml"))
               for sequence in request["sequences"]):
            application = load_submission(Path(request["folder"]))
            correspondence = Path(request["correspondence"]) if request["correspondence"] else None
            refreshed = build_request(application, correspondence)
            for key in ("content_folders", "content_files", "content_exclusions", "excluded_document_roots"):
                if key in request:
                    refreshed[key] = request[key]
            request = refreshed
        result = extract_suggestions(request, extract_fda_1571_xfa_fields)
        Path(report_path).write_text(json.dumps(result), encoding="utf-8")
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ET.ParseError):
        logger.exception("Application summary refresh failed")
        return 1


class SearchTaskSignals(QObject):
    progress = Signal(int, int, int)
    completed = Signal(int, str, object, object, object)


class SearchTask(QRunnable):
    def __init__(
        self,
        generation: int,
        mode: str,
        query: str,
        candidates: List[SearchCandidate],
        text_cache: Dict[str, List[str]],
        pdf_backend: Literal["pdfium"] = "pdfium",
    ) -> None:
        super().__init__()
        self.generation = generation
        self.mode = mode
        self.query = query
        self.candidates = candidates
        self.text_cache = text_cache
        self.pdf_backend: Literal["pdfium"] = pdf_backend
        self.signals = SearchTaskSignals()
        self.cancelled = Event()

    @staticmethod
    def _read_document(
        path: Path,
        query: str = "",
        cancelled: Event | None = None,
        backend: Literal["pdfium"] = "pdfium",
    ) -> Tuple[List[str], List[List[Tuple[float, float]]]]:
        suffix = path.suffix.casefold()
        if suffix == ".xml":
            return [read_xml_source(path)], [[]]
        if suffix in (TEXT_SUFFIXES | {".docx", ".eml", ".msg"}):
            return [extract_non_pdf_text(path)], [[]]
        if suffix == ".pdf":
            result = search_pdf(path, query, cancelled, backend=backend)
            return (
                [page.text for page in result.pages],
                [] if result.extracted_form else
                [list(page.match_locations) for page in result.pages],
            )
        raise ValueError("Text search is not supported for this file type.")

    @staticmethod
    def _read_pdf_locations(
        path: Path,
        query: str,
        cancelled: Event | None = None,
        backend: Literal["pdfium"] = "pdfium",
    ) -> List[List[Tuple[float, float]]]:
        result = search_pdf(path, query, cancelled, backend=backend)
        if result.extracted_form:
            return []
        return [list(page.match_locations) for page in result.pages]

    def _search_container_names(self, candidate: SearchCandidate, errors: List[Tuple[str, str]]) -> List[SearchHit]:
        hits: List[SearchHit] = []
        pending: list[tuple[ContentSource, int]] = [(DiskFileSource(candidate.document_path), 0)]
        visited = 0
        folded_query = self.query.casefold()
        while pending and not self.cancelled.is_set():
            source, depth = pending.pop()
            visited += 1
            if visited > 1000 or depth > 16:
                errors.append((str(candidate.document_path), "Nested container search exceeds the supported limit."))
                break
            try:
                suffix = Path(source.name).suffix.casefold()
                if suffix == ".zip":
                    index = zip_index(source)
                    children = [child for entries in index.children.values() for child in entries]
                else:
                    parent = source.record if isinstance(source, EmailAttachmentSource) else source
                    children = [EmailAttachmentSource(record) for record in read_email(parent).children]
            except (OSError, ValueError, RuntimeError, LookupError, zipfile.BadZipFile) as error:
                errors.append((str(candidate.document_path), "Unable to search {}: {}".format(source.name, error)))
                continue
            for child in children:
                if folded_query in child.name.casefold():
                    if len(hits) >= 10_000:
                        errors.append((str(candidate.document_path), "Container search results are limited to 10,000 matches."))
                        return hits
                    archive_path = (child.entry_path if isinstance(child, ZipFolderSource) else
                                    child.entry_name if isinstance(child, ZipEntrySource) else child.name)
                    hits.append(SearchHit(
                        candidate.sequence_number, candidate.sequence_title, child.name,
                        candidate.document_path, 0, child.name, 0,
                        application_title=candidate.application_title,
                        application_path=candidate.application_path,
                        record_type=record_format(Path(child.name), is_folder=isinstance(child, ZipFolderSource)),
                        location_label="Contained in {}: {}".format(source.name, archive_path),
                        match_source="container_name", content_source=child,
                    ))
                if (not isinstance(child, ZipFolderSource)
                        and not (isinstance(child, EmailAttachmentSource) and child.record.limitation)
                        and Path(child.name).suffix.casefold() in {".zip", ".eml", ".msg"}):
                    pending.append((child, depth + 1))
        return hits

    def run(self) -> None:
        cache_updates: Dict[str, List[str]] = {}
        errors: List[Tuple[str, str]] = []
        hits: List[SearchHit] = []
        folded_query = self.query.casefold()
        total = len(self.candidates)

        for candidate_index, candidate in enumerate(self.candidates, start=1):
            if self.cancelled.is_set():
                break
            path = candidate.document_path
            if (folded_query and not path.is_dir()
                    and path.suffix.casefold() in {".zip", ".eml", ".msg"}):
                hits.extend(self._search_container_names(candidate, errors))
            cache_key = str(path.resolve()).casefold()
            spl_document: SplDocument | None = None
            spl_failed = False
            if path.suffix.casefold() == ".xml" and not candidate.metadata_only:
                try:
                    if is_spl(path):
                        spl_document = parse_spl(path, include_images=False)
                except (OSError, ValueError, ET.ParseError, UnicodeError, LookupError) as error:
                    errors.append((str(path), "Unable to extract SPL content: {}".format(error)))
                    spl_failed = True
            if spl_document is not None:
                page_texts = [section.title + "\n" + section.text for section in spl_document.all_sections()]
                cache_updates[cache_key] = page_texts
            else:
                page_texts = ([] if candidate.metadata_only or spl_failed or path.suffix.casefold() == ".zip"
                              else self.text_cache.get(cache_key))
            locations: List[List[Tuple[float, float]]] = []
            if page_texts is None:
                try:
                    page_texts, locations = self._read_document(
                        path, self.query, self.cancelled, self.pdf_backend
                    )
                    cache_updates[cache_key] = page_texts
                except PdfSearchCancelled:
                    self.cancelled.set()
                    break
                except (
                    OSError,
                    RuntimeError,
                    ValueError,
                    ET.ParseError,
                    UnicodeDecodeError,
                    LookupError,
                ) as error:
                    errors.append((str(path), str(error)))
                    page_texts = []
            elif self.query and path.suffix.casefold() == ".pdf":
                try:
                    if self.pdf_backend == "pdfium":
                        page_texts, locations = self._read_document(
                            path, self.query, self.cancelled, self.pdf_backend
                        )
                        cache_updates[cache_key] = page_texts
                    else:
                        locations = self._read_pdf_locations(
                            path, self.query, self.cancelled, self.pdf_backend
                        )
                except PdfSearchCancelled:
                    self.cancelled.set()
                    break
                except (
                    OSError,
                    RuntimeError,
                    ValueError,
                ) as error:
                    errors.append((str(path), str(error)))
            is_safety_report = candidate.record_type == "ICSR XML"
            if (folded_query and path.suffix.casefold() == ".xml"
                    and not candidate.metadata_only and spl_document is None):
                try:
                    is_safety_report = is_icsr(path)
                except (OSError, ValueError, UnicodeError, LookupError) as error:
                    errors.append((str(path), str(error)))
            if folded_query:
                content_matched = False
                extracted_form = path.suffix.casefold() == ".pdf" and bool(page_texts) and not locations
                for page_index, page_text in enumerate(page_texts):
                    if self.cancelled.is_set():
                        break
                    search_spans = (
                        search_text_spans(page_text, self.query, self.cancelled)
                        if path.suffix.casefold() == ".pdf" else None
                    )
                    folded_text = page_text.casefold() if search_spans is None else ""
                    if path.suffix.casefold() == ".pdf" and search_spans is None:
                        logger.info(
                            "PDF text matching fallback "
                            "(reason=normalized_offset_mapping_unavailable)"
                        )
                    offset = 0
                    match_ordinal = 0
                    span_index = 0
                    while True:
                        if self.cancelled.is_set():
                            break
                        if search_spans is not None:
                            if span_index >= len(search_spans):
                                break
                            match_offset, match_end = search_spans[span_index]
                            span_index += 1
                        else:
                            match_offset = folded_text.find(folded_query, offset)
                            if match_offset < 0:
                                break
                            match_end = match_offset + len(self.query)
                        content_matched = True
                        snippet_start = max(0, match_offset - 70)
                        snippet_end = min(
                            len(page_text), match_end + 100
                        )
                        snippet = " ".join(
                            page_text[snippet_start:snippet_end].split()
                        )
                        location = (
                            locations[page_index][match_ordinal]
                            if page_index < len(locations)
                            and match_ordinal < len(locations[page_index])
                            else None
                        )
                        hits.append(
                            SearchHit(
                                sequence_number=candidate.sequence_number,
                                sequence_title=candidate.sequence_title,
                                document_title=candidate.document_title,
                                document_path=path,
                                page_number=0 if extracted_form else page_index + 1,
                                snippet=snippet,
                                match_index=match_ordinal,
                                location=location,
                                application_title=candidate.application_title,
                                application_path=candidate.application_path,
                                record_type=("Structured Product Labeling" if spl_document is not None
                                             else "ICSR XML" if is_safety_report
                                             else candidate.record_type or record_format(path)),
                                location_label=("Extracted form data" if extracted_form else
                                                spl_document.all_sections()[page_index].title
                                                if spl_document is not None else candidate.location_label or str(path)),
                                match_source=("extracted_form" if extracted_form else
                                              "spl_section" if spl_document is not None else "content"),
                            )
                        )
                        match_ordinal += 1
                        offset = match_offset + max(1, len(folded_query))
                    if self.cancelled.is_set():
                        break
                if self.cancelled.is_set():
                    break
                metadata_text = candidate.metadata_text + ("\n" + path.name if path.suffix.casefold() == ".zip" else "")
                if spl_document is not None:
                    metadata_text += "\n" + "\n".join(
                        "{}: {}".format(label, value) for label, value in spl_document.fields
                        if value != "Not Available")
                if is_safety_report and not content_matched and not candidate.metadata_only:
                    try:
                        cases = parse_icsr(path)
                        metadata_text += "\n" + "\n".join(
                            "{}: {}".format(label, value)
                            for case in cases for _section, rows in case.sections
                            for label, value in rows
                        )
                    except (OSError, ET.ParseError, ValueError, UnicodeError, LookupError) as error:
                        errors.append((str(path), "Unable to extract ICSR metadata: {}".format(error)))
                if not content_matched and folded_query in metadata_text.casefold():
                    offset = metadata_text.casefold().find(folded_query)
                    snippet = " ".join(metadata_text[max(0, offset - 70):offset + len(self.query) + 100].split())
                    hits.append(SearchHit(
                        candidate.sequence_number, candidate.sequence_title,
                        candidate.document_title, path, 0, snippet, 0,
                        application_title=candidate.application_title,
                        application_path=candidate.application_path,
                        record_type=("Structured Product Labeling" if spl_document is not None else
                                     "ICSR XML" if is_safety_report else candidate.record_type or record_format(path)),
                        location_label=candidate.location_label or str(path),
                        match_source="spl_metadata" if spl_document is not None else "metadata",
                    ))
            self.signals.progress.emit(self.generation, candidate_index, total)

        if self.cancelled.is_set():
            self.signals.completed.emit(self.generation, self.mode, [], {}, [])
        else:
            self.signals.completed.emit(
                self.generation, self.mode, hits, cache_updates, errors
            )


def _sequence_application_numbers(sequence: SubmissionSequence) -> List[str]:
    metadata = sequence.metadata
    return list(dict.fromkeys(
        record.application_number for record in (metadata.applications if metadata else [])
        if record.application_number and
        (not record.sequence_number or record.sequence_number == sequence.number)
    ))


def _submission_search_documents(
    application: SubmissionModel,
    sequence_numbers: Optional[set[str]] = None,
) -> List[SearchCandidate]:
    candidates: List[SearchCandidate] = []

    def append_nodes(
        nodes: List[SubmissionNode],
        sequence_number: str,
        sequence_title: str,
        application_ids: str,
    ) -> None:
        for node in nodes:
            if isinstance(node, SectionNode):
                append_nodes(node.children, sequence_number, sequence_title, application_ids)
            elif (
                node.has_reference
                and node.path_error is None
                and node.document_path is not None
            ):
                candidates.append(
                    SearchCandidate(
                        application_title=application.product_id,
                        application_path=application.folder_path,
                        sequence_number=sequence_number,
                        sequence_title=sequence_title,
                        document_title=node.title or node.document_path.name,
                        document_path=node.document_path,
                        metadata_text="\n".join(filter(None, (node.title, application_ids))),
                    )
                )

    for sequence in application.sequences:
        if sequence_numbers is not None and sequence.number not in sequence_numbers:
            continue
        append_nodes(
            sequence.nodes,
            sequence.number,
            "Sequence {}".format(sequence.number),
            structured_application_ids(
                (record.application_type or "", record.application_number or "")
                for record in (sequence.metadata.applications if sequence.metadata else [])
                if not record.sequence_number or record.sequence_number == sequence.number
            ).identifier,
        )
    return candidates


def _search_worker() -> int:
    """Run application-wide text extraction outside the GUI process."""
    try:
        request = json.load(sys.stdin)
        candidates = [
            SearchCandidate(
                item["application_title"], Path(item["application_path"]),
                item["sequence_number"], item["sequence_title"],
                item["document_title"], Path(item["document_path"]),
                item.get("record_type", ""), item.get("location_label", ""),
                item.get("metadata_text", ""), item.get("metadata_only", False),
            )
            for item in request["candidates"]
        ]
        errors: List[Tuple[str, str]] = []
        for snapshot in request.get("study_applications", []):
            application = application_from_snapshot(snapshot)
            catalog = build_study_catalog(application, as_of_sequence=request.get("study_sequence_number"))
            hidden_studies = set(snapshot.get("hidden_studies", []))
            if hidden_studies:
                catalog = replace(catalog, studies=tuple(
                    study for study in catalog.studies if study.key not in hidden_studies
                ))
            metadata = catalog.document_metadata()
            candidates = [
                replace(candidate, metadata_text=candidate.metadata_text + "\n" + metadata.get(
                    (candidate.sequence_number, candidate.document_path), "",
                ))
                if candidate.application_path == application.folder_path
                else candidate
                for candidate in candidates
            ]
            errors.extend((str(application.folder_path), warning) for warning in catalog.warnings)
        seen = {
            (str(candidate.application_path.resolve()).casefold(),
             str(candidate.document_path.resolve()).casefold())
            for candidate in candidates
        }
        for sequence in request.get("sequence_roots", []):
            root = Path(sequence["path"])
            if not root.is_dir():
                errors.append((str(root), "Sequence folder does not exist."))
                continue
            def sequence_error(error: OSError) -> None:
                errors.append((str(error.filename or root), str(error)))
            for directory, _, filenames in walk_content(
                root, onerror=sequence_error,
                excluded_roots=tuple(Path(path) for path in sequence.get("excluded_roots", [])),
            ):
                for filename in sorted(filenames, key=str.casefold):
                    path = Path(directory) / filename
                    if path.suffix.casefold() != ".xml":
                        continue
                    key = (str(Path(sequence["application_path"]).resolve()).casefold(),
                           str(path.resolve()).casefold())
                    if key in seen:
                        continue
                    try:
                        safety = is_icsr(path)
                        labeling = not safety and is_spl(path)
                        if not safety and not labeling:
                            continue
                    except (OSError, ValueError, UnicodeError, LookupError) as error:
                        errors.append((str(path), str(error)))
                        continue
                    seen.add(key)
                    candidates.append(SearchCandidate(
                        sequence["application_title"], Path(sequence["application_path"]),
                        sequence["number"], "Sequence {}".format(sequence["number"]),
                        path.name, path, record_type="ICSR XML" if safety else "Structured Product Labeling",
                    ))
        for folder in request["correspondence"]:
            root = Path(folder["path"])
            if not root.is_dir():
                errors.append((str(root), "Non-eCTD folder does not exist."))
                continue
            def onerror(error: OSError) -> None:
                errors.append((str(error.filename or root), str(error)))
            for directory, _, filenames in walk_content(
                root, onerror=onerror,
                excluded_roots=tuple(Path(path) for path in folder.get("excluded_roots", [])),
            ):
                for filename in sorted(filenames, key=str.casefold):
                    path = Path(directory) / filename
                    if path.suffix.casefold() not in EXTRACTABLE_SUFFIXES | {".zip"}:
                        errors.append((str(path), "Text search is not supported for this file type."))
                        continue
                    key = (str(Path(folder["application_path"]).resolve()).casefold(),
                           str(path.resolve()).casefold())
                    if key in seen:
                        continue
                    seen.add(key)
                    candidates.append(SearchCandidate(
                        folder["application_title"], Path(folder["application_path"]),
                        "__correspondence__", folder.get("record_type", "Correspondence"), path.stem, path,
                        metadata_only=path.suffix.casefold() == ".zip",
                    ))
        def send(message: dict) -> None:
            print(json.dumps(message, ensure_ascii=True), flush=True)

        task = SearchTask(
            request["generation"], request["mode"], request["query"], candidates, {},
            pdf_backend="pdfium",
        )
        task.signals.progress.connect(
            lambda generation, completed, total: send(
                {"type": "progress", "completed": completed, "total": total}
            )
        )
        def completed(_generation: int, _mode: str, hits: list, _cache: dict, task_errors: list) -> None:
            serialized = []
            for hit in hits:
                row = asdict(hit)
                row["document_path"] = str(hit.document_path)
                row["application_path"] = str(hit.application_path) if hit.application_path else None
                row["content_source"] = source_to_data(hit.content_source) if hit.content_source is not None else None
                serialized.append(row)
                if len(serialized) == 250:
                    send({"type": "hits", "hits": serialized})
                    serialized = []
            if serialized:
                send({"type": "hits", "hits": serialized})
            send({"type": "completed", "errors": errors + task_errors})
        task.signals.completed.connect(completed)
        task.run()
        return 0
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError):
        logger.exception("Application search worker failed")
        return 1


class SelectablePdfView(QPdfView):
    """PDF view with text selection layered over Qt's document rendering."""

    def __init__(self) -> None:
        super().__init__()
        self._selection: List[Tuple[int, QPdfSelection]] = []
        self.user_link_regions: List[Tuple[int, QRectF, bool]] = []
        self._page_text: Dict[int, QPdfSelection] = {}
        self._selection_anchor: Optional[Tuple[int, QPointF]] = None
        self._press_position: Optional[QPoint] = None
        self._drag_position: Optional[QPoint] = None
        self._selecting = False
        self._selection_scroll_timer = QTimer(self)
        self._selection_scroll_timer.setInterval(50)
        self._selection_scroll_timer.timeout.connect(self._scroll_selection)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def clear_text_selection(self) -> None:
        self._selection_scroll_timer.stop()
        self._selection.clear()
        self._selection_anchor = None
        self._press_position = None
        self._drag_position = None
        self._selecting = False
        self.viewport().update()

    def clear_document_text(self) -> None:
        self.clear_text_selection()
        self._page_text.clear()
        self.user_link_regions.clear()

    def _page_rectangles(self) -> List[QRectF]:
        document = self.document()
        if document is None or document.status() != QPdfDocument.Status.Ready:
            return []
        screen = QApplication.primaryScreen()
        if screen is None:
            return []
        scale = screen.logicalDotsPerInch() / 72.0 * self.zoomFactor()
        margins = self.documentMargins()
        sizes = [
            (document.pagePointSize(page) * scale).toSize()
            for page in range(document.pageCount())
        ]
        if not sizes:
            return []
        # Match QPdfView's centered, vertically stacked custom-zoom layout.
        document_width = (
            max(size.width() for size in sizes) + margins.left() + margins.right()
        )
        layout_width = max(document_width, self.viewport().width())
        top = margins.top() - self.verticalScrollBar().value()
        horizontal_scroll = self.horizontalScrollBar().value()
        rectangles = []
        for size in sizes:
            left = (layout_width - size.width()) // 2 - horizontal_scroll
            rectangles.append(QRectF(left, top, size.width(), size.height()))
            top += size.height() + self.pageSpacing()
        return rectangles

    def pdf_position(
        self, position: QPoint, nearest: bool = False
    ) -> Optional[Tuple[int, QPointF]]:
        document = self.document()
        if document is None:
            return None
        rectangles = self._page_rectangles()
        if not rectangles:
            return None
        point = QPointF(position)
        page = next(
            (index for index, rect in enumerate(rectangles) if rect.contains(point)),
            None,
        )
        if page is None:
            if not nearest:
                return None
            page = min(
                range(len(rectangles)),
                key=lambda index: (
                    max(rectangles[index].top() - point.y(), 0.0,
                        point.y() - rectangles[index].bottom())
                ),
            )
        rect = rectangles[page]
        size = document.pagePointSize(page)
        return page, QPointF(
            max(
                0.0,
                min(size.width(), (point.x() - rect.left()) * size.width() / rect.width()),
            ),
            max(
                0.0,
                min(size.height(), (point.y() - rect.top()) * size.height() / rect.height()),
            ),
        )

    def _nearest_text_point(
        self, all_text: QPdfSelection, point: QPointF
    ) -> Optional[QPointF]:
        bounds = all_text.bounds()
        if not bounds:
            return None
        rectangles = [polygon.boundingRect() for polygon in bounds]
        aligned = [
            item for item in rectangles
            if item.top() <= point.y() <= item.bottom()
        ] or rectangles
        rect = min(
            aligned,
            key=lambda item: (
                max(item.left() - point.x(), 0.0, point.x() - item.right()) ** 2
                + max(item.top() - point.y(), 0.0, point.y() - item.bottom()) ** 2
            ),
        )
        return QPointF(
            max(rect.left(), min(rect.right(), point.x())),
            max(rect.top(), min(rect.bottom(), point.y())),
        )

    @staticmethod
    def _text_position_key(
        all_text: QPdfSelection, point: QPointF
    ) -> Optional[Tuple[int, float]]:
        rectangles = [polygon.boundingRect() for polygon in all_text.bounds()]
        if not rectangles:
            return None
        aligned = [
            index for index, item in enumerate(rectangles)
            if item.top() <= point.y() <= item.bottom()
        ]
        candidates = aligned or list(range(len(rectangles)))
        index = min(
            candidates,
            key=lambda item: (
                max(rectangles[item].left() - point.x(), 0.0,
                    point.x() - rectangles[item].right()) ** 2
                + max(rectangles[item].top() - point.y(), 0.0,
                      point.y() - rectangles[item].bottom()) ** 2
            ),
        )
        rect = rectangles[index]
        offset = point.x() if rect.width() >= rect.height() else point.y()
        return index, offset

    def _update_selection(self, position: QPoint) -> None:
        document = self.document()
        target = self.pdf_position(position, nearest=True)
        anchor = self._selection_anchor
        if document is None or target is None or anchor is None:
            return
        first, last = (anchor, target) if anchor[0] <= target[0] else (target, anchor)
        selections: List[Tuple[int, QPdfSelection]] = []
        for page in range(first[0], last[0] + 1):
            if page not in self._page_text:
                self._page_text[page] = document.getAllText(page)
            all_text = self._page_text[page]
            bounds = all_text.bounds()
            if not bounds:
                continue
            if page != first[0] and page != last[0]:
                selection = all_text
            else:
                start = (
                    self._nearest_text_point(all_text, first[1])
                    if page == first[0] else bounds[0].boundingRect().center()
                )
                end = (
                    self._nearest_text_point(all_text, last[1])
                    if page == last[0] else bounds[-1].boundingRect().center()
                )
                if start is None or end is None:
                    continue
                if page == first[0] and page == last[0]:
                    start_key = self._text_position_key(all_text, start)
                    end_key = self._text_position_key(all_text, end)
                    if (start_key is not None and end_key is not None
                            and start_key > end_key):
                        start, end = end, start
                selection = document.getSelection(page, start, end)
                if page != first[0] and selection.isValid():
                    selection = document.getSelectionAtIndex(page, 0, selection.endIndex())
                elif page != last[0] and selection.isValid():
                    selection = document.getSelectionAtIndex(
                        page, selection.startIndex(),
                        all_text.endIndex() - selection.startIndex(),
                    )
            if selection.isValid() and selection.text():
                selections.append((page, selection))
        self._selection = selections
        self.viewport().update()

    def _scroll_selection(self) -> None:
        if not self._selecting or self._drag_position is None:
            self._selection_scroll_timer.stop()
            return
        position = self._drag_position
        height = self.viewport().height()
        delta = min(-1, (position.y() - 20) // 3) if position.y() < 20 else (
            max(1, (position.y() - height + 20) // 3)
            if position.y() > height - 20 else 0
        )
        if delta:
            scrollbar = self.verticalScrollBar()
            scrollbar.setValue(scrollbar.value() + delta)
            self._update_selection(position)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clear_text_selection()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._press_position = event.position().toPoint()
            self._selection_anchor = self.pdf_position(self._press_position)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        position = event.position().toPoint()
        if (
            self._selection_anchor is not None
            and self._press_position is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            if (
                (position - self._press_position).manhattanLength()
                >= QApplication.startDragDistance()
            ):
                self._selecting = True
            if self._selecting:
                self._drag_position = position
                self._update_selection(position)
                if position.y() < 20 or position.y() > self.viewport().height() - 20:
                    self._selection_scroll_timer.start()
                else:
                    self._selection_scroll_timer.stop()
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._selecting:
            self._update_selection(event.position().toPoint())
            self._selection_scroll_timer.stop()
            self._selection_anchor = None
            self._press_position = None
            self._drag_position = None
            self._selecting = False
            event.accept()
            return
        self._selection_anchor = None
        self._press_position = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.matches(QKeySequence.StandardKey.Copy) and self._selection:
            QApplication.clipboard().setText(
                "\n".join(selection.text() for _, selection in self._selection)
            )
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        document = self.document()
        if document is not None and document.status() == QPdfDocument.Status.Ready:
            with timing("PDF rendering (Qt paint)"):
                super().paintEvent(event)
        else:
            super().paintEvent(event)
        self._paint_user_links()
        if not self._selection:
            return
        document = self.document()
        if document is None:
            return
        rectangles = self._page_rectangles()
        painter = QPainter(self.viewport())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(48, 120, 220, 100))
        for page, selection in self._selection:
            if page >= len(rectangles):
                continue
            rect = rectangles[page]
            size = document.pagePointSize(page)
            painter.save()
            painter.translate(rect.topLeft())
            painter.scale(rect.width() / size.width(), rect.height() / size.height())
            for polygon in selection.bounds():
                painter.drawPolygon(polygon)
            painter.restore()
        painter.end()

    def _paint_user_links(self) -> None:
        document = self.document()
        if document is None or not self.user_link_regions:
            return
        rectangles = self._page_rectangles()
        painter = QPainter(self.viewport())
        for page, bounds, highlighted in self.user_link_regions:
            if page >= len(rectangles):
                continue
            rect = rectangles[page]
            size = document.pagePointSize(page)
            painter.save()
            painter.translate(rect.topLeft())
            painter.scale(rect.width() / size.width(), rect.height() / size.height())
            if highlighted:
                painter.fillRect(bounds, QColor(255, 190, 45, 100))
            painter.setPen(QColor("#4488bb"))
            painter.drawLine(bounds.bottomLeft(), bounds.bottomRight())
            painter.restore()
        painter.end()


class NumericTableItem(QTableWidgetItem):
    def __lt__(self, other: QTableWidgetItem) -> bool:
        def key(text: str) -> tuple[int, int, str]:
            return (0, int(text), "") if text.isdecimal() else (1, 0, text.casefold())

        return key(self.text()) < key(other.text())


class EmptyContentPanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.addStretch()
        self.message_label = QLabel("No content is available for this file.")
        self.message_label.setWordWrap(True)
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.message_label)
        self.open_external_button = QPushButton("Open in Default Application")
        self.open_external_button.setToolTip(
            "Available for existing local files; contained records cannot be opened directly."
        )
        self.open_external_button.setEnabled(False)
        self.open_external_button.hide()
        layout.addWidget(self.open_external_button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.details_label = QLabel()
        self.details_label.setTextFormat(Qt.TextFormat.PlainText)
        self.details_label.setWordWrap(True)
        self.details_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.details_label)
        layout.addStretch()

    def set_details(self, file_type: str, reason: str = "") -> None:
        details = ["File Type: " + file_type]
        if reason:
            details.append("Reason: " + reason)
        self.details_label.setText("\n".join(details))


class ContentReadSignals(QObject):
    completed = Signal(object, object, object, str)


class ZipIndexSignals(QObject):
    completed = Signal(object, object, str)


class ZipIndexTask(QRunnable):
    def __init__(self, source: ContentSource) -> None:
        super().__init__()
        self.source = source
        self.signals = ZipIndexSignals()

    def run(self) -> None:
        result = None
        error = ""
        try:
            result = zip_index(self.source)
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
            logger.warning("Unable to read ZIP archive: %s", exc)
            error = str(exc)
        self.signals.completed.emit(self, result, error)


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".ico", ".svg"}
MAX_IMAGE_PIXELS = 20_000_000


class ImageTaskSignals(QObject):
    completed = Signal(object, object, str)


class ImageTask(QRunnable):
    def __init__(self, source: Path | bytes) -> None:
        super().__init__()
        self.source = source
        self.signals = ImageTaskSignals()

    def run(self) -> None:
        buffer = None
        if isinstance(self.source, bytes):
            buffer = QBuffer()
            buffer.setData(QByteArray(self.source))
            if not buffer.open(QIODevice.OpenModeFlag.ReadOnly):
                self.signals.completed.emit(self, None, "Unable to open image data.")
                return
            reader = QImageReader(buffer)
        else:
            reader = QImageReader(str(self.source))
        reader.setAutoTransform(True)
        size = reader.size()
        if not size.isValid() or size.width() * size.height() > MAX_IMAGE_PIXELS:
            self.signals.completed.emit(self, None, "The image has invalid or unsupported dimensions.")
            return
        image = reader.read()
        if image.isNull():
            self.signals.completed.emit(self, None, reader.errorString())
        elif image.width() * image.height() > MAX_IMAGE_PIXELS:
            self.signals.completed.emit(self, None, "The image exceeds the supported dimensions.")
        else:
            self.signals.completed.emit(self, image, "")


class ContentReadTask(QRunnable):
    def __init__(self, source: ContentSource) -> None:
        super().__init__()
        self.source = source
        self.signals = ContentReadSignals()

    def run(self) -> None:
        data = None
        preview = None
        error = ""
        try:
            limit = (MAX_TEXT_BYTES if Path(self.source.name).suffix.casefold()
                     in TEXT_SUFFIXES | {".docx", ".eml", ".msg"} else MAX_FILE_BYTES)
            data = self.source.read(limit)
            if Path(self.source.name).suffix.casefold() in {".eml", ".msg"}:
                parent = self.source.record if isinstance(self.source, EmailAttachmentSource) else self.source
                preview = read_email(parent).preview()
        except (OSError, ValueError, RuntimeError, LookupError, zipfile.BadZipFile) as exc:
            logger.warning("Unable to read contained record: %s", exc)
            error = str(exc)
        self.signals.completed.emit(self, data, preview, error)


class DocxRenderSignals(QObject):
    completed = Signal(object, object, object, object, str)


class DocxRenderTask(QRunnable):
    def __init__(self, source: ContentSource, data: Optional[bytes] = None) -> None:
        super().__init__()
        self.source = source
        self.data = data
        self.signals = DocxRenderSignals()

    def run(self) -> None:
        pdf = None
        text = None
        navigation = ()
        error = ""
        try:
            if self.data is None:
                # Word can briefly deny reads while saving a replacement file.
                for attempt in range(10):
                    try:
                        self.data = self.source.read(MAX_TEXT_BYTES)
                        break
                    except PermissionError as exc:
                        if attempt == 9:
                            raise
                        logger.warning("Word source is temporarily unreadable; retrying: %s", exc)
                        time.sleep(0.2)
            data = self.data
            assert data is not None
            try:
                from docx_renderer import render_docx
                pdf = render_docx(data)
            except ImportError as exc:
                logger.warning("Advanced Word rendering is unavailable: %s", exc)
                error = "Advanced Word rendering is unavailable."
                text, navigation = extract_word_preview(data)
            except (OSError, ValueError, RuntimeError) as exc:
                error = str(exc)
                text, navigation = extract_word_preview(data)
        except (OSError, ValueError, RuntimeError, LookupError) as exc:
            error = str(exc)
        self.signals.completed.emit(self, pdf, text, navigation, error)


class ExtractedFormSignals(QObject):
    completed = Signal(object, object, str)


class ExtractedFormTask(QRunnable):
    def __init__(self, source: Path | bytes) -> None:
        super().__init__()
        self.source = source
        self.source_stamp: tuple[int, int] | None = None
        self.signals = ExtractedFormSignals()

    def run(self) -> None:
        form = None
        error = ""
        try:
            before = self.source.stat() if isinstance(self.source, Path) else None
            form = extract_xfa(self.source)
            if before is not None:
                after = self.source.stat()
                if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
                    raise ValueError("The source document changed during extraction.")
                self.source_stamp = (after.st_mtime_ns, after.st_size)
        except (OSError, RuntimeError, ValueError, ET.ParseError) as exc:
            logger.warning("Unable to extract dynamic form data: %s", exc)
            form = None
            error = str(exc)
        self.signals.completed.emit(self, form, error)


def _measure_document_load(function):
    @wraps(function)
    def wrapped(pane, document_path, *args, **kwargs):
        if document_path is None:
            pane._metric_load = None
            return function(pane, document_path, *args, **kwargs)
        pane._begin_metric_load(document_path.name)
        pane._metric_dispatching = True
        try:
            return function(pane, document_path, *args, **kwargs)
        finally:
            pane._metric_dispatching = False
            pane._finish_metric_load()
    return wrapped


def _measure_document_completion(active_attribute):
    def decorate(function):
        @wraps(function)
        def wrapped(pane, task, *args, **kwargs):
            active = task is getattr(pane, active_attribute)
            try:
                return function(pane, task, *args, **kwargs)
            finally:
                if active:
                    pane._finish_metric_load()
        return wrapped
    return decorate


class DocumentViewerPane(QWidget):
    """Reusable document preview pane with Qt PDF viewing and navigation."""

    PDF_PREVIEW_BUSY_RETRY_MS = 50
    PDF_PREVIEW_BUSY_TIMEOUT_SECONDS = 10.0
    PDF_FILE_SIZE_LIMIT_MESSAGE = (
        "This PDF exceeds URV's maximum supported file size of {} MiB.".format(
            MAX_FILE_BYTES // (1024 * 1024)
        )
    )
    PDF_PAGE_COUNT_LIMIT_MESSAGE = (
        "This PDF exceeds URV's maximum supported page count of {:,} pages.".format(
            MAX_PDF_PAGES
        )
    )
    PDF_PASSWORD_REQUIRED_MESSAGE = (
        "This PDF is password-protected and cannot be previewed without a password."
    )
    PDF_INVALID_MESSAGE = (
        "This PDF could not be opened because its structure is invalid or damaged."
    )
    PDF_MISSING_MESSAGE = (
        "The source PDF could not be found at its recorded location."
    )
    PDF_ACCESS_MESSAGE = (
        "URV could not access this PDF. Check the file location and permissions."
    )
    PDF_BUSY_MESSAGE = (
        "PDF inspection is temporarily unavailable. Please try opening the document again."
    )
    PDF_UNSUPPORTED_MESSAGE = (
        "This PDF contains features that URV cannot currently preview."
    )
    PDF_UNKNOWN_MESSAGE = (
        "URV could not display this PDF. The specific cause could not be determined."
    )

    remote_document_requested = Signal(object, int, object)
    search_requested = Signal(object, str, str)
    search_availability_changed = Signal()
    view_state_changed = Signal(object)
    define_document_requested = Signal(object, object)
    document_availability_changed = Signal(object, bool)
    reveal_requested = Signal(object)
    separate_window_requested = Signal(object)
    metrics_document_started = Signal(str)
    metrics_search_changing = Signal()
    dms_document_opened = Signal(str)

    @timed("viewer initialization")
    def __init__(
        self, settings: Optional[QSettings] = None,
        preference_settings: Optional[PreferenceSettings] = None,
    ) -> None:
        super().__init__()
        self._metric_load = None
        self._metric_dispatching = False
        self._metric_search_started = None
        self.settings = settings if settings is not None else QSettings("eCTD Viewer", "eCTD Viewer")
        self.preference_settings = preference_settings or PreferenceSettings(self.settings, None)
        self.repository_roots: tuple[Path, ...] = ()
        self.regional_adapters = default_regional_adapter_registry()
        self.study_application: Optional[SubmissionModel] = None
        self._bookmarks_manual_visibility: Optional[bool] = None
        self._restoring_bookmark_width = False
        self.document_path: Optional[Path] = None
        self.document_source: Optional[ContentSource] = None
        self.remote_dms_document: Optional[DmsRetrievedDocument] = None
        self._dms_open_pending = False
        self._dms_docx_pdf_loading = False
        self._source_tasks: set[ContentReadTask] = set()
        self._active_source_task: Optional[ContentReadTask] = None
        self._image_tasks: set[ImageTask] = set()
        self._active_image_task: Optional[ImageTask] = None
        self._docx_tasks: set[DocxRenderTask] = set()
        self._active_docx_task: Optional[DocxRenderTask] = None
        self._form_tasks: set[ExtractedFormTask] = set()
        self._active_form_task: Optional[ExtractedFormTask] = None
        self._dynamic_pdf: Path | bytes | None = None
        self._form_search_request: tuple[str, int] | None = None
        self._document_stamp: Optional[tuple[int, int]] = None
        self._pdf_buffer: Optional[QBuffer] = None
        self._document_watcher = QFileSystemWatcher(self)
        self._document_watcher.fileChanged.connect(self._watch_document)
        self._document_watcher.directoryChanged.connect(self._watch_document)
        self.search_scope_text = "Current Document"
        self.search_query = ""
        self._define_tasks: set[DefineTask] = set()
        self._icsr_tasks: set[IcsrTask] = set()
        self._active_icsr_task: Optional[IcsrTask] = None
        self._pending_icsr_search: Optional[Tuple[str, int, bool]] = None
        self._icsr_source_text: Optional[str] = None
        self._icsr_anchor_positions: dict[str, int] = {}
        self._icsr_highlight_timer = QTimer(self)
        self._icsr_highlight_timer.setSingleShot(True)
        self._icsr_highlight_timer.timeout.connect(self._clear_icsr_highlight)
        self._active_define_task: Optional[DefineTask] = None
        self._selected_define_dataset: Optional[DefineDataset] = None
        self._define_datasets: Tuple[DefineDataset, ...] = ()
        self._define_documents: Tuple[DefineDocument, ...] = ()
        self._pending_define_search = ""
        self._define_source: Optional[str] = None
        self._pending_remote_source_path: Optional[Path] = None
        self._pending_destination_page: Optional[int] = None
        self.zoom_factor = 1.0
        self._diagnostics_reported_path: Optional[Path] = None
        self._link_scan_in_progress = False
        self._navigation_event_count = 0
        self._internal_link_click_id = 0
        self._hover_request_id = 0
        self._hover_check_pending = False
        self._hover_link_position: Optional[Tuple[int, QPointF]] = None
        self._pdf_preview_retry_token = 0
        self._pdf_preview_retry_state: Optional[Tuple[int, Path, float]] = None
        self._pdf_preview_retry_timer = QTimer(self)
        self._pdf_preview_retry_timer.setSingleShot(True)
        self._pdf_preview_retry_timer.timeout.connect(self._retry_pdf_preview)
        self._contained_pdf_retry_token = 0
        self._contained_pdf_retry_state: Optional[Tuple[int, bytes, float]] = None
        self._contained_pdf_retry_timer = QTimer(self)
        self._contained_pdf_retry_timer.setSingleShot(True)
        self._contained_pdf_retry_timer.timeout.connect(self._retry_contained_pdf_preview)
        self.pdf_document = QPdfDocument(self)
        self.pdf_document.statusChanged.connect(self._on_document_status_changed)
        self.bookmark_model = QPdfBookmarkModel(self)
        self.link_model = QPdfLinkModel(self)
        self.search_model = QPdfSearchModel(self)

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(8, 8, 8, 8)
        self.viewer_toolbar = QToolBar("Viewer", self)
        self.viewer_toolbar.setMovable(False)
        self.viewer_toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.bookmarks_action = self.viewer_toolbar.addAction("Bookmarks")
        self.bookmarks_action.setCheckable(True)
        self.bookmarks_action.setEnabled(False)
        self.bookmarks_action.setToolTip("Show or hide document bookmarks.")
        self.bookmarks_action.triggered.connect(self._toggle_bookmarks)
        self.actions_button = QToolButton(self.viewer_toolbar)
        self.actions_button.setText("Actions")
        self.actions_button.setToolTip("Show actions for the current document.")
        self.actions_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.actions_menu = QMenu(self.actions_button)
        self.actions_menu.setToolTipsVisible(True)
        self.actions_button.setMenu(self.actions_menu)
        self.reveal_action = self.actions_menu.addAction("Reveal in Submission Tree")
        self.reveal_action.setToolTip("Show this record in the submission tree.")
        self.reveal_action.setEnabled(False)
        self.reveal_action.triggered.connect(lambda: self.reveal_requested.emit(self))
        self.separate_window_action = self.actions_menu.addAction("Open in Separate Window")
        self.separate_window_action.setToolTip("Open this record in a separate Viewer window.")
        self.separate_window_action.setEnabled(False)
        self.separate_window_action.triggered.connect(lambda: self.separate_window_requested.emit(self))
        self.external_action = self.actions_menu.addAction("Open in Default Application")
        self.external_action.setToolTip("Open this file in its default application.")
        self.external_action.setEnabled(False)
        self.external_action.triggered.connect(self._open_document_externally)
        self.user_links_action = self.actions_menu.addAction("View Linked Records")
        self.user_links_action.setEnabled(False)
        self.user_links_action.setToolTip("View relationships stored in the URV project.")
        self.remote_provenance_action = self.actions_menu.addAction(
            "View DMS Metadata & Provenance"
        )
        self.remote_provenance_action.setVisible(False)
        self.remote_provenance_action.setEnabled(False)
        self.remote_provenance_action.triggered.connect(self._show_remote_provenance)
        for action in (
            self.reveal_action, self.separate_window_action, self.external_action,
            self.user_links_action, self.remote_provenance_action,
        ):
            action.changed.connect(self._sync_document_actions_button)
        self._sync_document_actions_button()
        self.viewer_toolbar.addWidget(self.actions_button)
        self.extracted_form_action = self.viewer_toolbar.addAction("Form Viewer")
        self.extracted_form_action.triggered.connect(lambda: self.show_extracted_form())
        self.extracted_form_action.setVisible(False)
        self.original_pdf_action = self.viewer_toolbar.addAction("Original PDF Pages")
        self.original_pdf_action.triggered.connect(self._open_original_pdf)
        self.original_pdf_action.setVisible(False)
        self.layout.addWidget(self.viewer_toolbar)
        self.remote_provenance_notice = QLabel()
        self.remote_provenance_notice.setWordWrap(True)
        self.remote_provenance_notice.hide()
        self.layout.addWidget(self.remote_provenance_notice)
        self.docx_notice = QLabel()
        self.docx_notice.setWordWrap(True)
        self.docx_notice.hide()
        self.layout.addWidget(self.docx_notice)
        self.zoom_in_shortcut = QShortcut(QKeySequence.StandardKey.ZoomIn, self)
        self.zoom_in_shortcut.setContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
        self.zoom_in_shortcut.activated.connect(
            lambda: self.set_zoom(self.zoom_factor + 0.1)
        )
        self.zoom_out_shortcut = QShortcut(QKeySequence.StandardKey.ZoomOut, self)
        self.zoom_out_shortcut.setContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
        self.zoom_out_shortcut.activated.connect(
            lambda: self.set_zoom(self.zoom_factor - 0.1)
        )
        self.reset_zoom_shortcut = QShortcut(QKeySequence("Ctrl+0"), self)
        self.reset_zoom_shortcut.setContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
        self.reset_zoom_shortcut.activated.connect(lambda: self.set_zoom(1.0))

        self.viewer_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.bookmarks_group = QGroupBox("Bookmarks")
        self.bookmarks = QTreeView()
        self.bookmarks.setHeaderHidden(True)
        self.bookmarks.setModel(self.bookmark_model)
        self.bookmarks.setEnabled(False)
        self.bookmarks.clicked.connect(self._navigate_to_bookmark)
        bookmarks_layout = QVBoxLayout(self.bookmarks_group)
        bookmarks_layout.addWidget(self.bookmarks)
        self.define_bookmarks = QListWidget()
        self.define_bookmarks.itemClicked.connect(self._define_bookmark_clicked)
        self.define_bookmarks.hide()
        bookmarks_layout.addWidget(self.define_bookmarks)
        self.icsr_bookmarks = QTreeWidget()
        self.icsr_bookmarks.setHeaderHidden(True)
        self.icsr_bookmarks.itemClicked.connect(self._icsr_bookmark_clicked)
        self.icsr_bookmarks.hide()
        bookmarks_layout.addWidget(self.icsr_bookmarks)
        self.text_bookmarks = QTreeWidget()
        self.text_bookmarks.setHeaderHidden(True)
        self.text_bookmarks.itemClicked.connect(self._text_bookmark_clicked)
        self.text_bookmarks.hide()
        bookmarks_layout.addWidget(self.text_bookmarks)
        self.viewer_splitter.addWidget(self.bookmarks_group)

        self.viewer_stack = QStackedWidget()
        self.message_label = QLabel("Select a PDF document to preview.")
        self.message_label.setWordWrap(True)
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message_page = QWidget()
        message_layout = QVBoxLayout(self.message_page)
        message_layout.addStretch()
        message_layout.addWidget(self.message_label)
        self.open_external_button = QPushButton("Open in Default Application")
        self.open_external_button.clicked.connect(self._open_document_externally)
        self.open_external_button.hide()
        message_layout.addWidget(
            self.open_external_button, 0, Qt.AlignmentFlag.AlignHCenter
        )
        self.extract_form_button = QPushButton("Open Form Viewer")
        self.extract_form_button.clicked.connect(lambda: self.show_extracted_form())
        self.extract_form_button.hide()
        message_layout.addWidget(self.extract_form_button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.open_original_pdf_button = QPushButton("Open Original PDF")
        self.open_original_pdf_button.clicked.connect(self._open_original_pdf)
        self.open_original_pdf_button.hide()
        message_layout.addWidget(self.open_original_pdf_button, 0, Qt.AlignmentFlag.AlignHCenter)
        message_layout.addStretch()
        self.viewer_stack.addWidget(self.message_page)
        self.extracted_form_viewer = ExtractedFormViewer()
        self.viewer_stack.addWidget(self.extracted_form_viewer)
        self.empty_content_page = EmptyContentPanel()
        self.empty_external_button = self.empty_content_page.open_external_button
        self.empty_external_button.clicked.connect(self._open_document_externally)
        self.viewer_stack.addWidget(self.empty_content_page)

        self.text_preview = QPlainTextEdit()
        self.text_preview.setReadOnly(True)
        self.viewer_stack.addWidget(self.text_preview)
        self.ectd_toc = EctdTocPreview(self)
        self.ectd_toc.document_requested.connect(self.define_document_requested.emit)
        self.viewer_stack.addWidget(self.ectd_toc)
        self.regional_toc = RegionalTocPreview(self)
        self.regional_toc.document_requested.connect(self.define_document_requested.emit)
        self.viewer_stack.addWidget(self.regional_toc)
        self.image_preview = QLabel()
        self.image_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_scroll = QScrollArea()
        self.image_scroll.setWidget(self.image_preview)
        self.viewer_stack.addWidget(self.image_scroll)
        self.stf_preview = StfPreview(self)
        self.stf_preview.document_requested.connect(self.define_document_requested.emit)
        self.stf_preview.loaded.connect(lambda: self._finish_dms_open(
            "" if self.stf_preview._metadata is not None
            else "Document rendering failed: the study file could not be opened."
        ))
        self.viewer_stack.addWidget(self.stf_preview)
        self.dataset_preview = DatasetPreview()
        self.dataset_preview.document_requested.connect(self.define_document_requested.emit)
        self.dataset_preview.loaded.connect(lambda: self._finish_dms_open(
            "" if self.dataset_preview.source is not None
            else "Document rendering failed: " + self.dataset_preview.status.text()
        ))
        self.viewer_stack.addWidget(self.dataset_preview)
        self.excel_preview = ExcelViewer()
        self.excel_preview.loaded.connect(lambda: self._finish_dms_open(
            "" if self.excel_preview.sheets
            else "Document rendering failed: " + self.excel_preview.status.text()
        ))
        self.viewer_stack.addWidget(self.excel_preview)
        self.spl_preview = SplViewer()
        self.spl_preview.loaded.connect(lambda: self._finish_dms_open(
            "" if self.spl_preview.document is not None
            else "Document rendering failed: the SPL document could not be opened."
        ))
        self.viewer_stack.addWidget(self.spl_preview)

        self.icsr_tabs = QTabWidget()
        self.icsr_report = QTextBrowser()
        self.icsr_report.setOpenLinks(False)
        self.icsr_tabs.addTab(self.icsr_report, "Safety Report")
        self.icsr_empty_report = EmptyContentPanel()
        self.icsr_raw_page = QWidget()
        raw_layout = QVBoxLayout(self.icsr_raw_page)
        raw_controls = QHBoxLayout()
        self.icsr_copy = QPushButton("Copy")
        self.icsr_copy.clicked.connect(self.icsr_copy_selection)
        self.icsr_search_status = QLabel()
        raw_controls.addWidget(self.icsr_copy)
        raw_controls.addWidget(self.icsr_search_status)
        raw_controls.addStretch()
        raw_layout.addLayout(raw_controls)
        self.icsr_source = XmlSourceEdit()
        raw_layout.addWidget(self.icsr_source)
        self.icsr_empty_source = EmptyContentPanel()
        self.icsr_empty_source.hide()
        raw_layout.addWidget(self.icsr_empty_source, 1)
        self.icsr_tabs.addTab(self.icsr_raw_page, "Raw XML")
        self.icsr_tabs.currentChanged.connect(self._icsr_tab_changed)
        self.viewer_stack.addWidget(self.icsr_tabs)

        self.define_inventory_page = QWidget()
        inventory_layout = QVBoxLayout(self.define_inventory_page)
        self.define_grid = QTableWidget(0, 7)
        self.define_grid.setHorizontalHeaderLabels(
            ["Dataset Name", "Description", "Class", "Structure", "Purpose", "Keys", "Linked Documentation"]
        )
        self.define_grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.define_grid.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.define_grid.setSortingEnabled(True)
        self.define_grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.define_grid.cellClicked.connect(self._define_grid_clicked)
        inventory_layout.addWidget(self.define_grid)
        self.define_inventory = QTextBrowser()
        self.define_inventory.setOpenLinks(False)
        self.define_inventory.setOpenExternalLinks(False)
        self.define_inventory.anchorClicked.connect(self._activate_define_link)
        inventory_layout.addWidget(self.define_inventory)
        self.define_empty_content = EmptyContentPanel()
        self.define_empty_content.hide()
        inventory_layout.addWidget(self.define_empty_content, 1)
        self.viewer_stack.addWidget(self.define_inventory_page)
        self.define_dataset_page = QWidget()
        detail_layout = QVBoxLayout(self.define_dataset_page)
        self.define_dataset_text = QPlainTextEdit()
        self.define_dataset_text.setReadOnly(True)
        self.define_dataset_text.setMaximumHeight(160)
        detail_layout.addWidget(self.define_dataset_text)
        self.define_variable_table = QTableWidget(0, 9)
        self.define_variable_table.setHorizontalHeaderLabels([
            "Variable Name", "Label", "Data Type", "Length", "Significant Digits",
            "Controlled Terminology/Codelist", "Origin", "Method", "Comment",
        ])
        self.define_variable_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.define_variable_table.setSortingEnabled(True)
        detail_layout.addWidget(self.define_variable_table)
        self.define_detail_documents = QTextBrowser()
        self.define_detail_documents.setMaximumHeight(120)
        self.define_detail_documents.setOpenLinks(False)
        self.define_detail_documents.anchorClicked.connect(self._activate_define_link)
        detail_layout.addWidget(self.define_detail_documents)
        self.viewer_stack.addWidget(self.define_dataset_page)

        self.pdf_view = SelectablePdfView()
        self.pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
        self.pdf_view.setZoomMode(QPdfView.ZoomMode.Custom)
        self.pdf_view.setZoomFactor(self.zoom_factor)
        self.pdf_view.setSearchModel(self.search_model)
        self.pdf_view.viewport().installEventFilter(self)
        self.pdf_view.viewport().setMouseTracking(True)
        self.pdf_view.installEventFilter(self)
        navigator = self.pdf_view.pageNavigator()
        navigator.jumped.connect(self._on_navigation_jumped)
        navigator.currentPageChanged.connect(self._on_current_page_changed)
        navigator.backAvailableChanged.connect(self._emit_view_state_changed)
        navigator.forwardAvailableChanged.connect(self._emit_view_state_changed)
        self.viewer_stack.addWidget(self.pdf_view)
        self.viewer_splitter.addWidget(self.viewer_stack)
        self.viewer_splitter.setStretchFactor(0, 1)
        self.viewer_splitter.setStretchFactor(1, 4)
        self.viewer_splitter.setSizes([180, 720])
        self.viewer_splitter.setChildrenCollapsible(False)
        self.viewer_splitter.splitterMoved.connect(self._bookmark_splitter_moved)
        self.bookmarks_group.installEventFilter(self)
        self.bookmarks_group.hide()
        self.layout.addWidget(self.viewer_splitter, 1)
        self._bookmark_update_timer = QTimer(self)
        self._bookmark_update_timer.setSingleShot(True)
        self._bookmark_update_timer.timeout.connect(self._refresh_bookmarks)
        for signal in (
            self.bookmark_model.modelReset, self.bookmark_model.rowsInserted,
            self.bookmark_model.rowsRemoved, self.bookmark_model.layoutChanged,
        ):
            signal.connect(lambda *_args: self._bookmark_update_timer.start(0))

        self.search_model.countChanged.connect(self._update_search_controls)
        self.search_model.statusChanged.connect(self._update_search_controls)
        self._update_search_controls()

    def _has_bookmarks(self) -> bool:
        if not self.icsr_bookmarks.isHidden():
            return self.icsr_bookmarks.topLevelItemCount() > 0
        if not self.define_bookmarks.isHidden():
            return self.define_bookmarks.count() > 0
        if not self.text_bookmarks.isHidden():
            return self.text_bookmarks.topLevelItemCount() > 0
        return (
            self.viewer_stack.currentWidget() is self.pdf_view
            and self.pdf_document.status() == QPdfDocument.Status.Ready
            and self.bookmark_model.rowCount() > 0
        )

    def _sync_bookmarks_action(self) -> None:
        self.bookmarks_action.setEnabled(self._has_bookmarks())
        self.bookmarks_action.setChecked(not self.bookmarks_group.isHidden())

    def _restore_bookmark_width(self) -> None:
        value = self.preference_settings.value("viewer/bookmarks_width", 180)
        try:
            width = int(str(value))
            if width <= 0:
                raise ValueError("width must be positive")
        except ValueError:
            logger.warning("Invalid saved bookmarks width: %r; using 180.", value)
            width = 180
        available = max(1, self.viewer_splitter.width() - self.viewer_splitter.handleWidth())
        self._restoring_bookmark_width = True
        try:
            self.viewer_splitter.setSizes([min(width, available), max(1, available - width)])
        finally:
            self._restoring_bookmark_width = False

    def _refresh_bookmarks(self) -> None:
        available = self._has_bookmarks()
        visible = available and self._bookmarks_manual_visibility is not False
        reopening = visible and self.bookmarks_group.isHidden()
        self.bookmarks_group.setVisible(visible)
        if reopening:
            self._restore_bookmark_width()
        self._sync_bookmarks_action()

    def activate_bookmarks(self) -> None:
        self._bookmarks_manual_visibility = None
        self._refresh_bookmarks()
        if not self.bookmarks_group.isHidden():
            self._restore_bookmark_width()

    def _toggle_bookmarks(self, checked: bool) -> None:
        self._bookmarks_manual_visibility = checked
        self.bookmarks_group.setVisible(checked and self._has_bookmarks())
        if not self.bookmarks_group.isHidden():
            self._restore_bookmark_width()
        self._sync_bookmarks_action()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self, self._restore_visible_bookmark_width)

    def _restore_visible_bookmark_width(self) -> None:
        if not self.bookmarks_group.isHidden():
            self._restore_bookmark_width()

    def _bookmark_splitter_moved(self, _position: int, _index: int) -> None:
        if self._restoring_bookmark_width or self.bookmarks_group.isHidden():
            return
        width = self.viewer_splitter.sizes()[0]
        if width > 0:
            if not self.preference_settings.set_values({"viewer/bookmarks_width": width}):
                logger.error("Unable to save bookmarks panel width.")
                QMessageBox.warning(self, "Unable to Save", "Unable to save bookmarks panel width.")

    def _set_text_bookmarks(self, bookmarks: Tuple[PreviewBookmark, ...]) -> None:
        self.text_bookmarks.clear()
        parents: list[tuple[int, QTreeWidgetItem]] = []
        for bookmark in bookmarks:
            while parents and parents[-1][0] >= bookmark.level:
                parents.pop()
            item = QTreeWidgetItem(
                parents[-1][1] if parents else self.text_bookmarks, [bookmark.title],
            )
            item.setData(0, Qt.ItemDataRole.UserRole, bookmark.position)
            parents.append((bookmark.level, item))
        self.bookmarks.hide()
        self.text_bookmarks.show()
        self.text_bookmarks.expandToDepth(1)
        self._refresh_bookmarks()

    def _text_bookmark_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        self.viewer_stack.setCurrentWidget(self.text_preview)
        cursor = self.text_preview.textCursor()
        cursor.setPosition(item.data(0, Qt.ItemDataRole.UserRole))
        self.text_preview.setTextCursor(cursor)
        self.text_preview.ensureCursorVisible()
        self.text_preview.setFocus()
        self.reveal_requested.emit(self)

    def _sync_document_actions_button(self) -> None:
        self.actions_button.setEnabled(any(
            action.isEnabled()
            for action in (
                self.reveal_action, self.separate_window_action, self.external_action,
                self.user_links_action, self.remote_provenance_action,
            )
        ))

    def _show_remote_provenance(self) -> None:
        document = self.remote_dms_document
        if document is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("DMS Source Metadata & Provenance")
        dialog.resize(760, 600)
        layout = QVBoxLayout(dialog)
        metadata = QPlainTextEdit()
        metadata.setReadOnly(True)
        metadata.setPlainText(format_dms_metadata(
            document.metadata,
            version_verified=document.download.version_verified,
        ))
        layout.addWidget(metadata, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()
        dialog.deleteLater()

    def _refresh_document_availability(self) -> None:
        valid = self.remote_dms_document is not None
        path = (self.document_source.origin_path
                if self.document_source is not None else self.document_path)
        if path is not None:
            try:
                valid = local_path(path).is_file()
            except (OSError, ValueError) as error:
                logger.warning("Unable to inspect Viewer document: %s", error)
        self.external_action.setEnabled(valid and self.document_path is not None)
        self.open_external_button.setEnabled(valid and self.document_path is not None)
        self.empty_external_button.setEnabled(valid and self.document_path is not None)
        self.document_availability_changed.emit(self, valid)

    def _watch_document(self, _changed_path: str = "") -> None:
        previous_stamp = self._document_stamp
        watched = self._document_watcher.files() + self._document_watcher.directories()
        if watched:
            self._document_watcher.removePaths(watched)
        source_path = (self.document_source.origin_path
                       if self.document_source is not None else self.document_path)
        stamp = None
        if source_path is not None:
            try:
                path = local_path(source_path)
                if path.parent.exists() and not self._document_watcher.addPath(str(path.parent)):
                    logger.warning("Unable to watch Viewer document state.")
                stat = path.stat()
                stamp = (stat.st_mtime_ns, stat.st_size)
                if path.exists() and not self._document_watcher.addPath(str(path)):
                    logger.warning("Unable to watch Viewer document state.")
            except (OSError, ValueError) as error:
                logger.warning("Unable to watch Viewer document state: %s", error)
        self._document_stamp = stamp
        self._refresh_document_availability()
        if (_changed_path and (previous_stamp is not None or stamp is not None)
                and stamp != previous_stamp
                and self.document_source is not None
                and Path(self.document_source.name).suffix.casefold() == ".docx"):
            self.set_source(self.document_source)

    def _begin_metric_load(self, name: str) -> None:
        self._metric_load = (metrics_manager.begin_file(Path(name).suffix), time.perf_counter())
        self.metrics_document_started.emit(name)

    def _finish_metric_load(self) -> None:
        if self._metric_load is None or self._metric_dispatching:
            return
        if any((self._active_source_task, self._active_image_task, self._active_docx_task,
                self._active_icsr_task, self._active_define_task,
                self.excel_preview._active_task, self.dataset_preview._active_task,
                self.spl_preview._active_task, self.stf_preview._active_task)):
            return
        if self.pdf_document.status() == QPdfDocument.Status.Loading:
            return
        token, started = self._metric_load
        self._metric_load = None
        metrics_manager.finish_file(token, (time.perf_counter() - started) * 1000)

    @_measure_document_load
    def set_document(
        self,
        document_path: Optional[Path],
        destination_page: Optional[int] = None,
        remote_source_path: Optional[Path] = None,
    ) -> None:
        """Load a selected document while retaining the pane's stable interface."""
        self._pdf_preview_retry_token += 1
        self._pdf_preview_retry_timer.stop()
        self._pdf_preview_retry_state = None
        self._contained_pdf_retry_token += 1
        self._contained_pdf_retry_timer.stop()
        self._contained_pdf_retry_state = None
        self._dms_open_pending = False
        self._dms_docx_pdf_loading = False
        self.remote_dms_document = None
        self.remote_provenance_action.setVisible(False)
        self.remote_provenance_action.setEnabled(False)
        self.remote_provenance_notice.clear()
        self.remote_provenance_notice.hide()
        self._active_source_task = None
        self._active_image_task = None
        self._active_docx_task = None
        self._active_form_task = None
        self._dynamic_pdf = None
        self._form_search_request = None
        self.extracted_form_viewer.clear_form()
        self.extracted_form_action.setVisible(False)
        self.original_pdf_action.setVisible(False)
        self.docx_notice.hide()
        self.document_source = DiskFileSource(document_path) if document_path is not None else None
        self._bookmarks_manual_visibility = None
        self.bookmarks_group.hide()
        self.bookmarks_action.setChecked(False)
        self.bookmarks_action.setEnabled(False)
        self.text_bookmarks.clear()
        self.text_bookmarks.hide()
        self.document_path = document_path
        self._watch_document()
        self._active_define_task = None
        self._active_icsr_task = None
        self._pending_icsr_search = None
        self._icsr_source_text = None
        self.icsr_search_status.clear()
        self.icsr_source.clear()
        self.icsr_source.show()
        self.icsr_empty_source.hide()
        if self.icsr_tabs.widget(0) is self.icsr_empty_report:
            self.icsr_tabs.removeTab(0)
            self.icsr_empty_report.hide()
            self.icsr_tabs.insertTab(0, self.icsr_report, "Safety Report")
        self.define_grid.show()
        self.define_inventory.show()
        self.define_empty_content.hide()
        self.text_preview.clear()
        self.ectd_toc.clear_preview()
        self.regional_toc.clear_preview()
        self.image_preview.clear()
        self.stf_preview.clear_preview()
        self.dataset_preview.clear_preview()
        self.excel_preview.clear_preview()
        self.spl_preview.clear_preview()
        self.icsr_report.clear()
        self._icsr_highlight_timer.stop()
        self._clear_icsr_highlight()
        self._icsr_anchor_positions.clear()
        self.icsr_bookmarks.clear()
        self.icsr_bookmarks.hide()
        self._selected_define_dataset = None
        self._define_datasets = ()
        self._define_documents = ()
        self.define_bookmarks.clear()
        self.define_bookmarks.hide()
        self.bookmarks.show()
        self._pending_define_search = ""
        self._define_source = None
        self._hover_request_id += 1
        self._hover_link_position = None
        self.pdf_view.viewport().unsetCursor()
        self.pdf_view.clear_document_text()
        self._pending_destination_page = destination_page
        self._pending_remote_source_path = remote_source_path
        self._diagnostics_reported_path = None
        self.pdf_view.setDocument(None)
        self.bookmark_model.setDocument(None)
        self.link_model.setDocument(None)
        self.search_model.setDocument(None)
        self.pdf_document.close()
        if self._pdf_buffer is not None:
            self._pdf_buffer.close()
            self._pdf_buffer.deleteLater()
        self._pdf_buffer = None
        had_search_query = bool(self.search_query)
        self.search_query = ""
        self._show_message("Select a PDF document to preview.")
        self._update_search_controls()
        if had_search_query:
            self.search_requested.emit(self, self.search_scope_text, "")

        if document_path is None:
            self._pending_destination_page = None
            self._pending_remote_source_path = None
            return
        try:
            document_path = (
                checked_file(document_path, MAX_TEXT_BYTES)
                if document_path.suffix.casefold() == ".xml"
                else checked_file(document_path)
            )
        except InputLimitError as error:
            logger.warning("Oversized document rejected: %s", type(error).__name__)
            if document_path.suffix.casefold() == ".xml":
                self._show_message(
                    "This XML file exceeds the supported viewing limit and cannot be opened in URV."
                )
            elif document_path.suffix.casefold() == ".pdf":
                self._show_message(self._pdf_input_limit_message(error))
            else:
                self._show_message("Unable to preview this file: " + str(error))
            return
        except (OSError, ValueError) as error:
            logger.warning("Unsafe or unreadable document rejected: %s", type(error).__name__)
            if document_path.suffix.casefold() == ".pdf":
                message = (self._pdf_os_error_message(error) if isinstance(error, OSError)
                           else self.PDF_ACCESS_MESSAGE)
                self._show_message(message)
            else:
                self._show_message("Unable to preview this file: " + str(error))
            return
        if not document_path.exists() or not document_path.is_file():
            self._pending_destination_page = None
            self._pending_remote_source_path = None
            self._show_message(
                self.PDF_MISSING_MESSAGE if document_path.suffix.casefold() == ".pdf"
                else "Unable to preview this document. The file could not be found."
            )
            return
        try:
            if document_path.stat().st_size == 0:
                self._show_empty_content("File is empty.")
                return
        except OSError as error:
            logger.warning("Unable to inspect selected file: %s", type(error).__name__)
            self._show_message(
                self._pdf_os_error_message(error)
                if document_path.suffix.casefold() == ".pdf" else "Unable to read this file."
            )
            return
        if document_path.suffix.lower() != ".pdf":
            self._pending_destination_page = None
            self._pending_remote_source_path = None
            if document_path.suffix.casefold() in IMAGE_SUFFIXES:
                self._show_image_document(document_path)
                return
            if document_path.suffix.casefold() == ".docx":
                self._show_docx_document(DiskFileSource(document_path))
                return
            if document_path.suffix.casefold() in {".xlsx", ".xlsm"}:
                self.excel_preview.set_file(document_path)
                self.viewer_stack.setCurrentWidget(self.excel_preview)
                return
            if document_path.suffix.casefold() == ".xpt":
                roots = tuple(root for root in self.repository_roots if document_path.is_relative_to(root))
                if self.study_application is not None and document_path.is_relative_to(self.study_application.folder_path):
                    root = self.study_application.folder_path
                else:
                    root = max(roots, key=lambda value: len(value.parts)) if roots else document_path.parent
                self.dataset_preview.set_file(document_path, root)
                self.viewer_stack.setCurrentWidget(self.dataset_preview)
                return
            if document_path.name.casefold() == "define.xml":
                self._show_define_document(document_path)
                return
            if document_path.suffix.casefold() == ".xml":
                if document_path.name.casefold() == "index.xml":
                    self._show_ectd_index_document(document_path)
                    return
                try:
                    if is_stf(document_path):
                        self.stf_preview.set_file(document_path, self.study_application)
                        self.viewer_stack.setCurrentWidget(self.stf_preview)
                        self._refresh_bookmarks()
                        return
                    if is_icsr(document_path):
                        self._show_icsr_document(document_path)
                        return
                    if is_spl(document_path):
                        self.spl_preview.set_file(document_path)
                        self.viewer_stack.setCurrentWidget(self.spl_preview)
                        return
                except InputLimitError as error:
                    logger.warning("Oversized XML rejected: %s", error)
                    self._show_message(
                        "This XML file exceeds the supported viewing limit and cannot be opened in URV."
                    )
                    return
                except (OSError, ValueError) as error:
                    logger.warning("Unable to read XML %s: %s", document_path, error)
                    self._show_message("Unable to read this XML file.")
                    return
                regional_result, regional_adapter = self.regional_adapters.detect(document_path)
                if regional_adapter is not None:
                    self._show_regional_toc_document(
                        document_path, regional_result, regional_adapter
                    )
                    return
                if (regional_result.status == RecognitionStatus.CONFLICTING
                        and self._regional_conflict_involves_registered_format(
                            regional_result
                        )):
                    self._report_regional_conflict(document_path)
                elif (regional_result.status == RecognitionStatus.INVALID
                        and regional_filename_looks_regional(document_path)):
                    logger.warning("Invalid regional XML rejected: %s", document_path.name)
                    self._show_message(
                        "Unable to display the regional XML table of contents. "
                        "The XML file is malformed, oversized, or could not be read safely."
                    )
                    return
                elif generic_regional_xml_candidate(document_path) is not None:
                    self._show_generic_regional_toc_document(document_path)
                    return
            if self._show_text_document(document_path):
                return
            self._show_empty_content(
                "Preview is not supported for this file type.", unsupported=True,
            )
            return
        self._start_pdf_preview(document_path, self._pdf_preview_retry_token)

    def _start_pdf_preview(
        self,
        document_path: Path,
        token: int,
        deadline: Optional[float] = None,
    ) -> None:
        if token != self._pdf_preview_retry_token or self.document_path != document_path:
            return
        if deadline is None:
            deadline = time.monotonic() + self.PDF_PREVIEW_BUSY_TIMEOUT_SECONDS
        self._pdf_preview_retry_state = None
        try:
            page_count, requires_xfa = self._pdf_preview_info(document_path)
        except InputLimitError as error:
            logger.warning("Oversized PDF rejected: %s", type(error).__name__)
            self._show_message(self._pdf_input_limit_message(error))
            return
        except PdfDocumentProcessingError as error:
            if getattr(error, "reason", "") == "pdfium_busy":
                if time.monotonic() >= deadline:
                    logger.warning("PDF preview inspection remained busy until timeout.")
                    self._show_message(self.PDF_BUSY_MESSAGE)
                    return
                self._show_message("Waiting for another PDF task to finish...")
                self._pdf_preview_retry_state = (token, document_path, deadline)
                self._pdf_preview_retry_timer.start(self.PDF_PREVIEW_BUSY_RETRY_MS)
                return
            self._show_pdf_inspection_failure(error)
            return
        except (OSError, RuntimeError, ValueError) as error:
            self._show_pdf_inspection_failure(error)
            return
        if requires_xfa:
            self._show_dynamic_form(document_path)
            return
        if page_count == 0:
            self._show_empty_content("PDF contains no pages.")
            return

        self.pdf_view.setDocument(self.pdf_document)
        self.bookmark_model.setDocument(self.pdf_document)
        self.link_model.setDocument(self.pdf_document)
        self.search_model.setDocument(self.pdf_document)
        self._show_message("Loading PDF...")
        try:
            with timing("PDF loading"):
                error = self.pdf_document.load(str(document_path))
        except Exception as error:
            self._pending_destination_page = None
            self._pending_remote_source_path = None
            logger.warning("PDF loading raised %s", type(error).__name__)
            self._show_message(self.PDF_UNKNOWN_MESSAGE)
            return

        if error != QPdfDocument.Error.None_:
            self._pending_destination_page = None
            self._pending_remote_source_path = None
            self._show_message(self._pdf_error_message(error))
            return
        self._on_document_status_changed()

    def _retry_pdf_preview(self) -> None:
        state = self._pdf_preview_retry_state
        if state is None:
            return
        token, document_path, deadline = state
        self._start_pdf_preview(document_path, token, deadline)

    def _start_contained_pdf_preview(
        self,
        data: bytes,
        token: int,
        deadline: Optional[float] = None,
    ) -> None:
        if token != self._contained_pdf_retry_token:
            return
        if deadline is None:
            deadline = time.monotonic() + self.PDF_PREVIEW_BUSY_TIMEOUT_SECONDS
        self._contained_pdf_retry_state = None
        try:
            page_count, requires_xfa = self._pdf_preview_info(data)
        except InputLimitError as error:
            logger.warning("Oversized PDF rejected: %s", type(error).__name__)
            message = self._pdf_input_limit_message(error)
            self._show_message(message)
            self._finish_dms_open("Document rendering failed: " + message)
            return
        except PdfDocumentProcessingError as error:
            if getattr(error, "reason", "") == "pdfium_busy":
                if time.monotonic() >= deadline:
                    logger.warning("Contained PDF preview remained busy until timeout.")
                    message = self.PDF_BUSY_MESSAGE
                    self._show_message(message)
                    self._finish_dms_open("Document rendering failed: " + message)
                    return
                self._show_message("Waiting for another PDF task to finish...")
                self._contained_pdf_retry_state = (token, data, deadline)
                self._contained_pdf_retry_timer.start(self.PDF_PREVIEW_BUSY_RETRY_MS)
                return
            message = self._pdf_inspection_failure_message(error)
            self._show_pdf_inspection_failure(error)
            self._finish_dms_open("Document rendering failed: " + message)
            return
        except (OSError, RuntimeError, ValueError) as error:
            message = self._pdf_inspection_failure_message(error)
            self._show_pdf_inspection_failure(error)
            self._finish_dms_open("Document rendering failed: " + message)
            return
        if requires_xfa:
            self._show_dynamic_form(data)
            self._finish_dms_open(
                "Unsupported document format: dynamic PDF forms cannot be displayed in the viewer."
            )
            return
        if page_count == 0:
            self._show_empty_content("PDF contains no pages.")
            return
        try:
            self._pdf_buffer = QBuffer(self)
            self._pdf_buffer.setData(QByteArray(data))
            if not self._pdf_buffer.open(QIODevice.OpenModeFlag.ReadOnly):
                raise ValueError("Unable to open the PDF buffer.")
            self.pdf_view.setDocument(self.pdf_document)
            self.bookmark_model.setDocument(self.pdf_document)
            self.link_model.setDocument(self.pdf_document)
            self.search_model.setDocument(self.pdf_document)
            self._show_message("Loading PDF...")
            with timing("PDF loading"):
                self.pdf_document.load(self._pdf_buffer)
            if self.pdf_document.error() != QPdfDocument.Error.None_:
                self._show_message(self._pdf_error_message(self.pdf_document.error()))
                self._finish_dms_open(
                    "Document rendering failed: " + self._pdf_error_message(self.pdf_document.error())
                )
            else:
                self._on_document_status_changed()
        except (OSError, RuntimeError, ValueError) as exc:
            logger.warning("Unable to preview contained PDF (%s).", type(exc).__name__)
            message = self.PDF_UNKNOWN_MESSAGE
            self._show_message(message)
            self._finish_dms_open("Document rendering failed: " + message)

    def _retry_contained_pdf_preview(self) -> None:
        state = self._contained_pdf_retry_state
        if state is None:
            return
        token, data, deadline = state
        self._start_contained_pdf_preview(data, token, deadline)

    @classmethod
    def _pdf_task_failure_message(cls, error: str) -> str:
        text = error.casefold()
        if "page-count" in text or "page count" in text or "pages" in text:
            return cls.PDF_PAGE_COUNT_LIMIT_MESSAGE
        if "size limit" in text or "file size" in text:
            return cls.PDF_FILE_SIZE_LIMIT_MESSAGE
        if "password" in text or "encrypted" in text:
            return cls.PDF_PASSWORD_REQUIRED_MESSAGE
        if "permission" in text or "access" in text:
            return cls.PDF_ACCESS_MESSAGE
        if ("not found" in text or "missing" in text or "not available" in text
                or "no longer available" in text or "no longer present" in text):
            return cls.PDF_MISSING_MESSAGE
        if "unsupported" in text or "not supported" in text:
            return cls.PDF_UNSUPPORTED_MESSAGE
        return cls.PDF_UNKNOWN_MESSAGE

    @classmethod
    def _pdf_os_error_message(cls, error: OSError) -> str:
        if isinstance(error, FileNotFoundError):
            return cls.PDF_MISSING_MESSAGE
        return cls.PDF_ACCESS_MESSAGE

    @classmethod
    def _pdf_input_limit_message(cls, error: BaseException) -> str:
        text = str(error).casefold()
        if "page" in text:
            return cls.PDF_PAGE_COUNT_LIMIT_MESSAGE
        if "file" in text or "size" in text:
            return cls.PDF_FILE_SIZE_LIMIT_MESSAGE
        return cls.PDF_UNKNOWN_MESSAGE

    @classmethod
    def _pdf_inspection_failure_message(cls, error: BaseException) -> str:
        if isinstance(error, FileNotFoundError):
            return cls.PDF_MISSING_MESSAGE
        if isinstance(error, OSError):
            return cls.PDF_ACCESS_MESSAGE
        reason = getattr(error, "reason", "")
        if reason == "pdfium_password_required":
            return cls.PDF_PASSWORD_REQUIRED_MESSAGE
        if reason == "pdfium_unsupported_security":
            return cls.PDF_UNSUPPORTED_MESSAGE
        if reason == "pdfium_file_error":
            return cls.PDF_ACCESS_MESSAGE
        if reason in {"pdfium_format_error", "pdfium_page_error"}:
            return cls.PDF_INVALID_MESSAGE
        if reason == "pdfium_busy":
            return cls.PDF_BUSY_MESSAGE
        if isinstance(error, (PdfStructureError, ValueError, RuntimeError)):
            return cls.PDF_UNKNOWN_MESSAGE
        return cls.PDF_UNKNOWN_MESSAGE

    def _show_pdf_inspection_failure(self, error: BaseException) -> None:
        reason = getattr(error, "reason", "") or type(error).__name__
        logger.warning("Unable to inspect PDF preview (%s).", reason)
        self._show_message(self._pdf_inspection_failure_message(error))

    def set_source(self, source: ContentSource) -> None:
        if isinstance(source, DiskFileSource):
            self.set_document(source.path)
            return
        self.set_document(None)
        self._begin_metric_load(source.name)
        self.document_source = source
        self._watch_document()
        self._show_message("Loading record...")
        task = ContentReadTask(source)
        self._active_source_task = task
        self._source_tasks.add(task)
        task.signals.completed.connect(self._contained_content_loaded)
        QThreadPool.globalInstance().start(task)

    def set_remote_document(self, document: DmsRetrievedDocument) -> None:
        """Preview a DMS download in memory without assigning it a disk origin."""
        self.set_document(None)
        self.remote_dms_document = document
        self._dms_open_pending = True
        identity = document.identity
        version = identity.version_id or "Not supplied"
        verification = (
            "verified" if document.download.version_verified else "not verified by the source"
        )
        self.remote_provenance_notice.setText(
            "Read-only DMS source: {} / {} / document {} / version {} "
            "(version {}). Content is held in memory only.".format(
                identity.source_system, identity.repository_id,
                identity.document_id, version, verification,
            )
        )
        self.remote_provenance_notice.show()
        self.remote_provenance_action.setVisible(True)
        self.remote_provenance_action.setEnabled(True)
        self._refresh_document_availability()
        source = DmsMemoryContentSource(document)
        self._begin_metric_load(source.name)
        self._show_message("Loading DMS document...")
        task = ContentReadTask(source)
        self._active_source_task = task
        self._source_tasks.add(task)
        task.signals.completed.connect(self._contained_content_loaded)
        QThreadPool.globalInstance().start(task)

    def _finish_dms_open(self, error: str = "") -> None:
        if not self._dms_open_pending:
            return
        self._dms_open_pending = False
        self.dms_document_opened.emit(error)

    @_measure_document_completion("_active_source_task")
    def _contained_content_loaded(self, task: ContentReadTask, data: Optional[bytes],
                                  email_preview: Optional[str], error: str) -> None:
        self._source_tasks.discard(task)
        if task is not self._active_source_task:
            return
        self._active_source_task = None
        suffix = Path(task.source.name).suffix.casefold()
        if error or data is None:
            message = (self._pdf_task_failure_message(error or "No content was returned.")
                       if suffix == ".pdf" else "Unable to preview this record: " + error)
            self._show_message(message)
            if isinstance(task.source, EStarAttachmentSource):
                QMessageBox.warning(self, "Unable to Open eSTAR Attachment", error)
            self._finish_dms_open("Document rendering failed: " + (message if suffix == ".pdf"
                                      else (error or "No content was returned.")))
            return
        if not data:
            self._show_empty_content("File is empty.")
            return
        try:
            if suffix == ".pdf":
                self._start_contained_pdf_preview(data, self._contained_pdf_retry_token)
                return
            if suffix in {".xlsx", ".xlsm"}:
                self.excel_preview.set_file(data)
                self.viewer_stack.setCurrentWidget(self.excel_preview)
                return
            if suffix in IMAGE_SUFFIXES:
                self._show_image_document(data)
                return
            if suffix == ".xpt":
                self.dataset_preview.set_file(Path(task.source.name), None, data)
                self.viewer_stack.setCurrentWidget(self.dataset_preview)
                return
            if task.source.name.casefold() == "define.xml":
                self._show_define_document(data)
                return
            if suffix == ".xml" and is_stf(data):
                self.stf_preview.set_file(data, None)
                self.viewer_stack.setCurrentWidget(self.stf_preview)
                self._refresh_bookmarks()
                return
            if suffix == ".xml" and is_icsr(data):
                self._show_icsr_document(data)
                return
            if suffix == ".xml" and is_spl(data):
                self.spl_preview.set_file(data, task.source.read_relative)
                self.viewer_stack.setCurrentWidget(self.spl_preview)
                return
            if suffix == ".docx":
                self._show_docx_document(task.source, data)
                return
            elif suffix == ".xml":
                text, navigation = read_xml_source(data), ()
            elif suffix in {".eml", ".msg"} and email_preview is not None:
                text, navigation = email_preview, ()
            elif suffix in TEXT_SUFFIXES:
                text, navigation = data.decode("utf-8-sig"), ()
            else:
                self._show_empty_content(
                    "Preview is not supported for this contained file type.", unsupported=True,
                )
                return
            self._display_text_content(text, suffix, navigation, task.source.name)
        except (OSError, RuntimeError, ValueError, LookupError, ET.ParseError) as exc:
            logger.warning("Unable to preview contained record (%s).", type(exc).__name__)
            message = (self.PDF_UNKNOWN_MESSAGE if suffix == ".pdf"
                       else "Unable to preview this record: " + str(exc))
            self._show_message(message)
            self._finish_dms_open("Document rendering failed: " + message)

    def _show_docx_document(self, source: ContentSource, data: Optional[bytes] = None) -> None:
        self._show_message("Rendering Word document...")
        task = DocxRenderTask(source, data)
        self._docx_tasks.add(task)
        self._active_docx_task = task
        task.signals.completed.connect(self._docx_loaded)
        QThreadPool.globalInstance().start(task)

    @_measure_document_completion("_active_docx_task")
    def _docx_loaded(self, task: DocxRenderTask, pdf: Optional[bytes], text: Optional[str],
                     navigation: Tuple[PreviewBookmark, ...], error: str) -> None:
        self._docx_tasks.discard(task)
        if task is not self._active_docx_task:
            return
        self._active_docx_task = None
        if pdf is not None:
            self.docx_notice.setText(
                "Converted Word preview may differ from the original. "
                "WMF/SVG images may be omitted and hidden text may be displayed."
            )
            self.docx_notice.show()
            self._pdf_buffer = QBuffer(self)
            self._pdf_buffer.setData(QByteArray(pdf))
            if self._pdf_buffer.open(QIODevice.OpenModeFlag.ReadOnly):
                self.pdf_view.setDocument(self.pdf_document)
                self.bookmark_model.setDocument(self.pdf_document)
                self.link_model.setDocument(self.pdf_document)
                self.search_model.setDocument(self.pdf_document)
                self._show_message("Loading PDF...")
                self._dms_docx_pdf_loading = True
                try:
                    with timing("PDF loading"):
                        self.pdf_document.load(self._pdf_buffer)
                finally:
                    self._dms_docx_pdf_loading = False
                if self.pdf_document.error() == QPdfDocument.Error.None_:
                    self._on_document_status_changed()
                    if self.search_query:
                        self.search_model.setSearchString("")
                        self.search_model.setSearchString(self.search_query)
                    return
            error = "Unable to display the rendered PDF."
            try:
                data = task.data if task.data is not None else task.source.read(MAX_TEXT_BYTES)
                text, navigation = extract_word_preview(data)
            except (OSError, ValueError, RuntimeError, LookupError) as exc:
                error += " " + str(exc)
        logger.warning("Word rendering failed: %s", error)
        if text is None:
            self._show_message("Unable to preview this Word document: " + error, offer_external=True)
            self._finish_dms_open("Document rendering failed: " + error)
            return
        self.docx_notice.setText("Word rendering failed; showing extracted text instead. " + error)
        self.docx_notice.show()
        self._display_text_content(text, ".docx", navigation, task.source.name)

    def _show_image_document(self, source: Path | bytes) -> None:
        self._show_message("Loading image...")
        task = ImageTask(source)
        self._image_tasks.add(task)
        self._active_image_task = task
        task.signals.completed.connect(self._image_loaded)
        QThreadPool.globalInstance().start(task)

    @_measure_document_completion("_active_image_task")
    def _image_loaded(self, task: ImageTask, image: Optional[QImage], error: str) -> None:
        self._image_tasks.discard(task)
        if task is not self._active_image_task:
            return
        self._active_image_task = None
        if error or image is None:
            logger.warning("Unable to preview image: %s", error)
            self._show_message("Unable to preview this image: " + error)
            self._finish_dms_open("Document rendering failed: " + (error or "The image could not be decoded."))
            return
        self.image_preview.setPixmap(QPixmap.fromImage(image))
        self.image_preview.adjustSize()
        self.viewer_stack.setCurrentWidget(self.image_scroll)
        self._finish_dms_open()

    def _show_icsr_document(self, document_path: Path | bytes) -> None:
        self.icsr_report.setPlainText("Loading safety report...")
        self.icsr_source.clear()
        self.bookmarks.hide()
        self.icsr_bookmarks.show()
        self.icsr_tabs.setCurrentIndex(0)
        self.viewer_stack.setCurrentWidget(self.icsr_tabs)
        task = IcsrTask(document_path)
        self._icsr_tasks.add(task)
        self._active_icsr_task = task
        task.signals.completed.connect(self._icsr_loaded)
        QThreadPool.globalInstance().start(task)

    @_measure_document_completion("_active_icsr_task")
    def _icsr_loaded(self, task: IcsrTask, cases: Optional[tuple[SafetyCase, ...]],
                     source: Optional[str], error: str, source_error: str) -> None:
        self._icsr_tasks.discard(task)
        if task is not self._active_icsr_task:
            return
        self._active_icsr_task = None
        self._icsr_source_text = source
        if source_error:
            self.icsr_source.setPlainText("Unable to read XML source.\n\n" + source_error)
        elif self.icsr_tabs.currentWidget() is self.icsr_raw_page:
            self._icsr_tab_changed()
        if error:
            self.icsr_report.setPlainText("Unable to parse the safety report.\n\n" + error)
        else:
            self._render_icsr_cases(cases or ())
        if self._pending_icsr_search:
            query, ordinal, report = self._pending_icsr_search
            self._pending_icsr_search = None
            self.find_icsr_match(query, ordinal, report)
        self._finish_dms_open("Document rendering failed: " + error if error else "")

    @staticmethod
    def _icsr_entry_name(title: str, rows: tuple[tuple[str, str], ...], index: int) -> str:
        fields = dict(rows)
        if title == "Products":
            name = fields.get("Product Name", "") or "Product {}".format(index)
            role = fields.get("Role", "")
            return "{} ({})".format(name, role) if role else name
        if title == "Reactions / Events":
            return fields.get("Preferred Term") or fields.get("Reported Event / MedDRA Code") or "Event {}".format(index)
        if title == "Causality Assessments":
            name = " - ".join(filter(None, (fields.get("Product", ""), fields.get("Event", ""))))
            return name or "Assessment {}".format(index)
        return "{} {}".format(title, index)

    def _render_icsr_cases(self, cases: tuple[SafetyCase, ...]) -> None:
        if not any(
            value.strip()
            for case in cases for _title, rows in case.sections
            for _label, value in rows
        ):
            self.icsr_bookmarks.clear()
            self._refresh_bookmarks()
            self.icsr_empty_report.set_details(
                "ICSR XML", "Record contains no displayable safety case information."
            )
            if self.icsr_tabs.widget(0) is not self.icsr_empty_report:
                report_selected = self.icsr_tabs.currentWidget() is self.icsr_report
                self.icsr_tabs.removeTab(0)
                self.icsr_report.hide()
                self.icsr_tabs.insertTab(0, self.icsr_empty_report, "Safety Report")
                if report_selected:
                    self.icsr_tabs.setCurrentWidget(self.icsr_empty_report)
            return
        if self.icsr_tabs.widget(0) is self.icsr_empty_report:
            report_selected = self.icsr_tabs.currentWidget() is self.icsr_empty_report
            self.icsr_tabs.removeTab(0)
            self.icsr_empty_report.hide()
            self.icsr_tabs.insertTab(0, self.icsr_report, "Safety Report")
            if report_selected:
                self.icsr_tabs.setCurrentWidget(self.icsr_report)
        blocks: list[str] = []
        boundary_items: list[tuple[QTreeWidgetItem, str]] = []
        case_items: list[tuple[QTreeWidgetItem, str]] = []
        next_anchor = 0

        def add_anchor(item: QTreeWidgetItem, heading: str, level: int) -> str:
            nonlocal next_anchor
            name = "icsr-{}".format(next_anchor)
            next_anchor += 1
            item.setData(0, Qt.ItemDataRole.UserRole, name)
            blocks.append('<h{0}><a name="{1}"></a>{2}</h{0}>'.format(level, name, escape(heading)))
            return name

        for case_index, case in enumerate(cases, 1):
            if not case.sections:
                blocks.append("<p>No case information is available.</p>")
                continue
            parent = None
            if len(cases) > 1:
                parent = QTreeWidgetItem(self.icsr_bookmarks, ["Case {}".format(case_index)])
            def bookmark(label: str) -> QTreeWidgetItem:
                return QTreeWidgetItem(parent if parent is not None else self.icsr_bookmarks, [label])

            summary = bookmark("Case Summary")
            summary_name = add_anchor(summary, "Case Summary" if parent is None else "Case {} - Case Summary".format(case_index), 2)
            if parent is not None:
                parent.setData(0, Qt.ItemDataRole.UserRole, summary_name)
                case_items.append((parent, summary_name))
            boundary_items.append((summary, summary_name))
            groups: dict[str, list[tuple[tuple[str, str], ...]]] = {}
            for title, rows in case.sections:
                groups.setdefault(title, []).append(rows)
            for title, entries in groups.items():
                section = bookmark(title)
                section_name = add_anchor(section, title, 3)
                boundary_items.append((section, section_name))
                child_items: list[tuple[QTreeWidgetItem, str]] = []
                for index, rows in enumerate(entries, 1):
                    if len(entries) > 1 and title in ("Products", "Reactions / Events", "Causality Assessments"):
                        label = self._icsr_entry_name(title, rows, index)
                        child = QTreeWidgetItem(section, [label])
                        child_items.append((child, add_anchor(child, label, 4)))
                    blocks.append("<table border='1' cellspacing='0' cellpadding='5' width='100%'>")
                    for label, value in rows:
                        if label.endswith(" Date"):
                            value = format_known_date(value)
                        blocks.append("<tr><td><b>{}</b></td><td>{}</td></tr>".format(
                            escape(label), escape(value).replace("\n", "<br>")))
                    blocks.append("</table>")
                boundary_items.extend(child_items)

        self.icsr_report.setHtml("".join(blocks))
        block = self.icsr_report.document().begin()
        while block.isValid():
            fragment_iterator = block.begin()
            while not fragment_iterator.atEnd():
                fragment = fragment_iterator.fragment()
                for name in fragment.charFormat().anchorNames():
                    self._icsr_anchor_positions[name] = fragment.position()
                fragment_iterator += 1
            block = block.next()
        for index, (item, name) in enumerate(boundary_items):
            if item.childCount():
                end_index = index + 1 + item.childCount()
            else:
                end_index = index + 1
            end_name = boundary_items[end_index][1] if end_index < len(boundary_items) else ""
            item.setData(0, Qt.ItemDataRole.UserRole + 1, end_name)
        for index, (item, _name) in enumerate(case_items):
            end_name = case_items[index + 1][1] if index + 1 < len(case_items) else ""
            item.setData(0, Qt.ItemDataRole.UserRole + 1, end_name)
        self.icsr_bookmarks.expandAll()
        self._refresh_bookmarks()

    def _icsr_bookmark_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        name = item.data(0, Qt.ItemDataRole.UserRole)
        if name not in self._icsr_anchor_positions:
            return
        self.icsr_tabs.setCurrentWidget(self.icsr_report)
        self.icsr_report.scrollToAnchor(name)
        cursor = QTextCursor(self.icsr_report.document())
        cursor.setPosition(self._icsr_anchor_positions[name])
        end_name = item.data(0, Qt.ItemDataRole.UserRole + 1)
        end = self._icsr_anchor_positions.get(end_name, self.icsr_report.document().characterCount() - 1)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        selection = QTextEdit.ExtraSelection()
        selection.cursor = cursor
        selection.format.setBackground(QColor("#fff2a8"))
        self.icsr_report.setExtraSelections([selection])
        self._icsr_highlight_timer.start(1800)
        self.reveal_requested.emit(self)

    def _clear_icsr_highlight(self) -> None:
        self.icsr_report.setExtraSelections([])

    def find_icsr_source(self, query: str) -> None:
        self.find_icsr_match(query)

    def find_icsr_match(self, query: str, ordinal: int = 0, report: bool = False) -> None:
        self.viewer_stack.setCurrentWidget(self.icsr_tabs)
        if report:
            self.icsr_tabs.setCurrentIndex(0)
        else:
            self.icsr_tabs.setCurrentWidget(self.icsr_raw_page)
        if self._active_icsr_task is not None:
            self._pending_icsr_search = (query, ordinal, report)
            return
        if report:
            target = self.icsr_report
        else:
            target = self.icsr_source
        target.moveCursor(QTextCursor.MoveOperation.Start)
        found = False
        for _ in range(1 if report else ordinal + 1):
            found = target.find(query)
            if not found:
                break
        if not found and report:
            target.moveCursor(QTextCursor.MoveOperation.Start)
            target.verticalScrollBar().setValue(0)
        self.icsr_search_status.setText("" if found else "Not found")

    def _icsr_tab_changed(self, *_args) -> None:
        if self.icsr_tabs.currentWidget() is self.icsr_raw_page and self._icsr_source_text is not None:
            source = self._icsr_source_text
            self._icsr_source_text = None
            self.icsr_source.setPlainText(source)
            if not source.strip():
                self.icsr_empty_source.set_details("XML", "File is empty.")
                self.icsr_source.hide()
                self.icsr_empty_source.show()

    def icsr_copy_selection(self) -> None:
        self.icsr_source.copy()

    def _show_ectd_index_document(self, document_path: Path) -> None:
        self._show_message("")
        self.ectd_toc.set_file(document_path)
        self.viewer_stack.setCurrentWidget(self.ectd_toc)
        self._update_search_controls()
        self._finish_dms_open()

    def _show_regional_toc_document(
        self, document_path: Path, detection, adapter,
    ) -> None:
        self._show_message("")
        boundary = regional_reference_boundary(document_path)
        self.regional_toc.set_regional_document(
            document_path, detection=detection, adapter=adapter, boundary=boundary,
        )
        self.viewer_stack.setCurrentWidget(self.regional_toc)
        self._update_search_controls()
        self._finish_dms_open(
            "" if self.regional_toc.loaded_regional
            else "Regional XML table of contents could not be loaded."
        )

    def _show_generic_regional_toc_document(self, document_path: Path) -> None:
        self._show_message("")
        boundary = regional_reference_boundary(document_path)
        self.regional_toc.set_generic_document(
            document_path,
            boundary=boundary,
            title=GENERIC_REGIONAL_TOC_TITLE,
        )
        self.viewer_stack.setCurrentWidget(self.regional_toc)
        self._update_search_controls()
        self._finish_dms_open(
            "" if self.regional_toc.loaded_generic
            else "Regional XML table of contents could not be loaded."
        )

    def _regional_conflict_involves_registered_format(
        self, regional_result,
    ) -> bool:
        """Separate known-format conflicts from filename-only hints."""
        format_registry = getattr(self.regional_adapters, "format_registry", None)
        if format_registry is None:
            return True
        try:
            spec = format_registry.format_for_signature(
                regional_result.root_local_name or "",
                regional_result.namespace or "",
            )
        except (AttributeError, TypeError, ValueError):
            return True
        return spec is not None

    def _report_regional_conflict(self, document_path: Path) -> None:
        message = (
            "Regional XML recognition conflict for {}; showing generic XML preview.".format(
                document_path.name
            )
        )
        logger.warning("Regional XML recognition conflict; showing generic XML preview.")
        status_bar = getattr(self.window(), "statusBar", None)
        if callable(status_bar):
            try:
                status_bar().showMessage(message, 10000)
            except (RuntimeError, AttributeError):
                pass

    def _show_define_document(self, document_path: Path | bytes) -> None:
        task = DefineTask(document_path, read_source=True)
        task.signals.completed.connect(self._define_document_loaded)
        self._define_tasks.add(task)
        self._active_define_task = task
        self.define_inventory.setPlainText("Loading define.xml...")
        self.text_preview.setPlainText("Loading XML source...")
        self._show_message("")
        self.viewer_stack.setCurrentWidget(self.define_inventory_page)
        QThreadPool.globalInstance().start(task)

    def set_study_application(self, application: Optional[SubmissionModel]) -> None:
        if self.study_application is application:
            return
        self.study_application = application
        if self.document_path is not None and self.viewer_stack.currentWidget() is self.stf_preview:
            self.stf_preview.set_file(self.document_path, application)

    @_measure_document_completion("_active_define_task")
    def _define_document_loaded(
        self, task: DefineTask, metadata: Optional[DefineMetadata],
        _error: str, source: Optional[str],
    ) -> None:
        self._define_tasks.discard(task)
        if task is not self._active_define_task:
            return
        self._active_define_task = None
        if source is not None and not source.strip().lstrip("\ufeff").strip():
            self._define_source = source
            self._show_empty_content("File is empty.")
            return
        self._define_datasets = metadata.datasets if metadata is not None else ()
        documents = list(metadata.documents) if metadata is not None else []
        for dataset in self._define_datasets:
            for document in dataset.documents:
                if document not in documents:
                    documents.append(document)
        self._define_documents = tuple(documents)
        self.define_grid.setSortingEnabled(False)
        self.define_grid.setRowCount(len(self._define_datasets))
        self.define_bookmarks.clear()
        for index, dataset in enumerate(self._define_datasets):
            self.define_bookmarks.addItem(dataset.name or "(name not provided)")
            self.define_bookmarks.item(index).setData(Qt.ItemDataRole.UserRole, index)
            cells = (dataset.name, dataset.label, dataset.dataset_class, dataset.structure,
                     dataset.purpose, ", ".join(dataset.keys), ", ".join(doc.title for doc in dataset.documents))
            for col, value in enumerate(cells):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, index)
                self.define_grid.setItem(index, col, item)
            if dataset.documents:
                links = QTextBrowser()
                links.setOpenLinks(False)
                links.setOpenExternalLinks(False)
                links.document().setDocumentMargin(0)
                links.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                links.anchorClicked.connect(self._activate_define_link)
                links.setHtml(self._define_document_links(dataset.documents))
                self.define_grid.setCellWidget(index, 6, links)
        for index, document in enumerate(self._define_documents):
            item = QListWidgetItem(document.title or document.href, self.define_bookmarks)
            item.setData(Qt.ItemDataRole.UserRole, "document:{}".format(index))
        self.define_grid.setSortingEnabled(True)
        self.bookmarks.hide()
        self.define_bookmarks.show()
        if metadata is None:
            self.define_inventory.setPlainText("Unable to parse define.xml")
        else:
            rows = [
                '<a href="dataset:{}">{}</a> - {}'.format(
                    index, escape(dataset.name or "(name not provided)"),
                    escape(dataset.label or "(label not provided)"))
                for index, dataset in enumerate(metadata.datasets)
            ]
            docs = self._define_document_links(metadata.documents)
            self.define_inventory.setHtml("<p>Dataset Inventory</p><p>" + ("<br>".join(rows) or "No datasets found.")
                                          + "</p><p>Associated documents: " + docs + "</p>")
            if not metadata.datasets and not metadata.documents:
                self.define_empty_content.set_details(
                    "XML", "Record contains no displayable datasets or linked documents."
                )
                self.define_grid.hide()
                self.define_inventory.hide()
                self.define_empty_content.show()
        self._define_source = source or ""
        self._refresh_bookmarks()
        if self.viewer_stack.currentWidget() is self.text_preview:
            self.text_preview.setPlainText(self._define_source)
        if self._pending_define_search:
            if self.viewer_stack.currentWidget() is not self.text_preview:
                self.text_preview.setPlainText(self._define_source)
            self.text_preview.find(self._pending_define_search)
            self._pending_define_search = ""
        self._finish_dms_open(
            "" if metadata is not None else "Document rendering failed: define.xml could not be parsed."
        )

    def _define_document_links(self, documents: Tuple[DefineDocument, ...]) -> str:
        return " | ".join('<a href="document:{}">{}</a>'.format(
            self._define_documents.index(doc), escape(doc.title)) for doc in documents) or "(none)"

    def _define_grid_clicked(self, row: int, _column: int) -> None:
        item = self.define_grid.item(row, 0)
        if item is not None:
            index = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(index, int) and 0 <= index < len(self._define_datasets):
                self.show_define_dataset(self._define_datasets[index])

    def _define_bookmark_clicked(self, item: QListWidgetItem) -> None:
        index = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(index, int) and 0 <= index < len(self._define_datasets):
            self.show_define_dataset(self._define_datasets[index])
            self.reveal_requested.emit(self)
        elif isinstance(index, str):
            self._activate_define_link(QUrl(index))

    def _activate_define_link(self, url: QUrl) -> None:
        if url.scheme() == "document" and url.path().isdigit():
            index = int(url.path())
            if index < len(self._define_documents):
                self._open_define_document(self._define_documents[index])
                return
        if url.scheme() != "dataset" or not url.path().isdigit():
            logger.warning("Invalid Define-XML dataset link: %s", url.toString())
            QMessageBox.warning(self, "Unable to Open Dataset", "This dataset link is invalid.")
            return
        index = int(url.path())
        if index >= len(self._define_datasets):
            logger.warning("Unknown Define-XML dataset link: %s", url.toString())
            QMessageBox.warning(self, "Unable to Open Dataset", "This dataset link is no longer available.")
            return
        self.show_define_dataset(self._define_datasets[index])

    def _open_define_document(self, document: DefineDocument) -> None:
        if self.document_path is None:
            return
        try:
            parsed = urlsplit(document.href)
        except ValueError:
            logger.warning("Invalid Define-XML document link: %s", document.href)
            QMessageBox.warning(self, "Unable to Open Document", "The document link is invalid.")
            return
        path = unquote(parsed.path).replace("\\", "/")
        if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment
                or not path or PureWindowsPath(path).is_absolute() or path.startswith(("/", "\\"))):
            QMessageBox.warning(self, "Unable to Open Document", "Only relative local document links are supported.")
            return
        try:
            boundary = next(
                (root for root in self.repository_roots if self.document_path.is_relative_to(root)),
                self.document_path.parent,
            )
            target = relative_reference(self.document_path.parent, document.href, boundary)
        except (OSError, RuntimeError, ValueError) as error:
            logger.warning("Invalid Define-XML document path %r: %s", path, error)
            QMessageBox.warning(self, "Unable to Open Document", "The document link contains an invalid path.")
            return
        if target.suffix.casefold() == ".xpt":
            QMessageBox.warning(self, "Unable to Open Document", "Dataset files are not opened from Define-XML.")
            return
        if not target.is_file():
            QMessageBox.warning(self, "Unable to Open Document", "The referenced document was not found:\n\n" + str(target))
            return
        page = None
        if document.page:
            if target.suffix.casefold() != ".pdf":
                QMessageBox.warning(self, "Unable to Open Document", "A page reference requires a PDF document.")
                return
            first = document.page.split()[0].split("-")[0]
            if not first.isdigit() or int(first) < 1:
                QMessageBox.warning(self, "Unable to Open Document", "The referenced page is invalid: " + document.page)
                return
            page = int(first) - 1
        self.define_document_requested.emit(target, page)

    def show_define_dataset(self, dataset: DefineDataset) -> None:
        self._selected_define_dataset = dataset
        lines = ["Dataset Name: {}".format(dataset.name)]
        for label, value in (("Dataset Label", dataset.label), ("Domain", dataset.domain),
                             ("Dataset Class", dataset.dataset_class), ("Structure", dataset.structure),
                             ("Description", dataset.label), ("Dataset file reference", dataset.file_reference)):
            if value:
                lines.append("{}: {}".format(label, value))
        if not dataset.file_reference:
            lines.append("Dataset file reference: Not specified in define.xml")
        if dataset.variables:
            lines.extend(["", "Variables:", *dataset.variables])
        self.define_dataset_text.setPlainText("\n".join(lines))
        self.define_variable_table.setSortingEnabled(False)
        self.define_variable_table.setRowCount(len(dataset.variable_details))
        for row, variable in enumerate(dataset.variable_details):
            for col, value in enumerate((variable.name, variable.label, variable.data_type,
                                         variable.length, variable.significant_digits, variable.codelist,
                                         variable.origin, variable.method, variable.comment)):
                item = NumericTableItem(value) if col in (3, 4) else QTableWidgetItem(value)
                self.define_variable_table.setItem(row, col, item)
        self.define_variable_table.setSortingEnabled(True)
        self.define_detail_documents.setHtml("<p>Associated documents: "
                                             + self._define_document_links(dataset.documents) + "</p>")
        self.viewer_stack.setCurrentWidget(self.define_dataset_page)

    def show_define_inventory(self) -> None:
        if not (self._define_source or "").strip() and self._active_define_task is None:
            return
        self._selected_define_dataset = None
        self.viewer_stack.setCurrentWidget(self.define_inventory_page)

    def _show_define_source(self) -> None:
        if self._define_source is not None:
            self.text_preview.setPlainText(self._define_source)
        if self.text_preview.toPlainText().strip():
            self.viewer_stack.setCurrentWidget(self.text_preview)
        else:
            self._show_empty_content("File is empty.")

    def find_define_source(self, query: str) -> None:
        self._show_define_source()
        if self._active_define_task is not None:
            self._pending_define_search = query
        else:
            self.text_preview.find(query)

    def _show_text_document(self, document_path: Path) -> bool:
        suffix = document_path.suffix.casefold()
        if suffix not in (TEXT_SUFFIXES | {".docx", ".eml", ".msg"}):
            return False

        navigation: Tuple[PreviewBookmark, ...] = ()
        try:
            if suffix == ".docx":
                content, navigation = extract_word_preview(document_path)
            else:
                content = (
                    read_xml_source(document_path) if suffix == ".xml"
                    else extract_non_pdf_text(document_path)
                )
        except InputLimitError as error:
            logger.warning("Oversized text document rejected: %s", error)
            self._show_message(
                "This XML file exceeds the supported viewing limit and cannot be opened in URV."
                if suffix == ".xml"
                else "Unable to preview this text document. The file could not be read."
            )
            return True
        except (OSError, UnicodeDecodeError, ValueError, LookupError) as error:
            logger.warning(
                "Unable to preview text document %s: %s", document_path, error
            )
            self._show_message(
                "Unable to preview this text document. The file could not be read.",
                offer_external=True,
            )
            return True

        self._display_text_content(content, suffix, navigation, str(document_path))
        return True

    def _display_text_content(self, content: str, suffix: str,
                              navigation: Tuple[PreviewBookmark, ...], name: str) -> None:
        content = content.replace("\r\n", "\n").replace("\r", "\n")
        self.text_preview.setPlainText(content)
        if (
            not content.strip().lstrip("\ufeff").strip()
            or suffix in {".html", ".htm"} and not has_displayable_html(content)
        ):
            self._show_empty_content("File contains no displayable content.")
            return
        self._show_message("")
        self.viewer_stack.setCurrentWidget(self.text_preview)
        self._update_search_controls()
        if suffix == ".xml":
            try:
                navigation = xml_preview_bookmarks(content)
            except (ExpatError, ET.ParseError) as error:
                logger.warning("Unable to generate XML bookmarks for %s: %s", name, error)
        if suffix in {".xml", ".docx"}:
            self._set_text_bookmarks(navigation)
        self._finish_dms_open()

    def navigate_to_destination(
        self, page: int, remote_source_path: Path
    ) -> None:
        self._pending_destination_page = page
        self._pending_remote_source_path = remote_source_path
        if self.pdf_document.status() == QPdfDocument.Status.Ready:
            self._on_document_status_changed()

    def _show_message(self, message: str, *, rich_text: bool = False,
                      offer_external: bool = False) -> None:
        self.message_label.setTextFormat(
            Qt.TextFormat.RichText if rich_text else Qt.TextFormat.PlainText
        )
        self.message_label.setText(message)
        self.viewer_stack.setCurrentWidget(self.message_page)
        self.open_external_button.setText("Open in Default Application")
        self.open_external_button.setVisible(offer_external)
        self.extract_form_button.hide()
        self.open_original_pdf_button.hide()
        self.bookmarks.setEnabled(False)
        self.bookmarks_group.hide()
        self._sync_bookmarks_action()
        self._update_search_controls()

    def _show_empty_content(self, reason: str = "", *, unsupported: bool = False) -> None:
        path = (Path(self.document_source.name) if self.document_source is not None
                else self.document_path)
        file_type = record_format(path) if path is not None else "Record"
        if file_type == "Microsoft Word":
            file_type = "Microsoft Word Document"
        self.empty_content_page.message_label.setText(
            "This file type cannot be displayed in the URV viewer." if unsupported
            else "No content is available for this file."
        )
        self.empty_external_button.setVisible(unsupported)
        self.empty_content_page.set_details(file_type, reason)
        self._pending_destination_page = None
        self._pending_remote_source_path = None
        self.open_external_button.hide()
        self.bookmarks.setEnabled(False)
        self.viewer_stack.setCurrentWidget(self.empty_content_page)
        self.bookmarks_group.hide()
        self._sync_bookmarks_action()
        self._update_search_controls()
        if unsupported:
            self._finish_dms_open("Unsupported document format: this file type cannot be displayed in URV.")
        else:
            self._finish_dms_open("Document rendering failed: " + (reason or "The document has no displayable content."))

    @staticmethod
    @timed("PDF preview inspection")
    def _pdf_preview_info(document_path: Path | bytes) -> Tuple[int, bool]:
        structure = inspect_pdf_structure(document_path)
        return structure.page_count, structure.form_type is PdfFormType.XFA

    def _show_dynamic_form(self, source: Path | bytes) -> None:
        self._dynamic_pdf = source
        self.extracted_form_action.setVisible(True)
        self.original_pdf_action.setVisible(True)
        self._show_message(
            "Dynamic Form Detected\n\n"
            "This document contains form technologies that cannot be rendered reliably inside URV.\n\n"
            "URV can display extracted form data in the Form Viewer for review purposes.\n\n"
            "This view is NOT the official document layout and should not be considered authoritative."
        )
        self.extract_form_button.show()
        self.open_original_pdf_button.show()
        self.open_external_button.setText("Open in System Viewer")
        if self.document_path is not None:
            self.open_external_button.show()
        self._update_search_controls()

    def show_extracted_form(self, query: str = "", ordinal: int = 0) -> None:
        if self._dynamic_pdf is None:
            return
        self.docx_notice.hide()
        if query:
            self._form_search_request = (query, ordinal)
        if self.extracted_form_viewer.form is not None:
            self.viewer_stack.setCurrentWidget(self.extracted_form_viewer)
            if self._form_search_request is not None:
                self.extracted_form_viewer.find(*self._form_search_request)
                self._form_search_request = None
            self._update_search_controls()
            return
        if self._active_form_task is not None:
            return
        self._show_message("Extracting stored form data...")
        task = ExtractedFormTask(self._dynamic_pdf)
        self._form_tasks.add(task)
        self._active_form_task = task
        task.signals.completed.connect(self._extracted_form_loaded)
        QThreadPool.globalInstance().start(task)

    def _extracted_form_loaded(self, task: ExtractedFormTask, form: ExtractedForm | None, error: str) -> None:
        self._form_tasks.discard(task)
        if task is not self._active_form_task:
            return
        self._active_form_task = None
        if error or form is None:
            self._show_message("Unable to extract stored form data: " + error)
            self.extract_form_button.show()
            self.open_original_pdf_button.show()
            if self.document_path is not None:
                self.open_external_button.show()
            return
        self.extracted_form_viewer.set_form(form, task.source, task.source_stamp)
        self.viewer_stack.setCurrentWidget(self.extracted_form_viewer)
        if self._form_search_request is not None:
            self.extracted_form_viewer.find(*self._form_search_request)
            self._form_search_request = None
        self._update_search_controls()

    def _open_original_pdf(self) -> None:
        source = self._dynamic_pdf
        if source is None:
            return
        self.docx_notice.setText(
            "The original PDF's static pages are shown; dynamic form content may be missing. "
            + EXTRACTED_FORM_WARNING
        )
        self.docx_notice.show()
        self.pdf_view.setDocument(self.pdf_document)
        self.bookmark_model.setDocument(self.pdf_document)
        self.link_model.setDocument(self.pdf_document)
        self.search_model.setDocument(self.pdf_document)
        self._show_message("Loading original PDF pages...")
        try:
            if isinstance(source, bytes):
                self._pdf_buffer = QBuffer(self)
                self._pdf_buffer.setData(QByteArray(source))
                if not self._pdf_buffer.open(QIODevice.OpenModeFlag.ReadOnly):
                    raise ValueError("Unable to open the PDF buffer.")
                with timing("PDF loading"):
                    self.pdf_document.load(self._pdf_buffer)
                error = self.pdf_document.error()
            else:
                with timing("PDF loading"):
                    error = self.pdf_document.load(str(source))
            if error != QPdfDocument.Error.None_:
                self._show_message(self._pdf_error_message(error))
            else:
                self._on_document_status_changed()
        except (OSError, RuntimeError, ValueError) as error:
            logger.warning("Unable to open original PDF pages (%s).", type(error).__name__)
            message = (self._pdf_os_error_message(error) if isinstance(error, OSError)
                       else self.PDF_UNKNOWN_MESSAGE)
            self._show_message(message)

    def _open_document_externally(self) -> None:
        if self.document_path is None:
            return
        try:
            target = local_path(self.document_path)
            if not target.is_file():
                raise FileNotFoundError("The document could not be found.")
        except (OSError, ValueError) as error:
            logger.warning(
                "Unable to open missing document in default application: %s",
                self.document_path,
            )
            QMessageBox.warning(
                self,
                "Unable to Open File",
                str(error),
            )
            return
        answer = QMessageBox.question(
            self, "Open Original File Externally",
            "This opens the original file in another application, which may allow editing "
            "or saving changes.\n\nURV's read-only protections do not extend to external applications. "
            "Only open files you trust.",
            QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Open:
            return
        if not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(target))
        ):
            logger.error(
                "Unable to open document in default application: %s",
                self.document_path,
            )
            QMessageBox.warning(
                self,
                "Unable to Open File",
                ("Windows" if sys.platform == "win32" else "The operating system")
                + " could not open this file. Check that an application is installed "
                "and associated with this file type.",
            )

    @classmethod
    def _pdf_error_message(cls, error: QPdfDocument.Error) -> str:
        messages = {
            QPdfDocument.Error.FileNotFound: cls.PDF_MISSING_MESSAGE,
            QPdfDocument.Error.InvalidFileFormat: cls.PDF_INVALID_MESSAGE,
            QPdfDocument.Error.IncorrectPassword: cls.PDF_PASSWORD_REQUIRED_MESSAGE,
            QPdfDocument.Error.UnsupportedSecurityScheme: cls.PDF_UNSUPPORTED_MESSAGE,
        }
        return messages.get(error, cls.PDF_UNKNOWN_MESSAGE)

    def _on_document_status_changed(self, *_args: object) -> None:
        self.view_state_changed.emit(self)
        status = self.pdf_document.status()
        if status in {QPdfDocument.Status.Ready, QPdfDocument.Status.Error}:
            self._finish_metric_load()
        if status == QPdfDocument.Status.Ready:
            if self.pdf_document.pageCount() == 0:
                self._show_empty_content("PDF contains no pages.")
                return
            self.viewer_stack.setCurrentWidget(self.pdf_view)
            self.bookmarks.setEnabled(True)
            self._refresh_bookmarks()
            QTimer.singleShot(0, lambda: self.bookmarks.expandToDepth(2))
            self._update_search_controls()
            if self._pending_destination_page is not None:
                page = self._pending_destination_page
                source_path = self._pending_remote_source_path
                self._pending_destination_page = None
                self._pending_remote_source_path = None
                if page < 0 or page >= self.pdf_document.pageCount():
                    logger.error(
                        "Invalid remote PDF destination: source=%s target=%s "
                        "destination_page=%d target_page_count=%d",
                        source_path,
                        self.document_path,
                        page + 1,
                        self.pdf_document.pageCount(),
                    )
                    self._show_message(
                        "Unable to follow this PDF link. Its destination page "
                        "does not exist in the target document."
                    )
                    return
                logger.info(
                    "Opening remote PDF link: source=%s target=%s destination_page=%d",
                    source_path,
                    self.document_path,
                    page + 1,
                )
                self.pdf_view.pageNavigator().jump(
                    page, QPointF(), self.pdf_view.zoomFactor()
                )
            if self.document_path != self._diagnostics_reported_path:
                self._diagnostics_reported_path = self.document_path
                QTimer.singleShot(0, self._log_document_diagnostics)
            self._finish_dms_open()
        elif status == QPdfDocument.Status.Error:
            self._pending_destination_page = None
            self._pending_remote_source_path = None
            error = self.pdf_document.error()
            logger.error("Qt PDF failed to load selected document: %s", error)
            self._show_message(self._pdf_error_message(error))
            if not self._dms_docx_pdf_loading:
                self._finish_dms_open("Document rendering failed: " + self._pdf_error_message(error))

    def _count_bookmarks(self, parent: QModelIndex = QModelIndex()) -> int:
        count = self.bookmark_model.rowCount(parent)
        for row in range(count):
            child = self.bookmark_model.index(row, 0, parent)
            count += self._count_bookmarks(child)
        return count

    def _log_document_diagnostics(self) -> None:
        bookmark_count = self._count_bookmarks()
        page_count = self.pdf_document.pageCount()
        logger.debug(
            "PDF diagnostics for %s: %d pages, %d bookmarks",
            self.document_path,
            page_count,
            bookmark_count,
        )

        current_page = self.pdf_view.pageNavigator().currentPage()
        total_link_count = 0
        self._link_scan_in_progress = True
        try:
            for page in range(page_count):
                self.link_model.setPage(page)
                QCoreApplication.processEvents()
                total_link_count += self.link_model.rowCount(QModelIndex())
        finally:
            self._link_scan_in_progress = False
            self.link_model.setPage(current_page)

        logger.debug(
            "PDF link annotations detected: %s (%d links across %d pages)",
            "yes" if total_link_count else "no",
            total_link_count,
            page_count,
        )
        self._inspect_displayed_page(current_page)

    def _inspect_displayed_page(self, page: int) -> None:
        if self.pdf_document.status() != QPdfDocument.Status.Ready:
            return
        self.link_model.setPage(page)
        QTimer.singleShot(
            0, lambda page=page: self._log_displayed_page_links(page)
        )

    def _log_displayed_page_links(self, page: int) -> None:
        if (
            self.pdf_document.status() != QPdfDocument.Status.Ready
            or self.pdf_view.pageNavigator().currentPage() != page
        ):
            return
        link_count = self.link_model.rowCount(QModelIndex())
        logger.debug(
            "PDF page %d: Qt detected %d link annotations",
            page + 1,
            link_count,
        )
        for row in range(link_count):
            link_index = self.link_model.index(row, 0)
            link = self.link_model.data(link_index, QPdfLinkModel.Role.Link.value)
            url = link.url().toString()
            logger.debug(
                "PDF link on page %d: destination page=%d, URL=%s",
                page + 1,
                link.page() + 1 if link.page() >= 0 else -1,
                url or "(none)",
            )

    def _on_current_page_changed(self, page: int) -> None:
        if self._link_scan_in_progress:
            return
        self.view_state_changed.emit(self)
        logger.debug("PDF current page changed to %d", page + 1)
        self._inspect_displayed_page(page)

    def _emit_view_state_changed(self) -> None:
        self.view_state_changed.emit(self)

    def _on_navigation_jumped(self, link: object) -> None:
        self._navigation_event_count += 1
        url = link.url().toString()
        logger.debug(
            "PDF navigation triggered: destination page=%d, URL=%s",
            link.page() + 1 if link.page() >= 0 else -1,
            url or "(none)",
        )

    def _pdf_position_at_viewport_point(
        self, position: QPoint
    ) -> Optional[Tuple[int, QPointF]]:
        return self.pdf_view.pdf_position(position)

    def _log_link_at_click(
        self,
        page: int,
        page_position: QPointF,
        viewport_position: QPoint,
    ) -> None:
        self.link_model.setPage(page)
        QTimer.singleShot(
            0,
            lambda: self._finish_link_at_click(
                page, page_position, viewport_position
            ),
        )

    def _schedule_hover_link_check(self, position: QPoint) -> None:
        self._hover_request_id += 1
        self._hover_link_position = self._pdf_position_at_viewport_point(position)
        if self._hover_link_position is None:
            self.pdf_view.viewport().unsetCursor()
            return
        if not self._hover_check_pending:
            self._hover_check_pending = True
            request_id = self._hover_request_id
            QTimer.singleShot(
                0, lambda: self._update_hover_link_cursor(request_id)
            )

    def _update_hover_link_cursor(self, request_id: int) -> None:
        if request_id != self._hover_request_id:
            self._hover_check_pending = False
            if self._hover_link_position is not None:
                self._hover_check_pending = True
                latest_request_id = self._hover_request_id
                QTimer.singleShot(
                    0,
                    lambda: self._update_hover_link_cursor(latest_request_id),
                )
            return

        self._hover_check_pending = False
        position = self._hover_link_position
        if (
            position is None
            or self.pdf_document.status() != QPdfDocument.Status.Ready
        ):
            self.pdf_view.viewport().unsetCursor()
            return

        page, page_position = position
        if self.link_model.page() != page:
            self.link_model.setPage(page)
            self._hover_check_pending = True
            QTimer.singleShot(
                0, lambda: self._update_hover_link_cursor(request_id)
            )
            return

        link = self.link_model.linkAt(page_position)
        if link.isValid() or not link.url().isEmpty():
            self.pdf_view.viewport().setCursor(
                Qt.CursorShape.PointingHandCursor
            )
        else:
            self.pdf_view.viewport().setCursor(Qt.CursorShape.IBeamCursor)

    def _finish_link_at_click(
        self,
        page: int,
        page_position: QPointF,
        viewport_position: QPoint,
    ) -> None:
        if (
            self.pdf_document.status() != QPdfDocument.Status.Ready
            or self.pdf_view.pageNavigator().currentPage() < 0
        ):
            return
        if self.link_model.page() != page:
            self._log_link_at_click(page, page_position, viewport_position)
            return

        link = self.link_model.linkAt(page_position)
        logger.debug(
            "PDF click probe: viewport=(%.1f, %.1f), page=%d, PDF point=(%.1f, %.1f)",
            viewport_position.x(),
            viewport_position.y(),
            page + 1,
            page_position.x(),
            page_position.y(),
        )
        if link.isValid():
            rectangles = link.rectangles()
            inside_annotation = any(
                rectangle.contains(page_position) for rectangle in rectangles
            )
            logger.debug(
                "PDF linkAt returned link: page=%d, destination page=%d, URL=%s, "
                "annotation rectangles=%s, click inside rectangle=%s",
                page + 1,
                link.page() + 1 if link.page() >= 0 else -1,
                link.url().toString() or "(none)",
                rectangles,
                inside_annotation,
            )
            if link.page() >= 0:
                self._schedule_internal_link_fallback(link)
            return

        if not link.url().isEmpty():
            self._open_remote_link(link, page, page_position)
            return

        nearest = None
        nearest_distance = float("inf")
        for row in range(self.link_model.rowCount(QModelIndex())):
            candidate = self.link_model.data(
                self.link_model.index(row, 0), QPdfLinkModel.Role.Link.value
            )
            for rectangle in candidate.rectangles():
                dx = max(rectangle.left() - page_position.x(), 0.0,
                         page_position.x() - rectangle.right())
                dy = max(rectangle.top() - page_position.y(), 0.0,
                         page_position.y() - rectangle.bottom())
                distance = (dx * dx + dy * dy) ** 0.5
                if distance < nearest_distance:
                    nearest_distance = distance
                    nearest = (candidate, rectangle)

        if nearest is None:
            logger.debug(
                "PDF linkAt returned no link; page %d has no link annotation rectangles",
                page + 1,
            )
            return

        candidate, rectangle = nearest
        logger.debug(
            "PDF linkAt returned no link; nearest annotation on page %d: "
            "rect=%s, distance=%.1f PDF points, destination page=%d, URL=%s",
            page + 1,
            rectangle,
            nearest_distance,
            candidate.page() + 1 if candidate.page() >= 0 else -1,
            candidate.url().toString() or "(none)",
        )

    def _schedule_internal_link_fallback(self, link: QPdfLink) -> None:
        source_path = self.document_path
        if source_path is None:
            return

        self._internal_link_click_id += 1
        click_id = self._internal_link_click_id
        navigation_count = self._navigation_event_count
        initial_page = self.pdf_view.pageNavigator().currentPage()
        QTimer.singleShot(
            50,
            lambda: self._navigate_internal_link_if_needed(
                link, source_path, click_id, navigation_count, initial_page
            ),
        )

    def _navigate_internal_link_if_needed(
        self,
        link: QPdfLink,
        source_path: Path,
        click_id: int,
        navigation_count: int,
        initial_page: int,
    ) -> None:
        navigator = self.pdf_view.pageNavigator()
        if (
            click_id != self._internal_link_click_id
            or self.document_path != source_path
            or self.pdf_document.status() != QPdfDocument.Status.Ready
            or self._navigation_event_count != navigation_count
            or navigator.currentPage() != initial_page
        ):
            return

        zoom = link.zoom()
        if zoom <= 0:
            zoom = self.pdf_view.zoomFactor()
        if (
            navigator.currentPage() == link.page()
            and navigator.currentLocation() == link.location()
            and abs(navigator.currentZoom() - zoom) < 0.001
        ):
            return

        logger.debug(
            "Qt did not navigate after internal PDF link click; applying "
            "fallback to page %d at %s",
            link.page() + 1,
            link.location(),
        )
        navigator.jump(link.page(), link.location(), zoom)

    def _show_pdf_link_error(self, message: str) -> None:
        if (
            self.pdf_document.status() == QPdfDocument.Status.Ready
            and self.document_path is not None
            and Path(self.document_path).suffix.casefold() == ".pdf"
        ):
            QMessageBox.warning(self, "Unable to Follow PDF Link", message)
            return
        self._show_message(message)

    def _open_remote_link(
        self, link: QPdfLink, source_page: int, page_position: QPointF
    ) -> None:
        source_path = self.document_path
        if source_path is None:
            return

        try:
            target_path = self._resolve_remote_target_path(
                source_path, link.url().toString()
            )
            boundary = next(
                (root for root in self.repository_roots if source_path.is_relative_to(root)),
                source_path.parent,
            )
            if not target_path.is_relative_to(local_path(boundary)):
                raise ValueError("PDF target is outside the loaded repository.")
        except ValueError as error:
            logger.warning(
                "Unsupported remote PDF action: source=%s url=%s error=%s",
                source_path,
                link.url().toString(),
                error,
            )
            self._show_pdf_link_error(
                "Unable to follow this PDF link. This remote link action is "
                "not supported."
            )
            return

        try:
            destination_page = self._remote_destination_page(
                source_path, target_path, source_page, page_position
            )
        except ValueError as error:
            logger.warning(
                "Invalid remote PDF destination: source=%s target=%s "
                "destination_page=unknown error=%s",
                source_path,
                target_path,
                error,
            )
            self._show_pdf_link_error(
                "Unable to follow this PDF link. The destination is invalid "
                "or this remote link action is not supported."
            )
            return

        logger.info(
            "PDF GoToR link: source=%s target=%s destination_page=%d",
            source_path,
            target_path,
            destination_page + 1,
        )
        if not target_path.is_file():
            logger.warning("Remote PDF target does not exist: %s", target_path)
            self._show_pdf_link_error(
                "Unable to follow this PDF link. The target document could "
                "not be found:\n\n{}".format(target_path)
            )
            return
        if target_path.suffix.lower() != ".pdf":
            self._show_pdf_link_error(
                "Unable to follow this PDF link. The target is not a PDF "
                "document."
            )
            return

        try:
            target_structure = inspect_pdf_structure(target_path)
            if destination_page >= target_structure.page_count:
                raise ValueError(
                    "Destination page {} is outside the target document "
                    "({} pages).".format(
                        destination_page + 1, target_structure.page_count
                    )
                )
        except (OSError, RuntimeError, ValueError) as error:
            logger.warning(
                "Unable to validate remote PDF destination: target=%s "
                "destination_page=%d error=%s",
                target_path,
                destination_page + 1,
                error,
            )
            self._show_pdf_link_error(
                "Unable to follow this PDF link. The target document or "
                "destination page could not be read."
            )
            return

        self.remote_document_requested.emit(
            target_path, destination_page, source_path
        )

    @staticmethod
    def _remote_destination_page(
        source_path: Path, target_path: Path, source_page: int,
        page_position: QPointF,
    ) -> int:
        """Return the zero-based remote GoToR destination page for a clicked link."""
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        def action_value(annotation, key: str):
            value = annotation.get(key)
            return value.get_object() if hasattr(value, "get_object") else value

        def file_spec_name(value) -> str:
            value = value.get_object() if hasattr(value, "get_object") else value
            if hasattr(value, "get"):
                value = value.get("/UF", value.get("/F", value))
                value = value.get_object() if hasattr(value, "get_object") else value
            return str(value or "")

        try:
            with local_path(source_path).open("rb") as stream:
                reader = PdfReader(stream, strict=False)
                if source_page < 0 or source_page >= len(reader.pages):
                    raise ValueError("Source page is outside the source PDF.")
                page = reader.pages[source_page]
                try:
                    height = float(page.mediabox.height)
                except (TypeError, ValueError, AttributeError):
                    height = 0.0
                annotations = action_value(page, "/Annots") or []
                candidates = []
                for annotation in annotations:
                    annotation = annotation.get_object() if hasattr(annotation, "get_object") else annotation
                    if not hasattr(annotation, "get"):
                        continue
                    if str(annotation.get("/Subtype", "")).lstrip("/") != "Link":
                        continue
                    action = action_value(annotation, "/A")
                    if not hasattr(action, "get"):
                        continue
                    if str(action.get("/S", "")).lstrip("/") != "GoToR":
                        continue
                    file_spec = action.get("/F", action.get("/UF", ""))
                    filename = file_spec_name(file_spec).replace("\\", "/").rsplit("/", 1)[-1]
                    if filename and filename.casefold() != target_path.name.casefold():
                        continue
                    destination = action.get("/D", annotation.get("/Dest"))
                    rect = annotation.get("/Rect")
                    contains = False
                    if rect is not None:
                        try:
                            x1, y1, x2, y2 = (float(rect[index]) for index in range(4))
                            x, y = page_position.x(), page_position.y()
                            if height:
                                y = height - y
                            contains = (min(x1, x2) <= x <= max(x1, x2)
                                        and min(y1, y2) <= y <= max(y1, y2))
                        except (IndexError, TypeError, ValueError):
                            contains = False
                    candidates.append((contains, destination))
                if not candidates:
                    raise ValueError("No matching remote PDF link was found on the source page.")
                inside = [destination for contains, destination in candidates if contains]
                if len(inside) > 1:
                    raise ValueError("Multiple remote PDF links match the click position.")
                if inside:
                    chosen = inside[0]
                elif len(candidates) == 1:
                    chosen = candidates[0][1]
                else:
                    raise ValueError(
                        "The remote PDF link at the click position could not be resolved."
                    )
                if chosen is None:
                    raise ValueError("The remote PDF destination is missing.")
                chosen = chosen.get_object() if hasattr(chosen, "get_object") else chosen
                if not isinstance(chosen, (list, tuple)):
                    raise ValueError("Remote named or non-array PDF destinations are not supported.")
                if not chosen:
                    raise ValueError("The remote PDF destination is empty.")
                first = chosen[0]
                first = first.get_object() if hasattr(first, "get_object") else first
                if isinstance(first, bool) or not isinstance(first, int):
                    raise ValueError("The remote PDF destination page is not an integer.")
                destination_page = first
                if destination_page < 0:
                    raise ValueError("The remote PDF destination page is negative.")
        except ValueError:
            raise
        except (OSError, RuntimeError, KeyError, TypeError, PyPdfError) as error:
            raise ValueError("Unable to read the source PDF remote link: {}".format(error)) from error
        if target_path.is_file():
            try:
                structure = inspect_pdf_structure(target_path)
            except (OSError, RuntimeError, ValueError) as error:
                raise ValueError(
                    "Unable to inspect the destination PDF: {}".format(error)
                ) from error
            if destination_page >= structure.page_count:
                raise ValueError(
                    "Destination page {} is outside the target document ({} pages).".format(
                        destination_page + 1, structure.page_count
                    )
                )
        return destination_page

    @staticmethod
    def _resolve_remote_target_path(source_path: Path, url_text: str) -> Path:
        parsed = urlsplit(url_text)
        if parsed.scheme not in ("", "file") or parsed.netloc not in ("", "localhost"):
            raise ValueError("Only local PDF GoToR targets are supported.")

        raw_path = unquote(parsed.path if parsed.scheme else url_text)
        if not raw_path:
            raise ValueError("The remote link does not specify a target file.")
        if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
            raw_path = raw_path[1:]

        target = Path(raw_path)
        if target.is_absolute() or PureWindowsPath(raw_path).is_absolute():
            return local_path(target)
        return local_path(source_path.parent / PurePosixPath(raw_path))


    def eventFilter(self, watched: object, event: QEvent) -> bool:
        if watched is self.bookmarks_group and event.type() in {
            QEvent.Type.ShowToParent, QEvent.Type.HideToParent,
        }:
            self._sync_bookmarks_action()
        if (
            watched in (self.pdf_view, self.pdf_view.viewport())
            and event.type() == QEvent.Type.Wheel
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            delta = event.angleDelta().y()
            if delta:
                self.set_zoom(self.zoom_factor + delta / 1200)
                event.accept()
                return True
        if (
            watched is self.pdf_view.viewport()
            and event.type() == QEvent.Type.Leave
        ):
            self._hover_request_id += 1
            self._hover_link_position = None
            self.pdf_view.viewport().unsetCursor()
        if (
            watched is self.pdf_view.viewport()
            and event.type() == QEvent.Type.MouseMove
        ):
            if not self.pdf_view._selecting:
                self._schedule_hover_link_check(event.position().toPoint())
            return super().eventFilter(watched, event)
        if (
            watched is self.pdf_view.viewport()
            and event.type()
            in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)
        ):
            position = event.position().toPoint()
            page_position = self._pdf_position_at_viewport_point(position)
            logger.debug(
                "PDF view received mouse %s at viewport=(%d, %d), "
                "page=%s, PDF point=%s",
                "press"
                if event.type() == QEvent.Type.MouseButtonPress
                else "release",
                position.x(),
                position.y(),
                page_position[0] + 1 if page_position else "(outside page)",
                page_position[1] if page_position else "(unmapped)",
            )
            if (
                event.type() == QEvent.Type.MouseButtonRelease
                and event.button() == Qt.MouseButton.LeftButton
                and not self.pdf_view._selecting
                and page_position is not None
            ):
                self._log_link_at_click(
                    page_position[0], page_position[1], position
                )
        return super().eventFilter(watched, event)

    def set_search_query(self, text: str, notify: bool = True) -> None:
        if notify:
            self._metric_search_started = time.perf_counter()
            self.metrics_search_changing.emit()
        self.search_query = text
        self.pdf_view.setCurrentSearchResultIndex(-1)
        self.search_model.setSearchString(
            text if not notify or self.search_scope_text == "Current Document" else ""
        )
        self._update_search_controls()
        if notify:
            self.search_requested.emit(self, self.search_scope_text, text)

    def _update_search_controls(self, *_args: object) -> None:
        self.search_availability_changed.emit()

    def _next_search_result(self) -> None:
        count = self.search_model.rowCount(QModelIndex())
        if count:
            current = self.pdf_view.currentSearchResultIndex()
            self.pdf_view.setCurrentSearchResultIndex((current + 1) % count)

    def _previous_search_result(self) -> None:
        count = self.search_model.rowCount(QModelIndex())
        if count:
            current = self.pdf_view.currentSearchResultIndex()
            target = count - 1 if current < 0 else (current - 1) % count
            self.pdf_view.setCurrentSearchResultIndex(target)

    def _navigate_to_bookmark(self, index: QModelIndex) -> None:
        page = self.bookmark_model.data(index, QPdfBookmarkModel.Role.Page)
        if page is None or int(page) < 0:
            return
        location = self.bookmark_model.data(index, QPdfBookmarkModel.Role.Location)
        if not isinstance(location, QPointF):
            location = QPointF()
        zoom = self.bookmark_model.data(index, QPdfBookmarkModel.Role.Zoom)
        if zoom is None or float(zoom) <= 0:
            zoom = self.pdf_view.zoomFactor()
        self.pdf_view.pageNavigator().jump(int(page), location, float(zoom))
        self.reveal_requested.emit(self)

    def set_zoom(self, factor: float) -> None:
        self.zoom_factor = max(0.5, min(3.0, factor))
        self.pdf_view.setZoomMode(QPdfView.ZoomMode.Custom)
        self.pdf_view.setZoomFactor(self.zoom_factor)

    def has_unsaved_changes(self) -> bool:
        editors = (
            self.findChildren(QPlainTextEdit)
            + self.findChildren(QTextEdit)
        )
        return any(
            not editor.isReadOnly() and editor.document().isModified()
            for editor in editors
        )


@dataclass
class ApplicationLibraryEntry:
    application: SubmissionModel
    identifier: str
    folder_name: str
    sequence_count: int
    most_recent_sequence: str


class AssociateApplicationDialog(QDialog):
    def __init__(self, applications: List[SubmissionModel], product: SubmissionModel, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Associate Existing Application")
        self.resize(720, 360)
        layout = QVBoxLayout(self)
        notice = QLabel("Choose a loaded application. Source files and application metadata are shared; "
                        "product information remains independent.")
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.applications = QTreeWidget()
        self.applications.setHeaderLabels(["Application", "Application ID", "Source folder"])
        linked = {str(path).casefold() for path in product.ectd_sources}
        for application in applications:
            associated = str(application.folder_path).casefold() in linked
            item = QTreeWidgetItem(self.applications, [
                application.display_name + (" (Already associated)" if associated else ""),
                application_display_id(application), str(application.folder_path),
            ])
            item.setData(0, Qt.ItemDataRole.UserRole, application)
            if associated:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
        layout.addWidget(self.applications)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_application(self) -> Optional[SubmissionModel]:
        item = self.applications.currentItem()
        if item is None or not item.flags() & Qt.ItemFlag.ItemIsEnabled:
            return None
        return item.data(0, Qt.ItemDataRole.UserRole)

    def accept(self) -> None:
        if self.selected_application() is None:
            QMessageBox.warning(self, "Choose Application", "Select an application that is not already associated.")
            return
        super().accept()


class NewApplicationDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("New Application")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_input = QLineEdit()
        self.description_input = QPlainTextEdit()
        self.location_input = QLineEdit()
        location = QHBoxLayout()
        location.addWidget(self.location_input)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        location.addWidget(browse)
        form.addRow("Product ID", self.name_input)
        form.addRow("Description (optional)", self.description_input)
        form.addRow("Existing application location", location)
        layout.addLayout(form)
        notice = QLabel("Files and folders are linked, not copied. The selected location is the application's identity.")
        notice.setWordWrap(True)
        layout.addWidget(notice)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Choose Application Location", self.location_input.text())
        if selected:
            self.location_input.setText(selected)


class NewProductDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("New Product")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_input = QLineEdit()
        self.id_input = QLineEdit()
        self.type_input = QLineEdit()
        form.addRow("Product Name (required)", self.name_input)
        form.addRow("Product ID (optional)", self.id_input)
        form.addRow("Product Type (optional)", self.type_input)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class RenameProductDialog(QDialog):
    def __init__(self, current_name: str, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Rename Product")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        current = QLabel(current_name)
        current.setTextFormat(Qt.TextFormat.PlainText)
        self.name_input = QLineEdit(current_name)
        self.name_input.selectAll()
        form.addRow("Current Name", current)
        form.addRow("New Name", self.name_input)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class ManageHiddenRecordsDialog(QDialog):
    def __init__(self, store: HiddenRecordStore, changed: Callable[[], None], parent: QWidget) -> None:
        super().__init__(parent)
        self.store = store
        self.changed = changed
        self.setWindowTitle("Manage Hidden Records")
        self.resize(850, 400)
        layout = QVBoxLayout(self)
        notice = QLabel("Hidden parent records also hide their children. Unhide the parent to show them.")
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.records = QTreeWidget()
        self.records.setColumnCount(4)
        self.records.setHeaderLabels(["Record Name", "Record Type", "Original Location", "Date Hidden"])
        self.records.setRootIsDecorated(False)
        self.records.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        layout.addWidget(self.records)
        buttons = QHBoxLayout()
        self.selected_button = QPushButton("Unhide Selected")
        self.selected_button.clicked.connect(self._unhide_selected)
        buttons.addWidget(self.selected_button)
        self.all_button = QPushButton("Unhide All")
        self.all_button.clicked.connect(self._unhide_all)
        buttons.addWidget(self.all_button)
        buttons.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self._populate()

    def _populate(self) -> None:
        self.records.clear()
        for record in self.store.records:
            item = QTreeWidgetItem([
                record.name, record.record_type, record.location,
                datetime.fromisoformat(record.hidden_at).strftime("%Y-%m-%d %H:%M"),
            ])
            item.setData(0, Qt.ItemDataRole.UserRole, record.identity)
            self.records.addTopLevelItem(item)
        self.all_button.setEnabled(bool(self.store.records))
        self.selected_button.setEnabled(bool(self.store.records))
        for column in range(4):
            self.records.resizeColumnToContents(column)

    def _unhide(self, identities: set[tuple[str, str, str]]) -> None:
        if not identities:
            return
        try:
            self.store.unhide(identities)
        except (OSError, ValueError) as error:
            logger.exception("Unable to unhide records")
            QMessageBox.warning(self, "Unable to Unhide Records", str(error))
            return
        self.changed()
        self._populate()

    def _unhide_selected(self) -> None:
        self._unhide({tuple(item.data(0, Qt.ItemDataRole.UserRole))
                      for item in self.records.selectedItems()})

    def _unhide_all(self) -> None:
        self._unhide({record.identity for record in self.store.records})


@dataclass
class LibraryScanResult:
    applications: List[SubmissionModel]
    workspace_applications: List[SubmissionModel]
    workspace_error: str
    invalid_roots: List[str]
    errors: List[str]
    invalid_candidates: int
    files_discovered: int
    folders_discovered: int
    preloaded_roots: List[str] = field(default_factory=list)


class LibraryScanSignals(QObject):
    progress = Signal(str)
    completed = Signal(object, str)


class LibraryScanTask(QRunnable):
    def __init__(
        self, roots: Tuple[Path, ...], include_records: bool,
        workspace_applications: Tuple[SubmissionModel, ...],
        preloaded_roots: Tuple[Path, ...] = (),
    ) -> None:
        super().__init__()
        self.roots = roots
        self.include_records = include_records
        self.workspace_applications = workspace_applications
        self.preloaded_roots = {self._preload_key(path) for path in preloaded_roots}
        self.signals = LibraryScanSignals()

    @staticmethod
    def _preload_key(path: Path) -> str:
        try:
            return str(Path(local_path(path)).resolve()).casefold()
        except (OSError, ValueError):
            return str(path).casefold()

    def run(self) -> None:
        try:
            result = self._scan()
        except Exception as error:
            logger.exception("Unable to scan application library")
            self.signals.completed.emit(None, str(error) or type(error).__name__)
            return
        applications = {
            str(model.folder_path).casefold(): model
            for model in (*result.applications, *result.workspace_applications)
        }
        logger.info("Library discovery counts", extra={
            "loading_file_count": result.files_discovered,
            "loading_folder_count": result.folders_discovered,
            "loading_sequence_count": sum(len(model.sequences) for model in applications.values()),
        })
        self.signals.completed.emit(result, "")

    def _scan(self) -> LibraryScanResult:
        candidates: Dict[str, Path] = {}
        invalid_roots: List[str] = []
        errors: List[str] = []
        files_discovered = 0
        folders_discovered = 0
        self.signals.progress.emit("Discovering application files...")
        with timing("scan directory enumeration"), timing("filesystem discovery"):
            for root in self.roots:
                try:
                    root = local_path(root)
                    if not root.is_dir():
                        invalid_roots.append(str(root))
                        continue
                    for directory, _, filenames in walk_content(
                        root, lambda error: errors.append("{}: {}".format(root, error))
                    ):
                        files_discovered += len(filenames)
                        folders_discovered += 1
                        if not any(name.casefold() in {"index.xml", "submissionunit.xml"} for name in filenames):
                            continue
                        sequence_directory = Path(directory)
                        if not sequence_directory.name.isdecimal():
                            continue
                        application_root = local_path(sequence_directory.parent)
                        candidates.setdefault(str(application_root).casefold(), application_root)
                except (OSError, ValueError) as error:
                    logger.exception("Unable to scan application library root %s", root)
                    errors.append("{}: {}".format(root, error))

        self.signals.progress.emit("Parsing detected applications...")
        applications: List[SubmissionModel] = []
        invalid_candidates = 0
        preloaded_roots: List[str] = []
        for root in candidates.values():
            key = self._preload_key(root)
            if key in self.preloaded_roots:
                preloaded_roots.append(key)
                continue
            try:
                with timing("application loading"), timing("regulatory parsing"):
                    application = (
                        load_submission(root) if self.include_records
                        else load_submission(root, include_records=False)
                    )
            except (OSError, ET.ParseError, ValueError) as error:
                invalid_candidates += 1
                logger.warning("Skipping invalid eCTD application candidate %s: %s", root, error)
                continue
            if self.include_records and not application.sequences:
                invalid_candidates += 1
                logger.warning("Skipping eCTD application candidate with no sequences: %s", root)
                continue
            applications.append(application)
        workspace_applications = []
        workspace_error = ""
        if self.workspace_applications:
            self.signals.progress.emit("Reading registered applications...")
        for application in self.workspace_applications:
            if application.workspace_product or application.folder_path.is_dir():
                try:
                    with timing("product loading" if application.workspace_product else "application loading"):
                        application = (
                            refresh_submission(application) if self.include_records
                            else replace(application, records_loaded=False)
                        )
                except (OSError, ValueError, ET.ParseError) as error:
                    workspace_error = "Unable to load created application {}: {}".format(
                        application.folder_path, error,
                    )
                    logger.exception("Unable to load created application")
                    continue
            workspace_applications.append(application)
        return LibraryScanResult(
            applications, workspace_applications, workspace_error,
            invalid_roots, errors, invalid_candidates, files_discovered, folders_discovered,
            preloaded_roots,
        )


class LibraryScanDialog(QDialog):
    scan_finished = Signal()

    def __init__(
        self, parent: QWidget, roots: Tuple[Path, ...], include_records: bool,
        workspace_applications: Tuple[SubmissionModel, ...],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Scanning Application Library")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.scan_result: Optional[LibraryScanResult] = None
        self.error = ""
        self.completed = False
        layout = QVBoxLayout(self)
        self.label = QLabel("Discovering application files...")
        layout.addWidget(self.label)
        progress = QProgressBar()
        progress.setRange(0, 0)
        layout.addWidget(progress)
        self.task = LibraryScanTask(roots, include_records, workspace_applications)
        self.task.signals.progress.connect(self.label.setText)
        self.task.signals.completed.connect(self._scan_completed)

    def _scan_completed(self, result: Optional[LibraryScanResult], error: str) -> None:
        self.scan_result = result
        self.error = error
        self.completed = True
        self.scan_finished.emit()

    def reject(self) -> None:
        if self.completed:
            super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.completed:
            super().closeEvent(event)
        else:
            event.ignore()


class ApplicationLibraryPanel(QWidget):
    """Manage configured library roots and display detected eCTD applications."""

    application_selected = Signal(object)

    def __init__(
        self,
        settings: QSettings,
        additional_roots: Optional[List[str]] = None,
        cached_applications: Optional[Dict[str, SubmissionModel]] = None,
        identity_registry: Optional[IdentityRegistry] = None,
        entity_data: Optional[EntityDataBridge] = None,
        defer_scan: bool = False,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.identity_registry = identity_registry
        self.workspace_applications = WorkspaceApplications(settings, entity_data)
        self.product_id_store = ProductIdentityStore(settings, entity_data)
        self._applications: Dict[str, SubmissionModel] = {}
        self._scan_succeeded = False
        self._scan_dialog: Optional[LibraryScanDialog] = None
        self._background_scan_task: Optional[LibraryScanTask] = None
        self._background_scan_roots: List[Path] = []
        self._background_scan_workspace_error = ""
        self._background_scan_abandoned = False
        self._pending_preloaded_models: Dict[str, SubmissionModel] = {}
        self._pending_preloaded_include_records = True
        self._application_load_status: Dict[str, Tuple[ApplicationLoadState, str]] = {}
        self._root_paths = self._configured_roots()
        self._root_prompt_pending = False

        for root in additional_roots or []:
            self._append_root(Path(root))
        self._persist_roots()

        layout = QVBoxLayout(self)
        heading = QLabel("Application Library")
        heading.setStyleSheet("font-weight: bold;")
        layout.addWidget(heading)
        layout.addWidget(
            QLabel(
                "Configured root folders are scanned for eCTD applications. "
                "Add other locations below."
            )
        )

        roots_heading = QLabel("Additional root folders")
        roots_heading.setStyleSheet("font-weight: bold;")
        layout.addWidget(roots_heading)
        self.roots_list = QListWidget()
        self.roots_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        layout.addWidget(self.roots_list)

        root_buttons = QHBoxLayout()
        self.add_root_button = QPushButton("Add Folder...")
        self.add_root_button.clicked.connect(self._choose_root)
        self.remove_root_button = QPushButton("Remove Selected")
        self.remove_root_button.clicked.connect(self._remove_selected_roots)
        self.scan_button = QPushButton("Rescan")
        self.scan_button.clicked.connect(
            lambda: self.scan(prompt_for_root=True)
        )
        root_buttons.addWidget(self.add_root_button)
        root_buttons.addWidget(self.remove_root_button)
        root_buttons.addStretch()
        root_buttons.addWidget(self.scan_button)
        layout.addLayout(root_buttons)

        applications_heading = QLabel("Detected applications")
        applications_heading.setStyleSheet("font-weight: bold;")
        layout.addWidget(applications_heading)
        self.applications_list = QTreeWidget()
        self.applications_list.setColumnCount(7)
        self.applications_list.setHeaderLabels(
            [
                "Product ID",
                "Application Number",
                "Submission Type",
                "Folder name",
                "Sequences",
                "Most recent sequence",
                "Product Name",
            ]
        )
        self.applications_list.setRootIsDecorated(False)
        self.applications_list.setAlternatingRowColors(True)
        self.applications_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.applications_list.itemDoubleClicked.connect(
            self._open_selected_application
        )
        layout.addWidget(self.applications_list, 1)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self._refresh_roots_list()
        if cached_applications is not None:
            self._show_cached_applications(cached_applications)
        elif defer_scan:
            self._scan_succeeded = False
            self.status_label.setText("Application library scan is queued.")
        else:
            self.scan()

    def _show_cached_applications(self, applications: Dict[str, SubmissionModel]) -> None:
        self._applications = dict(applications)
        self._register_identities(applications.values())
        self._scan_succeeded = True
        registered = {str(model.folder_path).casefold() for model in self.workspace_applications.get()}
        entries = sorted(
            applications.items(),
            key=lambda entry: (entry[1].product_id.casefold(), entry[1].display_name.casefold(),
                               str(entry[1].folder_path).casefold()),
        )
        for key, application in entries:
            item = QTreeWidgetItem([
                application.product_id, application_display_id(application),
                submission_type(application),
                application.display_name if key in registered else format_application_display_name(application.display_name),
                str(len(application.sequences)),
                application.sequences[-1].number if application.sequences else "--",
                self.product_id_store.display_name(application),
            ])
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            tooltip = ("Locally registered product; no source folder is required."
                       if application.workspace_product else str(application.folder_path))
            item.setToolTip(0, tooltip)
            item.setToolTip(1, tooltip)
            item.setData(0, int(Qt.ItemDataRole.UserRole) + 1, tooltip)
            self._apply_application_load_indicator(item, key)
            self.applications_list.addTopLevelItem(item)
        for column in (0, 2, 3):
            self.applications_list.resizeColumnToContents(column)
        self.status_label.setText("Showing cached applications; rescan to check for changes.")

    def _register_identities(self, models: Iterable[SubmissionModel]) -> None:
        if self.identity_registry is None:
            return
        try:
            keys = _identity_model_keys(models, include_products=True)
        except (OSError, ValueError):
            logger.error("Unable to collect stable identity evidence.",
                         extra={"identity_event": "unavailable"})
            return
        _register_identity_keys(self.identity_registry, keys)

    @staticmethod
    def _likely_scan_roots() -> List[Path]:
        locations = (
            QStandardPaths.StandardLocation.DesktopLocation,
            QStandardPaths.StandardLocation.DocumentsLocation,
            QStandardPaths.StandardLocation.DownloadLocation,
        )
        roots: List[Path] = []
        seen = set()
        for location in locations:
            path_text = QStandardPaths.writableLocation(location)
            if not path_text:
                continue
            path = Path(path_text).expanduser()
            try:
                path = local_path(path)
                key = str(path).casefold()
                if path.is_dir() and key not in seen:
                    roots.append(path)
                    seen.add(key)
            except (OSError, ValueError):
                logger.warning("Automatic library location is not a readable local folder.")
        return roots

    def _scan_roots(self) -> List[Path]:
        roots: List[Path] = []
        seen = set()
        roots_to_scan = list(self._root_paths)
        if self.settings.value(
            AUTO_SEARCH_COMMON_FOLDERS_SETTING, False, type=bool
        ):
            roots_to_scan.extend(self._likely_scan_roots())
        for path in roots_to_scan:
            key = self._root_key(path)
            if key not in seen:
                roots.append(path)
                seen.add(key)
        return roots

    @staticmethod
    def _root_key(path: Path) -> str:
        return str(path.expanduser().absolute()).casefold()

    def _configured_roots(self) -> List[Path]:
        configured = self.settings.value("library/root_folders", [])
        if isinstance(configured, str):
            configured = [configured]
        if not isinstance(configured, (list, tuple)):
            logger.warning(
                "Ignoring invalid configured application library roots: %r",
                configured,
            )
            return []
        roots: List[Path] = []
        seen = set()
        for value in configured:
            if not isinstance(value, str) or not value.strip():
                continue
            path = Path(value).expanduser()
            key = self._root_key(path)
            if key not in seen:
                roots.append(path)
                seen.add(key)
        return roots

    def _append_root(self, path: Path) -> bool:
        path = path.expanduser()
        key = self._root_key(path)
        if any(self._root_key(existing) == key for existing in self._root_paths):
            return False
        self._root_paths.append(path)
        return True

    def _persist_roots(self) -> None:
        self.settings.setValue(
            "library/root_folders", [str(path) for path in self._root_paths]
        )
        self.settings.sync()

    def _refresh_roots_list(self) -> None:
        self.roots_list.clear()
        for path in self._root_paths:
            self.roots_list.addItem(str(path))

    def _choose_root(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self, "Add Application Library Root"
        )
        if not selected:
            return
        if self._append_root(Path(selected)):
            self._persist_roots()
            self._refresh_roots_list()
            self.scan()

    def _remove_selected_roots(self) -> None:
        selected = {self.roots_list.row(item) for item in self.roots_list.selectedItems()}
        if not selected:
            self.status_label.setText("Select one or more root folders to remove.")
            return
        self._root_paths = [
            path for index, path in enumerate(self._root_paths)
            if index not in selected
        ]
        self._persist_roots()
        self._refresh_roots_list()
        self.scan()

    @timed("library scanning")
    @timed("record scanning")
    def scan(self, prompt_for_root: bool = False) -> None:
        if self._scan_dialog is not None:
            return
        if self._background_scan_task is not None:
            self.status_label.setText("Application library scan is already in progress.")
            return
        roots = self._scan_roots()
        include_records = self.settings.value("display/ectd", True, type=bool)
        workspace_error = ""
        try:
            workspace_applications = tuple(deepcopy(self.workspace_applications.get()))
        except (OSError, ValueError) as error:
            workspace_applications = ()
            workspace_error = str(error)
            logger.exception("Unable to read created application registrations")
        result = LibraryScanResult([], [], workspace_error, [], [], 0, 0, 0)
        dialog = None
        if roots or workspace_applications:
            dialog = LibraryScanDialog(self, tuple(roots), include_records, workspace_applications)
            self._scan_dialog = dialog
            loop = QEventLoop(self)
            dialog.scan_finished.connect(loop.quit)
            dialog.show()
            QThreadPool.globalInstance().start(dialog.task)
            loop.exec()
            loop.deleteLater()
            if not dialog.completed:
                dialog.task.signals.completed.connect(
                    lambda _result, _error: self._finish_interrupted_scan(dialog)
                )
                self._scan_succeeded = False
                self.status_label.setText("Application library scanning was interrupted.")
                return
            if dialog.scan_result is None:
                self._scan_succeeded = False
                message = "Unable to scan application library: " + dialog.error
                self.status_label.setText(message)
                self._scan_dialog = None
                dialog.accept()
                dialog.deleteLater()
                QMessageBox.warning(self, "Unable to Scan Application Library", message)
                return
            result = dialog.scan_result
            if workspace_error and not result.workspace_error:
                result.workspace_error = workspace_error
            dialog.label.setText("Finalizing application library...")
        finalization_error = ""
        try:
            self._apply_library_scan(result, roots, prompt_for_root)
        except Exception as error:
            logger.exception("Unable to finalize application library")
            self._scan_succeeded = False
            finalization_error = str(error) or type(error).__name__
            self.status_label.setText("Unable to finalize application library: " + finalization_error)
        finally:
            if dialog is not None:
                self._scan_dialog = None
                dialog.accept()
                dialog.deleteLater()
        if finalization_error:
            QMessageBox.warning(self, "Unable to Scan Application Library", finalization_error)

    def start_deferred_scan(
        self, preloaded_models: Optional[Dict[str, SubmissionModel]] = None,
    ) -> bool:
        if self._scan_dialog is not None or self._background_scan_task is not None:
            return False
        roots = self._scan_roots()
        include_records = self.settings.value("display/ectd", True, type=bool)
        workspace_error = ""
        try:
            workspace_applications = tuple(deepcopy(self.workspace_applications.get()))
        except (OSError, ValueError) as error:
            workspace_applications = ()
            workspace_error = str(error)
            logger.exception("Unable to read created application registrations")
        self._pending_preloaded_models = {
            self._normalize_load_key(key): model
            for key, model in (preloaded_models or {}).items()
        }
        self._pending_preloaded_include_records = include_records
        self._background_scan_roots = roots
        self._background_scan_workspace_error = workspace_error
        self._background_scan_abandoned = False
        self._scan_succeeded = False
        if not roots and not workspace_applications:
            result = LibraryScanResult([], [], workspace_error, [], [], 0, 0, 0)
            self._background_scan_completed(result, "")
            return True
        preloaded_roots = tuple(
            model.folder_path for model in self._pending_preloaded_models.values()
        )
        task = LibraryScanTask(
            tuple(roots), include_records, workspace_applications,
            preloaded_roots=preloaded_roots,
        )
        self._background_scan_task = task
        self.status_label.setText("Scanning application library in the background...")
        task.signals.progress.connect(self._background_scan_progress)
        task.signals.completed.connect(self._background_scan_completed)
        QThreadPool.globalInstance().start(task)
        return True

    def _background_scan_progress(self, message: str) -> None:
        if self._background_scan_task is None or self._background_scan_abandoned:
            return
        self.status_label.setText(message)

    def _background_scan_completed(
        self, result: Optional[LibraryScanResult], error: str,
    ) -> None:
        if self._background_scan_abandoned:
            self._background_scan_task = None
            self._pending_preloaded_models = {}
            return
        roots = self._background_scan_roots
        workspace_error = self._background_scan_workspace_error
        include_records = self._pending_preloaded_include_records
        preloaded_models = self._pending_preloaded_models
        self._background_scan_task = None
        self._background_scan_roots = []
        self._background_scan_workspace_error = ""
        self._pending_preloaded_models = {}
        if result is None:
            self._scan_succeeded = False
            message = "Unable to scan application library: " + (error or "Unknown error")
            self.status_label.setText(message)
            self._notify_window_status(message)
            return
        for key in result.preloaded_roots:
            model = preloaded_models.get(key)
            if model is None:
                continue
            if include_records and not model.sequences:
                continue
            result.applications.append(model)
        if workspace_error and not result.workspace_error:
            result.workspace_error = workspace_error
        finalization_error = ""
        try:
            self._apply_library_scan(result, roots, False)
        except Exception as error_value:
            logger.exception("Unable to finalize application library")
            self._scan_succeeded = False
            finalization_error = str(error_value) or type(error_value).__name__
            self.status_label.setText("Unable to finalize application library: " + finalization_error)
        if finalization_error:
            self._notify_window_status(
                "Application library scan could not finish. Check the application log."
            )
        elif not self._scan_succeeded:
            self._notify_window_status(
                "Application library scan finished with issues. Check the library panel."
            )

    def cancel_background_scan(self) -> None:
        self._background_scan_abandoned = True
        self._background_scan_task = None
        self._background_scan_roots = []
        self._background_scan_workspace_error = ""
        self._pending_preloaded_models = {}

    @staticmethod
    def _normalize_load_key(value: str) -> str:
        try:
            return str(local_path(Path(value)).resolve()).casefold()
        except (OSError, ValueError):
            return str(value).casefold()

    def set_application_load_state(
        self, key: str, state: ApplicationLoadState, error: str = "",
    ) -> None:
        state = ApplicationLoadState(state)
        normalized = self._normalize_load_key(key)
        if state is ApplicationLoadState.NOT_LOADED:
            self._application_load_status.pop(normalized, None)
        else:
            self._application_load_status[normalized] = (state, str(error))
        for index in range(self.applications_list.topLevelItemCount()):
            item = self.applications_list.topLevelItem(index)
            self._apply_application_load_indicator(
                item, item.data(0, Qt.ItemDataRole.UserRole)
            )

    def _apply_application_load_indicator(
        self, item: QTreeWidgetItem, root_key: object,
    ) -> None:
        base_role = int(Qt.ItemDataRole.UserRole) + 1
        base = item.data(0, base_role)
        if not isinstance(base, str):
            base = item.toolTip(0)
            item.setData(0, base_role, base)
        status = self._application_load_status.get(
            self._normalize_load_key(str(root_key or ""))
        )
        if status is None or status[0] is ApplicationLoadState.READY:
            item.setToolTip(0, base)
            item.setToolTip(1, base)
            return
        state, error = status
        if state is ApplicationLoadState.QUEUED:
            suffix = "Loading status: Queued."
        elif state is ApplicationLoadState.LOADING:
            suffix = "Loading status: Loading..."
        else:
            suffix = "Loading status: Failed." + (" " + error if error else "")
        tooltip = base + "\n" + suffix if base else suffix
        item.setToolTip(0, tooltip)
        item.setToolTip(1, tooltip)

    def _notify_window_status(self, message: str) -> None:
        parent = self.parent()
        status_bar = getattr(parent, "statusBar", None)
        if callable(status_bar):
            try:
                status_bar().showMessage(message, 15000)
            except RuntimeError:
                pass

    def _apply_library_scan(
        self, result: LibraryScanResult, roots: List[Path], prompt_for_root: bool,
    ) -> None:
        metrics_manager.count_files(result.files_discovered)
        invalid_roots = result.invalid_roots
        scan_errors = result.errors
        invalid_candidates = result.invalid_candidates
        entries: List[ApplicationLibraryEntry] = []
        unavailable_applications: List[str] = []
        for application in result.applications:
            try:
                self.product_id_store.initialize(application)
            except (OSError, ET.ParseError, ValueError) as error:
                invalid_candidates += 1
                logger.warning(
                    "Skipping invalid eCTD application candidate %s: %s",
                    application.folder_path,
                    error,
                )
                continue
            entries.append(
                ApplicationLibraryEntry(
                    application=application,
                    identifier=application.product_id,
                    folder_name=format_application_display_name(
                        application.display_name
                    ),
                    sequence_count=len(application.sequences),
                    most_recent_sequence=application.sequences[-1].number if application.sequences else "--",
                )
            )

        workspace_error = result.workspace_error
        try:
            for application in result.workspace_applications:
                key = str(application.folder_path).casefold()
                self.product_id_store.initialize(application)
                entries = [entry for entry in entries
                           if str(entry.application.folder_path).casefold() != key]
                entries.append(ApplicationLibraryEntry(
                    application=application, identifier=application.product_id,
                    folder_name=application.display_name, sequence_count=len(application.sequences),
                    most_recent_sequence=application.sequences[-1].number if application.sequences else "--",
                ))
                if not application.workspace_product and not application.folder_path.is_dir():
                    unavailable_applications.append(str(application.folder_path))
        except (OSError, ValueError) as error:
            workspace_error = str(error)
            logger.exception("Unable to read created application registrations")

        entries.sort(
            key=lambda entry: (
                entry.identifier.casefold(),
                entry.folder_name.casefold(),
                str(entry.application.folder_path).casefold(),
            )
        )
        applications: Dict[str, SubmissionModel] = {}
        items: List[QTreeWidgetItem] = []
        for entry in entries:
            root_key = str(entry.application.folder_path).casefold()
            applications[root_key] = entry.application
            item = QTreeWidgetItem(
                [
                    entry.identifier,
                    application_display_id(entry.application),
                    submission_type(entry.application),
                    entry.folder_name,
                    str(entry.sequence_count),
                    entry.most_recent_sequence,
                    self.product_id_store.display_name(entry.application),
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, root_key)
            tooltip = ("Locally registered product; no source folder is required."
                       if entry.application.workspace_product else str(entry.application.folder_path))
            item.setToolTip(0, tooltip)
            item.setToolTip(1, tooltip)
            item.setData(0, int(Qt.ItemDataRole.UserRole) + 1, tooltip)
            self._apply_application_load_indicator(item, root_key)
            items.append(item)
            if entry.application.product_identity_error:
                scan_errors.append(entry.application.product_identity_error)
        self.applications_list.clear()
        self.applications_list.addTopLevelItems(items)
        self._applications = applications
        self._register_identities(entry.application for entry in entries)
        metrics_manager.count_records(sum(
            sequence.document_count for entry in entries
            for sequence in entry.application.sequences
        ))
        self.applications_list.resizeColumnToContents(0)
        self.applications_list.resizeColumnToContents(2)
        self.applications_list.resizeColumnToContents(3)

        messages = [
            "Found {} application(s) while scanning {} folder(s).".format(
                len(entries), len(roots)
            )
        ]
        if not roots and not entries:
            messages.append(
                "No common user folders are available to scan. Add a root folder "
                "to begin building your library."
            )
        if invalid_roots:
            messages.append(
                "{} configured root folder(s) could not be found.".format(
                    len(invalid_roots)
                )
            )
            for path in invalid_roots:
                logger.warning("Configured application library root not found: %s", path)
        if invalid_candidates:
            messages.append(
                "{} invalid application candidate(s) skipped; see the log for details.".format(
                    invalid_candidates
                )
            )
        if scan_errors:
            messages.append(
                "{} root folder(s) could not be fully scanned.".format(
                    len(scan_errors)
                )
            )
        if workspace_error:
            messages.append(workspace_error)
        if unavailable_applications:
            messages.append("Created application location(s) unavailable: " + "; ".join(unavailable_applications))
        self._scan_succeeded = not (
            invalid_roots or invalid_candidates or scan_errors or workspace_error or unavailable_applications
        )
        self.status_label.setText(" ".join(messages))
        self.status_label.setToolTip(_plain_tooltip("\n".join(scan_errors)))
        if prompt_for_root and not entries and not self._root_prompt_pending:
            self._root_prompt_pending = True
            QTimer.singleShot(0, self._prompt_for_application_root)

    def _finish_interrupted_scan(self, dialog: LibraryScanDialog) -> None:
        if self._scan_dialog is dialog:
            self._scan_dialog = None
        dialog.deleteLater()

    def _prompt_for_application_root(self) -> None:
        self._root_prompt_pending = False
        if self.applications_list.topLevelItemCount():
            return
        selected = QFileDialog.getExistingDirectory(
            self,
            "Locate an eCTD Submission",
            "",
            QFileDialog.Option.ShowDirsOnly,
        )
        if not selected:
            self.status_label.setText(
                "No eCTD applications were found in common folders. Use Add Folder "
                "to select a folder containing submissions or an application folder."
            )
            return
        if self._append_root(Path(selected)):
            self._persist_roots()
            self._refresh_roots_list()
        self.scan()

    def _open_selected_application(self, item: QTreeWidgetItem) -> None:
        root_key = item.data(0, Qt.ItemDataRole.UserRole)
        application = self._applications.get(root_key)
        if application is None:
            logger.error(
                "Selected application is no longer available in the library scan: %r",
                root_key,
            )
            self.status_label.setText(
                "The selected application is no longer available. Rescan the library."
            )
            return
        if not application.workspace_product and not application.folder_path.is_dir():
            QMessageBox.warning(
                self, "Unable to Open Application",
                "Application location is unavailable: {}".format(application.folder_path),
            )
            return
        self.application_selected.emit(application)


UI_ZOOM_SETTING = "display/ui_zoom"


def _read_ui_zoom(settings: QSettings | PreferenceSettings) -> int:
    value = str(settings.value(UI_ZOOM_SETTING, 100)).strip()
    if value not in {str(level) for level in UI_ZOOM_LEVELS}:
        raise ValueError("Invalid saved UI zoom level.")
    return int(value)


class UiZoomController(QObject):
    def __init__(self, window: "EctdWindow", settings: QSettings, preferences: PreferenceSettings) -> None:
        super().__init__(window)
        self.window = window
        self.settings = settings
        self.preferences = preferences
        self.level = _read_ui_zoom(preferences)
        self._wheel_delta = 0
        self._wheel_unit = None
        self._base_stylesheet = window.styleSheet()
        self._base_window_font = QFont("Tahoma", 8)
        self._app = QApplication.instance()
        baseline = self._app.property("urv_ui_base_font")
        if not isinstance(baseline, QFont):
            baseline = QFont(self._app.font())
            self._app.setProperty("urv_ui_base_font", baseline)
        self._base_app_font = QFont(baseline)
        self._app.setProperty("urv_ui_zoom_controller", self)
        self._apply()
        self._app.installEventFilter(self)

    @staticmethod
    def _scaled_font(font: QFont, level: int) -> QFont:
        result = QFont(font)
        if font.pointSizeF() > 0:
            result.setPointSizeF(font.pointSizeF() * level / 100)
        elif font.pixelSize() > 0:
            result.setPixelSize(max(1, round(font.pixelSize() * level / 100)))
        return result

    def _apply(self) -> None:
        self._app.setFont(self._scaled_font(self._base_app_font, self.level))
        font = self._scaled_font(self._base_window_font, self.level)
        stylesheet = self._base_stylesheet.replace(
            "font-size: 9pt;", "font-size: {:g}pt;".format(9 * self.level / 100),
        )
        self.window.setFont(font)
        self.window.setStyleSheet(stylesheet)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (self._app.property("urv_ui_zoom_controller") is not self
                or not isinstance(watched, QWidget) or not isinstance(event, QWheelEvent)
                or not event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            return False
        widget = watched
        belongs = False
        while widget is not None:
            if isinstance(widget, QPdfView):
                return False
            if widget is self.window:
                belongs = True
            widget = widget.parentWidget()
        if not belongs:
            return False
        delta = event.angleDelta().y()
        unit = 120
        if not delta:
            delta = event.pixelDelta().y()
            unit = 40
        if not delta:
            return False
        if self._wheel_unit != unit:
            self._wheel_delta = 0
            self._wheel_unit = unit
        self._wheel_delta += delta
        steps = abs(self._wheel_delta) // unit
        if steps:
            direction = 1 if self._wheel_delta > 0 else -1
            self._wheel_delta -= direction * steps * unit
            index = UI_ZOOM_LEVELS.index(self.level)
            level = UI_ZOOM_LEVELS[max(0, min(len(UI_ZOOM_LEVELS) - 1, index + direction * steps))]
            if level != self.level:
                if not self.preferences.set_values({UI_ZOOM_SETTING: level}, rollback_on_failure=True):
                    logger.error("Unable to save UI zoom preference.")
                    self.window.statusBar().showMessage(
                        "Unable to save UI zoom. Check permissions for your user settings.", 10000,
                    )
                else:
                    self.level = level
                    self._apply()
                    self.window.statusBar().showMessage("UI Zoom: {}%".format(level), 3000)
        event.accept()
        return True

    def stop(self) -> None:
        self._app.removeEventFilter(self)
        if self._app.property("urv_ui_zoom_controller") is self:
            self._app.setProperty("urv_ui_zoom_controller", None)
            self._app.setFont(self._base_app_font)


class SeparateDocumentWindow(QMainWindow):
    activated = Signal(object)
    returning = Signal(object)

    def __init__(
        self, parent: QMainWindow, pane: DocumentViewerPane, title: str
    ) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.pane = pane
        self.document_title = title
        self.setWindowTitle("{} - URV".format(title))
        self.resize(900, 700)
        self.setCentralWidget(pane)

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowActivate:
            self.activated.emit(self.pane)
        return super().event(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.returning.emit(self)
        super().closeEvent(event)


class EctdWindow(QMainWindow):
    application_summary_refreshed = Signal(object)

    @timed("UI initialization")
    def __init__(
        self,
        library_roots: Optional[List[str]] = None,
        settings: Optional[QSettings] = None,
        startup_progress: Optional[Callable[[int, str], None]] = None,
        user_data_manager: Optional[UserDataManager] = None,
        regional_adapters: Optional[RegionalAdapterRegistry] = None,
        startup_t0: Optional[float] = None,
    ) -> None:
        super().__init__()
        self._startup_t0 = startup_t0
        if startup_progress is not None:
            startup_progress(30, "Initializing settings and services...")
        self.application: Optional[SubmissionModel] = None
        self._loaded_applications: Dict[str, LoadedApplicationState] = {}
        self._unrestored_workspace_paths: List[str] = []
        self._unavailable_workspace_items: Dict[str, QTreeWidgetItem] = {}
        self._unrestored_local_applications: List[dict] = []
        self._workspace_local_applications: set[str] = set()
        self._workspace_restore_error = False
        self._workspace_restore_issues: List[str] = []
        self._product_relevance_flags: Dict[str, Dict[str, List[dict]]] = {}
        self._navigator_relevance_matches: Dict[
            Tuple[QPersistentModelIndex, QPersistentModelIndex], List[dict]
        ] = {}
        self._study_tasks: set[StudyTask] = set()
        self._preserve_application_selection = False
        self._syncing_document_tree = False
        self._zip_tasks: set[ZipIndexTask] = set()
        self._zip_indexes: dict[tuple, tuple[tuple[int, int], ZipIndex]] = {}
        self._pending_source_reveal: Optional[tuple[ContentSource, SubmissionModel, bool]] = None
        self._editing_record_status = False
        self._deferred_record_refresh = False
        self._summary_process: Optional[QProcess] = None
        self._summary_temp: Optional[tempfile.TemporaryDirectory] = None
        self._summary_application: Optional[SubmissionModel] = None
        self._text_cache: Dict[str, List[str]] = {}
        self._search_generation = 0
        self._background_task_id = 0
        self._search_tasks: Dict[int, SearchTask] = {}
        self._application_search_process: Optional[QProcess] = None
        self._application_search_buffer = b""
        self._application_search_completed = False
        self._application_search_hits: List[SearchHit] = []
        self._search_debounce = QTimer(self)
        self._search_debounce.setSingleShot(True)
        self._search_debounce.setInterval(350)
        self._pending_search: Optional[Tuple[DocumentViewerPane, str, str, int, Optional[str], Optional[str]]] = None
        self._search_debounce.timeout.connect(self._start_pending_application_search)
        self._search_render_timer = QTimer(self)
        self._search_render_timer.setSingleShot(True)
        self._search_render_timer.timeout.connect(self._continue_search_render)
        self._search_render_iterator = None
        self._search_render_summary = ""
        self._search_hits: List[SearchHit] = []
        self._active_search_query = ""
        self._metric_search = None
        self._metrics_dialog = None
        self._active_search_mode = "Current Document"
        self._active_search_hit_index = -1
        self._preserve_search_results_on_tab_change = False
        self._closing = False
        self._submission_parse_dialog: Optional[SubmissionParseDialog] = None
        self._progressive_restore_active = False
        self._progressive_restore_dialog: Optional[WorkspaceRestoreDialog] = None
        self._progressive_restore_plan: Optional[WorkspaceRestorePlan] = None
        self._progressive_auto_item: Optional[QTreeWidgetItem] = None
        self._pending_saved_selected = ""
        self._pending_saved_expanded: Optional[List[str]] = None
        self._deferred_library_scan_scheduled = False
        self._progressive_load_queue: Optional[ApplicationLoadingQueue] = None
        self._progressive_placeholders: Dict[str, QTreeWidgetItem] = {}
        self._progressive_user_selected_key: Optional[str] = None
        self._dms_sessions = DmsSessions()
        self._dms_dialog: Optional[DmsBrowserDialog] = None
        self._restoring_workspace = True
        self._define_tree_tasks: Dict[Path, DefineTask] = {}
        self._define_tree_cache: Dict[Path, Tuple[Tuple[int, int], Optional[DefineMetadata], str]] = {}
        self._record_metadata_tasks: Dict[Tuple[Path, Path], RecordMetadataTask] = {}
        self._record_metadata_cache: Dict[
            Tuple[Path, Path], Tuple[Tuple[int, int], Optional[LifecycleEvent], str]
        ] = {}
        self._estar_index_cache: Dict[Path, Tuple[Tuple[int, int], bool]] = {}
        self._indexed_pdf_inspection_worker = IndexedPdfInspectionWorker(self)
        self._active_document_pane: Optional[DocumentViewerPane] = None
        self._search_pane_context: Dict[DocumentViewerPane, Tuple[str, str]] = {}
        self._separate_document_windows: Dict[
            DocumentViewerPane, SeparateDocumentWindow
        ] = {}
        self._document_indexing: set[str] = set()
        self._search_pool = QThreadPool.globalInstance()
        self.setWindowTitle("URV")
        self.resize(1100, 720)
        self.setFont(QFont("Tahoma", 8))
        self.setStyleSheet(
            """
            QMainWindow, QMenuBar, QMenu, QToolBar, QStatusBar {
                background-color: #d4d0c8;
                color: #000000;
                font-family: Tahoma, "Segoe UI";
                font-size: 9pt;
            }
            QMenuBar {
                border-bottom: 1px solid #808080;
            }
            QMenuBar::item {
                padding: 3px 7px;
                background: transparent;
            }
            QMenuBar::item:selected, QMenu::item:selected {
                background-color: #0a246a;
                color: #ffffff;
            }
            QMenu {
                border: 1px solid #808080;
            }
            QToolBar {
                border: none;
                border-bottom: 1px solid #808080;
                spacing: 2px;
                padding: 2px;
            }
            QToolButton, QPushButton {
                background-color: #d4d0c8;
                border-top: 1px solid #ffffff;
                border-left: 1px solid #ffffff;
                border-right: 1px solid #808080;
                border-bottom: 1px solid #808080;
                border-radius: 0;
                padding: 3px 7px;
            }
            QToolButton:hover, QPushButton:hover {
                background-color: #e4e0d8;
            }
            QTreeWidget, QTreeView, QLineEdit, QPlainTextEdit {
                background-color: #ffffff;
                color: #000000;
                border: 1px solid #808080;
                selection-background-color: #0a246a;
                selection-color: #ffffff;
            }
            QTabWidget::pane {
                border: 1px solid #808080;
                top: -1px;
            }
            QSplitter::handle {
                background-color: #c0c0c0;
            }
            QSplitter::handle:horizontal {
                width: 4px;
            }
            QSplitter::handle:vertical {
                height: 4px;
            }
            QStatusBar {
                border-top: 1px solid #ffffff;
            }
            QStatusBar::item {
                border: 1px inset #a0a0a0;
            }
            """
        )

        configuration_started = time.perf_counter()
        self.settings = settings or QSettings("eCTD Viewer", "eCTD Viewer")
        self.license_manager = LicenseManager(self.settings)
        self.license_manager.get_license_tier()
        if self.settings.property("urv_temporary_defaults"):
            user_data_manager = None
        self.preference_settings = PreferenceSettings(self.settings, user_data_manager)
        self.review_data = ReviewDataBridge(self.settings, user_data_manager)
        self.identity_registry: Optional[IdentityRegistry] = None
        if self.review_data.manager is not None:
            try:
                self.identity_registry = IdentityRegistry(self.review_data.manager)
            except IdentityRegistryError:
                logger.error("Stable identity registry is unavailable.",
                             extra={"identity_event": "unavailable"})
        self.entity_data = EntityDataBridge(self.identity_registry, user_data_manager)
        _read_ui_zoom(self.preference_settings)
        try:
            self.hidden_records = HiddenRecordStore(self.settings, self.review_data)
        except ValueError as error:
            logger.exception("Unable to load hidden records")
            QMessageBox.critical(self, "Unable to Load Hidden Records", str(error))
            raise
        self._hidden_visibility_cache: Dict[str, HiddenVisibility] = {}
        self.link_controller = RecordLinkController(self)
        self.feature_flags = FeatureFlags.from_settings(self.settings)
        self.display_preferences = DisplayPreferences(self.settings, self.feature_flags)
        self.show_ectd_technical_files = read_boolean_setting(
            self.settings, "display/show_ectd_technical_files", False
        )
        self._changing_display = False
        self._discarded_search_generations: set[int] = set()
        self._summary_selection: Optional[QTreeWidgetItem] = None
        self.metadata_store = RegulatoryMetadataStore(self.settings, self.review_data, self.entity_data)
        self.non_ectd_folders = NonEctdFolders(self.settings)
        self.regional_adapters = (
            regional_adapters if regional_adapters is not None
            else default_regional_adapter_registry()
        )
        self.dms_sources = DmsSourceStore(self.settings)
        self._content_services: Dict[str, CorrespondenceService] = {}
        if self.display_preferences.enabled("non_ectd"):
            self._content_services["non_ectd"] = CorrespondenceService(self.settings, review_data=self.review_data)
        self.correspondence_service = self._content_services.get("non_ectd")
        self._content_configuration_errors: Dict[str, str] = {}
        self._saved_search_scope = str(
            self.preference_settings.value("search/scope", "Current Document")
        )
        log_timing("configuration loading", configuration_started)
        self._restoring_window_state = False
        self._window_state_restored = False
        self.workspace = QStackedWidget()
        if startup_progress is not None:
            startup_progress(40, "Loading application data...")
        startup_path_started = time.perf_counter()
        startup_snapshot = None
        snapshot_restored = False
        if self.feature_flags.enable_snapshot_startup:
            from snapshot_startup import load_startup_snapshot
            from workspace_snapshot import SnapshotError, SnapshotStorageError
            try:
                if read_boolean_setting(self.settings, "snapshot/startup_invalid", False):
                    raise SnapshotError("The previous snapshot was not saved successfully.")
                startup_snapshot = load_startup_snapshot(
                    self.settings, tuple(Path(path) for path in library_roots or []),
                    self.review_data.manager,
                )
                if startup_snapshot is None:
                    logger.info("No workspace snapshot is available; using normal startup.")
            except (SnapshotError, SnapshotStorageError, OSError, ValueError) as error:
                logger.warning("Snapshot startup unavailable; using normal startup: %s", type(error).__name__)
        try:
            self.library_panel = ApplicationLibraryPanel(
                self.settings, additional_roots=library_roots,
                cached_applications=startup_snapshot.library_applications if startup_snapshot is not None else None,
                identity_registry=self.identity_registry,
                entity_data=self.entity_data,
                defer_scan=self.feature_flags.enable_progressive_startup,
            )
        except (OSError, ValueError, RuntimeError, TypeError) as error:
            if startup_snapshot is None:
                raise
            logger.warning("Snapshot library restore failed; using normal startup: %s", type(error).__name__)
            startup_snapshot = None
            self.library_panel = ApplicationLibraryPanel(
                self.settings, additional_roots=library_roots, identity_registry=self.identity_registry,
                entity_data=self.entity_data,
                defer_scan=self.feature_flags.enable_progressive_startup,
            )
        self.library_panel.setParent(self)
        self.library_panel.hide()
        self.library_panel.application_selected.connect(
            self._open_application_from_library
        )

        if startup_progress is not None:
            startup_progress(55, "Initializing document viewers...")
        self.tree = QTreeWidget()
        self._combined_selection_source = "tree"
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.itemSelectionChanged.connect(
            lambda: setattr(self, "_combined_selection_source", "tree")
        )
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(200)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.tree.customContextMenuRequested.connect(
            self._show_tree_context_menu
        )
        self.tree.currentItemChanged.connect(
            self._on_tree_current_item_changed
        )
        self.tree.itemExpanded.connect(self._populate_contained_records)
        self.tree.itemClicked.connect(self._on_tree_item_clicked)
        self.navigator_view_mode = QComboBox()
        self.navigator_view_mode.addItems(["Chronology View", "Current View", "Study View", "Current CMC View"])
        self.navigator_view_mode.setAccessibleName("Navigator view")
        self.navigator_view_mode.currentIndexChanged.connect(
            self._navigator_view_changed
        )
        self.navigator_view_mode.setEnabled(self.display_preferences.enabled("ectd"))
        self.lifecycle_warnings_button = QPushButton()
        self.lifecycle_warnings_button.clicked.connect(self._show_lifecycle_warnings)
        self.lifecycle_warnings_button.hide()

        self.regulatory_summary = QGroupBox("Record Details")
        self.properties = QFormLayout(self.regulatory_summary)
        self.properties.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )

        metadata_panel = QWidget()
        metadata_layout = QVBoxLayout(metadata_panel)
        metadata_layout.setContentsMargins(4, 4, 4, 4)
        self.advanced_toggle = QToolButton()
        self.advanced_toggle.setText("Advanced Technical Metadata")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setChecked(False)
        self.advanced_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.advanced_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.advanced_toggle.toggled.connect(self._set_advanced_visible)
        metadata_layout.addWidget(self.advanced_toggle)
        self.advanced_panel = QWidget()
        self.advanced_properties = QFormLayout(self.advanced_panel)
        self.advanced_properties.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )
        self.advanced_scroll = QScrollArea()
        self.advanced_scroll.setWidgetResizable(True)
        self.advanced_scroll.setWidget(self.advanced_panel)
        self.advanced_scroll.setVisible(False)
        metadata_layout.addWidget(self.advanced_scroll, 1)

        self.search_results = QTreeWidget()
        self.search_results.setObjectName("searchResultsView")
        self.search_results.setColumnCount(6)
        self.search_results.setHeaderLabels(
            ["Document Name", "Record Type", "Location", "Sequence", "Page", "Match Snippet"]
        )
        self.search_results.setUniformRowHeights(True)
        self.search_results.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.search_results.itemSelectionChanged.connect(
            lambda: setattr(self, "_combined_selection_source", "search")
        )
        self.search_results.itemDoubleClicked.connect(
            self._navigate_to_search_result
        )
        self.search_results.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.search_results.customContextMenuRequested.connect(self._show_search_result_menu)
        self.search_progress = QProgressBar()
        self.search_progress.setRange(0, 1)
        self.search_progress.setValue(0)
        self.search_progress.hide()
        self.search_summary = QLabel()
        self.search_summary.setWordWrap(True)
        self.search_results_panel = QWidget()
        search_controls_layout = QVBoxLayout(self.search_results_panel)
        search_controls_layout.setContentsMargins(4, 4, 4, 4)
        search_controls = QHBoxLayout()
        self.dock_search_field = QLineEdit()
        self.dock_search_field.setPlaceholderText("Search")
        self.dock_search_field.setAccessibleName("Search results query")
        self.dock_search_field.textChanged.connect(self._dock_search_text_changed)
        search_controls.addWidget(self.dock_search_field, 1)
        self.dock_previous_result_button = QToolButton()
        self.dock_previous_result_button.setArrowType(Qt.ArrowType.LeftArrow)
        self.dock_previous_result_button.setToolTip("Previous result (Shift+F3)")
        self.dock_previous_result_button.setAccessibleName("Previous result")
        self.dock_previous_result_button.clicked.connect(lambda: self._navigate_search_result(-1))
        search_controls.addWidget(self.dock_previous_result_button)
        self.dock_next_result_button = QToolButton()
        self.dock_next_result_button.setArrowType(Qt.ArrowType.RightArrow)
        self.dock_next_result_button.setToolTip("Next result (F3)")
        self.dock_next_result_button.setAccessibleName("Next result")
        self.dock_next_result_button.clicked.connect(lambda: self._navigate_search_result(1))
        search_controls.addWidget(self.dock_next_result_button)
        search_controls_layout.addLayout(search_controls)
        scope_row = QHBoxLayout()
        scope_label = QLabel("Search Scope")
        scope_row.addWidget(scope_label)
        self.dock_search_scope = QComboBox()
        self.dock_search_scope.addItems([
            "Current Document", "Current Sequence", "Current Application", "All Loaded Applications"
        ])
        self.dock_search_scope.setAccessibleName("Search results scope")
        scope_label.setBuddy(self.dock_search_scope)
        self.dock_search_scope.currentTextChanged.connect(self._dock_search_scope_changed)
        scope_row.addWidget(self.dock_search_scope, 1)
        search_controls_layout.addLayout(scope_row)
        self.dock_match_count_label = QLabel("0 matches")
        search_controls_layout.addWidget(self.dock_match_count_label)
        search_controls_layout.addWidget(self.search_summary)
        search_controls_layout.addWidget(self.search_progress)
        search_controls_layout.addWidget(self.search_results, 1)
        self.search_results_panel.setFocusProxy(self.dock_search_field)

        self.document_tabs = QTabWidget()
        self.document_tabs.setTabsClosable(True)
        self.document_tabs.tabCloseRequested.connect(self._close_document_tab)
        self.document_tabs.tabBar().setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.document_tabs.tabBar().customContextMenuRequested.connect(
            self._show_document_tab_menu
        )
        self._document_panes: Dict[object, DocumentViewerPane] = {}
        self._add_document_tab()

        self.viewer_page = QWidget()
        viewer_layout = QVBoxLayout(self.viewer_page)
        viewer_layout.setContentsMargins(4, 4, 4, 4)
        self.viewer_dock_host = QMainWindow()
        self.document_viewer_dock = QDockWidget("Viewer", self.viewer_dock_host)
        self.document_viewer_dock.setObjectName("documentViewerDock")
        self.document_viewer_dock.setWidget(self.document_tabs)
        self.document_viewer_dock.setAllowedAreas(
            Qt.DockWidgetArea.AllDockWidgetAreas
        )
        self.document_viewer_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self.viewer_dock_host.addDockWidget(
            Qt.DockWidgetArea.LeftDockWidgetArea, self.document_viewer_dock
        )
        viewer_layout.addWidget(self.viewer_dock_host, 1)
        self.workspace.addWidget(self.viewer_page)
        self.setCentralWidget(self.workspace)

        self._create_dock_widgets(metadata_panel)
        if self.feature_flags.enable_leafy:
            self.leafy = LeafyAssistant(self, self.settings)
            self._leafy_context_timer = QTimer(self)
            self._leafy_context_timer.setSingleShot(True)
            self._leafy_context_timer.setInterval(300)
            self._leafy_context_timer.timeout.connect(self._update_leafy_context)
        if startup_progress is not None:
            startup_progress(70, "Preparing menus and workspace...")
        self._create_actions_and_menus()
        self._create_status_bar()
        if self.feature_flags.enable_leafy:
            self.leafy.notice.connect(lambda message: self.statusBar().showMessage(message, 8000))
            self.leafy.state_changed.connect(self._sync_leafy_actions)
            self.leafy.action_requested.connect(self._leafy_action)
            self.link_controller.changed.connect(self._queue_leafy_context)
            self.tree.currentItemChanged.connect(self._queue_leafy_context)
            self.navigator_view_mode.currentIndexChanged.connect(self._queue_leafy_context)
            self.document_tabs.currentChanged.connect(self._queue_leafy_context)
            for index in range(self.document_tabs.count()):
                pane = self.document_tabs.widget(index)
                if isinstance(pane, DocumentViewerPane):
                    self._connect_leafy_pane(pane)
            self.leafy.load_settings()
        self._update_refresh_action()
        for dock in (
            self.navigator_dock,
            self.regulatory_summary_dock,
            self.metadata_dock,
            self.search_results_dock,
            self.document_viewer_dock,
        ):
            dock.visibilityChanged.connect(self._save_window_state)
            dock.dockLocationChanged.connect(self._save_window_state)
            dock.topLevelChanged.connect(self._save_window_state)
        self.document_tabs.currentChanged.connect(self._on_document_tab_changed)
        self._on_document_tab_changed()
        QApplication.instance().focusChanged.connect(
            self._on_document_focus_changed
        )
        screen_removed = getattr(QApplication.instance(), "screenRemoved", None)
        if screen_removed is not None:
            screen_removed.connect(self._on_screen_removed)
        if startup_progress is not None:
            startup_progress(85, "Restoring the workspace...")
        progressive_pending = False
        try:
            if startup_snapshot is not None:
                from snapshot_startup import restore_startup_snapshot
                try:
                    restore_startup_snapshot(self, startup_snapshot)
                    snapshot_restored = True
                    warning = QLabel("Snapshot: sources not validated")
                    warning.setToolTip("Refresh all products to check for source changes.")
                    self.statusBar().addPermanentWidget(warning)
                except (SnapshotError, OSError, ValueError, RuntimeError, TypeError) as error:
                    logger.warning("Snapshot restore failed; using normal startup: %s", type(error).__name__)
                    with QSignalBlocker(self.tree), QSignalBlocker(self.navigator_view_mode):
                        self.tree.clear()
                        self.navigator_view_mode.setCurrentIndex(0)
                    self._loaded_applications.clear()
                    self._workspace_local_applications.clear()
                    self._hidden_visibility_cache.clear()
                    self.application = None
                    self._summary_selection = None
                    self.navigator_model.filters = HistoryFilters()
                    self.navigator_model.sort_column = 0
                    self.navigator_model.sort_order = Qt.SortOrder.AscendingOrder
                    if not self.feature_flags.enable_progressive_startup:
                        self.library_panel.scan()
                    if self.feature_flags.enable_progressive_startup:
                        progressive_pending = self._prepare_progressive_restore()
                    else:
                        self._restore_workspace()
            elif self.feature_flags.enable_progressive_startup:
                progressive_pending = self._prepare_progressive_restore()
            else:
                self._restore_workspace()
        finally:
            if not progressive_pending:
                self._restoring_workspace = False
            log_timing("snapshot startup path" if snapshot_restored else "current startup path",
                       startup_path_started)
        if snapshot_restored:
            self._log_startup_checkpoint("T2")
            self._log_startup_checkpoint("T3")
        self._ui_zoom = UiZoomController(self, self.settings, self.preference_settings)

    def _log_startup_checkpoint(self, checkpoint: str) -> None:
        if self._startup_t0 is None:
            return
        elapsed = max(0.0, (time.perf_counter() - self._startup_t0) * 1000.0)
        log_timing_ms(checkpoint_timing_operation(checkpoint), elapsed)

    def _connect_leafy_pane(self, pane: DocumentViewerPane) -> None:
        pane.spl_preview.loaded.connect(self._queue_leafy_context)
        pane.dataset_preview.loaded.connect(self._queue_leafy_context)
        pane.dataset_preview.members.currentIndexChanged.connect(self._queue_leafy_context)
        pane.viewer_stack.currentChanged.connect(self._queue_leafy_context)

    def _sync_leafy_actions(self) -> None:
        with QSignalBlocker(self.leafy_enable_action):
            self.leafy_enable_action.setChecked(self.leafy.enabled)
        self.leafy_hide_action.setEnabled(self.leafy.active)
        self.leafy_show_action.setEnabled(self.leafy.enabled and self.leafy.session_hidden)
        with QSignalBlocker(self.leafy_frequency_actions):
            self._leafy_frequency_actions[self.leafy.frequency].setChecked(True)
        if self.leafy.active:
            self._queue_leafy_context()
        else:
            self._leafy_context_timer.stop()

    def _queue_leafy_context(self, *_args: object) -> None:
        if self.feature_flags.enable_leafy and self.leafy.active and not self._closing:
            self.leafy.clear_observation()
            self._leafy_context_timer.start()

    def _leafy_action(self, action: str) -> None:
        if not self.feature_flags.enable_leafy or not self.leafy.active:
            return
        if action == "show_chronology":
            self.navigator_view_mode.setCurrentText("Chronology View")
            self.navigator_dock.show()
            self.navigator_dock.raise_()
        elif action == "show_details":
            self.regulatory_summary_dock.show()
            self.regulatory_summary_dock.raise_()
        elif action == "open_search":
            self.search_results_dock.show()
            self.search_results_dock.raise_()
            self.dock_search_field.setFocus(Qt.FocusReason.OtherFocusReason)
        elif action == "open_related":
            record = self._link_record_for_item(self.tree.currentItem())
            if record is None or self.link_controller.manager is None:
                self.statusBar().showMessage("No linked-record project or selected record is available.", 8000)
            else:
                self.link_controller.run(lambda: self.link_controller.browse(record))

    def _leafy_planned_date(
        self, application: SubmissionModel, event: LifecycleEvent,
        planning_roots: tuple[Path, ...], today: date,
    ) -> Optional[date]:
        record_date = event.event_date
        if (record_date is None or not today <= record_date <= today + timedelta(days=15)
                or event.date_source in ("file_modified", "unavailable")):
            return None
        is_planning = any(event.source_document.is_relative_to(root) for root in planning_roots)
        status = self.metadata_store.get_status(
            application.folder_path, event.source_document,
            default_status="Planned" if is_planning else "Completed",
        )
        return record_date if status.strip().casefold() == "planned" else None

    def _leafy_timeline_facts(
        self, application: SubmissionModel, planning_roots: tuple[Path, ...], today: date,
    ) -> tuple[Optional[date], int, Optional[date], int]:
        state = self._loaded_applications.get(self._application_key(application))
        if state is None or state.tree_item is None:
            return None, 0, None, 0
        dates: Counter[date] = Counter()
        upcoming: list[date] = []
        stack = [state.tree_item.child(index) for index in range(state.tree_item.childCount())]
        if self.navigator_view_mode.currentText() == "Chronology View":
            for child in stack:
                payload = child.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, SubmissionSequence):
                    event = self._sequence_lifecycle_event(application.folder_path, payload)
                elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                    event = payload.event
                else:
                    continue
                if event.event_date is not None:
                    dates[event.event_date] += 1
        while stack and planning_roots:
            child = stack.pop()
            payload = child.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                event = payload.event
                if any(event.source_document.is_relative_to(root) for root in planning_roots):
                    planned_date = self._leafy_planned_date(application, event, planning_roots, today)
                    if planned_date is not None:
                        upcoming.append(planned_date)
                    stack.extend(child.child(index) for index in range(child.childCount()))
        cluster_date = min(dates, key=lambda value: (-dates[value], value)) if dates else None
        cluster_count = dates[cluster_date] if cluster_date is not None else 0
        return cluster_date, cluster_count, min(upcoming) if upcoming else None, len(upcoming)

    def _update_leafy_context(self) -> None:
        if not self.leafy.active or self._closing or self._changing_display:
            return
        item = self.tree.currentItem()
        payload = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        application = self._application_for_tree_item(item) or self.application
        sequence_numbers = tuple(sequence.number for sequence in application.sequences) if application else ()
        kind: LeafyKind = "none"
        selected_path: Optional[Path] = None
        sequence_number = ""
        associated_sequence = ""
        document_count = None
        event = None
        planning_roots = tuple(folder.path for folder in self._non_ectd_folders_for(application)
                               if folder.role == "submissions_planning" and folder.enabled
                               and self.display_preferences.enabled("submissions_planning")) if application else ()
        if isinstance(payload, SubmissionModel):
            kind = "application"
        elif isinstance(payload, SubmissionSequence):
            kind = "sequence"
            sequence_number = payload.number
            document_count = payload.document_count
        elif isinstance(payload, StudySelection):
            kind = "study"
        elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            event = payload.event
            selected_path = event.source_document if not event.is_folder else None
            associated_sequence = (event.associated_sequence or "")[:80]
            if event.record_format == "SPL Document":
                kind = "spl"
            elif selected_path is not None and selected_path.suffix.casefold() == ".xpt":
                kind = "dataset"
            elif event.source_type == "Correspondence" or "fda" in event.event_type.casefold():
                kind = "correspondence"
            else:
                kind = "record"
        elif isinstance(payload, SubmissionNodeSelection):
            kind = "record"
            sequence_number = payload.sequence_number
            if isinstance(payload.node, DocumentNode):
                selected_path = payload.node.document_path
                if selected_path is not None and selected_path.suffix.casefold() == ".xpt":
                    kind = "dataset"
        pane = self._active_document_pane
        if item is None and pane is not None and pane.document_path is not None:
            selected_path = pane.document_path
            kind = "dataset" if selected_path.suffix.casefold() == ".xpt" else "record"
        dataset_variables = dataset_min = dataset_max = None
        spl_sections = spl_tables = spl_ndcs = None
        spl_product = dataset_type = ""
        spl_ndc_examples: tuple[str, ...] = ()
        spl_section_titles: tuple[str, ...] = ()
        dataset_variable_names: tuple[str, ...] = ()
        spl_packages = dataset_related_documents = None
        dataset_has_define = None
        if (pane is not None and selected_path is not None and pane.document_path is not None
                and self._document_key(pane.document_path) == self._document_key(selected_path)):
            if pane.viewer_stack.currentWidget() is pane.spl_preview:
                kind = "spl"
                document = pane.spl_preview.document
                if document is not None:
                    sections = document.all_sections()
                    spl_sections = len(sections)
                    spl_tables, spl_ndcs = document.table_count, document.ndc_count
                    fields = dict(document.fields)
                    product = fields.get("Product Name", "")
                    spl_product = product[:120] if product != "Not Available" else ""
                    ndcs = fields.get("NDC(s)", "")
                    spl_ndc_examples = tuple(value.strip() for value in ndcs.split(";")[:3]
                                             if value.strip() and value.strip() != "Not Available")
                    spl_section_titles = tuple(section.title[:80] for section in sections[:3] if section.title)
                    spl_packages = document.package_count
            elif pane.viewer_stack.currentWidget() is pane.dataset_preview:
                kind = "dataset"
                model = pane.dataset_preview.table_model
                if model is not None:
                    dataset_variables = len(model.dataset.variables)
                    dataset_min, dataset_max = model.dataset.minimum_records, model.dataset.maximum_records
                    dataset_variable_names = tuple(variable.name for variable in model.dataset.variables[:3])
                    index = pane.dataset_preview.members.currentIndex()
                    if 0 <= index < len(pane.dataset_preview.contexts):
                        dataset_context = pane.dataset_preview.contexts[index]
                        dataset_type = dataset_context.dataset_type
                        dataset_has_define = dataset_context.metadata is not None
                        dataset_related_documents = len(dataset_context.documents)
        cluster_date = upcoming_date = None
        cluster_count = upcoming_count = 0
        today = date.today()
        if application is not None and kind == "application":
            cluster_date, cluster_count, upcoming_date, upcoming_count = self._leafy_timeline_facts(
                application, planning_roots, today)
        planned_date = (self._leafy_planned_date(application, event, planning_roots, today)
                        if application is not None and event is not None else None)
        record = self._link_record_for_item(item)
        can_open_related = record is not None and self.link_controller.manager is not None
        related_links = None
        labeling_links = dataset_links = 0
        if can_open_related and record is not None and pane is not None:
            adapter = next((adapter for adapter in self.link_controller.adapters if adapter.pane is pane), None)
            pane_record = adapter.record() if adapter is not None else None
            if adapter is not None and pane_record is not None and pane_record.record_id == record.record_id:
                links = [link for link in adapter.cached_links
                         if record.record_id in (link.source.record.record_id, link.target.record.record_id)]
                related_links = len(links)
                for link in links:
                    target = link.target if link.source.record.record_id == record.record_id else link.source
                    if isinstance(target.location, TextLocation) and target.location.view.startswith("spl_"):
                        labeling_links += 1
                    if target.record.document_path and Path(target.record.document_path).suffix.casefold() == ".xpt":
                        dataset_links += 1
        self.leafy.set_context(LeafyContext(
            kind=kind, view=self.navigator_view_mode.currentText(), sequence_numbers=sequence_numbers,
            sequence_number=sequence_number, document_count=document_count,
            associated_sequence=associated_sequence, dataset_variables=dataset_variables,
            dataset_min_records=dataset_min, dataset_max_records=dataset_max,
            spl_sections=spl_sections, spl_tables=spl_tables, spl_ndcs=spl_ndcs,
            spl_product=spl_product, spl_ndc_examples=spl_ndc_examples,
            spl_section_titles=spl_section_titles, spl_packages=spl_packages,
            dataset_variable_names=dataset_variable_names, dataset_type=dataset_type,
            dataset_has_define=dataset_has_define, dataset_related_documents=dataset_related_documents,
            related_links=related_links, can_open_related=can_open_related,
            related_labeling_links=labeling_links, related_dataset_links=dataset_links,
            cluster_date=cluster_date, cluster_count=cluster_count, upcoming_date=upcoming_date,
            upcoming_count=upcoming_count, planned_date=planned_date,
        ))

    def _content_area_for_path(self, path: Path) -> str:
        resolved = local_path(path)
        matches: list[tuple[int, str]] = []
        for state in self._loaded_applications.values():
            folders = self._non_ectd_folders_for(state.model)
            if (resolved in self.non_ectd_folders.files(state.model.folder_path)
                    and not any(folder.role == "submissions_planning"
                                and resolved.is_relative_to(local_path(folder.path)) for folder in folders)):
                matches.append((len(resolved.parts), "non_ectd"))
            for folder in folders:
                root = local_path(folder.path)
                if resolved.is_relative_to(root):
                    matches.append((len(root.parts), folder.role))
        area = max(matches)[1] if matches else "ectd"
        if area == "non_ectd" and resolved.suffix.casefold() == ".pdf":
            cached = self._estar_index_cache.get(resolved)
            if cached is not None:
                try:
                    stat = resolved.stat()
                    if cached == ((stat.st_mtime_ns, stat.st_size), True):
                        return "estar"
                except OSError as error:
                    logger.warning("Unable to check eSTAR source state: %s", error)
        return area

    def _repository_roots(self) -> tuple[Path, ...]:
        roots = [Path(path) for path in self._unrestored_workspace_paths]
        for state in self._loaded_applications.values():
            roots.append(state.model.folder_path)
            roots.extend(self._configured_content_roots(state.model))
            roots.extend(self.non_ectd_folders.files(state.model.folder_path))
        return tuple(roots)

    def _export_roots(self) -> Iterable[Path]:
        if self._workspace_restore_error:
            raise ValueError("Exports are blocked until the saved workspace settings are repaired.")
        roots = (tuple(state.model.folder_path for state in self._loaded_applications.values())
                 + tuple(Path(path) for path in self._unrestored_workspace_paths))
        return self.non_ectd_folders.export_roots(roots)

    def _path_display_enabled(self, path: Path) -> bool:
        area = self._content_area_for_path(path)
        if not self.display_preferences.enabled(area):
            return False
        if area in ("non_ectd", "estar", "submissions_planning"):
            resolved = local_path(path)
            return any(
                (folder.role == area or (folder.role == "non_ectd" and area == "estar"))
                and folder.enabled and resolved.is_relative_to(local_path(folder.path))
                for state in self._loaded_applications.values()
                for folder in self._non_ectd_folders_for(state.model)
            ) or (area in ("non_ectd", "estar") and any(
                resolved in self.non_ectd_folders.files(state.model.folder_path)
                for state in self._loaded_applications.values()
            ))
        return True

    def _reset_display_search(self) -> None:
        self._search_generation += 1
        self._search_debounce.stop()
        self._pending_search = None
        self._cancel_application_search()
        self._search_render_timer.stop()
        self._search_render_iterator = None
        for generation, task in self._search_tasks.items():
            self._discarded_search_generations.add(generation)
            task.cancelled.set()
        self._search_pool.waitForDone()
        self._document_indexing.clear()
        self._text_cache.clear()
        self._search_hits = []
        self._application_search_hits = []
        self._active_search_query = ""
        self._active_search_hit_index = -1
        self.search_results.clear()
        self.search_progress.hide()
        self.search_summary.clear()
        self._cancel_summary_refresh()

    def _display_changed(self, key: str, selected: bool) -> None:
        checkbox = self.display_checkboxes[key]
        previous = self.display_preferences.selected[key]
        current = self.tree.currentItem()
        payload = current.data(0, Qt.ItemDataRole.UserRole) if current is not None else None
        if (key == "folders" and not selected
                and isinstance(payload, (LifecycleTreeItem, NonEctdFolder))
                and self._content_area_for_path(payload.event.source_document) == "submissions_planning"
                and not self._confirm_planning_change()):
            with QSignalBlocker(checkbox):
                checkbox.setChecked(previous)
            return
        panes = {
            self.document_tabs.widget(index) for index in range(self.document_tabs.count())
        } | set(self._separate_document_windows)
        affected = [
            pane for pane in panes if isinstance(pane, DocumentViewerPane)
            and pane.document_source is not None
            and (self._content_area_for_path(pane.document_source.origin_path)
                 in (FOLDER_AREAS if key == "folders" else (key,))
                 or (isinstance(pane.document_source, EStarAttachmentSource)
                     and key == "folders"
                     and self._content_area_for_path(pane.document_source.origin_path) == "ectd"))
        ] if not selected else []
        if any(pane.has_unsaved_changes() for pane in affected):
            answer = QMessageBox.question(
                self, "Change Display",
                "Some affected Viewer tabs have unsaved changes. Discard them and close these records?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                with QSignalBlocker(checkbox):
                    checkbox.setChecked(previous)
                return
        reloaded = {}
        try:
            if key == "ectd" and selected:
                workspace_keys = {
                    self._application_key(item)
                    for item in self.library_panel.workspace_applications.get()
                }
                for application_key, state in self._loaded_applications.items():
                    if not state.model.records_loaded:
                        reloaded[application_key] = (
                            refresh_submission(state.model) if application_key in workspace_keys
                            else load_submission(state.model.folder_path)
                        )
                        self.library_panel.product_id_store.initialize(reloaded[application_key])
                for application_key, state in self._loaded_applications.items():
                    model = reloaded.get(application_key, state.model)
                    if state.scan_ectd_physical or model.sequences:
                        state.unindexed_content, state.unindexed_scan_errors = self._scan_unindexed_content(model, True)
                        state.scan_ectd_physical = True
            self.display_preferences.save(key, selected)
        except (OSError, ValueError, ET.ParseError) as error:
            logger.exception("Unable to change Display preferences")
            QMessageBox.warning(self, "Unable to Change Display", str(error))
            with QSignalBlocker(checkbox):
                checkbox.setChecked(previous)
            return

        if self._progressive_restore_active or self._progressive_restore_plan is not None:
            self._cancel_progressive_restore()
        self._changing_display = True
        try:
            self._reset_display_search()
            self._define_tree_cache.clear()
            for pane in panes:
                if isinstance(pane, DocumentViewerPane):
                    pane.set_search_query("", notify=False)
            for pane in affected:
                detached = self._separate_document_windows.get(pane)
                if detached is not None:
                    detached.close()
                index = self.document_tabs.indexOf(pane)
                if index >= 0:
                    self._close_document_tab(index)
            if key == "folders":
                if self.display_preferences.enabled("non_ectd"):
                    self._content_services["non_ectd"] = CorrespondenceService(self.settings, review_data=self.review_data)
                else:
                    self._content_services.pop("non_ectd", None)
                self.correspondence_service = self._content_services.get("non_ectd")
            if key == "ectd" and not selected:
                with QSignalBlocker(self.navigator_view_mode):
                    self.navigator_view_mode.setCurrentIndex(0)
            self.tree.setCurrentItem(None)
            for application_key, state in self._loaded_applications.items():
                if key == "ectd":
                    state.model = reloaded.get(application_key, state.model) if selected else replace(
                        state.model, sequences=[], metadata=None, identifier="Not provided",
                        records_loaded=state.model.records_loaded and not state.model.sequences,
                    )
                    state.study_catalog = None
                    state.study_task = None
                    state.study_error = ""
                    if self.application is not None and self._application_key(self.application) == application_key:
                        self.application = state.model
                        self.setWindowTitle("URV - {}".format(self._product_display_name(state.model)))
                    if state.tree_item is not None:
                        state.tree_item.setData(0, Qt.ItemDataRole.UserRole, state.model)
                        state.tree_item.setText(
                            0, "eCTD Application: " + state.model.folder_path.name
                            if state.product_parent else self._product_display_name(state.model))
                state.last_selected_item = None
                state.last_sequence_number = None
                self._refresh_lifecycle_tree(state.model, state.tree_item)
            if key == "ectd":
                # Discard the library's old parsed models too; discovery remains available.
                self.library_panel.scan()
            self._update_refresh_action()
            self.navigator_view_mode.setEnabled(self.display_preferences.enabled("ectd"))
            self._update_history_notice()
        finally:
            self._changing_display = False
        self._clear_record_details()
        self._clear_form(self.advanced_properties)
        active = self._active_document_pane
        if active is not None and active.document_path is not None:
            self._sync_document_tree_selection(active)
        self._sync_dock_search(self._active_document_pane)
        self._update_status_bar()

    def _update_refresh_action(self) -> None:
        self.refresh_action.setEnabled(bool(self._loaded_applications))

    def _set_show_ectd_technical_files(self, enabled: bool) -> None:
        previous = self.show_ectd_technical_files
        if any(editor.pages.currentIndex() == 1
               for editor in self.regulatory_summary.findChildren(UserNotesEditor)):
            answer = QMessageBox.question(
                self, "Change Technical Files",
                "Changing this setting will discard the unsaved User Notes draft. Continue?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                with QSignalBlocker(self.show_technical_files_action):
                    self.show_technical_files_action.setChecked(previous)
                return
        try:
            scans = {}
            if enabled and self.display_preferences.enabled("ectd"):
                for key, state in self._loaded_applications.items():
                    if state.scan_ectd_physical or state.model.sequences:
                        scans[key] = self._scan_unindexed_content(state.model, True)
            setting_key = "display/show_ectd_technical_files"
            had_setting = self.settings.contains(setting_key)
            old_setting = self.settings.value(setting_key)
            self.settings.setValue(setting_key, enabled)
            self.settings.sync()
            if self.settings.status() != QSettings.Status.NoError:
                if had_setting:
                    self.settings.setValue(setting_key, old_setting)
                else:
                    self.settings.remove(setting_key)
                self.settings.sync()
                raise OSError("Unable to save the eCTD technical files setting.")
        except (OSError, ValueError) as error:
            logger.exception("Unable to change eCTD technical files setting")
            QMessageBox.warning(self, "Unable to Change Technical Files", str(error))
            with QSignalBlocker(self.show_technical_files_action):
                self.show_technical_files_action.setChecked(previous)
            return
        selected = self.tree.currentItem()
        selected_application = self._application_for_tree_item(selected)
        payload = selected.data(0, Qt.ItemDataRole.UserRole) if selected is not None else None
        selected_path = None
        if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            selected_path = payload.event.source_document
        elif isinstance(payload, SubmissionSequence):
            selected_path = payload.folder_path
        elif isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            selected_path = payload.node.document_path
        self._reset_display_search()
        self.show_ectd_technical_files = enabled
        self._changing_display = True
        try:
            self.tree.setCurrentItem(None)
            for key, state in self._loaded_applications.items():
                if key in scans:
                    state.unindexed_content, state.unindexed_scan_errors = scans[key]
                    state.scan_ectd_physical = True
                state.last_selected_item = None
                self._refresh_lifecycle_tree(state.model, state.tree_item)
            if selected_application is not None:
                state = self._loaded_applications[self._application_key(selected_application)]
                target = self._find_document_tree_item(selected_path, state.model) if selected_path else None
                self.tree.setCurrentItem(target or state.tree_item)
        finally:
            self._changing_display = False
        self._show_selection(self.tree.currentItem(), None, update_viewer=False)

    @timed("workspace item loading")
    def _load_library_application(
        self, application: SubmissionModel, *, precomputed_scan: Optional[UnindexedScanResult] = None,
        incremental: bool = False,
    ) -> Optional[Generator[object, None, None]]:
        steps = self._load_library_application_steps(application, precomputed_scan, incremental)
        if incremental:
            return steps
        for _ in steps:
            pass
        return None

    def _load_library_application_steps(
        self, application: SubmissionModel, precomputed_scan: Optional[UnindexedScanResult],
        incremental: bool,
    ) -> Generator[object, None, None]:
        has_sequences = bool(application.sequences)
        local_application = (not application.workspace_product and application.records_loaded
                             and not application.sequences)
        try:
            self.library_panel.product_id_store.initialize(application)
            self._non_ectd_folders_for(application)
            self.non_ectd_folders.files(application.folder_path)
        except (OSError, ValueError) as error:
            logger.exception("Unable to load application record settings")
            QMessageBox.warning(
                self, "Unable to Load Application",
                str(error),
            )
            return
        if not self.display_preferences.enabled("ectd"):
            application = replace(
                application, sequences=[], metadata=None, identifier="Not provided",
                records_loaded=application.records_loaded and not application.sequences,
            )
        elif not application.records_loaded:
            with timing("product loading" if application.workspace_product else "application loading"):
                application = (refresh_submission(application) if application.workspace_product
                               else load_submission(application.folder_path))
            try:
                self.library_panel.product_id_store.initialize(application)
            except (OSError, ValueError) as error:
                logger.exception("Unable to load Product ID")
                QMessageBox.warning(self, "Unable to Load Product ID", str(error))
                return
        has_sequences = has_sequences or bool(application.sequences)
        self.library_panel._register_identities([application])
        application_key = self._application_key(application)
        already_local = application_key in self._workspace_local_applications
        if local_application:
            self._workspace_local_applications.add(application_key)
        state = self._loaded_applications.get(application_key)
        if state is None:
            state = LoadedApplicationState(
                model=application, scan_ectd_physical=has_sequences,
            )
            if has_sequences and self.display_preferences.enabled("ectd"):
                try:
                    if precomputed_scan is None:
                        state.unindexed_content, state.unindexed_scan_errors = self._scan_unindexed_content(
                            application, True
                        )
                    else:
                        state.unindexed_content = precomputed_scan.content
                        state.unindexed_scan_errors = precomputed_scan.errors
                except (OSError, ValueError) as error:
                    logger.exception("Unable to scan eCTD application files")
                    QMessageBox.warning(self, "Unable to Scan eCTD Application Files", str(error))
                    return
            self._loaded_applications[application_key] = state
            tree_complete = False
            try:
                if application.workspace_product:
                    self._load_product_sources(state)
                if incremental:
                    staging = QTreeWidget()
                    steps = self._populate_tree_steps(application, staging)
                    try:
                        while True:
                            try:
                                step = next(steps)
                            except StopIteration:
                                break
                            finally:
                                # Incomplete applications must not be visible between Qt batches.
                                if self._loaded_applications.get(application_key) is state:
                                    self._loaded_applications.pop(application_key)
                            yield step
                            if application_key in self._loaded_applications:
                                raise RuntimeError("This application was loaded while navigation was being built.")
                            self._loaded_applications[application_key] = state
                    finally:
                        steps.close()
                    self._loaded_applications[application_key] = state
                    if self._navigator_refresh_timer.isActive():
                        if self._submission_parse_dialog is not None:
                            self._submission_parse_dialog.label.setText(
                                "Finalizing navigation for {}...".format(application.display_name)
                            )
                        self._navigator_refresh_timer.stop()
                        self._refresh_navigator_projection()
                else:
                    self._populate_tree(application)
                tree_complete = True
            finally:
                if not tree_complete and (incremental or not application.workspace_product):
                    if self._loaded_applications.get(application_key) is state:
                        self._loaded_applications.pop(application_key)
                    if not already_local and application_key not in self._loaded_applications:
                        self._workspace_local_applications.discard(application_key)
                    if state.tree_item is not None:
                        index = self.tree.indexOfTopLevelItem(state.tree_item)
                        if index >= 0:
                            self.tree.takeTopLevelItem(index)
        else:
            application = state.model
        self._unrestored_workspace_paths = [
            path for path in self._unrestored_workspace_paths
            if str(local_path(Path(path))).casefold() != application_key
        ]
        self._unrestored_local_applications = [
            entry for entry in self._unrestored_local_applications
            if str(local_path(Path(entry["path"]))).casefold() != application_key
        ]
        unavailable_item = self._unavailable_workspace_items.pop(application_key, None)
        if unavailable_item is not None:
            index = self.tree.indexOfTopLevelItem(unavailable_item)
            if index >= 0:
                self.tree.takeTopLevelItem(index)
        if self._progressive_restore_active:
            self._update_refresh_action()
            self._update_workspace_empty_state()
        else:
            self._activate_loaded_application(application, state)

    def _activate_loaded_application(self, application: SubmissionModel, state: LoadedApplicationState) -> None:
        application_item = state.tree_item
        selected_item = state.last_selected_item or application_item
        if application_item is None or selected_item is None:
            raise RuntimeError(
                "Loaded application tree state was not initialized."
            )
        self.application = application
        self.tree.setCurrentItem(selected_item if not application_item.isHidden() else None)
        self.setWindowTitle(
            "URV - {}".format(
                self._product_display_name(application)
            )
        )
        self.workspace.setCurrentWidget(self.viewer_page)
        for pane in [self.document_tabs.widget(i) for i in range(self.document_tabs.count())] + list(self._separate_document_windows):
            if isinstance(pane, DocumentViewerPane):
                pane._refresh_document_availability()
        self._update_status_bar()
        self._update_refresh_action()
        self._update_workspace_empty_state()
        if application.product_identity_error:
            self.statusBar().showMessage(application.product_identity_error, 15000)

    def _workspace_snapshot(self, excluded: Optional[set[str]] = None) -> dict:
        excluded = excluded or set()
        paths = [str(state.model.folder_path) for key, state in self._loaded_applications.items()
                 if not state.product_parent and key not in excluded]
        paths.extend(path for path in self._unrestored_workspace_paths
                     if self._document_key(Path(path)) not in excluded)
        expanded = [str(state.model.folder_path) for key, state in self._loaded_applications.items()
                    if key not in excluded and state.tree_item is not None and state.tree_item.isExpanded()]
        if self._pending_saved_expanded:
            for path in self._pending_saved_expanded:
                if path not in expanded and self._document_key(Path(path)) not in excluded:
                    expanded.append(path)
        current = self.tree.currentItem()
        payload = current.data(0, Qt.ItemDataRole.UserRole) if current is not None else None
        if isinstance(payload, LoadingWorkspaceApplication):
            selected_path = str(payload.path) if payload.key not in excluded else ""
        else:
            selected = (payload.model if isinstance(payload, UnavailableWorkspaceApplication)
                        else self._application_for_tree_item(current) or self.application)
            selected_path = (str(selected.folder_path) if selected is not None
                             and self._application_key(selected) not in excluded else "")
        if self._pending_saved_selected and self._document_key(
                Path(self._pending_saved_selected)) not in excluded:
            current_item = current
            if current_item is None or (
                    self._progressive_auto_item is not None
                    and current_item is self._progressive_auto_item):
                selected_path = self._pending_saved_selected
        local_applications = [
            {"path": str(state.model.folder_path), "name": state.model.display_name,
             "description": state.model.workspace_description, "product_id": state.model.product_id}
            for key, state in self._loaded_applications.items()
            if key not in excluded and not state.product_parent and not state.model.workspace_product
            and key in self._workspace_local_applications
        ]
        local_applications.extend(
            entry for entry in self._unrestored_local_applications
            if self._document_key(Path(entry["path"])) not in excluded)
        return {"paths": paths, "expanded": expanded, "selected": selected_path,
                "local_applications": local_applications}

    @timed("workspace restoration")
    def _restore_workspace(self) -> None:
        restoration_started = time.perf_counter()
        plan = self._build_workspace_restore_plan(restoration_started, progressive=False)
        if plan is None:
            return
        errors = plan.errors
        if plan.jobs:
            dialog = WorkspaceRestoreDialog(
                self, plan.jobs, self.display_preferences.enabled("ectd"),
                plan.completed_job, plan.finalize,
            )
            self._submission_parse_dialog = dialog
            dialog.start()
            dialog.exec()
            if not dialog.completed:
                self._workspace_restore_error = True
                dialog.abandoned = True
                dialog.loading_finished.connect(lambda: self._finish_interrupted_submission_parse(dialog))
                logger.warning("Workspace restoration was interrupted while work was still running.")
                return
            if dialog.fatal_error:
                errors.append("Workspace restoration could not finish: " + dialog.fatal_error)
            self._submission_parse_dialog = None
            dialog.deleteLater()
        else:
            plan.finalize()
        if errors:
            QMessageBox.warning(self, "Unable to Restore Some Products",
                                "Some sources or records could not be restored. Saved associations remain "
                                "unchanged and will be retried on startup:\n\n"
                                + "\n".join(dict.fromkeys(errors)))

    def _build_workspace_restore_plan(
        self, restoration_started: float, *, progressive: bool,
    ) -> Optional[WorkspaceRestorePlan]:
        try:
            session = read_session(self.settings)
            registered = {self._application_key(model): model
                          for model in self.library_panel.workspace_applications.get()}
        except (OSError, ValueError) as error:
            self._workspace_restore_error = True
            logger.exception("Unable to read workspace")
            QMessageBox.warning(self, "Unable to Restore Workspace", str(error))
            self._update_workspace_empty_state()
            self._log_startup_checkpoint("T3")
            return None
        if session is None:
            session = {"paths": [str(model.folder_path) for model in registered.values()],
                       "expanded": [], "selected": "", "local_applications": []}
        local_applications = {
            str(local_path(Path(entry["path"]))).casefold(): entry
            for entry in session["local_applications"]
        }
        errors: List[str] = []
        self._workspace_restore_issues = errors
        jobs: List[WorkspaceRestoreJob] = []
        for path in session["paths"]:
            key = str(local_path(Path(path))).casefold()
            try:
                model = registered.get(key)
                if model is None and key in local_applications:
                    entry = local_applications[key]
                    self._workspace_local_applications.add(key)
                    app_name = entry["name"]
                    product_id = entry["product_id"]
                    if self.entity_data.is_authoritative("applications"):
                        values = self.entity_data.read("applications", Path(path), {})
                        app_name = values.get("display_name", Path(path).name or "Application")
                    if self.entity_data.is_authoritative("products"):
                        values = self.entity_data.read("products", Path(path), {})
                        product_id = values.get("product_id", "")
                    model = SubmissionModel(Path(path), app_name, "Not provided", [],
                                            workspace_description=entry["description"],
                                            product_id=product_id)
            except (OSError, ValueError, ET.ParseError) as error:
                jobs.append(WorkspaceRestoreJob(Path(path), preparation_error=str(error) or type(error).__name__))
                continue
            if model is not None and model.workspace_product:
                for source in model.ectd_sources:
                    source_model = registered.get(self._document_key(source))
                    if source_model is not None and source_model.workspace_product:
                        source_model = None
                    jobs.append(WorkspaceRestoreJob(source, source_model, key))
            jobs.append(WorkspaceRestoreJob(Path(path), model))

        first_application_logged = False

        def completed_job(job: WorkspaceRestoreJob, error: str) -> None:
            nonlocal first_application_logged
            if error == "__cancelled__":
                if progressive:
                    self._discard_cancelled_application(job.path)
                return
            if not error:
                key = self._document_key(job.path)
                state = self._loaded_applications.get(key)
                if progressive:
                    user_selected = (not job.parent_key
                                     and self._progressive_user_selected_key == key)
                    if not job.parent_key:
                        queue = self._progressive_load_queue
                        status = queue.status(key) if queue is not None else None
                        if status is not None:
                            queue.mark_ready(key, status.generation)
                        self._remove_progressive_placeholder(key)
                        self._update_library_application_indicator(key, ApplicationLoadState.READY)
                    attached = (state is not None and state.tree_item is not None
                                and state.tree_item.treeWidget() is self.tree)
                    if attached and (user_selected or (
                            self.application is None and self.tree.currentItem() is None)):
                        self._activate_loaded_application(state.model, state)
                        if user_selected:
                            self._progressive_user_selected_key = None
                        else:
                            self._progressive_auto_item = state.tree_item
                    if attached:
                        self._update_progressive_status()
                if not first_application_logged and state is not None and not state.model.workspace_product:
                    first_application_logged = True
                    self._log_startup_checkpoint("T2")
                return
            path = str(job.path)
            key = self._document_key(job.path)
            logger.warning("Unable to restore workspace application: %s", error)
            errors.append("{}: {}".format(path, error))
            if progressive and not job.parent_key:
                queue = self._progressive_load_queue
                status = queue.status(key) if queue is not None else None
                if status is not None:
                    queue.mark_failed(key, status.generation, error)
                self._update_library_application_indicator(key, ApplicationLoadState.FAILED, error)
            if job.parent_key:
                model = SubmissionModel(job.path, job.path.name, "Not provided", [])
                item = QTreeWidgetItem(["eCTD Application: " + job.path.name + " (Unavailable)"])
                item.setData(0, Qt.ItemDataRole.UserRole,
                             UnavailableWorkspaceApplication(model, error, job.parent_key))
                item.setToolTip(0, _plain_tooltip("{}\n{}".format(path, error)))
                self._unavailable_workspace_items[job.parent_key + "|" + key] = item
                if progressive:
                    self._update_progressive_status()
                return
            for child_key, child in list(self._loaded_applications.items()):
                if child.product_parent == key:
                    self._loaded_applications.pop(child_key)
            if not any(self._document_key(Path(existing)) == key
                       for existing in self._unrestored_workspace_paths):
                self._unrestored_workspace_paths.append(path)
            if key in local_applications and not any(
                    self._document_key(Path(entry["path"])) == key
                    for entry in self._unrestored_local_applications):
                self._unrestored_local_applications.append(local_applications[key])
            model = registered.get(key) or SubmissionModel(job.path, job.path.name, "Not provided", [])
            placeholder = (self._progressive_placeholders.pop(key, None)
                           if progressive else None)
            if placeholder is not None:
                item = placeholder
                item.setText(0, self.library_panel.product_id_store.display_name(model) + " (Unavailable)")
                item.setData(0, Qt.ItemDataRole.UserRole, UnavailableWorkspaceApplication(model, error))
                item.setToolTip(0, _plain_tooltip("{}\n{}".format(path, error)))
                self._remember_product_order(model)
            else:
                item = QTreeWidgetItem([self.library_panel.product_id_store.display_name(model) + " (Unavailable)"])
                item.setData(0, Qt.ItemDataRole.UserRole, UnavailableWorkspaceApplication(model, error))
                item.setToolTip(0, _plain_tooltip("{}\n{}".format(path, error)))
                self._remember_product_order(model)
                self.tree.addTopLevelItem(item)
            self._unavailable_workspace_items[key] = item
            if progressive:
                self._update_progressive_status()

        def finalize() -> None:
            if progressive:
                self._finalize_progressive_loading_ui()
            expanded = {str(local_path(Path(path))).casefold() for path in session["expanded"]}
            for key, state in self._loaded_applications.items():
                if state.tree_item is not None:
                    state.tree_item.setExpanded(key in expanded)
            current_item = self.tree.currentItem()
            user_selected = (progressive and current_item is not None
                             and current_item is not self._progressive_auto_item)
            if session["selected"] and not user_selected:
                selected = self._loaded_applications.get(str(local_path(Path(session["selected"]))).casefold())
                if selected is not None and selected.tree_item is not None and not selected.tree_item.isHidden():
                    self.tree.setCurrentItem(selected.tree_item)
                else:
                    item = self._unavailable_workspace_items.get(
                        str(local_path(Path(session["selected"]))).casefold())
                    if item is not None:
                        self.tree.setCurrentItem(item)
            if progressive:
                self._pending_saved_selected = ""
                self._pending_saved_expanded = None
            self._update_workspace_empty_state()
            self._log_workspace_restoration_counts(
                sum(not state.model.workspace_product for state in self._loaded_applications.values()),
                len(set(errors)),
            )
            log_timing("total workspace restoration", restoration_started)
            self._log_startup_checkpoint("T3")
            if progressive:
                self._progressive_user_selected_key = None

        return WorkspaceRestorePlan(
            jobs=jobs, session=session, local_applications=local_applications,
            errors=errors, completed_job=completed_job, finalize=finalize,
        )

    def _prepare_progressive_restore(self) -> bool:
        restoration_started = time.perf_counter()
        plan = self._build_workspace_restore_plan(restoration_started, progressive=True)
        if plan is None:
            self._schedule_deferred_library_scan()
            return False
        self._pending_saved_selected = plan.session["selected"]
        self._pending_saved_expanded = list(plan.session["expanded"])
        for path in plan.session["paths"]:
            key = self._document_key(Path(path))
            if all(self._document_key(Path(existing)) != key
                   for existing in self._unrestored_workspace_paths):
                self._unrestored_workspace_paths.append(path)
        for entry in plan.session["local_applications"]:
            key = self._document_key(Path(entry["path"]))
            if all(self._document_key(Path(existing["path"])) != key
                   for existing in self._unrestored_local_applications):
                self._unrestored_local_applications.append(entry)
        self._update_workspace_empty_state()
        if not plan.jobs:
            self._pending_saved_selected = ""
            self._pending_saved_expanded = None
            plan.finalize()
            self._schedule_deferred_library_scan()
            return False
        self._init_progressive_loading_ui(plan)
        self._progressive_restore_plan = plan
        QTimer.singleShot(0, self._start_progressive_restore)
        return True

    def _start_progressive_restore(self) -> None:
        plan = self._progressive_restore_plan
        if plan is None or self._closing or self._progressive_restore_dialog is not None:
            return
        self._progressive_restore_plan = None
        if not plan.jobs:
            self._clear_progressive_loading_ui()
            plan.finalize()
            self._restoring_workspace = False
            self._update_workspace_empty_state()
            self._schedule_deferred_library_scan()
            return
        dialog = WorkspaceRestoreDialog(
            self, plan.jobs, self.display_preferences.enabled("ectd"),
            plan.completed_job, plan.finalize,
            on_job_started=self._progressive_job_started,
        )
        dialog.setWindowModality(Qt.WindowModality.NonModal)
        dialog.hide()
        self._progressive_restore_active = True
        self._progressive_restore_dialog = dialog
        dialog.loading_finished.connect(lambda: self._progressive_restore_finished(dialog))
        dialog.start()

    def _progressive_restore_finished(self, dialog: "WorkspaceRestoreDialog") -> None:
        if self._progressive_restore_dialog is not dialog:
            return
        self._progressive_restore_dialog = None
        self._progressive_restore_active = False
        self._restoring_workspace = False
        self._schedule_deferred_library_scan()
        if dialog.abandoned:
            self._clear_progressive_loading_ui()
            dialog.deleteLater()
            self._update_workspace_empty_state()
            return
        errors = self._workspace_restore_issues
        if dialog.fatal_error:
            errors.append("Workspace restoration could not finish: " + dialog.fatal_error)
        dialog.deleteLater()
        self._update_workspace_empty_state()
        self._update_progressive_status(final=True)
        if errors:
            self.statusBar().showMessage(
                "Some workspace items could not be restored. Check unavailable items and the application log.",
                15000,
            )

    def _schedule_deferred_library_scan(self) -> None:
        if (not self.feature_flags.enable_progressive_startup
                or self._deferred_library_scan_scheduled):
            return
        self._deferred_library_scan_scheduled = True
        QTimer.singleShot(0, self._start_deferred_library_scan)

    def _start_deferred_library_scan(self) -> None:
        if not self.feature_flags.enable_progressive_startup or self._closing:
            return
        preloaded = {
            key: state.model for key, state in self._loaded_applications.items()
            if not state.model.workspace_product
        }
        self.library_panel.start_deferred_scan(preloaded_models=preloaded)

    def _init_progressive_loading_ui(self, plan: WorkspaceRestorePlan) -> None:
        queue = ApplicationLoadingQueue()
        self._progressive_load_queue = queue
        self._progressive_placeholders = {}
        self._progressive_user_selected_key = None
        seen = set()
        first = True
        for job in plan.jobs:
            if job.parent_key:
                continue
            key = self._document_key(job.path)
            if key in seen or key in self._loaded_applications:
                continue
            seen.add(key)
            queue.enqueue(key, LoadPriority.FIRST if first else LoadPriority.BACKGROUND)
            first = False
            name = (job.model.display_name if job.model is not None
                    else job.path.name or str(job.path))
            payload = LoadingWorkspaceApplication(
                key=key, name=name, path=job.path, model=job.model,
            )
            item = QTreeWidgetItem([name + " (Queued)"])
            item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
            item.setData(0, Qt.ItemDataRole.UserRole, payload)
            item.setToolTip(0, _plain_tooltip(
                "{}\nWaiting to load. Select this application to load it sooner.".format(job.path)
            ))
            self.tree.addTopLevelItem(item)
            self._progressive_placeholders[key] = item
            self._update_library_application_indicator(key, ApplicationLoadState.QUEUED)
        self._update_progressive_status()

    def _progressive_job_started(self, job: WorkspaceRestoreJob) -> None:
        queue = self._progressive_load_queue
        if queue is None or self._closing:
            return
        key = job.parent_key or self._document_key(job.path)
        status = queue.status(key)
        if status is not None and status.state is ApplicationLoadState.QUEUED:
            queue.begin(key)
        self._set_progressive_placeholder_state(key, ApplicationLoadState.LOADING)
        self._update_progressive_status()

    def _set_progressive_placeholder_state(
        self, key: str, state: ApplicationLoadState, error: str = "",
    ) -> None:
        item = self._progressive_placeholders.get(key)
        if item is None:
            return
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(payload, LoadingWorkspaceApplication):
            return
        payload.state = state
        payload.error = error
        if state is ApplicationLoadState.LOADING:
            item.setText(0, payload.name + " (Loading...)")
            item.setToolTip(0, _plain_tooltip("{}\nLoading application...".format(payload.path)))
        else:
            item.setText(0, payload.name + " (Queued)")
            item.setToolTip(0, _plain_tooltip(
                "{}\nWaiting to load. Select this application to load it sooner.".format(payload.path)
            ))

    def _remove_progressive_placeholder(self, key: str) -> None:
        item = self._progressive_placeholders.pop(key, None)
        if item is None:
            return
        index = self.tree.indexOfTopLevelItem(item)
        if index >= 0:
            self.tree.takeTopLevelItem(index)

    def _finalize_progressive_loading_ui(self) -> None:
        queue = self._progressive_load_queue
        for key, item in list(self._progressive_placeholders.items()):
            self._progressive_placeholders.pop(key, None)
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if not isinstance(payload, LoadingWorkspaceApplication):
                continue
            message = "Application was not restored."
            if queue is not None:
                status = queue.status(key)
                if status is not None and status.state is ApplicationLoadState.QUEUED:
                    status = queue.begin(key) or status
                if status is not None and status.state is ApplicationLoadState.LOADING:
                    queue.mark_failed(key, status.generation, message)
            model = payload.model or SubmissionModel(
                payload.path, payload.path.name or "Application", "Not provided", [],
            )
            item.setText(0, self.library_panel.product_id_store.display_name(model) + " (Unavailable)")
            item.setData(0, Qt.ItemDataRole.UserRole,
                         UnavailableWorkspaceApplication(model, message))
            item.setToolTip(0, _plain_tooltip("{}\n{}".format(payload.path, message)))
            self._remember_product_order(model)
            self._unavailable_workspace_items[key] = item
            self._update_library_application_indicator(key, ApplicationLoadState.FAILED, message)
        self._progressive_placeholders.clear()

    def _clear_progressive_loading_ui(self) -> None:
        for item in self._progressive_placeholders.values():
            index = self.tree.indexOfTopLevelItem(item)
            if index >= 0:
                self.tree.takeTopLevelItem(index)
        self._progressive_placeholders.clear()
        queue = self._progressive_load_queue
        if queue is not None:
            for key in queue.states():
                self._update_library_application_indicator(key, ApplicationLoadState.NOT_LOADED)
        self._progressive_load_queue = None
        self._progressive_user_selected_key = None

    def _update_progressive_status(self, final: bool = False) -> None:
        queue = self._progressive_load_queue
        if queue is None:
            return
        states = list(queue.states().values())
        if not states:
            return
        total = len(states)
        ready = states.count(ApplicationLoadState.READY)
        loading = states.count(ApplicationLoadState.LOADING)
        queued = states.count(ApplicationLoadState.QUEUED)
        failed = states.count(ApplicationLoadState.FAILED)
        if final:
            message = "Applications loaded: {} of {} ready, {} failed.".format(
                ready, total, failed)
            self.statusBar().showMessage(message, 15000 if failed else 8000)
        else:
            self.statusBar().showMessage(
                "Loading applications: {} of {} ready, {} loading, {} queued, {} failed.".format(
                    ready, total, loading, queued, failed)
            )

    def _update_library_application_indicator(
        self, key: str, state: ApplicationLoadState, error: str = "",
    ) -> None:
        setter = getattr(self.library_panel, "set_application_load_state", None)
        if callable(setter):
            setter(key, state, error)

    def _promote_plan_jobs(self, plan: WorkspaceRestorePlan, key: str) -> None:
        jobs = plan.jobs
        for index, job in enumerate(jobs):
            if job.parent_key or self._document_key(job.path) != key:
                continue
            start = index
            while start > 0 and jobs[start - 1].parent_key == key:
                start -= 1
            if start == 0:
                return
            group = jobs[start:index + 1]
            del jobs[start:index + 1]
            jobs[0:0] = group
            return

    def _prioritize_progressive_application(self, key: str) -> None:
        queue = self._progressive_load_queue
        if queue is None:
            return
        status = queue.status(key)
        if status is None:
            return
        if status.state is ApplicationLoadState.QUEUED:
            if queue.promote(key):
                dialog = self._progressive_restore_dialog
                if dialog is not None:
                    dialog.promote_job(key)
                plan = self._progressive_restore_plan
                if plan is not None:
                    self._promote_plan_jobs(plan, key)
        elif status.state is ApplicationLoadState.LOADING:
            queue.promote(key)
        self._update_progressive_status()

    def _discard_cancelled_application(self, path: Path) -> None:
        key = self._document_key(path)
        state = self._loaded_applications.pop(key, None)
        if state is not None and state.tree_item is not None:
            item = state.tree_item
            if item.parent() is not None:
                item.parent().removeChild(item)
            else:
                index = self.tree.indexOfTopLevelItem(item)
                if index >= 0:
                    self.tree.takeTopLevelItem(index)
        self._workspace_local_applications.discard(key)
        self._product_relevance_flags.pop(key, None)
        self._hidden_visibility_cache.pop(key, None)
        self._content_configuration_errors.pop(key, None)
        self._unrestored_workspace_paths = [
            existing for existing in self._unrestored_workspace_paths
            if self._document_key(Path(existing)) != key
        ]
        self._unrestored_local_applications = [
            entry for entry in self._unrestored_local_applications
            if self._document_key(Path(entry["path"])) != key
        ]
        unavailable = self._unavailable_workspace_items.pop(key, None)
        if unavailable is not None:
            index = self.tree.indexOfTopLevelItem(unavailable)
            if index >= 0:
                self.tree.takeTopLevelItem(index)
        self._remove_progressive_placeholder(key)
        self._update_library_application_indicator(key, ApplicationLoadState.NOT_LOADED)
        self._update_workspace_empty_state()
        self._update_progressive_status()
        self._schedule_deferred_library_scan()

    def _remove_loading_workspace_application(self, payload: LoadingWorkspaceApplication) -> None:
        key = payload.key
        model = payload.model
        if model is None:
            try:
                registered = self.library_panel.workspace_applications.get()
            except (OSError, ValueError):
                registered = []
            model = next((item for item in registered
                          if self._application_key(item) == key), None)
        if model is None:
            model = SubmissionModel(payload.path, payload.name, "Not provided", [])
        if QMessageBox.question(
                self, "Remove Product",
                "This will remove the product from URV but will not delete or alter any source files or folders.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.library_panel.workspace_applications.remove_from_workspace(
                model, None, self._workspace_snapshot({key}))
        except (OSError, ValueError) as error:
            logger.exception("Unable to remove product from workspace")
            QMessageBox.warning(self, "Unable to Remove Product", str(error))
            return
        queue = self._progressive_load_queue
        if queue is not None:
            queue.invalidate(key)
        plan = self._progressive_restore_plan
        if plan is not None:
            plan.jobs[:] = [job for job in plan.jobs
                            if self._document_key(job.path) != key and job.parent_key != key]
        dialog = self._progressive_restore_dialog
        if dialog is not None:
            dialog.cancel_job(key)
        self._remove_progressive_placeholder(key)
        if self._progressive_user_selected_key == key:
            self._progressive_user_selected_key = None
        if self._pending_saved_selected and self._document_key(
                Path(self._pending_saved_selected)) == key:
            self._pending_saved_selected = ""
        if self._pending_saved_expanded:
            self._pending_saved_expanded = [
                path for path in self._pending_saved_expanded
                if self._document_key(Path(path)) != key
            ]
        self._unrestored_workspace_paths = [
            existing for existing in self._unrestored_workspace_paths
            if self._document_key(Path(existing)) != key
        ]
        self._unrestored_local_applications = [
            entry for entry in self._unrestored_local_applications
            if self._document_key(Path(entry["path"])) != key
        ]
        self._update_library_application_indicator(key, ApplicationLoadState.NOT_LOADED)
        if self.tree.topLevelItemCount() and self.tree.currentItem() is None:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self._update_workspace_empty_state()
        self._update_progressive_status()

    def _retry_unavailable_workspace_application(
        self, unavailable: UnavailableWorkspaceApplication,
    ) -> None:
        key = self._application_key(unavailable.model)
        queue = self._progressive_load_queue
        status = queue.status(key) if queue is not None else None
        if status is None or status.state is not ApplicationLoadState.FAILED:
            return
        self._load_library_application(unavailable.model)
        if key in self._loaded_applications:
            if queue is not None:
                retried = queue.enqueue(key, LoadPriority.FOREGROUND, retry=True)
                queue.begin(key)
                queue.mark_ready(key, retried.generation)
            self._update_library_application_indicator(key, ApplicationLoadState.READY)
            self._update_progressive_status()

    def _cancel_progressive_restore(self) -> None:
        self._progressive_restore_plan = None
        self._restoring_workspace = False
        self._clear_progressive_loading_ui()
        dialog = self._progressive_restore_dialog
        if dialog is None:
            return
        self._progressive_restore_dialog = None
        self._progressive_restore_active = False
        dialog.abandoned = True
        try:
            dialog.loading_finished.disconnect()
        except (RuntimeError, TypeError):
            pass
        dialog.cancel_pdf_inspection()
        dialog.hide()
        dialog.deleteLater()
        self._restoring_workspace = False

    @staticmethod
    def _log_workspace_restoration_counts(applications: int, errors: int) -> None:
        logger.info("Workspace restoration counts", extra={
            "loading_application_count": applications,
            "loading_failure_count": errors,
        })

    def _restore_linked_application_steps(
        self, product_key: str, model: SubmissionModel, scan: Optional[UnindexedScanResult],
    ) -> Generator[object, None, None]:
        key = self._application_key(model)
        self.library_panel.product_id_store.initialize(model)
        state = LoadedApplicationState(
            model=model, scan_ectd_physical=bool(model.sequences),
            unindexed_content=scan.content if scan is not None else {},
            unindexed_scan_errors=scan.errors if scan is not None else [],
            product_parent=product_key,
        )
        staging = QTreeWidget()
        item = QTreeWidgetItem(["eCTD Application: " + model.folder_path.name])
        item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
        item.setData(0, Qt.ItemDataRole.UserRole, model)
        item.setToolTip(0, str(model.folder_path))
        staging.addTopLevelItem(item)
        state.tree_item = item
        state.content_service = CorrespondenceService(self.settings, review_data=self.review_data, retain_loaded=True)
        steps = self._build_lifecycle_tree_steps(
            model, item, incremental=True, defer_study=True, background_inspection=True,
        )
        try:
            with state.content_service.loaded_snapshot(False):
                while True:
                    if key in self._loaded_applications:
                        raise RuntimeError("This application was loaded while navigation was being built.")
                    self._loaded_applications[key] = state
                    try:
                        step = next(steps)
                    except StopIteration:
                        break
                    finally:
                        self._loaded_applications.pop(key, None)
                    yield step
            self._loaded_applications[key] = state
            try:
                self._register_tree_identities(model, item)
                staging.takeTopLevelItem(0)
                if state.study_loading_item is not None:
                    item.removeChild(state.study_loading_item)
                    state.study_loading_item = None
                    self._add_study_view(state, item)
            except Exception:
                self._loaded_applications.pop(key, None)
                raise
        finally:
            steps.close()

    def _update_workspace_empty_state(self) -> None:
        empty = (not self._unrestored_workspace_paths
                 and not any(not state.product_parent for state in self._loaded_applications.values()))
        self.empty_workspace_widget.setVisible(empty)

    def _remove_unavailable_workspace_application(self, unavailable: UnavailableWorkspaceApplication) -> None:
        key = self._application_key(unavailable.model)
        item_key = unavailable.parent_key + "|" + key if unavailable.parent_key else key
        parent_state = self._loaded_applications.get(unavailable.parent_key)
        if (unavailable.parent_key and parent_state is None) or item_key not in self._unavailable_workspace_items:
            QMessageBox.warning(self, "Unable to Remove Application", "The application association is no longer available.")
            return
        parent = parent_state.model if parent_state is not None else None
        if QMessageBox.question(
                self, "Remove Product",
                "This will remove the {} from URV but will not delete or alter any source files or folders."
                .format("eCTD application" if parent else "product"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return
        try:
            with self._remove_product_order_transaction(unavailable.model, parent is None):
                self.library_panel.workspace_applications.remove_from_workspace(
                    unavailable.model, parent, self._workspace_snapshot({key} if parent is None else set()))
        except (OSError, ValueError) as error:
            logger.exception("Unable to remove unavailable product")
            QMessageBox.warning(self, "Unable to Remove Product", str(error))
            return
        if self._progressive_load_queue is not None:
            self._progressive_load_queue.invalidate(key)
        self._update_library_application_indicator(key, ApplicationLoadState.NOT_LOADED)
        if parent is None:
            self._unrestored_workspace_paths = [
                path for path in self._unrestored_workspace_paths
                if str(local_path(Path(path))).casefold() != key
            ]
            self._unrestored_local_applications = [
                entry for entry in self._unrestored_local_applications
                if str(local_path(Path(entry["path"]))).casefold() != key
            ]
        item = self._unavailable_workspace_items.pop(item_key)
        if parent_state is not None and parent_state.tree_item is not None:
            parent.ectd_sources = tuple(path for path in parent.ectd_sources
                                        if str(local_path(path)).casefold() != key)
            parent_state.tree_item.removeChild(item)
            self.tree.setCurrentItem(parent_state.tree_item)
        elif self.tree.indexOfTopLevelItem(item) >= 0:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
        if parent_state is None and self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        elif parent_state is None:
            self.application = None
            self.setWindowTitle("URV")
            self._update_status_bar()
        self.library_panel.scan()
        self._update_workspace_empty_state()

    def _remove_current_workspace_application(self) -> None:
        item = self.tree.currentItem()
        payload = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if isinstance(payload, UnavailableWorkspaceApplication):
            self._remove_unavailable_workspace_application(payload)
        elif self.application is not None:
            self._remove_workspace_application(self.application)

    def _remove_workspace_application(
        self, application: SubmissionModel, product: Optional[SubmissionModel] = None,
    ) -> None:
        key = self._application_key(application)
        state = self._loaded_applications.get(key)
        if state is None:
            return
        if self._workspace_restore_error:
            QMessageBox.warning(self, "Unable to Remove Product",
                                "Repair the saved workspace settings before removing a product.")
            return
        parent = product or self._associated_product(application)
        parent_state = self._loaded_applications.get(self._application_key(parent)) if parent is not None else None
        if parent is not None and parent_state is None:
            QMessageBox.warning(self, "Unable to Remove Application", "The associated product is no longer loaded.")
            return
        parent = parent_state.model if parent_state is not None else None
        if parent is not None and key not in parent_state.ectd_children:
            QMessageBox.warning(self, "Unable to Remove Application", "This application is not associated with the product.")
            return
        removing_product = self._application_key(parent) if parent is not None else key
        retained_children = {
            child_key for child_key in ([key] if parent is not None else state.ectd_children)
            if any(product_key != removing_product for product_key in
                   self._application_product_keys(self._loaded_applications[child_key].model))
        }
        removed_keys = ({key} if parent is not None else {key, *state.ectd_children}) - retained_children
        panes = {self.document_tabs.widget(i) for i in range(self.document_tabs.count())}
        panes.update(self._separate_document_windows)
        affected = []
        for pane in panes:
            if isinstance(pane, DocumentViewerPane):
                owner = self._application_for_pane(pane)
            else:
                owner = None
            if owner is not None and self._application_key(owner) in removed_keys:
                affected.append(pane)
        selected = self._application_for_tree_item(self.tree.currentItem())
        draft = (selected is not None and self._application_key(selected) in (removed_keys | {key})
                 and any(editor.pages.currentIndex() == 1
                         for editor in self.regulatory_summary.findChildren(UserNotesEditor)))
        unsaved = draft or any(isinstance(pane, DocumentViewerPane) and pane.has_unsaved_changes()
                               for pane in affected)
        message = ("This will remove the {} from URV but will not delete or alter any source files or folders."
                   .format("eCTD application" if parent else "product"))
        if unsaved:
            message += "\n\nUnsaved changes in affected records will be discarded."
        if QMessageBox.question(self, "Remove Product", message,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return
        try:
            with self._remove_product_order_transaction(application, parent is None):
                self.library_panel.workspace_applications.remove_from_workspace(
                    application, parent, self._workspace_snapshot(removed_keys))
        except (OSError, ValueError) as error:
            logger.exception("Unable to remove product from workspace")
            QMessageBox.warning(self, "Unable to Remove Product", str(error))
            return
        if self._progressive_load_queue is not None:
            for removed_key in removed_keys:
                self._progressive_load_queue.invalidate(removed_key)
                self._update_library_application_indicator(
                    removed_key, ApplicationLoadState.NOT_LOADED)
        self._reset_display_search()
        for pane in affected:
            detached = self._separate_document_windows.get(pane)
            if detached is not None:
                detached.close()
            index = self.document_tabs.indexOf(pane)
            if index >= 0:
                self._close_document_tab(index)
        self.tree.setCurrentItem(None)
        if parent_state is not None:
            parent_state.ectd_children.remove(key)
            parent.ectd_sources = tuple(path for path in parent.ectd_sources
                                        if str(local_path(path)).casefold() != key)
            if key not in retained_children and state.tree_item is not None and parent_state.tree_item is not None:
                parent_state.tree_item.removeChild(state.tree_item)
        for child_key in retained_children:
            child = self._loaded_applications[child_key]
            if child.product_parent == removing_product:
                remaining = [product_key for product_key in self._application_product_keys(child.model)
                             if product_key != removing_product]
                child.product_parent = remaining[0]
                target = self._loaded_applications[remaining[0]].tree_item
                if target is not None and child.tree_item is not None:
                    if child.tree_item.parent() is not None:
                        child.tree_item.parent().removeChild(child.tree_item)
                    target.addChild(child.tree_item)
        if parent_state is None and state.tree_item is not None:
            index = self.tree.indexOfTopLevelItem(state.tree_item)
            if index >= 0:
                self.tree.takeTopLevelItem(index)
        for removed_key in removed_keys:
            self._loaded_applications.pop(removed_key, None)
            self._workspace_local_applications.discard(removed_key)
            self._product_relevance_flags.pop(removed_key, None)
            self._hidden_visibility_cache.pop(removed_key, None)
            self._content_configuration_errors.pop(removed_key, None)
        for unavailable_key, item in list(self._unavailable_workspace_items.items()):
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, UnavailableWorkspaceApplication) and payload.parent_key in removed_keys:
                self._unavailable_workspace_items.pop(unavailable_key)
        self.application = None
        if parent_state is not None and parent_state.tree_item is not None:
            self.tree.setCurrentItem(parent_state.tree_item)
        elif self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        else:
            self.setWindowTitle("URV")
            self._update_status_bar()
        if parent is None or not retained_children:
            self.library_panel.scan()
        self._schedule_navigator_refresh()
        self._update_refresh_action()
        self._update_lifecycle_warnings()
        self._update_workspace_empty_state()

    def _sync_dock_search(self, pane: Optional[DocumentViewerPane], *_args: object) -> None:
        if pane is not self._active_document_pane:
            return
        self.dock_search_scope.setEnabled(pane is not None)
        can_search_document = (
            pane is not None and pane.document_path is not None and pane.document_path.is_file()
            and (pane.pdf_document.status() == QPdfDocument.Status.Ready or pane._dynamic_pdf is not None
                 if pane.document_path.suffix.casefold() == ".pdf"
                 else pane.document_path.suffix.casefold() in EXTRACTABLE_SUFFIXES)
        )
        if pane is not None and pane.document_source is not None and not isinstance(pane.document_source, DiskFileSource):
            suffix = Path(pane.document_source.name).suffix.casefold()
            can_search_document = (
                (pane.pdf_document.status() == QPdfDocument.Status.Ready
                 or pane.extracted_form_viewer.form is not None) if suffix in {".pdf", ".docx"}
                else pane.viewer_stack.currentWidget() is pane.text_preview
            )
            if suffix == ".docx" and pane.viewer_stack.currentWidget() is pane.text_preview:
                can_search_document = True
        self.dock_search_field.setEnabled(
            pane is not None and (pane.search_scope_text != "Current Document" or can_search_document)
        )
        if pane is not None:
            with QSignalBlocker(self.dock_search_scope), QSignalBlocker(self.dock_search_field):
                self.dock_search_scope.setCurrentText(pane.search_scope_text)
                self.dock_search_field.setText(pane.search_query)
        pdf_current = (
            pane is not None and pane.search_scope_text == "Current Document"
            and pane.document_source is not None
            and pane._dynamic_pdf is None
            and pane.viewer_stack.currentWidget() is pane.pdf_view
        )
        count = pane.search_model.rowCount(QModelIndex()) if pdf_current and pane is not None else len(self._search_hits)
        self.dock_previous_result_button.setEnabled(pane is not None and count > 0)
        self.dock_next_result_button.setEnabled(pane is not None and count > 0)
        self.dock_match_count_label.setText("{} match{}".format(count, "" if count == 1 else "es"))
        if pdf_current and pane is not None and pane.search_query.strip() and pane.search_model.status() == QPdfSearchModel.Status.Searching:
            self.dock_match_count_label.setText("Searching...")

    def _dock_search_scope_changed(self, scope: str) -> None:
        pane = self._active_document_pane
        if pane is not None:
            pane.search_scope_text = scope
            self._save_search_scope(scope)
            pane.set_search_query(pane.search_query)

    def _dock_search_text_changed(self, text: str) -> None:
        if self._active_document_pane is not None:
            self._active_document_pane.set_search_query(text)

    def _open_application_from_library(self, application: SubmissionModel) -> None:
        key = self._application_key(application)
        queue = self._progressive_load_queue
        if self._progressive_restore_active and queue is not None:
            status = queue.status(key)
            if status is not None and status.state in (
                    ApplicationLoadState.QUEUED, ApplicationLoadState.LOADING):
                self._progressive_user_selected_key = key
                self._pending_saved_selected = str(application.folder_path)
                self._prioritize_progressive_application(key)
                return
        self._load_library_application(application)
        if key in self._loaded_applications and queue is not None:
            status = queue.status(key)
            if status is not None and status.state is ApplicationLoadState.FAILED:
                retried = queue.enqueue(key, LoadPriority.FOREGROUND, retry=True)
                queue.begin(key)
                queue.mark_ready(key, retried.generation)
            self._update_library_application_indicator(key, ApplicationLoadState.READY)
            self._update_progressive_status()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def _new_application(self) -> None:
        dialog = NewApplicationDialog(self)
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:
                try:
                    location = dialog.location_input.text().strip()
                    if not location:
                        raise ValueError("Choose an existing application location.")
                    path = local_path(Path(location))
                    if (str(path).casefold() in self.library_panel._applications
                            or str(path).casefold() in self._loaded_applications):
                        raise ValueError("This application location is already in the library.")
                    application = self.library_panel.workspace_applications.add(
                        dialog.name_input.text(), dialog.description_input.toPlainText(), path,
                    )
                except LicenseRequiredError as error:
                    show_license_required(self, error)
                    return
                except (OSError, ValueError) as error:
                    QMessageBox.warning(self, "Unable to Create Application", str(error))
                    continue
                self.library_panel.scan()
                self._load_library_application(application)
                return
        finally:
            dialog.deleteLater()

    def _new_product(self) -> Optional[SubmissionModel]:
        dialog = NewProductDialog(self)
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:
                try:
                    product = self.library_panel.workspace_applications.add_product(
                        dialog.name_input.text(), dialog.id_input.text(), dialog.type_input.text())
                except (OSError, ValueError) as error:
                    QMessageBox.warning(self, "Unable to Create Product", str(error))
                    continue
                self.library_panel.scan()
                self._load_library_application(product)
                return product if self._application_key(product) in self._loaded_applications else None
        finally:
            dialog.deleteLater()
        return None

    def _product_display_name(self, application: SubmissionModel) -> str:
        parent = self._associated_product(application)
        if parent is not None:
            application = parent
        return self.library_panel.product_id_store.display_name(application)

    def _application_product_keys(self, application: SubmissionModel) -> List[str]:
        key = self._application_key(application)
        return [product_key for product_key, state in self._loaded_applications.items()
                if state.model.workspace_product and key in state.ectd_children]

    def _associated_product(self, application: SubmissionModel) -> Optional[SubmissionModel]:
        if application.workspace_product:
            return None
        keys = self._application_product_keys(application)
        if hasattr(self, "navigator_model"):
            item = self.tree.itemFromIndex(QModelIndex(self.navigator_model.preferred_product))
            preferred = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
            if isinstance(preferred, SubmissionModel) and self._application_key(preferred) in keys:
                return preferred
        state = self._loaded_applications.get(self._application_key(application))
        primary = self._loaded_applications.get(state.product_parent) if state is not None else None
        return primary.model if primary is not None else None

    def _product_application_items(self, product: SubmissionModel) -> List[QTreeWidgetItem]:
        state = self._loaded_applications.get(self._application_key(product))
        if state is None:
            return []
        return [child.tree_item for key in state.ectd_children
                if (child := self._loaded_applications.get(key)) is not None and child.tree_item is not None]

    def _rename_product(self, application: SubmissionModel) -> None:
        state = self._loaded_applications.get(self._application_key(application))
        if state is None or state.product_parent or state.tree_item is None:
            QMessageBox.warning(self, "Unable to Rename Product", "The product is no longer available.")
            return
        dialog = RenameProductDialog(self._product_display_name(application), self)
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:
                try:
                    name = self.library_panel.product_id_store.rename(application, dialog.name_input.text())
                except (OSError, ValueError) as error:
                    logger.warning("Unable to rename product: %s", error)
                    QMessageBox.warning(self, "Unable to Rename Product", str(error))
                    continue
                state.tree_item.setText(0, name)
                key = self._application_key(application)
                for index in range(self.library_panel.applications_list.topLevelItemCount()):
                    item = self.library_panel.applications_list.topLevelItem(index)
                    if item.data(0, Qt.ItemDataRole.UserRole) == key:
                        item.setText(6, name)
                        break
                active = (self._loaded_applications.get(self._application_key(self.application))
                          if self.application is not None else None)
                if active is not None and (self._application_key(active.model) == key
                                           or self._associated_product(active.model) is state.model):
                    self.setWindowTitle("URV - {}".format(name))
                break
        finally:
            dialog.deleteLater()

    def _show_document_viewer_page(self, visible: bool) -> None:
        if visible:
            self.workspace.setCurrentWidget(self.viewer_page)
            if self.application is None:
                self.setWindowTitle("URV")
            else:
                self.setWindowTitle(
                    "URV - {}".format(
                        self._product_display_name(self.application)
                    )
                )
            self._update_status_bar()

    def _display_panel_toggled(self, expanded: bool) -> None:
        key = "display/panel_expanded"
        if not self.preference_settings.set_values({key: expanded}, rollback_on_failure=True):
            with QSignalBlocker(self.display_toggle):
                self.display_toggle.setChecked(not expanded)
            logger.error("Unable to save Display panel state.")
            QMessageBox.warning(self, "Unable to Save Display State",
                                "The Display panel state could not be saved. Check settings storage and try again.")
            return
        self.display_content.setVisible(expanded)
        self.display_toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    @timed("navigator creation")
    def _create_dock_widgets(self, metadata_panel: QWidget) -> None:
        self.navigator_dock = QDockWidget("Navigator", self)
        self.navigator_dock.setObjectName("navigatorDock")
        self.navigator_dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        self.navigator_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        navigator_panel = QWidget()
        navigator_layout = QVBoxLayout(navigator_panel)
        navigator_layout.setContentsMargins(4, 4, 4, 4)
        self.display_group = QGroupBox()
        display_group_layout = QVBoxLayout(self.display_group)
        display_group_layout.setContentsMargins(4, 4, 4, 4)
        self.display_toggle = QToolButton()
        self.display_toggle.setText("Display")
        self.display_toggle.setAccessibleName("Display panel")
        self.display_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.display_toggle.setCheckable(True)
        self.display_toggle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        display_group_layout.addWidget(self.display_toggle)
        self.display_content = QWidget()
        display_layout = QGridLayout(self.display_content)
        display_layout.setContentsMargins(0, 0, 0, 0)
        display_layout.setColumnStretch(0, 1)
        self.display_checkboxes: Dict[str, QCheckBox] = {}
        self.display_add_buttons: Dict[str, QPushButton] = {}
        for row, (key, label, button_label) in enumerate((
            ("ectd", "eCTD", "Add eCTD"),
            ("folders", "Folders", "Add Folder"),
        )):
            if not self.display_preferences.available[key]:
                continue
            checkbox = QCheckBox(label)
            checkbox.setChecked(self.display_preferences.enabled(key))
            checkbox.toggled.connect(
                lambda checked, key=key: self._display_changed(key, checked)
            )
            self.display_checkboxes[key] = checkbox
            display_layout.addWidget(checkbox, row, 0)
            button = QPushButton(button_label)
            button.setToolTip(button_label + " to a product.")
            if key == "folders":
                button.setEnabled(self.feature_flags.enable_non_ectd)
            button.clicked.connect(lambda _checked=False, key=key: self._add_display_folder(key))
            self.display_add_buttons[key] = button
            display_layout.addWidget(button, row, 1)
        self.add_product_button = QPushButton("Add New Product")
        self.add_product_button.clicked.connect(self._new_product)
        display_layout.addWidget(self.navigator_view_mode, 2, 0)
        display_layout.addWidget(self.add_product_button, 2, 1)
        display_group_layout.addWidget(self.display_content)
        expanded = parse_boolean_setting(
            self.preference_settings.value("display/panel_expanded", True), "display/panel_expanded"
        )
        self.display_toggle.setChecked(expanded)
        self.display_toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self.display_content.setVisible(expanded)
        self.display_toggle.toggled.connect(self._display_panel_toggled)
        navigator_layout.addWidget(self.display_group)
        navigator_layout.addWidget(self.lifecycle_warnings_button)
        navigator_layout.addWidget(QLabel("Regulatory History"))
        self.history_notice = QLabel("Submission chronology and indexed eSTAR records are shown in Chronology View.")
        self.history_notice.setWordWrap(True)
        self.history_notice.hide()
        navigator_layout.addWidget(self.history_notice)
        self.tree.setParent(navigator_panel)
        self.tree.hide()
        self.navigator_tree = QTreeView()
        self.navigator_tree.setAccessibleName("Regulatory history and record contents")
        self.navigator_tree.setIconSize(QSize(16, 16))
        self.navigator_tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.navigator_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.navigator_tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._navigator_refresh_timer = QTimer(self)
        self._navigator_refresh_timer.setSingleShot(True)
        self._navigator_refresh_timer.setInterval(0)
        self._navigator_refresh_timer.timeout.connect(self._refresh_navigator_projection)
        self.navigator_model = ProductNavigatorModel(
            self.tree, self._navigator_order_key, self._schedule_navigator_refresh,
            self._navigator_application_label, self._navigator_product_suffix, self.navigator_tree,
            self._product_application_items, self._navigator_product_appearance,
        )
        self.navigator_tree.setModel(self.navigator_model)
        self.navigator_tree.setItemDelegate(NavigatorItemDelegate(self.navigator_tree))
        self.navigator_tree.setTreePosition(0)
        header = NavigatorHeader(self.navigator_tree)
        self.navigator_tree.setHeader(header)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionsMovable(True)
        header.setFirstSectionMovable(True)
        header.setStretchLastSection(False)
        header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        date_width = max(
            self.navigator_tree.fontMetrics().horizontalAdvance(
                format_display_date(date(2025, month, 28)) + " \u26a0"
            ) for month in range(1, 13)
        ) + 2 * self.navigator_tree.indentation() + 16
        indent_width = 2 * self.navigator_tree.indentation() + 16
        sn_width = max(55, self.navigator_tree.fontMetrics().horizontalAdvance("0000") + indent_width)
        application_width = max(110, self.navigator_tree.fontMetrics().horizontalAdvance("IND 731415") + indent_width)
        region_width = max(55, self.navigator_tree.fontMetrics().horizontalAdvance("US") + indent_width)
        self._navigator_column_order = list(ProductNavigatorModel.HEADERS)
        self._navigator_hidden_columns: set[str] = set()
        self._navigator_column_widths = {
            "date": max(160, date_width), "sn": sn_width,
            "title": max(240, date_width + 40, sn_width + 40, application_width + 40, region_width + 40),
            "application_id": application_width, "region": region_width,
        }
        self._navigator_default_column_widths = self._navigator_column_widths.copy()
        self._navigator_columns_save_timer = QTimer(self)
        self._navigator_columns_save_timer.setSingleShot(True)
        self._navigator_columns_save_timer.setInterval(500)
        self._navigator_columns_save_timer.timeout.connect(self._save_navigator_columns)
        self._navigator_header_move_pending = False
        self._restore_navigator_columns()
        self._apply_navigator_columns()
        self.navigator_tree.setSortingEnabled(True)
        header.sectionMoved.connect(self._navigator_header_moved)
        header.sectionResized.connect(self._navigator_header_resized)
        header.interactionFinished.connect(self._navigator_header_released)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._show_navigator_columns_menu)
        self.navigator_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        filter_bar = QHBoxLayout()
        self.navigator_filter_status = QLabel()
        self.navigator_clear_filters = QPushButton("Clear Filters")
        self.navigator_clear_filters.clicked.connect(self._clear_navigator_filters)
        filter_bar.addWidget(self.navigator_filter_status, 1)
        filter_bar.addWidget(self.navigator_clear_filters)
        navigator_layout.addLayout(filter_bar)
        self.navigator_filter_status.hide()
        self.navigator_clear_filters.hide()
        navigator_layout.addWidget(self.navigator_tree, 1)
        tree_model = self.tree.model()
        tree_model.rowsInserted.connect(self._schedule_navigator_refresh)
        tree_model.rowsRemoved.connect(self._schedule_navigator_refresh)
        tree_model.modelReset.connect(self._schedule_navigator_refresh)
        tree_model.dataChanged.connect(self._schedule_navigator_refresh)
        self._syncing_navigator = False
        self.tree.itemSelectionChanged.connect(self._sync_navigator_selection)
        self.tree.currentItemChanged.connect(self._sync_navigator_selection)
        self.tree.itemExpanded.connect(self._sync_navigator_expansion)
        self.tree.itemCollapsed.connect(self._sync_navigator_expansion)
        self.navigator_tree.selectionModel().selectionChanged.connect(self._navigator_selection_changed)
        self.navigator_tree.selectionModel().currentChanged.connect(self._navigator_current_changed)
        self.navigator_tree.expanded.connect(self._navigator_expanded)
        self.navigator_tree.collapsed.connect(self._navigator_collapsed)
        self.navigator_tree.clicked.connect(self._navigator_clicked)
        self.navigator_tree.customContextMenuRequested.connect(self._show_navigator_context_menu)
        self.empty_workspace_widget = QWidget()
        empty_layout = QVBoxLayout(self.empty_workspace_widget)
        empty_layout.setContentsMargins(0, 0, 0, 0)
        empty_label = QLabel("No products have been added.")
        empty_label.setWordWrap(True)
        empty_layout.addWidget(empty_label)
        new_product_button = QPushButton("Create New Product")
        new_product_button.clicked.connect(self._new_product)
        empty_layout.addWidget(new_product_button)
        navigator_layout.addWidget(self.empty_workspace_widget)
        self.empty_product_message = QLabel("No regulatory records have been added to this product.")
        self.empty_product_message.setWordWrap(True)
        self.empty_product_message.hide()
        navigator_layout.addWidget(self.empty_product_message)
        self.navigator_dock.setWidget(navigator_panel)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.navigator_dock)

        self.search_results_dock = QDockWidget("Search", self)
        self.search_results_dock.setObjectName("searchDock")
        self.search_results_dock.setWidget(self.search_results_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.search_results_dock)
        self.search_results_dock.visibilityChanged.connect(self._focus_visible_search)

        self.regulatory_summary_dock = QDockWidget("Record Details", self)
        self.regulatory_summary_dock.setObjectName("regulatorySummaryDock")
        self.regulatory_summary_scroll = QScrollArea()
        self.regulatory_summary_scroll.setWidgetResizable(True)
        self.regulatory_summary_scroll.setWidget(self.regulatory_summary)
        self.regulatory_summary_dock.setWidget(self.regulatory_summary_scroll)
        self.addDockWidget(
            Qt.DockWidgetArea.RightDockWidgetArea,
            self.regulatory_summary_dock,
        )

        self.metadata_dock = QDockWidget("Metadata Panel", self)
        self.metadata_dock.setObjectName("metadataDock")
        self.metadata_dock.setWidget(metadata_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.metadata_dock)
        self.tabifyDockWidget(self.search_results_dock, self.regulatory_summary_dock)
        self.tabifyDockWidget(self.regulatory_summary_dock, self.metadata_dock)
        self.setTabPosition(Qt.DockWidgetArea.RightDockWidgetArea, QTabWidget.TabPosition.North)
        self.search_results_dock.raise_()

        for dock in (
            self.navigator_dock,
            self.regulatory_summary_dock,
            self.metadata_dock,
            self.search_results_dock,
        ):
            dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
            dock.setFeatures(
                QDockWidget.DockWidgetFeature.DockWidgetClosable
                | QDockWidget.DockWidgetFeature.DockWidgetMovable
                | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            )

        self.resizeDocks(
            [self.navigator_dock], [520],
            Qt.Orientation.Horizontal,
        )
        self.resizeDocks(
            [self.regulatory_summary_dock, self.metadata_dock],
            [300, 300],
            Qt.Orientation.Horizontal,
        )
    def _focus_visible_search(self, visible: bool) -> None:
        if visible and not self._restoring_window_state:
            QTimer.singleShot(0, self._focus_search_query)

    def _focus_search_query(self) -> None:
        if self.dock_search_field.isVisible() and self.dock_search_field.isEnabled():
            self.dock_search_field.setFocus(Qt.FocusReason.OtherFocusReason)

    def _show_regulatory_submissions_report(self) -> None:
        applications = self._report_applications()
        dialog = RegulatorySubmissionsReportDialog(
            applications, self._collect_regulatory_report_records, self,
            protected_roots=self._export_roots(),
        )
        dialog.exec()

    def _show_user_data_report(self) -> None:
        from record_link_ui import PROJECT_SETTING
        from record_links import DATABASE_NAME, LinkManager
        from user_data_report import build_user_data_report
        from user_data_report_ui import UserDataReportDialog
        import sqlite3

        manager = self.review_data.manager
        if manager is None:
            QMessageBox.warning(self, "User Data Report", "The persistent user data store is unavailable.")
            return
        try:
            roots = tuple(self.link_controller.protected_roots())
            link_manager = self.link_controller.manager
            project = str(self.settings.value(PROJECT_SETTING, ""))
            if link_manager is None and project:
                link_manager = LinkManager(Path(project), lambda: roots, require_existing=True)
            titles = {}
            pending = [self.tree.topLevelItem(index) for index in range(self.tree.topLevelItemCount())]
            while pending:
                item = pending.pop()
                pending.extend(item.child(index) for index in range(item.childCount()))
                reference = self._link_record_for_item(item)
                if reference is not None and reference.record_id.startswith("record:"):
                    titles.setdefault("record-path-sha256:" + reference.record_id[7:], item.text(0))
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, SubmissionSequence):
                    application = self._application_for_tree_item(item)
                    if application is not None:
                        key = "sequence:{}:{}".format(
                            RegulatoryMetadataStore._identity(application.folder_path), payload.number)
                        titles.setdefault(key, item.text(0))
            report = build_user_data_report(manager, self.settings, link_manager, titles=titles)
            protected = (*roots, manager.get_user_data_path(),
                         *((link_manager.path,) if link_manager else ()),
                         *((Path(project) / DATABASE_NAME,) if project else ()),
                         *((Path(self.settings.fileName()),)
                           if self.settings.format() == QSettings.Format.IniFormat else ()))
            dialog = UserDataReportDialog(report, self, protected_roots=protected)
        except (OSError, ValueError, sqlite3.Error) as error:
            logger.exception("Unable to generate user data report")
            QMessageBox.warning(self, "User Data Report Failed", str(error))
            return
        dialog.exec()

    def _report_applications(self) -> List[Tuple[str, str]]:
        states = sorted(
            self._loaded_applications.items(),
            key=lambda item: (item[1].model.product_id.casefold(), item[0]),
        )
        names = [state.model.product_id for _, state in states]
        counts = Counter(name.casefold() for name in names)
        return [
            (key, "{} ({})".format(name, state.model.folder_path)
             if counts[name.casefold()] > 1 else name)
            for (key, state), name in zip(states, names)
        ]

    def _show_record_date_report(self) -> None:
        def collect(keys: List[str], include_notes: bool) -> Tuple[List[ReportRecord], List[str]]:
            records, warnings = self._collect_regulatory_report_records(
                keys, include_notes, include_sequence_content=True,
            )
            if self.navigator_view_mode.currentIndex() != 0:
                warnings.append("Indexed eSTAR chronology records are available in Chronology View.")
            return records, warnings

        dialog = RegulatorySubmissionsReportDialog(
            self._report_applications(), collect, self,
            protected_roots=self._export_roots(), record_date_report=True,
        )
        dialog.exec()

    def _combined_pdf_selection(
        self, items: List[QTreeWidgetItem], *, search: bool = False,
    ) -> Tuple[List["PackageRecord"], List[SubmissionModel], List[str]]:
        from combined_pdf import PackageRecord

        records: List[PackageRecord] = []
        applications: Dict[str, SubmissionModel] = {}
        warnings: List[str] = []
        selected = set(items)
        seen: set[str] = set()

        def visible(item: Optional[QTreeWidgetItem]) -> bool:
            while item is not None:
                if item.isHidden():
                    return False
                item = item.parent()
            return True

        def append(application: SubmissionModel, path: Path, title: str,
                   parents: tuple[tuple[str, str], ...], number: str = "") -> None:
            if self._hidden_path(application, path, number) or not self._path_display_enabled(path):
                return
            key = str(local_path(path)).casefold()
            if key in seen:
                return
            seen.add(key)
            override_key = self.metadata_store._event_key(application.folder_path, path) + "/title"
            title = str(self.settings.value(override_key, "")).strip() or title.strip()
            records.append(PackageRecord(path, title, parents))
            applications[self._application_key(application)] = application

        def visit_search(item: QTreeWidgetItem) -> None:
            if not visible(item):
                return
            hit = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(hit, SearchHit):
                if isinstance(hit.content_source, EStarAttachmentSource):
                    warnings.append("{}: eSTAR form and embedded attachments are not supported in combined PDFs.".format(
                        hit.document_title))
                    return
                state = (self._loaded_applications.get(str(local_path(hit.application_path)).casefold())
                         if hit.application_path is not None else None)
                application = state.model if state is not None else self._application_for_path(hit.document_path)
                if application is None:
                    warnings.append("{}: application is no longer loaded.".format(hit.document_title))
                    return
                app_key = self._application_key(application)
                parents = ((app_key, application.product_id),)
                if hit.sequence_number and not hit.sequence_number.startswith("__"):
                    parents += ((app_key + ":" + hit.sequence_number, hit.sequence_title),)
                append(application, hit.document_path, hit.document_title, parents, hit.sequence_number)
                return
            for index in range(item.childCount()):
                visit_search(item.child(index))

        def visit_tree(item: QTreeWidgetItem, application: SubmissionModel,
                       parents: tuple[tuple[str, str], ...]) -> None:
            if not visible(item):
                return
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, (EStarFormSelection, EStarAttachmentSelection)) or (
                isinstance(payload, LifecycleTreeItem) and payload.event.estar is not None
            ):
                warnings.append("{}: eSTAR form and embedded attachments are not supported in combined PDFs.".format(
                    item.text(0)))
                return
            if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
                node = payload.node
                if node.document_path is None or node.path_error:
                    warnings.append("{}: no usable source document.".format(node.title or item.text(0)))
                else:
                    append(application, node.document_path, node.title, parents, payload.sequence_number)
                return
            if isinstance(payload, LifecycleTreeItem) and not payload.event.is_folder:
                append(application, payload.event.source_document, payload.event.event_title, parents)
                return
            if not isinstance(payload, SubmissionModel):
                title = payload.event.event_title if isinstance(payload, NonEctdFolder) else item.text(0)
                parents += ((self._application_key(application) + ":" + str(id(item)), title),)
            for index in range(item.childCount()):
                visit_tree(item.child(index), application, parents)

        def tree_order(item: QTreeWidgetItem) -> tuple[int, ...]:
            positions = []
            parent = item.parent()
            while parent is not None:
                positions.append(parent.indexOfChild(item))
                item = parent
                parent = item.parent()
            tree = item.treeWidget()
            positions.append(tree.indexOfTopLevelItem(item) if tree is not None else -1)
            return tuple(reversed(positions))

        for item in sorted(items, key=tree_order):
            if not visible(item):
                continue
            ancestor = item.parent()
            while ancestor is not None and ancestor not in selected:
                ancestor = ancestor.parent()
            if ancestor is not None:
                continue
            if search:
                visit_search(item)
                continue
            application = self._application_for_tree_item(item)
            if application is None:
                warnings.append("{}: application is no longer loaded.".format(item.text(0)))
                continue
            parents = [(self._application_key(application), application.product_id)]
            ancestors = []
            ancestor = item.parent()
            while ancestor is not None and not isinstance(
                ancestor.data(0, Qt.ItemDataRole.UserRole), SubmissionModel
            ):
                ancestors.append(ancestor)
                ancestor = ancestor.parent()
            for ancestor in reversed(ancestors):
                payload = ancestor.data(0, Qt.ItemDataRole.UserRole)
                title = payload.event.event_title if isinstance(payload, NonEctdFolder) else ancestor.text(0)
                parents.append((self._application_key(application) + ":" + str(id(ancestor)), title))
            visit_tree(item, application, tuple(parents))
        return records, list(applications.values()), warnings

    def _create_combined_pdf_from_selection(self) -> None:
        search = self._combined_selection_source == "search" and bool(self.search_results.selectedItems())
        items = self.search_results.selectedItems() if search else self.tree.selectedItems()
        self._create_combined_pdf(items, search=search)

    def _create_combined_pdf(self, items: List[QTreeWidgetItem], *, search: bool = False) -> None:
        self._create_combined_pdf_enabled(items, search=search)

    def _create_combined_pdf_enabled(self, items: List[QTreeWidgetItem], *, search: bool = False) -> None:
        from combined_pdf import PackageOptions
        from combined_pdf_ui import CombinedPdfDialog, CombinedPdfViewer

        try:
            records, applications, warnings = self._combined_pdf_selection(items, search=search)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Create Combined PDF", str(error))
            return
        if warnings:
            QMessageBox.information(self, "Records Not Included", "\n".join(warnings))
        if not records:
            QMessageBox.information(self, "Create Combined PDF",
                                    "Select one or more visible records with source files.")
            return
        try:
            values = [self._summary_values(application) for application in applications]
            protected_roots = tuple(self._export_roots()) + tuple(record.path for record in records)
        except (OSError, ValueError, CorrespondenceError) as error:
            QMessageBox.warning(self, "Create Combined PDF", str(error))
            return
        options = PackageOptions(
            tuple(application.product_id for application in applications),
            tuple(value["product_name"] for value in values if value["product_name"]),
            tuple(value["application_id"] for value in values if value["application_id"]),
        )
        dialog = CombinedPdfDialog(records, options, protected_roots, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.open_result:
            return
        result = dialog.pdf_data if dialog.pdf_data is not None else dialog.output_path
        if result is None:
            QMessageBox.warning(self, "Unable to Open Combined PDF", "The generated PDF is unavailable.")
            return
        try:
            pane = CombinedPdfViewer(result)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Unable to Open Combined PDF", str(error))
            return
        index = self.document_tabs.addTab(pane, "Combined Review Package")
        self.document_tabs.setCurrentIndex(index)
        self._show_document_viewer_page(True)
        self.document_viewer_dock.show()
        self.document_viewer_dock.raise_()

    def _collect_regulatory_report_records(
        self, application_keys: List[str], include_user_notes: bool = True, *,
        include_sequence_content: bool = False,
    ) -> Tuple[List[ReportRecord], List[str]]:
        if any(key not in self._loaded_applications for key in application_keys):
            raise ValueError("A selected application is no longer loaded.")
        states = [self._loaded_applications[key] for key in application_keys]
        names = [state.model.product_id for state in states]
        all_names = [
            state.model.product_id.casefold()
            for state in self._loaded_applications.values()
        ]
        counts = Counter(all_names)
        records: List[ReportRecord] = []
        warnings: List[str] = []
        for key, state, name in zip(application_keys, states, names):
            application = state.model
            event_notes, sequence_notes = (
                self.metadata_store.get_user_notes_snapshot(application.folder_path)
                if include_user_notes else ({}, {})
            )
            if counts[name.casefold()] > 1:
                name = "{} ({})".format(name, application.folder_path)

            def add_event(event: LifecycleEvent, sequence_number: Optional[str] = None) -> None:
                if self._hidden_path(application, event.source_document, sequence_number or ""):
                    return
                record_key = event.record_identity or self.metadata_store._identity(event.source_document)
                records.append(ReportRecord(
                    application_key=key,
                    application_name=name,
                    application_number=event.application_id,
                    record_key=record_key,
                    record_date=event.event_date,
                    author=event.author or "",
                    source_type=event.source_type,
                    record_format=event.record_format,
                    description=event.description or "",
                    user_notes=(
                        sequence_notes.get(sequence_number, "") if sequence_number is not None
                        else event_notes.get(record_key, "")
                    ),
                    record_title=event.event_title,
                    date_evidence=event.date_evidence,
                ))
                if event.extraction_error:
                    warnings.append("{}: {}: {}".format(name, event.source_document, event.extraction_error))
                if "application_id" not in event.user_override_values and event.application_id_evidence.needs_review:
                    warnings.append("{}: {}: {}".format(
                        name, event.source_document, _application_id_review_message(event.application_id_evidence)
                    ))

            for sequence in application.sequences if self.display_preferences.enabled("ectd") else []:
                add_event(self._sequence_lifecycle_event(application.folder_path, sequence), sequence.number)
            if self.hidden_records.for_application(application.folder_path):
                warnings.append("{}: Hidden records are excluded from this report.".format(name))
            warnings.extend("{}: {}".format(name, error) for error in state.content_scan_errors)
            if state.tree_item is None:
                raise ValueError("The loaded application has no navigator data: {}".format(name))
            pending = [state.tree_item.child(i) for i in range(state.tree_item.childCount())]
            while pending:
                item = pending.pop()
                if item.isHidden():
                    continue
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                    is_source_root = (
                        isinstance(payload, NonEctdFolder)
                        and (any(local_path(payload.path) == local_path(root)
                                 for root in self._configured_content_roots(application))
                             or payload.path in state.unindexed_content)
                    )
                    if not is_source_root and self._path_display_enabled(payload.event.source_document):
                        add_event(payload.event)
                    if isinstance(payload, NonEctdFolder):
                        pending.extend(item.child(i) for i in range(item.childCount()))
                elif include_sequence_content and isinstance(payload, SubmissionSequence):
                    pending.extend(item.child(i) for i in range(item.childCount()))
        return records, warnings

    def _create_actions_and_menus(self) -> None:
        self.new_product_action = QAction("New Product...", self)
        self.new_product_action.triggered.connect(self._new_product)
        self.new_application_action = QAction("&New Application...", self)
        self.new_application_action.triggered.connect(self._new_application)
        self.refresh_action = QAction("Refresh", self)
        self.refresh_action.setStatusTip(
            "Rescan the selected application's source content for external changes; "
            "metadata edits and view switches reuse loaded source data"
        )
        self.refresh_action.setEnabled(False)
        self.refresh_action.triggered.connect(self._refresh_application)
        self.open_action = QAction("&Open", self)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.setStatusTip("Open an eCTD submission folder")
        self.open_action.triggered.connect(self._open_submission)

        self.back_action = QAction("&Back", self)
        self.back_action.setShortcut(QKeySequence("Alt+Left"))
        self.back_action.triggered.connect(self._navigate_back)
        self.back_action.setEnabled(False)

        self.forward_action = QAction("&Forward", self)
        self.forward_action.setShortcut(QKeySequence("Alt+Right"))
        self.forward_action.triggered.connect(self._navigate_forward)
        self.forward_action.setEnabled(False)

        self.expand_all_action = QAction("Expand All", self)
        self.expand_all_action.triggered.connect(self.tree.expandAll)
        self.collapse_all_action = QAction("Collapse All", self)
        self.collapse_all_action.triggered.connect(self.tree.collapseAll)

        self.search_action = QAction("&Search", self)
        self.search_action.setShortcut(QKeySequence.StandardKey.Find)
        self.search_action.triggered.connect(self._focus_search)
        self.regulatory_report_action = QAction("Regulatory Submissions Report", self)
        self.regulatory_report_action.setStatusTip("Generate a report for loaded applications")
        self.regulatory_report_action.triggered.connect(self._show_regulatory_submissions_report)
        self.study_inventory_action = QAction("Study Inventory Report", self)
        self.study_inventory_action.setStatusTip("Report STF studies, linked documents and document lifecycle history")
        self.study_inventory_action.triggered.connect(self._show_study_inventory_report)
        self.combined_pdf_action = QAction(COMBINED_PDF_ACTION_LABEL, self)
        self.combined_pdf_action.setStatusTip(
            "Create a read-only combined PDF review package from selected records")
        self.combined_pdf_action.triggered.connect(self._create_combined_pdf_from_selection)
        self.product_relevance_action = QAction("Product Relevance View", self)
        self.product_relevance_action.setStatusTip("Review possible product identity conflicts")
        self.product_relevance_action.triggered.connect(self._review_product_relevance)
        self.edit_application_information_action = QAction(
            "Edit Application Regulatory Information...", self
        )
        self.edit_application_information_action.setEnabled(False)
        self.edit_application_information_action.triggered.connect(
            self._edit_current_application_information
        )
        self.next_search_result_action = QAction("Next Search Result", self)
        self.next_search_result_action.setShortcut(QKeySequence("F3"))
        self.next_search_result_action.triggered.connect(
            lambda: self._navigate_search_result(1)
        )
        self.previous_search_result_action = QAction(
            "Previous Search Result", self
        )
        self.previous_search_result_action.setShortcut(QKeySequence("Shift+F3"))
        self.previous_search_result_action.triggered.connect(
            lambda: self._navigate_search_result(-1)
        )

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        exit_action.triggered.connect(self.close)
        about_action = QAction("&About URV", self)
        about_action.triggered.connect(self._show_about)
        third_party_action = QAction("Third-Party Software", self)
        third_party_action.triggered.connect(self._show_third_party_software)

        self.previous_tab_action = QAction("Previous Document Tab", self)
        self.previous_tab_action.setShortcut(QKeySequence("Ctrl+Shift+Tab"))
        self.previous_tab_action.triggered.connect(
            lambda: self.document_tabs.setCurrentIndex(
                max(0, self.document_tabs.currentIndex() - 1)
            )
        )
        self.next_tab_action = QAction("Next Document Tab", self)
        self.next_tab_action.setShortcut(QKeySequence("Ctrl+Tab"))
        self.next_tab_action.triggered.connect(
            lambda: self.document_tabs.setCurrentIndex(
                min(
                    self.document_tabs.count() - 1,
                    self.document_tabs.currentIndex() + 1,
                )
            )
        )

        menu_bar = self.menuBar()
        file_menu = menu_bar.addMenu("&File")
        file_menu.addAction(self.new_product_action)
        file_menu.addAction(self.new_application_action)
        file_menu.addAction(self.open_action)
        remove_action = file_menu.addAction("Remove Product...")
        remove_action.triggered.connect(self._remove_current_workspace_application)
        file_menu.addSeparator()
        file_menu.addAction(exit_action)

        view_menu = menu_bar.addMenu("&View")
        view_menu.addAction(self.refresh_action)
        view_menu.addSeparator()
        self.show_technical_files_action = QAction("Show eCTD Technical Files", self)
        self.show_technical_files_action.setCheckable(True)
        self.show_technical_files_action.setChecked(self.show_ectd_technical_files)
        self.show_technical_files_action.toggled.connect(self._set_show_ectd_technical_files)
        view_menu.addAction(self.show_technical_files_action)

        navigate_menu = menu_bar.addMenu("&Navigate")
        navigate_menu.addAction(self.back_action)
        navigate_menu.addAction(self.forward_action)
        navigate_menu.addSeparator()
        navigate_menu.addAction(self.expand_all_action)
        navigate_menu.addAction(self.collapse_all_action)
        navigate_menu.addSeparator()
        navigate_menu.addAction(self.search_action)
        navigate_menu.addAction(self.next_search_result_action)
        navigate_menu.addAction(self.previous_search_result_action)

        tools_menu = menu_bar.addMenu("&Tools")
        dms_action = tools_menu.addAction("Connect to DMS (Development)...")
        dms_action.setToolTip(
            "Browse pre-approved local mock DMS APIs using transient credentials."
        )
        dms_action.triggered.connect(self._open_dms_browser)
        published_check_action = tools_menu.addAction("eCTD Published Output Check")
        published_check_action.setToolTip("Read-only review of one published US FDA eCTD 3.2.2 sequence.")
        published_check_action.triggered.connect(self._published_output_check)
        license_menu = tools_menu.addMenu("License Tier (Testing)")
        license_group = QActionGroup(self)
        license_group.setExclusive(True)
        for tier, label in ((LicenseTier.FREE, "Free"), (LicenseTier.PROFESSIONAL, "Professional")):
            action = license_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.license_manager.get_license_tier() == tier)
            license_group.addAction(action)
            action.triggered.connect(lambda _checked=False, value=tier: self._set_license_tier(value))
        self._license_actions = license_group
        tools_menu.addAction(self.refresh_action)
        tools_menu.addAction(self.combined_pdf_action)
        self._metrics_dialog = PerformanceMetricsDialog(
            self, metrics_manager, self._metrics_gauges,
            self._reset_metrics_private_values, self._metrics_export_roots,
        )
        metrics_action = tools_menu.addAction("Performance Metrics")
        metrics_action.triggered.connect(self._show_performance_metrics)
        manage_hidden_action = tools_menu.addAction("Manage Hidden Records...")
        manage_hidden_action.triggered.connect(self._manage_hidden_records)
        tools_menu.addAction(self.edit_application_information_action)
        self.snapshot_startup_action = tools_menu.addAction("Enable Snapshot Startup (Experimental)")
        self.snapshot_startup_action.setCheckable(True)
        self.snapshot_startup_action.setChecked(self.feature_flags.enable_snapshot_startup)
        self.snapshot_startup_action.toggled.connect(self._set_snapshot_startup_enabled)
        if self.feature_flags.enable_leafy:
            leafy_menu = tools_menu.addMenu("Regulatory Assistant (Experimental)")
            self.leafy_enable_action = leafy_menu.addAction("Enable Leafy")
            self.leafy_enable_action.setCheckable(True)
            self.leafy_enable_action.triggered.connect(self.leafy.set_enabled)
            self.leafy_hide_action = leafy_menu.addAction("Hide for Session")
            self.leafy_hide_action.triggered.connect(self.leafy.hide_for_session)
            self.leafy_show_action = leafy_menu.addAction("Show Leafy")
            self.leafy_show_action.triggered.connect(self.leafy.show_for_session)
            frequency_menu = leafy_menu.addMenu("Observation Frequency")
            self.leafy_frequency_actions = QActionGroup(self)
            self.leafy_frequency_actions.setExclusive(True)
            self._leafy_frequency_actions = {}
            for key in FREQUENCIES:
                action = frequency_menu.addAction(key.capitalize())
                action.setCheckable(True)
                self.leafy_frequency_actions.addAction(action)
                action.triggered.connect(lambda _checked=False, value=key: self.leafy.set_frequency(value))
                self._leafy_frequency_actions[key] = action
        self.link_controller.add_tools_actions(tools_menu)

        reports_menu = menu_bar.addMenu("&Reports")
        reports_menu.addAction(self.regulatory_report_action)
        reports_menu.addAction(self.study_inventory_action)
        reports_menu.addAction(self.product_relevance_action)
        self.user_data_report_action = reports_menu.addAction("User Data Report")
        self.user_data_report_action.triggered.connect(self._show_user_data_report)
        self.record_date_report_action = reports_menu.addAction("Record Date Report")
        self.record_date_report_action.triggered.connect(self._show_record_date_report)

        window_menu = menu_bar.addMenu("&Window")
        window_menu.addAction(self.previous_tab_action)
        window_menu.addAction(self.next_tab_action)
        window_menu.addSeparator()
        self.undock_navigator_action = QAction("Undock Navigator", self)
        self.undock_navigator_action.setObjectName("undockNavigatorAction")
        self.undock_navigator_action.setToolTip(
            "Detach the Navigator panel into its own window, or dock it back into URV."
        )
        self.undock_navigator_action.triggered.connect(self._toggle_navigator_docked)
        self.navigator_dock.topLevelChanged.connect(self._navigator_dock_floating_changed)
        self._update_navigator_dock_action()
        window_menu.addAction(self.undock_navigator_action)
        window_menu.addSeparator()
        for dock in (
            self.navigator_dock,
            self.regulatory_summary_dock,
            self.metadata_dock,
            self.search_results_dock,
            self.document_viewer_dock,
        ):
            window_menu.addAction(dock.toggleViewAction())
        self.document_viewer_dock.toggleViewAction().triggered.connect(
            self._show_document_viewer_page
        )

        help_menu = menu_bar.addMenu("&Help")
        help_menu.addAction(about_action)
        help_menu.addAction(third_party_action)

    def _set_license_tier(self, tier: LicenseTier) -> None:
        try:
            self.license_manager.set_license_tier(tier)
        except OSError as error:
            logger.warning("Unable to save license tier: %s", error)
            QMessageBox.warning(self, "Unable to Save License Tier", str(error))
            for action, value in zip(self._license_actions.actions(), (LicenseTier.FREE, LicenseTier.PROFESSIONAL)):
                action.setChecked(self.license_manager.get_license_tier() == value)
            return
        self.statusBar().showMessage("License tier: " + tier.value.capitalize(), 5000)

    def _metrics_gauges(self) -> dict:
        states = list(self._loaded_applications.values())
        return {
            "products_loaded": self.tree.topLevelItemCount(),
            "applications_loaded": sum(not state.model.workspace_product for state in states),
            "records_loaded": len(self.navigator_model._records),
            "cached_records": len(self._record_metadata_cache),
            "cached_documents": len(self._text_cache),
        }

    def _reset_metrics_private_values(self) -> None:
        self._metric_search = None

    def _metrics_export_roots(self) -> Iterable[Path]:
        return (
            *self.link_controller.protected_roots(),
            *(adapter.pane.document_source.origin_path.parent
              for adapter in self.link_controller.adapters
              if adapter.pane.document_source is not None
              and self._application_for_pane(adapter.pane) is None),
        )

    def _show_performance_metrics(self) -> None:
        if self._metrics_dialog is None:
            return
        self._metrics_dialog.refresh()
        self._metrics_dialog.show()
        self._metrics_dialog.raise_()
        self._metrics_dialog.activateWindow()

    def _set_snapshot_startup_enabled(self, enabled: bool) -> None:
        key = "features/enable_snapshot_startup"
        existed = self.settings.contains(key)
        previous = self.settings.value(key)
        self.settings.setValue(key, enabled)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            if existed:
                self.settings.setValue(key, previous)
            else:
                self.settings.remove(key)
            self.settings.sync()
            with QSignalBlocker(self.snapshot_startup_action):
                self.snapshot_startup_action.setChecked(not enabled)
            logger.error("Unable to save snapshot startup setting.")
            QMessageBox.warning(self, "Unable to Save Setting", "Unable to save the snapshot startup setting.")
            return
        self.statusBar().showMessage(
            "Snapshot startup changes take effect after restart. Cached sources are not validated automatically.", 12000
        )

    def _create_status_bar(self) -> None:
        status = self.statusBar()
        status.showMessage("Ready")
        self.application_status = QLabel("Product ID: --")
        self.application_status.setTextFormat(Qt.TextFormat.PlainText)
        self.sequence_status = QLabel("Sequence: --")
        self.document_status = QLabel("Document: --")
        self.page_status = QLabel("Page: --")
        self.document_status.setMaximumWidth(260)
        for widget in (
            self.application_status,
            self.sequence_status,
            self.document_status,
            self.page_status,
        ):
            status.addPermanentWidget(widget)

    def _open_submission(self) -> None:
        if self._submission_parse_dialog is not None:
            return
        initial_directory = (
            str(self.application.folder_path) if self.application else ""
        )
        selected = QFileDialog.getExistingDirectory(
            self,
            "Open eCTD Submission",
            initial_directory,
            QFileDialog.Option.ShowDirsOnly,
        )
        if not selected:
            return
        try:
            path = local_path(Path(selected))
            if not self.display_preferences.enabled("ectd") and not is_ectd_folder(path):
                registered = self.library_panel.workspace_applications.get()
                if (all(item.folder_path != path for item in registered)
                        and self._document_key(path) not in self._loaded_applications):
                    self.license_manager.require_folder(is_ectd=False)
        except LicenseRequiredError as error:
            show_license_required(self, error)
            return
        except (OSError, ET.ParseError, ValueError) as error:
            logger.exception("Unable to open eCTD submission: %s", selected)
            QMessageBox.warning(
                self,
                "Unable to Open Submission",
                "The selected folder could not be loaded as an eCTD submission.\n\n{}".format(
                    error
                ),
            )
            self.statusBar().showMessage("Unable to open submission", 5000)
            return
        dialog = SubmissionParseDialog(
            self, selected, self.display_preferences.enabled("ectd"),
            self._prepare_open_submission_discovery, self._finish_open_submission,
        )
        self._submission_parse_dialog = dialog
        try:
            dialog.start()
            dialog.exec()
            application = dialog.application
            if not dialog.completed:
                dialog.abandoned = True
                dialog.loading_finished.connect(lambda: self._finish_interrupted_submission_parse(dialog))
                logger.warning("Application loading was interrupted while work was still running.")
                return
            if application is None:
                message = dialog.error or "Application loading failed."
                QMessageBox.warning(
                    self, "Unable to Open Submission",
                    "The selected folder could not be loaded as an eCTD submission.\n\n{}".format(message),
                )
                self.statusBar().showMessage("Unable to open submission", 5000)
                return
        finally:
            if dialog.completed:
                self._submission_parse_dialog = None
                dialog.deleteLater()

    def _prepare_open_submission_discovery(self, application: SubmissionModel) -> Optional[UnindexedScanTask]:
        if (not self.display_preferences.enabled("ectd") or not application.sequences
                or self._application_key(application) in self._loaded_applications):
            return None
        linked_files = tuple(self.non_ectd_folders.files(application.folder_path))
        excluded_roots = tuple(self._configured_content_roots(application))
        indexed_paths: List[Path] = []
        pending = [node for sequence in application.sequences for node in sequence.nodes]
        while pending:
            node = pending.pop()
            if isinstance(node, SectionNode):
                pending.extend(node.children)
            elif node.document_path is not None:
                indexed_paths.append(node.document_path)
        return UnindexedScanTask(
            application.folder_path, tuple(sequence.folder_path for sequence in application.sequences),
            tuple(indexed_paths), linked_files, excluded_roots,
        )

    def _finish_open_submission(
        self, application: SubmissionModel, scan: Optional[UnindexedScanResult],
    ) -> Optional[Generator[object, None, None]]:
        if scan is None:
            return self._load_library_application(application, incremental=True)
        return self._load_library_application(application, precomputed_scan=scan, incremental=True)

    def _finish_interrupted_submission_parse(self, dialog: SubmissionParseDialog) -> None:
        if self._submission_parse_dialog is dialog:
            self._submission_parse_dialog = None
        dialog.cancel_pdf_inspection()
        dialog.deleteLater()

    def _navigate_back(self) -> None:
        pane = self._active_document_pane
        if isinstance(pane, DocumentViewerPane):
            pane.pdf_view.pageNavigator().back()

    def _navigate_forward(self) -> None:
        pane = self._active_document_pane
        if isinstance(pane, DocumentViewerPane):
            pane.pdf_view.pageNavigator().forward()

    def _focus_search(self) -> None:
        pane = self._active_document_pane
        if isinstance(pane, DocumentViewerPane):
            self.search_results_dock.show()
            self.search_results_dock.raise_()
            self.dock_search_scope.setCurrentText("Current Document")
            if self.isMinimized():
                self.showNormal()
            self.raise_()
            self.activateWindow()
            self.dock_search_field.setFocus()
            self.dock_search_field.selectAll()

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About URV",
            "Universal Regulatory Viewer (URV)\nVersion Beta {}\n\n"
            "Copyright © 2026 Michael Matthews\n\n"
            "Third-party software notices available in the release package.".format(URV_VERSION),
        )

    def _show_third_party_software(self) -> None:
        QMessageBox.information(
            self,
            "Third-Party Software",
            "URV uses third-party open-source and commercial software components.\n\n"
            "See the ThirdPartyLicenses folder or bundled notice materials for license and attribution information.\n\n"
            "Component inventory:\n\n"
            "- Python\n"
            "- PyInstaller\n"
            "- PySide6 / Qt / shiboken6\n"
            "- OpenSSL\n"
            "- SQLite\n"
            "- pypdfium2 / PDFium\n"
            "- pypdf\n"
            "- cryptography\n"
            "- cffi\n"
            "- pycparser\n"
            "- openpyxl\n"
            "- et_xmlfile\n"
            "- defusedxml\n"
            "- olefile\n"
            "- mtdxpdf",
            QMessageBox.StandardButton.Close,
        )

    def _update_status_bar(self) -> None:
        if not hasattr(self, "sequence_status"):
            return
        self.edit_application_information_action.setEnabled(self.application is not None)
        pane = self._active_document_pane
        document_path = (
            pane.document_path if isinstance(pane, DocumentViewerPane) else None
        )
        remote_document = (
            pane.remote_dms_document
            if isinstance(pane, DocumentViewerPane) else None
        )
        sequence_number: Optional[str] = None
        if remote_document is None and document_path is not None:
            sequence_number = self._sequence_number_for_path(document_path)
        if remote_document is None and sequence_number is None:
            current_item = self.tree.currentItem()
            if current_item is not None:
                payload = current_item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, SubmissionSequence):
                    sequence_number = payload.number
                elif isinstance(payload, SubmissionNodeSelection):
                    sequence_number = payload.sequence_number
        current_item = self.tree.currentItem()
        application = self._application_for_path(document_path)
        if application is None and remote_document is None:
            application = self._application_for_tree_item(current_item)
        if application is None and remote_document is None:
            application = self.application
        application_name = (
            application.product_id
            if application is not None
            else "--"
        )
        self.application_status.setText(
            "Product ID: {}".format(application_name)
        )
        self.application_status.setToolTip(
            str(application.folder_path) if application is not None else ""
        )

        self.sequence_status.setText(
            "Sequence: {}".format(sequence_number or "--")
        )
        document_name = (
            remote_document.name if remote_document is not None else
            pane.document_source.name
            if isinstance(pane, DocumentViewerPane) and pane.document_source is not None
            else "--"
        )
        self.document_status.setText("Document: {}".format(document_name))
        if remote_document is not None:
            identity = remote_document.identity
            self.document_status.setToolTip(
                "{} / {} / {} / {}".format(
                    identity.source_system, identity.repository_id,
                    identity.document_id, identity.version_id or "version not supplied",
                )
            )
        else:
            self.document_status.setToolTip(
                str(document_path) if document_path is not None else ""
            )
        self.statusBar().showMessage("Ready")
        page_text = "--"
        if (
            isinstance(pane, DocumentViewerPane)
            and pane.pdf_document.status() == QPdfDocument.Status.Ready
        ):
            current_page = pane.pdf_view.pageNavigator().currentPage()
            if current_page >= 0:
                page_text = "{}/{}".format(
                    current_page + 1, pane.pdf_document.pageCount()
                )
        self.page_status.setText("Page: {}".format(page_text))
        self.back_action.setEnabled(
            isinstance(pane, DocumentViewerPane)
            and pane.pdf_view.pageNavigator().backAvailable()
        )
        self.forward_action.setEnabled(
            isinstance(pane, DocumentViewerPane)
            and pane.pdf_view.pageNavigator().forwardAvailable()
        )

    def _on_document_view_state_changed(
        self, pane: DocumentViewerPane
    ) -> None:
        if pane is self._active_document_pane:
            application = self._application_for_pane(pane)
            if application is not None:
                self._activate_application_context(application)
                self._sync_document_tree_selection(pane)
        self._schedule_document_index(pane)
        if pane is self._active_document_pane:
            self._sync_dock_search(pane)
            self._update_status_bar()

    def _on_document_tab_changed(self) -> None:
        pane = self.document_tabs.currentWidget()
        self._set_active_document_pane(
            pane if isinstance(pane, DocumentViewerPane) else None
        )

    def _on_document_focus_changed(
        self, _previous: Optional[QWidget], current: Optional[QWidget]
    ) -> None:
        while current is not None:
            if isinstance(current, DocumentViewerPane):
                if (
                    current in self._separate_document_windows
                    or current is self.document_tabs.currentWidget()
                ):
                    self._set_active_document_pane(current)
                return
            if current is self.document_tabs:
                pane = self.document_tabs.currentWidget()
                if isinstance(pane, DocumentViewerPane):
                    self._set_active_document_pane(pane)
                return
            current = current.parentWidget()

    def _set_active_document_pane(
        self, pane: Optional[DocumentViewerPane]
    ) -> None:
        if isinstance(pane, DocumentViewerPane):
            pane._refresh_document_availability()
        if pane is self._active_document_pane:
            return
        self._active_document_pane = pane
        if isinstance(pane, DocumentViewerPane):
            pane.activate_bookmarks()
        self._sync_dock_search(pane)
        if isinstance(pane, DocumentViewerPane):
            application = self._application_for_pane(pane)
            if application is not None:
                self._activate_application_context(application)
                self._sync_document_tree_selection(pane)
            self._schedule_document_index(pane)
            if not self._preserve_search_results_on_tab_change:
                self._start_search(
                    pane,
                    pane.search_scope_text,
                    pane.search_query,
                )
        self._update_status_bar()
        if hasattr(self, "leafy"):
            self._queue_leafy_context()

    def _activate_application_context(
        self, application: SubmissionModel
    ) -> None:
        self.application = application
        self.setWindowTitle(
            "URV - {}".format(
                self._product_display_name(application)
            )
        )
        state = self._loaded_applications.get(
            self._application_key(application)
        )
        application_item = state.tree_item if state is not None else None
        if (
            application_item is not None
            and self._application_for_tree_item(self.tree.currentItem())
            is not application
        ):
            self._preserve_application_selection = True
            try:
                self.tree.setCurrentItem(application_item)
            finally:
                self._preserve_application_selection = False

    def _save_search_scope(self, scope: str) -> None:
        self._saved_search_scope = scope
        if not self.preference_settings.set_values({"search/scope": scope}):
            logger.error("Unable to save search scope.")

    def _schedule_document_index(self, pane: DocumentViewerPane) -> None:
        path = pane.document_path
        if self._changing_display or (path is not None and not self._path_display_enabled(path)):
            return
        if path is None or path.suffix.casefold() not in {
            ".pdf",
            ".xml",
            ".txt",
            ".csv",
            ".json",
            ".html",
            ".htm",
            ".xsl",
            ".xsd",
            ".dtd",
        }:
            return
        key = self._document_key(path)
        if key in self._text_cache or key in self._document_indexing:
            return
        if path.suffix.casefold() == ".pdf" and (
            pane.pdf_document.status() != QPdfDocument.Status.Ready
            and pane._dynamic_pdf is None
        ):
            return
        self._document_indexing.add(key)
        candidate = self._search_document_details(path)
        self._launch_search_task(
            "index",
            "",
            [candidate],
        )

    def _search_document_details(self, path: Path) -> SearchCandidate:
        active_application = self._application_for_path(path)
        if active_application is not None:
            for candidate in self._search_event_candidates(active_application):
                if self._document_key(candidate.document_path) == self._document_key(path):
                    return candidate
        for state in self._loaded_applications.values():
            application = state.model
            for candidate in _submission_search_documents(application):
                if self._document_key(candidate.document_path) == self._document_key(path):
                    return candidate
        application = self._application_for_path(path)
        sequence_number = self._sequence_number_for_path(path) or "--"
        return SearchCandidate(
            application_title=(
                application.product_id
                if application is not None
                else "Unassigned Application"
            ),
            application_path=(
                application.folder_path
                if application is not None
                else path.parent
            ),
            sequence_number=sequence_number,
            sequence_title=(
                "Sequence {}".format(sequence_number)
                if sequence_number != "--"
                else "Unassigned Sequence"
            ),
            document_title=path.name,
            document_path=path,
        )

    def _search_event_candidates(
        self, application: SubmissionModel, sequence_number: Optional[str] = None,
    ) -> List[SearchCandidate]:
        state = self._loaded_applications.get(self._application_key(application))
        if state is None or state.tree_item is None:
            return []
        roots = [folder.resolve() for _, _, folder in self._enabled_content_folders(application)]
        files = {
            path for path in self.non_ectd_folders.files(application.folder_path)
            if self._path_display_enabled(path)
        } if (self.display_preferences.enabled("non_ectd") or self.display_preferences.enabled("estar")) else set()
        unindexed = {
            local_path(path) for paths in state.unindexed_content.values() for path in paths
        } if self.display_preferences.enabled("ectd") else set()
        if not roots and not files and not unindexed:
            return []
        candidates: List[SearchCandidate] = []
        pending = [state.tree_item]
        while pending:
            item = pending.pop()
            pending.extend(item.child(index) for index in range(item.childCount()))
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if not isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                continue
            if isinstance(payload, LifecycleTreeItem) and payload.sequence is not None:
                continue
            event = payload.event
            if (isinstance(payload, NonEctdFolder)
                    and (event.source_document.resolve() in roots
                         or event.source_document.resolve() in state.unindexed_content)):
                continue
            if (event.source_document.resolve() not in files
                    and event.source_document.resolve() not in unindexed
                    and not any(event.source_document.resolve().is_relative_to(root) for root in roots)):
                continue
            if sequence_number is not None and not re.search(
                r"(?<!\d){}(?!\d)".format(re.escape(sequence_number)),
                event.associated_sequence or "",
            ):
                continue
            associated = [
                sequence.number for sequence in application.sequences
                if re.search(r"(?<!\d){}(?!\d)".format(re.escape(sequence.number)),
                             event.associated_sequence or "")
            ]
            result_sequence = sequence_number or (associated[0] if len(associated) == 1 else None)
            path = event.source_document
            metadata = "\n".join(filter(None, (
                event.event_title, event.event_type, event.source_type, event.author,
                event.description, event.associated_sequence, event.user_notes,
                event.application_id,
                *(candidate.identifier for candidate in event.application_id_evidence.candidates),
                *(event.estar.application_id_texts if event.estar is not None else ()),
                format_display_date(event.event_date) if event.event_date else "",
                event.event_date.isoformat() if event.event_date else "",
            )))
            candidates.append(SearchCandidate(
                application.product_id,
                application.folder_path, result_sequence or "__correspondence__",
                "Sequence {}".format(result_sequence) if result_sequence else "Non-eCTD Records",
                event.event_title or path.name, path,
                ("ICSR XML" if event.source_type == "ICSR" else
                 "Structured Product Labeling" if event.record_format == "SPL Document" else event.record_format),
                str(path), metadata, path.is_dir() or event.estar is not None
                or path.suffix.casefold() not in EXTRACTABLE_SUFFIXES,
                event.event_date, event.date_source, event.application_id,
            ))
        return candidates

    def _selected_search_sequence(
        self, pane: DocumentViewerPane,
    ) -> Tuple[Optional[SubmissionModel], Optional[str]]:
        if not self.display_preferences.enabled("ectd"):
            return None, None
        current = self.tree.currentItem()
        selected_application = self._application_for_tree_item(current)
        payload = current.data(0, Qt.ItemDataRole.UserRole) if current is not None else None
        if selected_application is not None:
            if isinstance(payload, SubmissionSequence):
                return selected_application, payload.number
            if isinstance(payload, SubmissionNodeSelection):
                return selected_application, payload.sequence_number
            if isinstance(payload, LifecycleTreeItem):
                matching = [
                    sequence.number for sequence in selected_application.sequences
                    if re.search(r"(?<!\d){}(?!\d)".format(re.escape(sequence.number)),
                                 payload.event.associated_sequence or "")
                ]
                if len(matching) == 1:
                    return selected_application, matching[0]
        application = self._application_for_pane(pane) or selected_application or self.application
        if application is None:
            return None, None
        state = self._loaded_applications.get(self._application_key(application))
        if state is not None and state.last_sequence_number is not None:
            return application, state.last_sequence_number
        if pane.document_path is not None:
            return application, self._sequence_number_for_path(pane.document_path)
        return application, None

    def _sequence_number_for_path(self, path: Path) -> Optional[str]:
        application = self._application_for_path(path)
        if application is None:
            return None
        try:
            relative_path = path.resolve().relative_to(
                application.folder_path.resolve()
            )
        except ValueError:
            return None
        if relative_path.parts and relative_path.parts[0].isdecimal():
            return relative_path.parts[0]
        return None

    def _current_pdf_search_hits(
        self, pane: DocumentViewerPane
    ) -> List[SearchHit]:
        contained = (pane.document_source if pane.document_source is not None
                     and not isinstance(pane.document_source, DiskFileSource) else None)
        path = contained.origin_path if contained is not None else pane.document_path
        if path is None or not self._path_display_enabled(path):
            return []
        candidate = self._search_document_details(path)
        hits: List[SearchHit] = []
        for row in range(pane.search_model.rowCount(QModelIndex())):
            model_index = pane.search_model.index(row, 0)
            page = pane.search_model.data(
                model_index, QPdfSearchModel.Role.Page.value
            )
            ordinal = pane.search_model.data(
                model_index, QPdfSearchModel.Role.IndexOnPage.value
            )
            before = pane.search_model.data(
                model_index, QPdfSearchModel.Role.ContextBefore.value
            )
            after = pane.search_model.data(
                model_index, QPdfSearchModel.Role.ContextAfter.value
            )
            location_data = pane.search_model.data(
                model_index, QPdfSearchModel.Role.Location.value
            )
            location = (
                (float(location_data.x()), float(location_data.y()))
                if isinstance(location_data, QPointF)
                else None
            )
            snippet = "{}{}{}".format(
                before or "", self._active_search_query, after or ""
            )
            hits.append(
                SearchHit(
                    sequence_number=candidate.sequence_number,
                    sequence_title=candidate.sequence_title,
                    document_title=contained.name if contained is not None else candidate.document_title,
                    document_path=path,
                    page_number=int(page) + 1 if page is not None else 1,
                    snippet=" ".join(snippet.split()),
                    match_index=int(ordinal) if ordinal is not None else row,
                    location=location,
                    application_title=candidate.application_title,
                    application_path=candidate.application_path,
                    content_source=contained,
                )
            )
        return [hit for hit in hits if not self._search_hit_hidden(hit)]

    def _on_current_pdf_search_changed(
        self, pane: DocumentViewerPane
    ) -> None:
        if (
            pane is not self._active_document_pane
            or pane.search_scope_text != "Current Document"
            or pane.document_source is None
            or pane._dynamic_pdf is not None
            or pane.viewer_stack.currentWidget() is not pane.pdf_view
            or not pane.search_query.strip()
        ):
            return
        self._active_search_query = pane.search_query
        self._search_hits = self._current_pdf_search_hits(pane)
        self._active_search_mode = "Current Document"
        self._active_search_hit_index = -1
        self._render_search_results(self._search_hits, self._active_search_mode)
        self._sync_dock_search(pane)
        if (pane.search_model.status() == QPdfSearchModel.Status.Finished
                and pane.search_model.searchString() == pane.search_query):
            self._finish_metric_search(self._search_generation, len(self._search_hits))

    def _finish_metric_search(self, generation: int, count: int) -> None:
        if self._metric_search is None or self._metric_search[0] != generation:
            return
        _, started, epoch = self._metric_search
        self._metric_search = None
        metrics_manager.record_search(epoch, (time.perf_counter() - started) * 1000, count)

    def _start_search(
        self, pane_object: object, scope: str, query: str
    ) -> None:
        started = time.perf_counter()
        if isinstance(pane_object, DocumentViewerPane):
            if pane_object._metric_search_started is not None:
                started = pane_object._metric_search_started
            pane_object._metric_search_started = None
        if self._changing_display:
            return
        if self._preserve_search_results_on_tab_change and not query.strip():
            return
        if not isinstance(pane_object, DocumentViewerPane):
            return
        pane = pane_object
        if pane.document_path is not None and not self._path_display_enabled(pane.document_path):
            return
        self._active_search_query = query
        self._active_search_mode = scope
        self._active_search_hit_index = -1
        self._search_generation += 1
        search_generation = self._search_generation
        self._metric_search = None
        if query.strip():
            self._metric_search = (search_generation, started, metrics_manager.begin_search())
            if self._metrics_dialog is not None:
                self._metrics_dialog.values["query"].setText(query)
        self._search_debounce.stop()
        self._pending_search = None
        self._cancel_application_search()
        self._search_render_timer.stop()
        self._search_render_iterator = None
        self._search_hits = []
        self._sync_dock_search(pane)
        if scope not in {"Current Sequence", "Current Application", "All Loaded Applications"}:
            self.search_progress.hide()
        if not query.strip():
            self._search_hits = []
            self.search_progress.hide()
            self._render_search_results([], scope)
            self.search_summary.clear()
            return
        if (
            scope == "Current Document"
            and pane.document_source is not None
            and pane._dynamic_pdf is None
            and pane.viewer_stack.currentWidget() is pane.pdf_view
        ):
            self.search_progress.hide()
            self._on_current_pdf_search_changed(pane)
            return

        if (scope == "Current Document" and pane.document_source is not None
                and not isinstance(pane.document_source, DiskFileSource)):
            source = pane.document_source
            form = pane.extracted_form_viewer.form
            if form is None and pane.viewer_stack.currentWidget() is not pane.text_preview:
                self.search_summary.setText("Search is not available for this contained record.")
                return
            candidate = self._search_document_details(source.origin_path)
            text = form.search_text() if form is not None else pane.text_preview.toPlainText()
            hits = []
            for index, match in enumerate(re.finditer(re.escape(query), text, re.IGNORECASE)):
                if index >= 10_000:
                    self.statusBar().showMessage("Search results are limited to 10,000 matches.", 8000)
                    break
                hits.append(SearchHit(
                    candidate.sequence_number, candidate.sequence_title, source.name,
                    source.origin_path, 0 if form is not None else 1, " ".join(text[max(0, match.start() - 60):match.end() + 60].split()),
                    index, application_title=candidate.application_title,
                    application_path=candidate.application_path, content_source=source,
                    match_source="extracted_form" if form is not None else "content",
                ))
            self.search_progress.hide()
            self._search_hits = hits
            self._render_search_results(hits, scope)
            self._sync_dock_search(pane)
            self._finish_metric_search(search_generation, len(hits))
            return

        if scope in {"Current Sequence", "Current Application", "All Loaded Applications"}:
            sequence_application = None
            sequence_number = None
            if scope == "Current Sequence":
                sequence_application, sequence_number = self._selected_search_sequence(pane)
                if sequence_application is None or sequence_number is None:
                    self._search_hits = []
                    self.search_results.clear()
                    self.search_progress.hide()
                    self.search_summary.setText("Select an eCTD sequence to search.")
                    return
            self._search_hits = []
            self.search_results.clear()
            self.search_progress.setRange(0, 0)
            self.search_progress.show()
            self.search_summary.setText("Waiting to search...")
            self._pending_search = (
                pane, scope, query, search_generation,
                self._application_key(sequence_application) if sequence_application else None,
                sequence_number,
            )
            self._search_debounce.start()
            return

        candidates: List[SearchCandidate] = []
        document_path = pane.document_path
        if scope == "Current Document":
            if document_path is not None:
                candidates = [self._search_document_details(document_path)]
        self.search_progress.hide()
        self.search_summary.setText("Searching...")
        self._search_hits = []
        self.search_results.clear()
        self._launch_search_task(
            scope, query, candidates, search_generation=search_generation
        )

    def _start_pending_application_search(self) -> None:
        pending = self._pending_search
        self._pending_search = None
        if pending is None:
            return
        pane, scope, query, generation, sequence_application_key, sequence_number = pending
        if generation != self._search_generation:
            return
        application = self._application_for_pane(pane)
        if application is None:
            application = self._application_for_tree_item(self.tree.currentItem()) or self.application
        if scope == "Current Sequence":
            state = self._loaded_applications.get(sequence_application_key or "")
            applications = [state.model] if state is not None else []
        elif scope == "Current Application":
            applications = [application] if application is not None else []
            if application is not None and application.workspace_product:
                product_state = self._loaded_applications.get(self._application_key(application))
                if product_state is not None:
                    applications.extend(self._loaded_applications[key].model
                                        for key in product_state.ectd_children
                                        if key in self._loaded_applications)
        else:
            applications = [state.model for state in self._loaded_applications.values()]
        candidates = []
        correspondence = []
        sequence_roots = []
        for app in applications:
            numbers = {sequence_number} if scope == "Current Sequence" and sequence_number else None
            submission_candidates = (
                _submission_search_documents(app, numbers)
                if self.display_preferences.enabled("ectd") else []
            )
            submission_candidates = [
                candidate for candidate in submission_candidates
                if self._path_display_enabled(candidate.document_path)
            ]
            candidates.extend(submission_candidates)
            by_path = {}
            for index in range(len(candidates) - len(submission_candidates), len(candidates)):
                candidate = candidates[index]
                by_path.setdefault(self._document_key(candidate.document_path), []).append(index)
            for event_candidate in self._search_event_candidates(app, sequence_number if numbers else None):
                indexes = by_path.get(self._document_key(event_candidate.document_path), [])
                match = next(
                    (index for index in indexes
                     if candidates[index].sequence_number == event_candidate.sequence_number),
                    indexes[0] if indexes and event_candidate.sequence_number == "__correspondence__" else None,
                )
                if match is None:
                    by_path.setdefault(self._document_key(event_candidate.document_path), []).append(len(candidates))
                    candidates.append(event_candidate)
                else:
                    existing = candidates[match]
                    candidates[match] = replace(
                        existing,
                        metadata_text="\n".join(filter(None, (existing.metadata_text, event_candidate.metadata_text))),
                        record_type=event_candidate.record_type or existing.record_type,
                    )
            for sequence in app.sequences if self.display_preferences.enabled("ectd") else []:
                if numbers is not None and sequence.number not in numbers:
                    continue
                sequence_roots.append({
                    "path": str(sequence.folder_path), "number": sequence.number,
                    "excluded_roots": [str(path) for path in self._configured_content_roots(app)],
                    "application_path": str(app.folder_path),
                    "application_title": app.product_id,
                })
                event = self._sequence_lifecycle_event(app.folder_path, sequence)
                metadata = "\n".join(filter(None, (
                    event.event_title, event.author, event.description, event.user_notes,
                    event.associated_sequence,
                    format_display_date(event.event_date) if event.event_date else "",
                    event.event_date.isoformat() if event.event_date else "",
                    event.application_id, *_sequence_application_numbers(sequence),
                )))
                candidates.append(SearchCandidate(
                    app.product_id, app.folder_path,
                    sequence.number, "Sequence {}".format(sequence.number),
                    event.event_title, sequence.folder_path,
                    "eCTD Sequence", str(sequence.folder_path), metadata, True,
                ))
            if scope != "Current Sequence":
                for area, _, folder in self._enabled_content_folders(app):
                    if area == "estar":
                        continue
                    correspondence.append({
                        "path": str(folder),
                        "record_type": "Non-eCTD",
                        "excluded_roots": [
                            str(path) for path in self._excluded_content_roots(app, folder)
                        ],
                        "application_path": str(app.folder_path),
                        "application_title": app.product_id,
                    })
        request = {
            "generation": generation, "mode": scope, "query": query,
            "candidates": [
                {
                    "application_title": item.application_title,
                    "application_path": str(item.application_path),
                    "sequence_number": item.sequence_number,
                    "sequence_title": item.sequence_title,
                    "document_title": item.document_title,
                    "document_path": str(item.document_path),
                    "record_type": item.record_type,
                    "location_label": item.location_label,
                    "metadata_text": item.metadata_text,
                    "metadata_only": item.metadata_only,
                }
                for item in candidates
            ],
            "correspondence": correspondence,
            "sequence_roots": sequence_roots,
            "study_applications": [
                {**snapshot_application(app), "hidden_studies": [
                    record.key for record in self.hidden_records.for_application(app.folder_path)
                    if record.kind == "study"
                ]} for app in applications
                if self.display_preferences.enabled("ectd")
            ],
            "study_sequence_number": sequence_number if scope == "Current Sequence" else None,
        }
        process = QProcess(self)
        _limit_worker_lifetime(process)
        self._application_search_process = process
        self._application_search_buffer = b""
        self._application_search_completed = False
        self._application_search_hits = []
        process.readyReadStandardOutput.connect(lambda: self._read_application_search(process, generation, scope))
        process.finished.connect(lambda code, status: self._application_search_finished(process, generation, code, status))
        process.errorOccurred.connect(lambda error: self._application_search_error(process, generation, error))
        executable = sys.executable
        args = ["--search-worker"] if getattr(sys, "frozen", False) else [str(Path(__file__).resolve()), "--search-worker"]
        self.search_summary.setText("Searching documents and records...")
        process.start(executable, args)
        if process is self._application_search_process:
            process.write(json.dumps(request, ensure_ascii=True).encode("utf-8"))
            process.closeWriteChannel()

    def _cancel_application_search(self) -> None:
        process = self._application_search_process
        self._application_search_process = None
        if process is not None:
            process.readyReadStandardOutput.disconnect()
            process.finished.disconnect()
            process.errorOccurred.disconnect()
            if process.state() != QProcess.ProcessState.NotRunning:
                process.finished.connect(process.deleteLater)
                process.kill()
            else:
                process.deleteLater()

    def _read_application_search(self, process: QProcess, generation: int, mode: str) -> None:
        if process is not self._application_search_process:
            process.readAllStandardOutput()
            return
        self._application_search_buffer += bytes(process.readAllStandardOutput())
        while b"\n" in self._application_search_buffer:
            line, self._application_search_buffer = self._application_search_buffer.split(b"\n", 1)
            try:
                message = json.loads(line.decode("utf-8"))
                if message["type"] == "progress":
                    self._on_search_progress(generation, message["completed"], message["total"])
                elif message["type"] == "hits":
                    hits = [
                        SearchHit(**{
                            **row, "document_path": Path(row["document_path"]),
                            "application_path": Path(row["application_path"]) if row["application_path"] else None,
                            "location": tuple(row["location"]) if row["location"] else None,
                            "content_source": source_from_data(row["content_source"]) if row.get("content_source") else None,
                        })
                        for row in message["hits"]
                    ]
                    self._application_search_hits.extend(hits)
                elif message["type"] == "completed":
                    self._application_search_completed = True
                    self._on_search_completed(
                        generation, mode, self._application_search_hits, {}, message["errors"]
                    )
                else:
                    raise ValueError("Unexpected search worker message.")
            except (ValueError, KeyError, TypeError) as error:
                logger.exception("Invalid search worker response")
                self._application_search_completed = True
                self.search_progress.hide()
                self.search_summary.setText("Search failed: invalid worker response.")
                self.statusBar().showMessage(str(error), 8000)
                process.kill()
                return

    def _application_search_error(self, process: QProcess, generation: int, error: QProcess.ProcessError) -> None:
        if process is self._application_search_process and generation == self._search_generation:
            logger.error("Application search process error: %s (%s)", error, process.errorString())
            self.search_progress.hide()
            self.search_summary.setText(
                "Search failed: {}. Check application-control policy and access to the URV executable.".format(
                    process.errorString())
            )
            if error == QProcess.ProcessError.FailedToStart:
                self._application_search_process = None
                process.deleteLater()

    def _application_search_finished(
        self, process: QProcess, generation: int, exit_code: int, _status: QProcess.ExitStatus
    ) -> None:
        if process is self._application_search_process:
            self._read_application_search(process, generation, self._active_search_mode)
            if not self._application_search_completed:
                details = bytes(process.readAllStandardError()).decode("utf-8", errors="replace").strip()
                if process.property("urv_timed_out"):
                    details = "the search exceeded its 120-second limit"
                logger.error("Application search worker exited %s: %s", exit_code, details)
                self.search_progress.hide()
                self.search_summary.setText(
                    "Search failed: {}. Check application-control policy, temporary-folder access "
                    "and available resources.".format(details or "worker exited unexpectedly (code {})".format(exit_code))
                )
            self._application_search_process = None
        process.deleteLater()

    def _launch_search_task(
        self,
        mode: str,
        query: str,
        candidates: List[SearchCandidate],
        search_generation: Optional[int] = None,
    ) -> None:
        candidates = [
            candidate for candidate in candidates if self._path_display_enabled(candidate.document_path)
        ]
        if search_generation is None:
            self._search_generation += 1
            search_generation = self._search_generation
        generation = search_generation
        task = SearchTask(
            generation,
            mode,
            query,
            candidates,
            dict(self._text_cache),
            pdf_backend="pdfium",
        )
        task.signals.progress.connect(self._on_search_progress)
        task.signals.completed.connect(self._on_search_completed)
        self._search_tasks[generation] = task
        self._search_pool.start(task)

    def _on_search_progress(
        self, generation: int, completed: int, total: int
    ) -> None:
        if (
            generation != self._search_generation
            or self._active_search_mode
            not in {"Current Sequence", "Current Application", "All Loaded Applications"}
        ):
            return
        self.search_progress.setRange(0, max(1, total))
        self.search_progress.setValue(completed)
        self.search_summary.setText(
            "Searching document {} of {}...".format(completed, total)
        )

    def _on_search_completed(
        self,
        generation: int,
        mode: str,
        hits_object: object,
        cache_updates_object: object,
        errors_object: object,
    ) -> None:
        task = self._search_tasks.pop(generation, None)
        if generation in self._discarded_search_generations:
            self._discarded_search_generations.discard(generation)
            return
        if isinstance(cache_updates_object, dict):
            self._text_cache.update({
                path: value for path, value in cache_updates_object.items()
                if self._path_display_enabled(Path(path))
            })
        errors = (
            errors_object if isinstance(errors_object, list) else []
        )
        if mode == "index":
            if task is not None:
                for candidate in task.candidates:
                    self._document_indexing.discard(
                        self._document_key(candidate.document_path)
                    )
            if errors:
                for path, error in errors:
                    logger.warning("Document indexing failed for %s: %s", path, error)
                    self.statusBar().showMessage(
                        "Unable to index {}: {}".format(Path(path).name, error),
                        8000,
                    )
            return
        if generation != self._search_generation:
            for path, error in errors:
                logger.warning(
                    "Stale search failed for %s: %s", path, error
                )
            return
        hits = ([hit for hit in hits_object if not self._search_hit_hidden(hit)]
                if isinstance(hits_object, list) else [])
        self._finish_metric_search(generation, len(hits))
        self._search_hits = hits
        self._sync_dock_search(self._active_document_pane)
        self.search_progress.hide()
        self._render_search_results(hits, mode, errors)

    def _render_search_results(
        self,
        hits: List[SearchHit],
        mode: str,
        errors: Optional[List[Tuple[str, str]]] = None,
    ) -> None:
        self._search_render_timer.stop()
        self._search_render_iterator = None
        self.search_results.clear()
        grouped: Dict[
            str, Dict[str, Dict[str, List[SearchHit]]]
        ] = {}
        for hit in hits:
            application_key = str(
                hit.application_path or hit.document_path.parent
            ).casefold()
            grouped.setdefault(application_key, {}).setdefault(
                hit.sequence_number, {}
            ).setdefault(str(hit.content_source.identity) if hit.content_source is not None
                         else str(hit.document_path), []).append(hit)

        def append_hits(parent: QTreeWidgetItem, matches: List[SearchHit]):
            for index, hit in enumerate(matches, start=1):
                item = QTreeWidgetItem(
                    [
                        "{} (match {})".format(hit.document_title, index),
                        hit.record_type or record_format(
                            Path(hit.content_source.name) if hit.content_source is not None else hit.document_path),
                        hit.location_label or str(hit.document_path),
                        hit.sequence_number if not hit.sequence_number.startswith("__") else "",
                        str(hit.page_number) if (Path(hit.content_source.name) if hit.content_source is not None
                                                 else hit.document_path).suffix.casefold() == ".pdf" and hit.page_number else "",
                        hit.snippet,
                    ]
                )
                item.setData(0, Qt.ItemDataRole.UserRole, hit)
                parent.addChild(item)
                yield None

        def append_sequence_results(
            parent: Optional[QTreeWidgetItem],
            sequences: Dict[str, Dict[str, List[SearchHit]]],
            expand_documents: bool,
        ):
            for sequence_number, documents in sequences.items():
                count = sum(len(items) for items in documents.values())
                sequence_title = next(
                    (items[0].sequence_title for items in documents.values()),
                    "Sequence {}".format(sequence_number),
                )
                sequence_item = QTreeWidgetItem(
                    ["{} ({} matches)".format(sequence_title, count), "", ""]
                )
                if parent is None:
                    self.search_results.addTopLevelItem(sequence_item)
                else:
                    parent.addChild(sequence_item)
                for document_hits in documents.values():
                    first = document_hits[0]
                    document_item = QTreeWidgetItem(
                        [
                            "{} ({} matches)".format(
                                first.document_title, len(document_hits)
                            ),
                            first.record_type or record_format(first.document_path),
                            first.location_label or str(first.document_path),
                            first.sequence_number if not first.sequence_number.startswith("__") else "",
                            "", "",
                        ]
                    )
                    sequence_item.addChild(document_item)
                    yield from append_hits(document_item, document_hits)
                    document_item.setExpanded(expand_documents)
                sequence_item.setExpanded(True)

        def render():
            if mode == "Current Document":
                for sequences in grouped.values():
                    for documents in sequences.values():
                        for document_hits in documents.values():
                            first = document_hits[0]
                            root = QTreeWidgetItem([
                                "{} ({} matches)".format(first.document_title, len(document_hits)),
                                "", "",
                            ])
                            self.search_results.addTopLevelItem(root)
                            yield from append_hits(root, document_hits)
                            root.setExpanded(True)
            elif mode in {"Current Sequence", "Current Application"}:
                for sequences in grouped.values():
                    yield from append_sequence_results(None, sequences, True)
            else:
                for sequences in grouped.values():
                    first_hit = next(
                        hit for sequence_documents in sequences.values()
                        for document_hits in sequence_documents.values() for hit in document_hits
                    )
                    application_count = sum(
                        len(document_hits) for sequence_documents in sequences.values()
                        for document_hits in sequence_documents.values()
                    )
                    application_item = QTreeWidgetItem([
                        "{} ({} matches)".format(first_hit.application_title, application_count),
                        "", "",
                    ])
                    self.search_results.addTopLevelItem(application_item)
                    yield from append_sequence_results(application_item, sequences, False)
                    application_item.setExpanded(True)

        self.search_results.setColumnWidth(0, 250)
        self.search_results.setColumnWidth(1, 110)
        self.search_results.setColumnWidth(2, 220)
        self.search_results.setColumnWidth(3, 80)
        self.search_results.setColumnWidth(4, 55)
        if not hits:
            self.search_summary.setText(
                "No matches found."
                if not errors
                else "No matches; {} document(s) could not be searched.".format(
                    len(errors)
                )
            )
        else:
            total_documents = len(
                {str(hit.document_path) for hit in hits}
            )
            summary = "{} matches in {} document(s).".format(
                len(hits), total_documents
            )
            if errors:
                summary += " {} document(s) could not be searched.".format(
                    len(errors)
                )
            self.search_summary.setText(summary)
        for path, error in errors or []:
            logger.warning("Search failed for %s: %s", path, error)
        self._search_render_summary = self.search_summary.text()
        if hits:
            self._search_render_iterator = iter(render())
            self.search_summary.setText(self._search_render_summary + " Displaying results...")
            self._search_render_timer.start(0)

    def _continue_search_render(self) -> None:
        iterator = self._search_render_iterator
        if iterator is None:
            return
        deadline = time.monotonic() + 0.008
        while time.monotonic() < deadline:
            try:
                next(iterator)
            except StopIteration:
                self._search_render_iterator = None
                self.search_summary.setText(self._search_render_summary)
                return
        self._search_render_timer.start(0)

    def _navigate_to_search_result(
        self, item: QTreeWidgetItem, column: int
    ) -> None:
        if column < 0 or column >= self.search_results.columnCount():
            return
        hit = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(hit, SearchHit):
            try:
                self._active_search_hit_index = self._search_hits.index(hit)
            except ValueError:
                self._active_search_hit_index = -1
            self._open_search_hit(hit)

    def _create_search_result_menu(self, hit: SearchHit) -> QMenu:
        menu = QMenu(self.search_results)
        if hit.record_type == "ICSR XML":
            action = menu.addAction("View Safety Report", lambda: self._open_search_hit(hit))
            menu.setDefaultAction(action)
            menu.addAction("View Raw XML", lambda: self._open_search_hit(hit, raw_icsr=True))
        else:
            menu.addAction("Open", lambda: self._open_search_hit(hit))
        if hit.match_source != "container_name":
            menu.addAction("Open in Separate Window", lambda: self._open_search_hit_separately(hit))
        menu.addAction("Reveal in Navigator", lambda: self._reveal_search_hit(hit))
        if hit.content_source is None:
            menu.addAction(COMBINED_PDF_ACTION_LABEL).triggered.connect(
                lambda: self._create_combined_pdf(self.search_results.selectedItems(), search=True)
            )
        return menu

    def _show_search_result_menu(self, position: QPoint) -> None:
        item = self.search_results.itemAt(position)
        hit = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if item is not None:
            if item.isSelected() and len(self.search_results.selectedItems()) > 1:
                self.search_results.setCurrentItem(item, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
            else:
                self.search_results.setCurrentItem(item)
            if isinstance(hit, SearchHit):
                menu = self._create_search_result_menu(hit)
            else:
                menu = QMenu(self.search_results)
                menu.addAction(COMBINED_PDF_ACTION_LABEL).triggered.connect(
                    lambda: self._create_combined_pdf(self.search_results.selectedItems(), search=True))
            menu.exec(self.search_results.viewport().mapToGlobal(position))

    def _open_search_hit_separately(self, hit: SearchHit) -> None:
        self._open_search_hit(hit)
        key = hit.content_source.identity if hit.content_source is not None else self._document_key(hit.document_path)
        pane = self._document_panes.get(key)
        if pane is not None and pane not in self._separate_document_windows:
            self._toggle_separate_document_window(pane)
        if pane is not None:
            self._activate_document_pane(pane)

    def _reveal_search_hit(self, hit: SearchHit) -> bool:
        state = self._loaded_applications.get(
            str(hit.application_path.resolve()).casefold()
        ) if hit.application_path is not None else None
        if state is None:
            self.statusBar().showMessage("This search result has no loaded application in the navigator.", 8000)
            return False
        if hit.content_source is not None:
            self._request_source_reveal(hit.content_source, state.model)
            return True
        for attempt in range(2):
            sequence_item = None
            matching_item = self._find_document_tree_item(
                hit.document_path, state.model,
                sequence_number=(hit.sequence_number if any(
                    sequence.format_version == "4.0" for sequence in state.model.sequences
                ) else None),
            )
            if matching_item is not None:
                self._select_document_tree_item(
                    matching_item, reveal=True, update_viewer=True
                )
                return True
            pending = [state.tree_item] if state.tree_item is not None else []
            while pending:
                item = pending.pop()
                pending.extend(item.child(index) for index in range(item.childCount()))
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, SubmissionSequence):
                    if payload.number == hit.sequence_number:
                        sequence_item = item
            if attempt == 0 and self.navigator_view_mode.currentText() != "Chronology View":
                self.navigator_view_mode.setCurrentText("Chronology View")
            else:
                break
        if sequence_item is not None:
            filters_before = self.navigator_model.filters
            self._select_document_tree_item(sequence_item, reveal=True, update_viewer=True)
            self.statusBar().showMessage(
                "The file is not listed in the navigator; its sequence is selected."
                + (" Navigator filters cleared to reveal it."
                   if filters_before != self.navigator_model.filters else ""), 8000
            )
            return True
        self.statusBar().showMessage("This result is not present in the navigator.", 8000)
        return False

    def _navigate_search_result(self, direction: int) -> None:
        pane = self._active_document_pane
        if (
            isinstance(pane, DocumentViewerPane)
            and pane.search_scope_text == "Current Document"
            and pane.document_source is not None
            and pane.viewer_stack.currentWidget() is pane.pdf_view
        ):
            if direction > 0:
                pane._next_search_result()
            else:
                pane._previous_search_result()
            return
        if not self._search_hits:
            return
        if self._active_search_hit_index < 0:
            index = 0 if direction > 0 else len(self._search_hits) - 1
        else:
            index = (self._active_search_hit_index + direction) % len(
                self._search_hits
            )
        self._active_search_hit_index = index
        self._open_search_hit(self._search_hits[index])

    def _open_search_hit(self, hit: SearchHit, raw_icsr: bool = False) -> None:
        if self._search_hit_hidden(hit):
            self.statusBar().showMessage(HIDDEN_RECORD_MESSAGE, 8000)
            return
        if not self._path_display_enabled(hit.document_path):
            self.statusBar().showMessage(DISABLED_CONTENT_AREA_MESSAGE, 5000)
            return
        if hit.content_source is not None and hit.match_source == "container_name":
            state = (self._loaded_applications.get(self._document_key(hit.application_path))
                     if hit.application_path is not None else None)
            if state is None:
                self.statusBar().showMessage("This search result has no loaded application.", 8000)
                return
            self._request_source_reveal(hit.content_source, state.model, open_target=True)
            return
        if hit.content_source is None and hit.document_path.suffix.casefold() == ".zip":
            state = (self._loaded_applications.get(self._document_key(hit.application_path))
                     if hit.application_path is not None else None)
            item = self._find_document_tree_item(hit.document_path, state.model) if state is not None else None
            if item is None:
                self.statusBar().showMessage("This archive is not present in the navigator.", 8000)
                return
            self._select_document_tree_item(item, reveal=True, update_viewer=True)
            item.setExpanded(True)
            return
        if hit.content_source is not None:
            self._preserve_search_results_on_tab_change = True
            try:
                self._open_record_source(hit.content_source, hit.document_title)
                pane = self._document_panes.get(hit.content_source.identity)
            finally:
                self._preserve_search_results_on_tab_change = False
            if pane is None:
                return
            pane.set_search_query(self._active_search_query, notify=False)
            pending = pane._active_source_task
            if pending is not None:
                pending.signals.completed.connect(
                    lambda _task, _data, _preview, error:
                    self._open_search_hit(hit) if not error and pane.document_source == hit.content_source else None
                )
                return
            if hit.match_source == "extracted_form":
                pane.show_extracted_form(self._active_search_query, hit.match_index)
                return
            docx_task = pane._active_docx_task
            if docx_task is not None:
                docx_task.signals.completed.connect(
                    lambda *_args: self._open_search_hit(hit)
                    if pane.document_source == hit.content_source else None
                )
                return
            if Path(hit.content_source.name).suffix.casefold() == ".docx" and pane.viewer_stack.currentWidget() is pane.pdf_view:
                if self._active_search_mode == "Current Document":
                    self._select_pdf_search_hit(pane, hit, 0)
                else:
                    self._select_docx_search_hit(pane, hit, 0)
            elif Path(hit.content_source.name).suffix.casefold() == ".pdf":
                self._select_pdf_search_hit(pane, hit, 0)
            else:
                pane.text_preview.moveCursor(QTextCursor.MoveOperation.Start)
                for _ in range(hit.match_index + 1):
                    if not pane.text_preview.find(self._active_search_query):
                        break
            return
        if hit.document_path.is_dir():
            self._reveal_search_hit(hit)
            return
        application = None
        if hit.application_path is not None:
            application = self._loaded_applications.get(
                str(hit.application_path.resolve()).casefold()
            )
            if application is not None:
                self._activate_application_context(application.model)
        key = self._document_key(hit.document_path)
        pane = self._document_panes.get(key)
        self._preserve_search_results_on_tab_change = True
        try:
            if pane is None:
                current = self.document_tabs.currentWidget()
                if (
                    isinstance(current, DocumentViewerPane)
                    and current.document_source is None
                ):
                    pane = current
                else:
                    pane = self._add_document_tab()
                self._document_panes[key] = pane
                if hit.application_path is not None:
                    self._search_pane_context[pane] = (
                        key, str(hit.application_path.resolve()).casefold()
                    )
                self.document_tabs.setTabText(
                    self.document_tabs.indexOf(pane), hit.document_title
                )
                pane.set_study_application(
                    application.model if application is not None else self._application_for_path(hit.document_path)
                )
                pane.set_document(hit.document_path)
                self._schedule_document_index(pane)
            if hit.application_path is not None:
                self._search_pane_context[pane] = (
                    key, str(hit.application_path.resolve()).casefold()
                )
            pane.set_study_application(
                application.model if application is not None else self._application_for_path(hit.document_path)
            )
            self._activate_document_pane(pane)
            if hit.application_path is not None:
                state = self._loaded_applications.get(
                    str(hit.application_path.resolve()).casefold()
                )
                if state is not None:
                    self._activate_application_context(state.model)
        finally:
            self._preserve_search_results_on_tab_change = False
        item = self._find_document_tree_item(
            hit.document_path, self._application_for_pane(pane)
        )
        if item is not None:
            self._select_document_tree_item(item)
        pane.search_scope_text = self._active_search_mode
        pane.set_search_query(self._active_search_query, notify=False)
        self._sync_dock_search(pane)
        if hit.match_source == "extracted_form":
            pane.show_extracted_form(self._active_search_query, hit.match_index)
            return
        docx_task = pane._active_docx_task
        if docx_task is not None:
            docx_task.signals.completed.connect(
                lambda *_args: self._open_search_hit(hit)
                if pane.document_path == hit.document_path else None
            )
            return
        if hit.match_source == "metadata" and hit.document_path.suffix.casefold() in {".pdf", ".docx"}:
            self.statusBar().showMessage("Match is in record metadata.", 8000)
        elif hit.document_path.suffix.casefold() == ".docx" and pane.viewer_stack.currentWidget() is pane.pdf_view:
            if self._active_search_mode == "Current Document":
                self._select_pdf_search_hit(pane, hit, 0)
            else:
                self._select_docx_search_hit(pane, hit, 0)
        elif hit.document_path.suffix.casefold() == ".pdf":
            QTimer.singleShot(
                100,
                lambda: self._select_pdf_search_hit(pane, hit, 0),
            )
        else:
            if pane.viewer_stack.currentWidget() is pane.stf_preview:
                pane.stf_preview.find_match(
                    self._active_search_query, in_source=hit.match_source != "metadata",
                )
            elif pane.viewer_stack.currentWidget() is pane.spl_preview:
                if hit.match_source == "spl_section":
                    pane.spl_preview.find_section(hit.page_number - 1, self._active_search_query, hit.match_index)
                elif hit.match_source == "spl_metadata":
                    pane.spl_preview.tabs.setCurrentWidget(pane.spl_preview.labeling_page)
                    pane.spl_preview.summary_tabs.setCurrentIndex(0)
                    self.statusBar().showMessage("Match is in SPL summary metadata.", 8000)
            elif hit.document_path.name.casefold() == "define.xml":
                pane.find_define_source(self._active_search_query)
            elif pane.viewer_stack.currentWidget() is pane.icsr_tabs:
                pane.find_icsr_match(
                    self._active_search_query, hit.match_index, report=not raw_icsr
                )
                if hit.match_source == "metadata":
                    self.statusBar().showMessage(
                        "Match is in report or record metadata.", 8000
                    )
            else:
                pane.text_preview.moveCursor(QTextCursor.MoveOperation.Start)
                found = False
                for _ in range(hit.match_index + 1):
                    found = pane.text_preview.find(self._active_search_query)
                    if not found:
                        break
                if not found and hit.match_source == "metadata":
                    self.statusBar().showMessage("Match is in record metadata.", 8000)

    def _select_docx_search_hit(self, pane: DocumentViewerPane, hit: SearchHit, attempt: int) -> None:
        if (pane.document_source is None
                or (hit.content_source is not None and pane.document_source != hit.content_source)
                or (hit.content_source is None and pane.document_path != hit.document_path)):
            return
        if hit.match_index < pane.search_model.rowCount(QModelIndex()):
            pane.pdf_view.setCurrentSearchResultIndex(hit.match_index)
        elif attempt < 30:
            QTimer.singleShot(100, lambda: self._select_docx_search_hit(pane, hit, attempt + 1))
        else:
            self.statusBar().showMessage("The match was not found in the rendered preview.", 8000)

    def _select_pdf_search_hit(
        self, pane: DocumentViewerPane, hit: SearchHit, attempt: int
    ) -> None:
        if hit.content_source is not None:
            if pane.document_source != hit.content_source:
                return
        elif (pane.document_path is None or self._document_key(pane.document_path)
              != self._document_key(hit.document_path)):
            return
        fallback_row: Optional[int] = None
        for row in range(pane.search_model.rowCount(QModelIndex())):
            model_index = pane.search_model.index(row, 0)
            page = pane.search_model.data(
                model_index, QPdfSearchModel.Role.Page.value
            )
            if page is None or int(page) + 1 != hit.page_number:
                continue
            if fallback_row is None:
                fallback_row = row
            ordinal = pane.search_model.data(
                model_index, QPdfSearchModel.Role.IndexOnPage.value
            )
            model_location = pane.search_model.data(
                model_index, QPdfSearchModel.Role.Location.value
            )
            location_matches = (
                hit.location is None
                or (
                    isinstance(model_location, QPointF)
                    and abs(model_location.x() - hit.location[0]) <= 2.0
                    and abs(model_location.y() - hit.location[1]) <= 2.0
                )
            )
            if (
                ordinal is not None
                and int(ordinal) == hit.match_index
                and location_matches
            ):
                pane.pdf_view.setCurrentSearchResultIndex(row)
                return
        if fallback_row is not None and hit.location is None:
            pane.pdf_view.setCurrentSearchResultIndex(fallback_row)
            return
        if attempt < 30 and pane.search_model.status() == QPdfSearchModel.Status.Searching:
            QTimer.singleShot(
                100,
                lambda: self._select_pdf_search_hit(pane, hit, attempt + 1),
            )
            return
        if hit.location is not None:
            pane.pdf_view.pageNavigator().jump(
                hit.page_number - 1,
                QPointF(hit.location[0], hit.location[1]),
                pane.pdf_view.zoomFactor(),
            )

    def _toggle_navigator_docked(self, _checked: bool = False) -> None:
        self._set_navigator_floating(not self.navigator_dock.isFloating())

    def _set_navigator_floating(self, floating: bool) -> None:
        dock = self.navigator_dock
        if floating:
            if not dock.isFloating():
                dock.setFloating(True)
            dock.show()
            self._ensure_dock_on_screen(dock)
            dock.raise_()
            dock.activateWindow()
        else:
            if dock.isFloating():
                dock.setFloating(False)
            self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
            dock.show()
        self._update_navigator_dock_action()

    def _navigator_dock_floating_changed(self, floating: bool) -> None:
        self._update_navigator_dock_action()
        if floating:
            self._ensure_dock_on_screen(self.navigator_dock)

    def _update_navigator_dock_action(self) -> None:
        action = getattr(self, "undock_navigator_action", None)
        if action is not None:
            action.setText(
                "Dock Navigator" if self.navigator_dock.isFloating() else "Undock Navigator"
            )

    def _on_screen_removed(self, _screen: object = None) -> None:
        QTimer.singleShot(0, lambda: self._ensure_dock_on_screen(self.navigator_dock))

    @staticmethod
    def _ensure_dock_on_screen(dock: QDockWidget) -> None:
        """Keep a floating dock visible if its previous monitor is unavailable."""
        if not dock.isFloating():
            return
        screens = QApplication.screens()
        if not screens:
            return
        frame = dock.frameGeometry()
        best_screen = None
        best_intersection = None
        best_area = 0
        for screen in screens:
            intersection = screen.availableGeometry().intersected(frame)
            area = intersection.width() * intersection.height() if intersection.isValid() else 0
            if area > best_area:
                best_area = area
                best_screen = screen
                best_intersection = intersection
        if best_screen is None or best_intersection is None or best_area <= 0:
            target = QApplication.primaryScreen() or screens[0]
            available = target.availableGeometry()
            width = min(max(dock.width(), 240), max(1, available.width()))
            height = min(max(dock.height(), 240), max(1, available.height()))
            x = available.x() + max(0, (available.width() - width) // 2)
            y = available.y() + max(0, (available.height() - height) // 2)
            dock.setGeometry(x, y, width, height)
            return
        available = best_screen.availableGeometry()
        if best_intersection.width() < 120 or best_intersection.height() < 60:
            width = min(max(dock.width(), 240), max(1, available.width()))
            height = min(max(dock.height(), 240), max(1, available.height()))
            x = available.x() + max(0, (available.width() - width) // 2)
            y = available.y() + max(0, (available.height() - height) // 2)
            dock.setGeometry(x, y, width, height)
            return
        width = min(frame.width(), available.width())
        height = min(frame.height(), available.height())
        x = min(max(frame.x(), available.x()), available.right() - width + 1)
        y = min(max(frame.y(), available.y()), available.bottom() - height + 1)
        if (x, y, width, height) != (frame.x(), frame.y(), frame.width(), frame.height()):
            dock.setGeometry(x, y, width, height)

    def _restore_window_state(self) -> None:
        if self._window_state_restored:
            return
        self._window_state_restored = True
        geometry = self.preference_settings.value("window/geometry")
        state, raw_state_version, state_source = self.preference_settings.window_state()
        state_version = int(raw_state_version)
        restored_state = False
        if geometry is not None:
            if not self.restoreGeometry(geometry):
                logger.warning("Unable to restore saved window geometry.")
                if not self.preference_settings.is_authoritative():
                    legacy_geometry = self.settings.value("window/geometry")
                    if isinstance(legacy_geometry, (QByteArray, bytes)) and legacy_geometry != geometry:
                        if not self.restoreGeometry(legacy_geometry):
                            logger.warning("Unable to restore legacy window geometry.")
        if state is not None:
            self._restoring_window_state = True
            try:
                restored_state = self.restoreState(state, state_version)
                if not restored_state and state_source == "store" and not self.preference_settings.is_authoritative():
                    logger.warning("Unable to restore saved window state; trying legacy settings.")
                    legacy_state = self.settings.value("window/state")
                    try:
                        legacy_version = int(self.settings.value("window/state_version", 0))
                    except (TypeError, ValueError):
                        legacy_version = 0
                    if isinstance(legacy_state, (QByteArray, bytes)):
                        restored_state = self.restoreState(legacy_state, legacy_version)
                        if restored_state:
                            state_source = "fallback"
                            state_version = legacy_version
                if not restored_state:
                    logger.warning("Unable to restore saved window state.")
                elif state_version < 5:
                    obsolete_dock = QDockWidget(self)
                    obsolete_dock.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
                    obsolete_dock.setObjectName("validationMessagesDock")
                    try:
                        if self.restoreDockWidget(obsolete_dock):
                            # Qt retains removed docks as placeholders unless renamed first.
                            obsolete_dock.setObjectName("")
                            self.removeDockWidget(obsolete_dock)
                    finally:
                        obsolete_dock.deleteLater()
            finally:
                self._restoring_window_state = False
        if state_version < 4:
            self._restoring_window_state = True
            try:
                for dock in (
                    self.search_results_dock, self.regulatory_summary_dock, self.metadata_dock,
                ):
                    dock.setFloating(False)
                    self.removeDockWidget(dock)
                    self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
                    dock.show()
                self.tabifyDockWidget(self.search_results_dock, self.regulatory_summary_dock)
                self.tabifyDockWidget(self.regulatory_summary_dock, self.metadata_dock)
                self.search_results_dock.raise_()
            finally:
                self._restoring_window_state = False
        self.setTabPosition(Qt.DockWidgetArea.RightDockWidgetArea, QTabWidget.TabPosition.North)
        viewer_state = self.preference_settings.value("window/document_viewer_state")
        if viewer_state is not None:
            self._restoring_window_state = True
            try:
                if not self.viewer_dock_host.restoreState(viewer_state):
                    logger.warning("Unable to restore document viewer state.")
                    if not self.preference_settings.is_authoritative():
                        legacy_viewer = self.settings.value("window/document_viewer_state")
                        if isinstance(legacy_viewer, (QByteArray, bytes)) and legacy_viewer != viewer_state:
                            if not self.viewer_dock_host.restoreState(legacy_viewer):
                                logger.warning("Unable to restore legacy document viewer state.")
            finally:
                self._restoring_window_state = False
        if restored_state and state_version < 5:
            if not self.preference_settings.set_values({
                "window/state": self.saveState(5), "window/state_version": 5,
            }, write_store=state_source != "fallback"):
                logger.error("Unable to save migrated window layout.")
        self._update_navigator_dock_action()
        self._ensure_dock_on_screen(self.navigator_dock)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._window_state_restored:
            QTimer.singleShot(0, self._restore_window_state)

    def _save_window_state(self) -> None:
        if self._restoring_window_state or not self._window_state_restored:
            return
        if not self.preference_settings.set_values({
            "window/state": self.saveState(5),
            "window/state_version": 5,
            "window/document_viewer_state": self.viewer_dock_host.saveState(),
        }):
            logger.error("Unable to save window layout.")
            self.statusBar().showMessage(
                "Unable to save window layout. Check permissions for your user settings.", 10000
            )

    def closeEvent(self, event: QCloseEvent) -> None:
        library = getattr(self, "library_panel", None)
        if self._submission_parse_dialog is not None or (
            library is not None and library._scan_dialog is not None
        ):
            event.ignore()
            return
        self._cancel_progressive_restore()
        worker = getattr(self, "_indexed_pdf_inspection_worker", None)
        if worker is not None:
            worker.shutdown()
        if library is not None and hasattr(library, "cancel_background_scan"):
            library.cancel_background_scan()
        if not self._workspace_restore_error:
            try:
                save_session(self.settings, self._workspace_snapshot())
            except (OSError, ValueError) as error:
                logger.exception("Unable to save workspace")
                QMessageBox.warning(self, "Unable to Save Workspace", str(error))
                event.ignore()
                return
        if self._dms_dialog is not None and not self._dms_dialog.shutdown():
            event.ignore()
            return
        self._dms_sessions.shutdown()
        if self._navigator_columns_save_timer.isActive():
            self._navigator_columns_save_timer.stop()
            self._save_navigator_columns()
        self._closing = True
        for index in range(self.document_tabs.count()):
            pane = self.document_tabs.widget(index)
            if isinstance(pane, (SequenceComparisonPane, PdfComparisonPane)):
                pane.cancel()
        if self.feature_flags.enable_leafy:
            self._leafy_context_timer.stop()
            self.leafy.shutdown()
        self._cancel_summary_refresh()
        if self.snapshot_startup_action.isChecked():
            from snapshot_startup import save_startup_snapshot
            from workspace_snapshot import SnapshotError, SnapshotStorageError
            self.settings.setValue("snapshot/startup_invalid", True)
            self.settings.sync()
            if self.settings.status() == QSettings.Status.NoError:
                try:
                    save_startup_snapshot(self)
                    self.settings.setValue("snapshot/startup_invalid", False)
                    self.settings.sync()
                    if self.settings.status() != QSettings.Status.NoError:
                        raise OSError("Unable to mark the snapshot valid.")
                except (SnapshotError, SnapshotStorageError, OSError, ValueError, RuntimeError) as error:
                    logger.warning("Unable to save workspace snapshot: %s", type(error).__name__)
            else:
                logger.error("Unable to mark the workspace snapshot invalid.")
        self._search_debounce.stop()
        self._search_render_timer.stop()
        self._search_render_iterator = None
        process = self._application_search_process
        self._cancel_application_search()
        if process is not None:
            if process.state() != QProcess.ProcessState.NotRunning:
                process.waitForFinished(1000)
            process.deleteLater()
        for window in list(self._separate_document_windows.values()):
            window.close()
        self.preference_settings.set_values({"window/geometry": self.saveGeometry()})
        self._save_window_state()
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            QMessageBox.warning(
                self, "Unable to Save Window Settings",
                "URV could not save the window layout. Check permissions for your user settings.",
            )
        self._ui_zoom.stop()
        super().closeEvent(event)

    @staticmethod
    def _document_key(document_path: Path) -> str:
        return str(document_path.resolve()).casefold()

    def _open_sequence_comparison(
        self, application: SubmissionModel, previous: SubmissionSequence,
        current: SubmissionSequence,
    ) -> None:
        def protected_roots() -> Iterable[Path]:
            roots = tuple(state.model.folder_path for state in self._loaded_applications.values())
            return self.non_ectd_folders.export_roots(roots + (application.folder_path,))

        pane = SequenceComparisonPane(application, previous, current, protected_roots,
                                      visibility=self._hidden_visibility(application))
        index = self.document_tabs.addTab(
            pane, "Compare {} to {}".format(current.number, previous.number)
        )
        self.document_tabs.setCurrentIndex(index)
        self._show_document_viewer_page(True)
        self.document_viewer_dock.show()
        self.document_viewer_dock.raise_()

    @staticmethod
    def _pdf_record_path(item: QTreeWidgetItem) -> Optional[Path]:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        path = None
        if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            if payload.node.has_reference and not payload.node.path_error:
                path = payload.node.document_path
        elif isinstance(payload, LifecycleTreeItem) and not payload.event.is_folder:
            path = payload.event.source_document
        return path if path is not None and path.suffix.casefold() == ".pdf" else None

    def _select_pdf_comparison(self, selected: Path) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select another PDF", str(selected.parent), "PDF files (*.pdf)"
        )
        if filename:
            self._choose_pdf_order(selected, Path(filename))

    def _choose_pdf_order(self, first: Optional[Path], second: Optional[Path]) -> None:
        if first is None or second is None:
            return
        options = [str(first), str(second)]
        older, accepted = QInputDialog.getItem(
            self, "PDF Version Order", "Select the older PDF:", options, 0, False
        )
        if not accepted:
            return
        if older not in options:
            QMessageBox.warning(self, "PDF Comparison", "Select one of the two PDFs.")
            return
        old_path, new_path = (first, second) if older == options[0] else (second, first)
        try:
            old_path, new_path = local_path(old_path), local_path(new_path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "PDF Comparison", str(error))
            return
        initial_roots = tuple(state.model.folder_path for state in self._loaded_applications.values())

        def protected_roots() -> Iterable[Path]:
            roots = tuple(state.model.folder_path for state in self._loaded_applications.values())
            return self.non_ectd_folders.export_roots(initial_roots + roots + (old_path, new_path))

        pane = PdfComparisonPane(old_path, new_path, protected_roots)
        index = self.document_tabs.addTab(pane, "PDF Comparison")
        self.document_tabs.setCurrentIndex(index)
        self._show_document_viewer_page(True)
        self.document_viewer_dock.show()
        self.document_viewer_dock.raise_()

    def _add_document_tab(
        self,
        document_path: Optional[Path] = None,
        destination_page: Optional[int] = None,
        remote_source_path: Optional[Path] = None,
    ) -> DocumentViewerPane:
        if document_path is not None and not self._path_display_enabled(document_path):
            raise ValueError(DISABLED_CONTENT_AREA_MESSAGE)
        pane = DocumentViewerPane(settings=self.settings, preference_settings=self.preference_settings)
        pane.regional_adapters = self.regional_adapters
        pane.metrics_document_started.connect(self._metrics_file_started)
        pane.metrics_search_changing.connect(lambda: setattr(self, "_metric_search", None))
        for preview in (pane.excel_preview, pane.dataset_preview, pane.spl_preview, pane.stf_preview):
            preview.loaded.connect(pane._finish_metric_load)
        pane.extracted_form_viewer.attachment_open_requested.connect(
            lambda attachment: self._open_form_attachment(pane, attachment)
        )
        pane.extracted_form_viewer.protected_roots = lambda: (
            tuple(self._export_roots())
            + ((pane.document_source.origin_path,) if pane.document_source is not None else ())
        )
        def study_record_hidden(record: LifecycleRecord) -> bool:
            application = pane.study_application
            return (application is not None and self._hidden_visibility(application).document_hidden(
                record.document, record.sequence.number,
                [(section.label, section.metadata.attributes) for section in record.sections]))
        pane.stf_preview.record_hidden = study_record_hidden
        if hasattr(self, "leafy"):
            self._connect_leafy_pane(pane)
        self.link_controller.attach(pane)
        pane.repository_roots = self._repository_roots()
        pane.study_application = self._application_for_path(document_path)
        if self.dock_search_scope.findText(self._saved_search_scope) >= 0:
            pane.search_scope_text = self._saved_search_scope
        pane.search_requested.connect(self._start_search)
        pane.search_requested.connect(self._sync_dock_search)
        pane.search_availability_changed.connect(lambda: self._sync_dock_search(pane))
        pane.search_model.countChanged.connect(
            lambda *_args, search_pane=pane: self._on_current_pdf_search_changed(
                search_pane
            )
        )
        pane.search_model.statusChanged.connect(
            lambda *_args, search_pane=pane: self._on_current_pdf_search_changed(
                search_pane
            )
        )
        pane.remote_document_requested.connect(self._open_remote_document)
        pane.define_document_requested.connect(self._open_define_associated_document)
        pane.view_state_changed.connect(self._on_document_view_state_changed)
        pane.document_availability_changed.connect(self._sync_viewer_actions)
        pane.reveal_requested.connect(self._reveal_document_pane)
        pane.separate_window_requested.connect(self._toggle_separate_document_window)
        tab_title = document_path.name if document_path is not None else "New tab"
        index = self.document_tabs.addTab(pane, tab_title)
        self.document_tabs.setCurrentIndex(index)
        if document_path is not None:
            self._document_panes[self._document_key(document_path)] = pane
            pane.set_document(
                document_path,
                destination_page=destination_page,
                remote_source_path=remote_source_path,
            )
            self._sync_dock_search(pane)
            self._schedule_document_index(pane)
        return pane

    def _metrics_file_started(self, name: str) -> None:
        if self._metrics_dialog is not None:
            self._metrics_dialog.values["filename"].setText(name)

    def _sync_viewer_actions(self, pane: DocumentViewerPane, valid: bool) -> None:
        pane.reveal_action.setEnabled(valid and self._application_for_pane(pane) is not None)
        pane.separate_window_action.setEnabled(
            valid and self.document_tabs.indexOf(pane) >= 0
        )

    def _open_define_associated_document(self, path: Path, page: Optional[int]) -> None:
        if page is not None and path.suffix.casefold() == ".pdf":
            self._open_remote_document(path, page, path)
        else:
            self._open_document_from_tree(path, path.name)
        pane = self._document_panes.get(self._document_key(path))
        if (
            pane is not None and pane is self._active_document_pane
            and self._path_display_enabled(path)
        ):
            self._reveal_document_pane(pane)

    def _link_record_for_item(
        self, item: Optional[QTreeWidgetItem]
    ) -> Optional[RecordReference]:
        if item is None:
            return None
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        application = self._application_for_tree_item(item)
        if application is None:
            return None
        path = None
        if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            if payload.node.path_error is None:
                path = payload.node.document_path
            if path is None:
                return self._metadata_link_record_for_item(item)
        elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            path = payload.event.source_document
        elif isinstance(payload, SubmissionSequence):
            path = payload.folder_path
        elif isinstance(payload, StudySelection):
            path = payload.study.revisions[-1].record.document.document_path
        return (
            RecordReference.for_path(application.folder_path, path, item.text(0))
            if path is not None else None
        )

    def _metadata_link_record_for_item(
        self, item: QTreeWidgetItem
    ) -> Optional[RecordReference]:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(payload, SubmissionNodeSelection) or not isinstance(payload.node, DocumentNode):
            return None
        application = self._application_for_tree_item(item)
        leaf_id = payload.node.metadata.attributes.get("ID", "")
        if application is None or not leaf_id:
            return None
        # An unresolved leaf is still an identifiable metadata record; its
        # unsafe/missing document reference is never used as a file locator.
        backbone = payload.node.source_path or (
            application.folder_path / payload.sequence_number / "index.xml"
        )
        return RecordReference.for_metadata(application.folder_path, backbone, leaf_id, item.text(0))

    def _open_user_link_record(self, record: RecordReference) -> Optional[DocumentViewerPane]:
        """Open an application-layer anchor without editing its source record."""
        root = local_path(Path(record.application_path))
        state = next(
            (state for state in self._loaded_applications.values()
             if local_path(state.model.folder_path) == root), None
        )
        if state is None and not record.record_id.startswith("standalone:"):
            try:
                application = load_submission(root)
            except ET.ParseError as error:
                raise ValueError("The linked application's XML could not be read: " + str(error)) from error
            self._load_library_application(application)
            state = next(
                (state for state in self._loaded_applications.values()
                 if local_path(state.model.folder_path) == root), None
            )
            if state is None:
                raise ValueError("The linked application could not be loaded.")
        iterator = QTreeWidgetItemIterator(self.tree)
        matching_item = None
        while iterator.value() is not None:
            item = iterator.value()
            reference = self._link_record_for_item(item)
            if record.record_id.startswith("metadata:"):
                reference = self._metadata_link_record_for_item(item)
            if reference is not None and reference.record_id == record.record_id:
                matching_item = item
                break
            iterator += 1
        if matching_item is not None:
            ancestor = matching_item
            while ancestor is not None:
                if ancestor.isHidden():
                    raise ValueError("The linked record is disabled in Display.")
                ancestor = ancestor.parent()
            self.tree.setCurrentItem(matching_item)
            self.tree.scrollToItem(matching_item)
        if record.document_path is None or Path(record.document_path).is_dir():
            if matching_item is None:
                raise ValueError("The linked metadata record is missing or disabled in Display.")
            self.workspace.setCurrentWidget(self.viewer_page)
            return None
        path = local_path(Path(record.document_path))
        if not self._path_display_enabled(path):
            raise ValueError("The linked content area is disabled in Display.")
        self._open_document_from_tree(path, record.title)
        pane = self._document_panes[self._document_key(path)]
        if state is not None:
            pane.set_study_application(state.model)
            self._search_pane_context[pane] = (
                self._document_key(path), self._application_key(state.model)
            )
        return pane

    def _published_output_check(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Select Published US FDA eCTD 3.2.2 Sequence Folder",
        )
        if not folder:
            return
        self._run_published_output_check(Path(folder))

    def _check_published_sequence(self, sequence: SubmissionSequence) -> None:
        if sequence.format_version != "3.2.2" or sequence.metadata is None:
            detail = (
                "The selected sequence uses eCTD " + sequence.format_version + "."
                if sequence.format_version != "3.2.2" else
                "The loaded sequence metadata does not identify a US FDA regional submission.")
            logger.warning("Published output sequence is unsupported or its US region is unverified")
            QMessageBox.warning(
                self, "eCTD Published Output Check",
                "This tool currently supports only US FDA eCTD 3.2.2 published sequences.\n\n" + detail,
            )
            return
        self._run_published_output_check(sequence.folder_path)

    def _run_published_output_check(self, folder: Path) -> None:
        from published_output_ui import PublishedOutputDialog
        try:
            dialog = PublishedOutputDialog(folder, self._open_published_output_document, self)
        except (OSError, ValueError) as error:
            logger.warning("Unable to start published output check: %s", error)
            QMessageBox.warning(self, "Unable to Start Published Output Check", str(error))
            return
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def _open_published_output_document(
        self, path: Path, title: str, root: Path, parent: QWidget,
    ) -> None:
        target = local_path(path)
        if not target.is_relative_to(local_path(root)) or not target.is_file():
            raise ValueError("The review document is outside the selected published sequence or is unavailable.")
        preview = QDialog(parent)
        preview.setWindowTitle(title + " - Published Output Review")
        preview.resize(1000, 750)
        layout = QVBoxLayout(preview)
        layout.addWidget(QLabel("Read-only source preview. Save any review exports outside the published sequence."))
        pane = DocumentViewerPane(self.settings)
        pane.repository_roots = (local_path(root),)
        layout.addWidget(pane)
        pane.set_document(target)
        pane.external_action.setVisible(False)
        pane.open_external_button.hide()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(preview.reject)
        layout.addWidget(buttons)
        try:
            preview.exec()
        finally:
            pane.set_document(None)
            preview.deleteLater()

    def _open_document_from_tree(
        self, document_path: Path, document_title: str
    ) -> None:
        self._open_record_source(content_source(document_path), document_title)

    def _ensure_dms_dialog(self) -> Optional[DmsBrowserDialog]:
        if self._dms_dialog is None:
            try:
                self._dms_dialog = DmsBrowserDialog(self, sessions=self._dms_sessions, settings=self.settings)
            except (OSError, ValueError, RuntimeError) as error:
                logger.warning(
                    "Unable to initialize DMS browser (%s).",
                    type(error).__name__,
                )
                QMessageBox.warning(
                    self,
                    "DMS Profiles Unavailable",
                    "The approved development DMS profiles could not be loaded.",
                )
                return None
            self._dms_dialog.open_document_requested.connect(self._open_dms_document)
            self._dms_dialog.search_page_loaded.connect(self._cache_dms_search_page)
            self._dms_dialog.session_changed.connect(self._update_dms_session_labels)
            self._dms_dialog.add_to_product_requested.connect(self._add_dms_documents_to_product)
        return self._dms_dialog

    def _open_dms_browser(self) -> None:
        dialog = self._ensure_dms_dialog()
        if dialog is not None:
            dialog.exec()

    def _associate_dms_source(self, product: SubmissionModel) -> None:
        dialog = self._ensure_dms_dialog()
        if dialog is None:
            return
        if dialog._active_task is not None or dialog._opening_document:
            QMessageBox.information(self, "DMS Busy", "Wait for the current DMS operation to finish.")
            return
        profile = dialog._selected_profile()
        if profile is None or dialog.connector is None:
            QMessageBox.information(self, "Add DMS Source", "Connect to a DMS using the DMS browser first.")
            return
        try:
            sources = self.dms_sources.get(product.folder_path)
            profile_id = str(profile["profile_id"])
            if any(source.profile_id == profile_id for source in sources):
                raise ValueError("This DMS source is already associated with the product.")
            references = tuple(reference_from_metadata(record, profile) for record in dialog._records)
            source = DmsSource(profile_id, str(profile["source_system"]),
                               str(profile["repository_id"]), dialog.profile_combo.currentText(), references)
            sources.append(source)
            self.dms_sources.save(product.folder_path, sources,
                                  secrets=self._dms_sessions.sensitive_values())
        except (OSError, ValueError, TypeError, KeyError) as error:
            QMessageBox.warning(self, "Unable to Add DMS Source", str(error))
            return
        state = self._loaded_applications.get(self._application_key(product))
        if state is not None and state.tree_item is not None:
            self._sync_dms_source_nodes(state, source)

    def _cache_dms_search_page(self, profile_id: str, records: object) -> None:
        dialog = self._dms_dialog
        if dialog is None or not isinstance(records, tuple):
            return
        profile = dialog.profiles.get(profile_id)
        if profile is None:
            return
        for state in list(self._loaded_applications.values()):
            if not state.model.workspace_product:
                continue
            try:
                sources = self.dms_sources.get(state.model.folder_path)
                index = next((i for i, source in enumerate(sources) if source.profile_id == profile_id), None)
                if index is None:
                    continue
                source = sources[index]
                if not source.auto_cache:
                    continue
                if (source.source_system, source.repository_id) != (profile["source_system"], profile["repository_id"]):
                    raise ValueError("The saved DMS source does not match the approved profile.")
                references = {ref.identity: ref for ref in source.references}
                for record in records:
                    reference = reference_from_metadata(record, profile)
                    references[reference.identity] = reference
                updated = replace(source, references=tuple(references.values()))
                if updated == source:
                    continue
                sources[index] = updated
                self.dms_sources.save(state.model.folder_path, sources,
                                      secrets=self._dms_sessions.sensitive_values())
            except (OSError, ValueError, TypeError, KeyError) as error:
                QMessageBox.warning(self, "Unable to Save DMS References", str(error))
                continue
            if state.tree_item is not None:
                self._sync_dms_source_nodes(state, updated)

    def _choose_dms_products(
        self, parent: QWidget, choices: list[SubmissionModel], default: int, count: int,
    ) -> list[SubmissionModel]:
        chooser = QDialog(parent)
        chooser.setWindowTitle("Add to Products")
        layout = QVBoxLayout(chooser)
        layout.addWidget(QLabel("Choose destinations for {} selected document(s):".format(count)))
        products = QListWidget()
        for index, product in enumerate(choices):
            item = QListWidgetItem("{} ({})".format(self._product_display_name(product), product.folder_path))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if index == default else Qt.CheckState.Unchecked)
            products.addItem(item)
        layout.addWidget(products)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(chooser.accept)
        buttons.rejected.connect(chooser.reject)
        layout.addWidget(buttons)
        accepted = chooser.exec() == QDialog.DialogCode.Accepted
        selected = ([product for i, product in enumerate(choices)
                     if products.item(i).checkState() == Qt.CheckState.Checked] if accepted else [])
        chooser.deleteLater()
        return selected

    @staticmethod
    def _show_dms_add_results(parent: QWidget, summary: str, details: str, *, has_errors: bool) -> None:
        message = QMessageBox(parent)
        message.setWindowTitle("DMS Add Results")
        message.setIcon(QMessageBox.Icon.Warning if has_errors else QMessageBox.Icon.Information)
        message.setText(summary)
        if details:
            message.setDetailedText(details)
        message.setStandardButtons(QMessageBox.StandardButton.Ok)
        message.exec()

    def _add_dms_documents_to_product(self, profile_id: str, records: object) -> None:
        dialog = self._dms_dialog
        if dialog is None:
            logger.warning("Cannot add DMS documents without an active browser.")
            return
        if (not isinstance(records, tuple) or not records
                or not all(isinstance(record, DocumentMetadata) for record in records)):
            dialog.status_label.setText("Select valid document rows before adding them to a product.")
            return
        profile = dialog.profiles.get(profile_id)
        if profile is None or str(dialog.profile_combo.currentData()) != profile_id or dialog.connector is None:
            dialog.status_label.setText("Connect to the selected DMS before adding documents.")
            return
        try:
            products = {self._application_key(item): item
                        for item in self.library_panel.workspace_applications.get() if item.workspace_product}
            for key, state in self._loaded_applications.items():
                if state.model.workspace_product:
                    products[key] = state.model
        except (OSError, ValueError) as error:
            QMessageBox.warning(dialog, "Unable to List Products", str(error))
            return
        if not products:
            QMessageBox.information(dialog, "Add to Product", "Create a product in URV before adding documents.")
            return
        choices = list(products.values())
        current = self._application_for_tree_item(self.tree.currentItem())
        current = self._associated_product(current) or current if current is not None else None
        current_key = self._application_key(current) if current is not None else None
        default = next((i for i, item in enumerate(choices)
                        if self._application_key(item) == current_key), 0)
        destinations = self._choose_dms_products(dialog, choices, default, len(records))
        if not destinations:
            return
        names = ["{} ({})".format(self._product_display_name(product), product.folder_path)
                 for product in destinations]
        if QMessageBox.question(
            dialog, "Confirm Add to Products",
            "Add {} selected document(s) to these products?\n\n{}".format(len(records), "\n".join(names)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return

        source_template = DmsSource(profile_id, str(profile["source_system"]),
                                    str(profile["repository_id"]), dialog.profile_combo.currentText(),
                                    auto_cache=False)
        secrets = self._dms_sessions.sensitive_values()
        prepared: list[tuple[str, DmsReference | None, str]] = []
        totals = {"added": 0, "duplicates": 0, "failed": 0}
        details: list[str] = []
        skipped: list[str] = []
        dialog._adding_to_products = True
        dialog.status_label.setText("Preparing selected DMS references...")
        dialog._update_controls()

        def finish() -> None:
            dialog._adding_to_products = False
            dialog._update_controls()
            message = (
                "Selected documents: {}\nDestination products: {}\n"
                "Document-product associations added: {}\nSkipped as duplicates: {}\nFailed: {}"
            ).format(len(records), ", ".join(names), totals["added"], totals["duplicates"], totals["failed"])
            dialog.status_label.setText(message)
            result_details = []
            if skipped:
                result_details.append("Already present:\n" + "\n".join(skipped))
            if details:
                result_details.append("Failures or display warnings:\n" + "\n".join(details))
            self._show_dms_add_results(dialog, message, "\n\n".join(result_details),
                                       has_errors=bool(totals["failed"] or details))

        def add_product(position: int) -> None:
            if position >= len(destinations):
                finish()
                return
            product = destinations[position]
            name = names[position]
            valid = []
            for document_id, reference, error in prepared:
                if reference is None:
                    totals["failed"] += 1
                    details.append("{} / {}: {}".format(name, document_id, error))
                else:
                    valid.append(reference)
            pending: list[DmsReference] = []
            try:
                sources = self.dms_sources.get(product.folder_path)
                index = next((i for i, source in enumerate(sources) if source.profile_id == profile_id), None)
                source = source_template if index is None else sources[index]
                if (source.source_system, source.repository_id) != (profile["source_system"], profile["repository_id"]):
                    raise ValueError("The saved DMS source does not match the approved profile.")
                known = {(item.source_system, item.repository_id, ref.identity.document_id)
                         for item in sources for ref in item.references}
                for reference in valid:
                    key = (reference.identity.source_system, reference.identity.repository_id,
                           reference.identity.document_id)
                    if key in known:
                        totals["duplicates"] += 1
                        skipped.append("{} / {}".format(name, reference.identity.document_id))
                    else:
                        known.add(key)
                        pending.append(reference)
                if pending:
                    updated = replace(source, references=source.references + tuple(pending))
                    if index is None:
                        sources.append(updated)
                    else:
                        sources[index] = updated
                    self.dms_sources.save(product.folder_path, sources, secrets=secrets)
            except (OSError, ValueError, TypeError, KeyError) as error:
                failed = pending if pending else valid
                totals["failed"] += len(failed)
                details.append("{} / {}: {}".format(
                    name, ", ".join(reference.identity.document_id for reference in failed), error))
            else:
                if pending:
                    totals["added"] += len(pending)
                    try:
                        state = self._loaded_applications.get(self._application_key(product))
                        if state is None:
                            self._load_library_application(product)
                            state = self._loaded_applications.get(self._application_key(product))
                        elif state.tree_item is not None:
                            self._sync_dms_source_nodes(state, updated)
                        if state is None or state.tree_item is None:
                            details.append("{}: saved references could not be displayed; reopen the product.".format(name))
                    except (OSError, ValueError, TypeError, KeyError) as error:
                        details.append("{}: references saved, but the navigator could not be updated: {}".format(
                            name, error))
            dialog.status_label.setText("Adding DMS references: {} of {} products processed.".format(
                position + 1, len(destinations)))
            QTimer.singleShot(0, lambda: add_product(position + 1))

        def prepare(position: int) -> None:
            stop = min(position + 25, len(records))
            for record in records[position:stop]:
                try:
                    reference = reference_from_metadata(record, profile)
                    self.dms_sources.validate([replace(source_template, references=(reference,))], secrets=secrets)
                    prepared.append((record.identity.document_id, reference, ""))
                except (ValueError, TypeError, KeyError) as error:
                    prepared.append((record.identity.document_id, None, str(error)))
            if stop < len(records):
                QTimer.singleShot(0, lambda: prepare(stop))
            else:
                QTimer.singleShot(0, lambda: add_product(0))

        QTimer.singleShot(0, lambda: prepare(0))

    def _browse_dms_source(self, selection: DmsNavigationSource) -> None:
        dialog = self._ensure_dms_dialog()
        if dialog is None:
            return
        if dialog._active_task is not None or dialog._opening_document:
            QMessageBox.information(self, "DMS Busy", "Wait for the current DMS operation to finish.")
            return
        source = selection.source
        profile = dialog.profiles.get(source.profile_id)
        if (profile is None or profile["source_system"] != source.source_system
                or profile["repository_id"] != source.repository_id):
            QMessageBox.warning(self, "DMS Source Unavailable",
                                "The saved source no longer matches an approved DMS profile.")
            return
        index = dialog.profile_combo.findData(source.profile_id)
        dialog.profile_combo.setCurrentIndex(index)
        if dialog.connector is not None and dialog.connector.session_state is not SessionState.AUTHENTICATED:
            dialog._disconnect()
        dialog.exec()

    def _update_dms_session_labels(self, profile_id: str) -> None:
        for state in self._loaded_applications.values():
            if not state.model.workspace_product or state.tree_item is None:
                continue
            for index in range(state.tree_item.childCount()):
                item = state.tree_item.child(index)
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, DmsNavigationSource) and payload.source.profile_id == profile_id:
                    label = self._dms_source_label(payload.source)
                    if item.text(0) != label:
                        item.setText(0, label)
                        if self.tree.currentItem() is item:
                            self._show_selection(item, None, update_viewer=False)

    def _open_dms_reference(self, selection: DmsNavigationDocument) -> None:
        dialog = self._ensure_dms_dialog()
        if dialog is None:
            return
        if dialog._active_task is not None or dialog._opening_document:
            QMessageBox.information(self, "DMS Busy", "Wait for the current DMS operation to finish.")
            return
        source = selection.source
        profile = dialog.profiles.get(source.profile_id)
        if (profile is None or profile["source_system"] != source.source_system
                or profile["repository_id"] != source.repository_id):
            QMessageBox.warning(self, "DMS Source Unavailable",
                                "The saved source no longer matches an approved DMS profile.")
            return
        dialog.profile_combo.setCurrentIndex(dialog.profile_combo.findData(source.profile_id))
        if dialog.connector is None or dialog.connector.session_state is not SessionState.AUTHENTICATED:
            QMessageBox.information(self, "DMS Disconnected",
                                    "Reconnect to this DMS before opening the document.")
            waiting = True

            def resume(profile_id: str) -> None:
                nonlocal waiting
                if (waiting and profile_id == source.profile_id and dialog.connector is not None
                        and dialog.connector.session_state is SessionState.AUTHENTICATED):
                    waiting = False
                    dialog.session_changed.disconnect(resume)
                    dialog.retrieve_identity(selection.reference.identity)

            dialog.session_changed.connect(resume)
            try:
                self._browse_dms_source(DmsNavigationSource(selection.product_path, source))
            finally:
                if waiting:
                    dialog.session_changed.disconnect(resume)
            return
        dialog.show()
        dialog.retrieve_identity(selection.reference.identity)

    def _open_dms_document(self, document: DmsRetrievedDocument) -> None:
        sender = self.sender()
        dialog = sender if isinstance(sender, DmsBrowserDialog) else None
        previous = self.document_tabs.currentWidget()
        pane = self.document_tabs.currentWidget()
        new_tab = (
            not isinstance(pane, DocumentViewerPane)
            or pane.document_source is not None
            or pane.document_path is not None
            or pane.remote_dms_document is not None
        )
        if new_tab:
            pane = self._add_document_tab()
        assert isinstance(pane, DocumentViewerPane)
        old_title = self.document_tabs.tabText(self.document_tabs.indexOf(pane))

        def finished(error: str) -> None:
            pane.dms_document_opened.disconnect(finished)
            if error:
                if new_tab:
                    self._close_document_tab(self.document_tabs.indexOf(pane))
                else:
                    pane.set_document(None)
                    self.document_tabs.setTabText(self.document_tabs.indexOf(pane), old_title)
                if previous is not None and self.document_tabs.indexOf(previous) >= 0:
                    self.document_tabs.setCurrentWidget(previous)
                if dialog is not None:
                    dialog.document_open_finished(error + " Check the file and try again.")
                else:
                    self.statusBar().showMessage(error, 15000)
                return
            self._show_document_viewer_page(True)
            self.document_viewer_dock.show()
            self.document_viewer_dock.raise_()
            if dialog is not None:
                dialog.document_open_finished(version_verified=document.download.version_verified)
            self.raise_()
            self.activateWindow()
            pane.viewer_stack.currentWidget().setFocus(Qt.FocusReason.OtherFocusReason)
            version_note = (
                "Version identity verified." if document.download.version_verified
                else "Warning: the source did not verify the retrieved version."
            )
            QTimer.singleShot(
                0, lambda: self.statusBar().showMessage("DMS document opened. " + version_note, 15000)
            )

        pane.dms_document_opened.connect(finished)
        self._activate_document_pane(pane)
        pane.repository_roots = self._repository_roots()
        pane.set_study_application(None)
        self.document_tabs.setTabText(
            self.document_tabs.indexOf(pane), document.name or "(untitled DMS document)"
        )
        try:
            pane.set_remote_document(document)
        except (OSError, RuntimeError, ValueError) as error:
            logger.warning("Unable to initialize DMS document preview: %s", error)
            finished("Document rendering failed: the viewer could not be initialized.")
            return
        self._sync_dock_search(pane)
        self._update_status_bar()

    def _open_record_source(self, source: ContentSource, document_title: str) -> None:
        document_path = source.origin_path
        if not self._path_display_enabled(document_path):
            self.statusBar().showMessage(DISABLED_CONTENT_AREA_MESSAGE, 5000)
            return
        if (isinstance(source, EStarAttachmentSource)
                and self._content_area_for_path(document_path) == "ectd"
                and not self.display_preferences.enabled("estar")):
            self.statusBar().showMessage(DISABLED_CONTENT_AREA_MESSAGE, 5000)
            return
        key = (self._document_key(document_path) if isinstance(source, DiskFileSource)
               else source.identity)
        selected_application = self._application_for_tree_item(self.tree.currentItem())
        study_application = (
            selected_application if selected_application is not None
            and document_path.is_relative_to(selected_application.folder_path)
            else self._application_for_path(document_path)
        )
        if study_application is not None and self._hidden_document_for_open(study_application, document_path):
            self.statusBar().showMessage(HIDDEN_RECORD_MESSAGE, 8000)
            return
        if (isinstance(source, EStarAttachmentSource) and study_application is not None
                and any(record.kind == "embedded" and record.key == self._estar_attachment_hidden_key(source)
                        for record in self.hidden_records.for_application(study_application.folder_path))):
            self.statusBar().showMessage(HIDDEN_RECORD_MESSAGE, 8000)
            return
        existing_pane = self._document_panes.get(key)
        if existing_pane is not None:
            existing_pane.set_study_application(study_application)
            self._activate_document_pane(existing_pane)
            return

        pane = self.document_tabs.currentWidget()
        if (
            not isinstance(pane, DocumentViewerPane)
            or pane.document_source is not None
            or pane.remote_dms_document is not None
        ):
            pane = self._add_document_tab()

        self._activate_document_pane(pane)
        pane.repository_roots = self._repository_roots()
        pane.set_study_application(study_application)
        self._document_panes[key] = pane
        self.document_tabs.setTabText(
            self.document_tabs.indexOf(pane), document_title or "(untitled)"
        )
        pane.set_source(source)
        self._sync_dock_search(pane)
        self._schedule_document_index(pane)

    def _open_remote_document(
        self,
        document_path: Path,
        destination_page: int,
        remote_source_path: Path,
    ) -> None:
        application = self._application_for_path(document_path)
        if application is not None and self._hidden_document_for_open(application, document_path):
            self.statusBar().showMessage(HIDDEN_RECORD_MESSAGE, 8000)
            return
        if not self._path_display_enabled(document_path):
            self.statusBar().showMessage(DISABLED_CONTENT_AREA_MESSAGE, 5000)
            return
        key = self._document_key(document_path)
        existing_pane = self._document_panes.get(key)
        if existing_pane is not None:
            self._activate_document_pane(existing_pane)
            existing_pane.navigate_to_destination(
                destination_page, remote_source_path
            )
            return

        self._add_document_tab(
            document_path,
            destination_page=destination_page,
            remote_source_path=remote_source_path,
        )

    def _activate_document_pane(self, pane: DocumentViewerPane) -> None:
        window = self._separate_document_windows.get(pane)
        if window is not None:
            if window.isMinimized():
                window.showNormal()
            else:
                window.show()
            window.raise_()
            window.activateWindow()
        else:
            self.document_tabs.setCurrentWidget(pane)
        self._set_active_document_pane(pane)

    def _toggle_separate_document_window(self, pane: DocumentViewerPane) -> None:
        window = self._separate_document_windows.get(pane)
        if window is not None:
            window.close()
            return
        index = self.document_tabs.indexOf(pane)
        if index < 0:
            logger.warning("Cannot detach a document pane that is not in the viewer.")
            return
        title = self.document_tabs.tabText(index)
        self.document_tabs.removeTab(index)
        window = SeparateDocumentWindow(self, pane, title)
        window.addAction(self.search_action)
        window.addAction(self.next_search_result_action)
        window.addAction(self.previous_search_result_action)
        self._separate_document_windows[pane] = window
        window.activated.connect(self._set_active_document_pane)
        window.returning.connect(self._return_separate_document)
        pane.show()
        window.show()
        self._set_active_document_pane(pane)

    def _return_separate_document(self, window: SeparateDocumentWindow) -> None:
        pane = window.pane
        del self._separate_document_windows[pane]
        window.takeCentralWidget()
        index = self.document_tabs.addTab(pane, window.document_title)
        self.document_tabs.setCurrentIndex(index)
        self._set_active_document_pane(pane)
        if not self._closing:
            self._show_document_viewer_page(True)
            self.document_viewer_dock.show()
        window.deleteLater()

    def _unregister_document_pane(self, pane: DocumentViewerPane) -> None:
        self._search_pane_context.pop(pane, None)
        for key, registered_pane in tuple(self._document_panes.items()):
            if registered_pane is pane:
                del self._document_panes[key]
                candidates = [
                    self.document_tabs.widget(index)
                    for index in range(self.document_tabs.count())
                ] + list(self._separate_document_windows)
                for candidate in candidates:
                    if (
                        isinstance(candidate, DocumentViewerPane)
                        and candidate is not pane
                        and candidate.document_path is not None
                        and self._document_key(candidate.document_path) == key
                    ):
                        self._document_panes[key] = candidate
                        break

    def _show_document_tab_menu(self, position: QPoint) -> None:
        tab_bar = self.document_tabs.tabBar()
        index = tab_bar.tabAt(position)
        if index < 0:
            return
        menu = self._create_document_tab_menu(index)
        menu.exec(tab_bar.mapToGlobal(position))
        menu.deleteLater()

    def _create_document_tab_menu(self, index: int) -> QMenu:
        menu = QMenu(self.document_tabs)
        widget = self.document_tabs.widget(index)
        close_action = menu.addAction("Close")
        close_action.setEnabled(widget is not None)
        close_all_action = menu.addAction(
            "Close All", self._close_all_document_tabs
        )
        close_all_action.setEnabled(self.document_tabs.count() > 0)
        if widget is not None:
            close_action.triggered.connect(
                lambda: self._close_document_tab(
                    self.document_tabs.indexOf(widget)
                )
            )
        return menu

    @timed("record lookup")
    def _find_document_tree_item(
        self, path: Path, application: Optional[SubmissionModel],
        *, sequence_number: Optional[str] = None,
    ) -> Optional[QTreeWidgetItem]:
        if application is None:
            return None
        state = self._loaded_applications.get(self._application_key(application))
        pending = (
            [state.tree_item]
            if state is not None and state.tree_item is not None else []
        )
        path_key = self._document_key(path)
        while pending:
            item = pending.pop()
            if item.isHidden():
                continue
            pending.extend(
                item.child(index) for index in reversed(range(item.childCount()))
            )
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            item_path = None
            if isinstance(payload, SubmissionNodeSelection) and isinstance(
                payload.node, DocumentNode
            ):
                if sequence_number is not None and payload.sequence_number != sequence_number:
                    continue
                item_path = payload.node.document_path
            elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                item_path = payload.event.source_document
            elif isinstance(payload, SubmissionSequence):
                item_path = payload.folder_path
            if item_path is not None and self._document_key(item_path) == path_key:
                return item
        return None

    def _select_document_tree_item(
        self, item: QTreeWidgetItem, reveal: bool = False,
        update_viewer: bool = False,
    ) -> None:
        if self._navigator_refresh_timer.isActive():
            self._navigator_refresh_timer.stop()
            self._refresh_navigator_projection()
        cleared_filters = False
        if reveal and self.navigator_view_mode.currentIndex() == 0 and self.navigator_model.filters.active_fields():
            ancestor = item
            while ancestor is not None:
                record = self.navigator_model._records.get(
                    QPersistentModelIndex(self.tree.indexFromItem(ancestor))
                )
                if record is not None:
                    if not self.navigator_model.matches_filters(record, date.today()):
                        self._clear_navigator_filters()
                        cleared_filters = True
                    break
                ancestor = ancestor.parent()
        parent = item.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        if reveal:
            self.navigator_dock.show()
            self.navigator_dock.raise_()
        previous_sync = self._syncing_document_tree
        self._syncing_document_tree = previous_sync or not update_viewer
        try:
            if self.tree.currentItem() is item:
                if not update_viewer:
                    self._show_selection(item, None, update_viewer=False)
            else:
                self.tree.setCurrentItem(item)
        finally:
            self._syncing_document_tree = previous_sync
        self.tree.scrollToItem(item)
        if cleared_filters:
            self.statusBar().showMessage("Navigator filters cleared to reveal the selected record.", 8000)

    def _sync_document_tree_selection(self, pane: DocumentViewerPane) -> None:
        if pane.document_source is not None and not isinstance(pane.document_source, DiskFileSource):
            item, _waiting = self._find_source_tree_item(pane.document_source, self._application_for_pane(pane))
            if item is not None and self.tree.currentItem() is not item:
                self._select_document_tree_item(item)
        elif pane.document_path is not None:
            item = self._find_document_tree_item(
                pane.document_path, self._application_for_pane(pane)
            )
            if item is not None and self.tree.currentItem() is not item:
                self._select_document_tree_item(item)

    def _find_source_tree_item(self, source: ContentSource,
                               application: Optional[SubmissionModel]) -> tuple[Optional[QTreeWidgetItem], bool]:
        if isinstance(source, EStarAttachmentSource):
            state = self._loaded_applications.get(self._application_key(application)) if application else None
            pending = [state.tree_item] if state is not None and state.tree_item is not None else []
            while pending:
                item = pending.pop()
                if item.isHidden():
                    continue
                candidate = self._source_for_tree_item(item)
                if candidate is not None and candidate.identity == source.identity:
                    return item, False
                pending.extend(item.child(index) for index in reversed(range(item.childCount())))
            return None, False
        try:
            chain = source_chain(source)
        except ValueError as error:
            logger.warning("Unable to navigate contained record: %s", error)
            return None, False
        item = self._find_document_tree_item(chain[0].origin_path, application)
        for entry in chain[1:]:
            if item is None:
                return None, False
            item.setExpanded(True)
            marker = item.data(0, Qt.ItemDataRole.UserRole + 1)
            if marker in ("zip", "zip-folder", "nested-email"):
                self._populate_contained_records(item)
                marker = item.data(0, Qt.ItemDataRole.UserRole + 1)
            if marker in ("zip-loading", "zip-populating"):
                return None, True
            found = None
            for index in range(item.childCount()):
                child = item.child(index)
                child_source = self._source_for_tree_item(child)
                if child_source is not None and child_source.identity == entry.identity:
                    found = child
                    break
            item = found
        return item, False

    def _continue_source_reveal(self) -> None:
        if self._pending_source_reveal is None:
            return
        source, application, open_target = self._pending_source_reveal
        item, waiting = self._find_source_tree_item(source, application)
        if waiting:
            return
        self._pending_source_reveal = None
        if item is None:
            self.statusBar().showMessage("This record is not present in the navigator.", 8000)
            return
        already_selected = self.tree.currentItem() is item
        self._select_document_tree_item(item, reveal=True, update_viewer=open_target)
        if open_target and already_selected:
            self._show_selection(item, None, update_viewer=True)
        if open_target and isinstance(source, EStarAttachmentSource):
            self._open_record_source(source, source.name)
        if open_target and isinstance(source, ZipFolderSource):
            item.setExpanded(True)

    def _request_source_reveal(self, source: ContentSource, application: SubmissionModel,
                               open_target: bool = False) -> None:
        self._pending_source_reveal = (source, application, open_target)
        self._continue_source_reveal()

    def _reveal_document_pane(self, pane: DocumentViewerPane) -> bool:
        if pane.document_source is not None and not isinstance(pane.document_source, DiskFileSource):
            application = self._application_for_pane(pane)
            if application is not None:
                self._activate_document_pane(pane)
                self._request_source_reveal(pane.document_source, application)
                return True
            self.statusBar().showMessage("This record is not present in the submission tree.", 8000)
            return False
        path = pane.document_path
        if path is None:
            self.statusBar().showMessage("This tab has no source record.", 8000)
            return False
        application = self._application_for_pane(pane)
        for attempt in range(2):
            item = self._find_document_tree_item(path, application)
            if item is not None:
                self._activate_document_pane(pane)
                self._select_document_tree_item(item, reveal=True)
                return True
            if (
                attempt == 0 and application is not None
                and self.navigator_view_mode.currentText() != "Chronology View"
            ):
                previous_sync = self._syncing_document_tree
                self._syncing_document_tree = True
                try:
                    self.navigator_view_mode.setCurrentText("Chronology View")
                finally:
                    self._syncing_document_tree = previous_sync
            else:
                break
        self.statusBar().showMessage(
            "This record is not present in the submission tree. "
            "Load or refresh its application to reveal it.", 8000
        )
        return False

    def _close_all_document_tabs(self) -> None:
        panes = [
            self.document_tabs.widget(index)
            for index in range(self.document_tabs.count())
        ]
        if any(
            isinstance(pane, DocumentViewerPane) and pane.has_unsaved_changes()
            for pane in panes
        ):
            answer = QMessageBox.question(
                self,
                "Close All Viewer Tabs",
                "Some Viewer tabs have unsaved changes. "
                "Discard those changes and close all tabs?",
                QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                return
        for pane in panes:
            index = self.document_tabs.indexOf(pane)
            if index >= 0:
                self._close_document_tab(index)

    def _close_document_tab(self, index: int) -> None:
        pane = self.document_tabs.widget(index)
        if isinstance(pane, DocumentViewerPane):
            self._unregister_document_pane(pane)
            pane.set_document(None)
        elif isinstance(pane, (SequenceComparisonPane, PdfComparisonPane)):
            pane.cancel()
        self.document_tabs.removeTab(index)
        if pane is not None:
            pane.deleteLater()

    def _product_uuid(self, application: SubmissionModel) -> str:
        if self.identity_registry is None:
            raise OSError("The product identity registry is unavailable.")
        try:
            return self.identity_registry.get_or_create_product_id(_identity_path_key(application.folder_path))
        except IdentityRegistryError as error:
            raise OSError("Unable to resolve the product identity.") from error

    def _remember_product_order(self, application: SubmissionModel) -> None:
        if self.entity_data.manager is None:
            return
        try:
            identifier = self._product_uuid(application)
            with self.entity_data.update_product_order(
                lambda order: order if identifier in order else [*order, identifier]
            ):
                pass
        except (OSError, ValueError) as error:
            logger.warning("Unable to save product order: %s", error)
            QMessageBox.warning(self, "Unable to Save Product Order", str(error))

    def _remove_product_order_transaction(self, application: SubmissionModel, is_product: bool):
        if not is_product or self.entity_data.manager is None:
            return nullcontext()
        identifier = self._product_uuid(application)
        return self.entity_data.update_product_order(
            lambda order: [value for value in order if value != identifier]
        )

    def _product_order_ranks(self) -> Dict[str, int]:
        if self.entity_data.manager is None:
            return {}
        try:
            if self.identity_registry is None:
                raise OSError("The product identity registry is unavailable.")
            order = self.entity_data.product_order()
            registry = self.identity_registry._read()
            indexes = IdentityRegistry._index(registry, "products")
            ranks = {identifier: index for index, identifier in enumerate(order)}
            self._product_order_error = ""
            return {key: ranks[identifier] for key, identifier in indexes.items() if identifier in ranks}
        except (OSError, IdentityRegistryError) as error:
            message = str(error)
            if getattr(self, "_product_order_error", "") != message:
                logger.warning("Unable to load product order: %s", error)
                self.statusBar().showMessage("Unable to load product order: " + message, 15000)
            self._product_order_error = message
            return {}

    def _move_product(self, item: QTreeWidgetItem, direction: int) -> None:
        if direction not in (-1, 1):
            raise ValueError("Invalid product movement.")
        try:
            roots = [self.tree.itemFromIndex(QModelIndex(index)) for index in self.navigator_model._roots]
            if any(root is None for root in roots) or item not in roots:
                raise ValueError("The product is no longer available.")
            position = roots.index(item)
            target = position + direction
            if not 0 <= target < len(roots):
                return
            identifiers = []
            for root in roots:
                assert root is not None
                payload = root.data(0, Qt.ItemDataRole.UserRole)
                model = payload.model if isinstance(payload, UnavailableWorkspaceApplication) else payload
                if not isinstance(model, SubmissionModel):
                    raise ValueError("A product identity is unavailable.")
                identifiers.append(self._product_uuid(model))
            if len(set(identifiers)) != len(identifiers):
                raise ValueError("Products share an identity and cannot be reordered.")

            def swap(order: List[str]) -> List[str]:
                result = [*order, *(value for value in identifiers if value not in order)]
                first, second = result.index(identifiers[position]), result.index(identifiers[target])
                result[first], result[second] = result[second], result[first]
                return result

            with self.entity_data.update_product_order(swap):
                pass
            self._navigator_refresh_timer.stop()
            self._refresh_navigator_projection()
        except (OSError, ValueError) as error:
            logger.warning("Unable to move product: %s", error)
            QMessageBox.warning(self, "Unable to Move Product", str(error))

    def _populate_tree(self, application: SubmissionModel) -> None:
        application_key = self._application_key(application)
        state = self._loaded_applications[application_key]
        application_item = state.tree_item
        if application_item is None:
            self._remember_product_order(application)
            application_item = QTreeWidgetItem(
                [self._product_display_name(application)]
            )
            application_item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
            application_item.setData(
                0, Qt.ItemDataRole.UserRole, application
            )
            self.tree.addTopLevelItem(application_item)
            state.tree_item = application_item
        self._refresh_lifecycle_tree(application, application_item)
        self.tree.resizeColumnToContents(0)

    def _populate_tree_steps(
        self, application: SubmissionModel, staging: QTreeWidget,
    ) -> Generator[object, None, None]:
        state = self._loaded_applications[self._application_key(application)]
        self._remember_product_order(application)
        application_item = QTreeWidgetItem([self._product_display_name(application)])
        application_item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
        application_item.setData(0, Qt.ItemDataRole.UserRole, application)
        staging.addTopLevelItem(application_item)
        state.tree_item = application_item
        state.content_service = CorrespondenceService(
            self.settings, review_data=self.review_data, retain_loaded=True,
        )
        state.indexed_estar_sources = None
        state.indexed_estar_errors = []
        started = time.perf_counter()
        complete = False
        try:
            with state.content_service.loaded_snapshot(False):
                yield from self._build_lifecycle_tree_steps(
                    application, application_item, incremental=True, defer_study=True,
                    background_inspection=True,
                )
            self._register_tree_identities(application, application_item)
            staging.takeTopLevelItem(0)
            self.tree.addTopLevelItem(application_item)
            if state.study_loading_item is not None:
                application_item.removeChild(state.study_loading_item)
                state.study_loading_item = None
                self._add_study_view(state, application_item)
            self.tree.resizeColumnToContents(0)
            complete = True
        finally:
            if not complete:
                application_item.takeChildren()
                index = self.tree.indexOfTopLevelItem(application_item)
                if index >= 0:
                    self.tree.takeTopLevelItem(index)
                state.tree_item = None
            if self.navigator_view_mode.currentIndex() == 0:
                log_timing("chronology generation", started)
            log_timing("document tree refresh", started)

    @timed("application association calculations")
    def _load_product_sources(self, product_state: LoadedApplicationState, *, refresh: bool = False) -> bool:
        product = product_state.model
        product_key = self._application_key(product)
        errors = []
        registered = {self._application_key(model): model
                      for model in self.library_panel.workspace_applications.get()}
        for path in product.ectd_sources:
            key = self._document_key(path)
            state = self._loaded_applications.get(key)
            try:
                if state is None:
                    if not refresh:
                        unavailable = next((
                            payload for item in self._unavailable_workspace_items.values()
                            if isinstance((payload := item.data(0, Qt.ItemDataRole.UserRole)),
                                          UnavailableWorkspaceApplication)
                            and self._application_key(payload.model) == key
                        ), None)
                        if unavailable is not None:
                            raise ValueError(unavailable.error)
                    with timing("application loading"):
                        model = registered.get(key)
                        if model is None or model.workspace_product:
                            model = load_submission(path, include_records=self.display_preferences.enabled("ectd"))
                    self.library_panel.product_id_store.initialize(model)
                    if model.sequences:
                        content, scan_errors = self._scan_unindexed_content(model, True)
                    else:
                        content, scan_errors = {}, []
                    state = LoadedApplicationState(
                        model=model, scan_ectd_physical=bool(model.sequences),
                        unindexed_content=content, unindexed_scan_errors=scan_errors,
                    )
                    state.tree_item = QTreeWidgetItem(["eCTD Application: " + path.name])
                    state.tree_item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
                    state.tree_item.setData(0, Qt.ItemDataRole.UserRole, model)
                    state.tree_item.setToolTip(0, str(path))
                    self._loaded_applications[key] = state
                    self._refresh_lifecycle_tree(model, state.tree_item)
                elif refresh:
                    model = refresh_submission(state.model)
                    self.library_panel.product_id_store.initialize(model)
                    state.unindexed_content, state.unindexed_scan_errors = self._scan_unindexed_content(
                        model, state.scan_ectd_physical or bool(model.sequences))
                    state.scan_ectd_physical = state.scan_ectd_physical or bool(model.sequences)
                    if not self.display_preferences.enabled("ectd"):
                        model = replace(model, sequences=[], metadata=None, identifier="Not provided",
                                        records_loaded=False)
                    state.model = model
                    state.last_selected_item = None
                    state.study_catalog = None
                    if state.tree_item is not None:
                        state.tree_item.setData(0, Qt.ItemDataRole.UserRole, model)
                        self._refresh_lifecycle_tree(model, state.tree_item)
                if not state.product_parent:
                    state.product_parent = product_key
                for unavailable_key, unavailable_item in list(self._unavailable_workspace_items.items()):
                    payload = unavailable_item.data(0, Qt.ItemDataRole.UserRole)
                    if (isinstance(payload, UnavailableWorkspaceApplication)
                            and self._application_key(payload.model) == key):
                        self._unavailable_workspace_items.pop(unavailable_key)
                        if unavailable_item.parent() is not None:
                            unavailable_item.parent().removeChild(unavailable_item)
                        else:
                            index = self.tree.indexOfTopLevelItem(unavailable_item)
                            if index >= 0:
                                self.tree.takeTopLevelItem(index)
                for associated in self._loaded_applications.values():
                    if (associated.model.workspace_product
                            and any(self._document_key(source) == key for source in associated.model.ectd_sources)
                            and key not in associated.ectd_children):
                        associated.ectd_children.append(key)
                if key not in product_state.ectd_children:
                    product_state.ectd_children.append(key)
                if state.tree_item is not None:
                    index = self.tree.indexOfTopLevelItem(state.tree_item)
                    if index >= 0 and state.product_parent == product_key:
                        self.tree.takeTopLevelItem(index)
                    state.tree_item.setText(0, "eCTD Application: " + path.name)
            except (OSError, ValueError, ET.ParseError) as error:
                errors.append("{}: {}".format(path, error))
                logger.warning("Unable to load linked eCTD application: %s", error)
                if state is None:
                    model = SubmissionModel(path, path.name, "Not provided", [])
                    item = QTreeWidgetItem(["eCTD Application: " + path.name + " (Unavailable)"])
                    item.setData(0, Qt.ItemDataRole.UserRole,
                                 UnavailableWorkspaceApplication(model, str(error), product_key))
                    item.setToolTip(0, _plain_tooltip("{}\n{}".format(path, error)))
                    self._unavailable_workspace_items[product_key + "|" + key] = item
        if errors:
            if self._restoring_workspace:
                self._workspace_restore_issues.extend(errors)
            else:
                QMessageBox.warning(self, "Unable to Load eCTD Application", "\n".join(errors))
        return not errors

    def _finish_product_tree(self, state: LoadedApplicationState) -> None:
        if state.model.workspace_product and state.tree_item is not None:
            for key in state.ectd_children:
                child = self._loaded_applications.get(key)
                if child is not None and child.tree_item is not None:
                    if child.product_parent == self._application_key(state.model):
                        state.tree_item.addChild(child.tree_item)
                    child.tree_item.setHidden(not self.display_preferences.enabled("ectd"))
                    self._apply_hidden_records(child.model)
            for item in self._unavailable_workspace_items.values():
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if (isinstance(payload, UnavailableWorkspaceApplication)
                        and payload.parent_key == self._application_key(state.model)):
                    state.tree_item.addChild(item)
                    item.setHidden(not self.display_preferences.enabled("ectd"))
            try:
                sources = self.dms_sources.get(state.model.folder_path)
            except ValueError as error:
                logger.error("Unable to load saved DMS sources: %s", error)
                state.tree_item.addChild(QTreeWidgetItem(["DMS sources unavailable: invalid saved configuration"]))
                self.statusBar().showMessage("Unable to load saved DMS sources; check workspace settings.", 15000)
                sources = []
            for source in sources:
                self._sync_dms_source_nodes(state, source)
            state.tree_item.setHidden(False)
        if hasattr(self, "empty_product_message"):
            selected = self.tree.currentItem()
            self.empty_product_message.setVisible(
                selected is state.tree_item and state.model.workspace_product
                and state.tree_item is not None and state.tree_item.childCount() == 0
                and not state.ectd_children)

    def _dms_source_label(self, source: DmsSource) -> str:
        session = self._dms_sessions.get(source.profile_id)
        connected = session is not None and session[0].session_state is SessionState.AUTHENTICATED
        return "{} ({}) - {}".format(
            source.name, source.repository_id, "Connected" if connected else "Disconnected"
        )

    def _sync_dms_source_nodes(self, state: LoadedApplicationState, source: DmsSource) -> None:
        root = state.tree_item
        if root is None:
            return
        children = [root.child(i) for i in range(root.childCount())]
        source_item = next((item for item in children
                            if isinstance(item.data(0, Qt.ItemDataRole.UserRole), DmsNavigationSource)
                            and item.data(0, Qt.ItemDataRole.UserRole).source.profile_id == source.profile_id), None)
        source_payload = DmsNavigationSource(state.model.folder_path, source)
        if source_item is None:
            source_item = QTreeWidgetItem([self._dms_source_label(source)])
            source_item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
            source_item.setData(0, Qt.ItemDataRole.UserRole, source_payload)
            root.addChild(source_item)
        else:
            if source_item.data(0, Qt.ItemDataRole.UserRole) != source_payload:
                source_item.setData(0, Qt.ItemDataRole.UserRole, source_payload)
            label = self._dms_source_label(source)
            if source_item.text(0) != label:
                source_item.setText(0, label)
        root.setHidden(False)
        existing = {}
        for i in reversed(range(source_item.childCount())):
            item = source_item.child(i)
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, DmsNavigationDocument):
                existing[payload.reference.identity] = item
            else:
                source_item.takeChild(i)
        if not source.references:
            hint = QTreeWidgetItem(["Browse / Reconnect DMS..."])
            hint.setData(0, Qt.ItemDataRole.UserRole, DmsNavigationSource(state.model.folder_path, source))
            source_item.addChild(hint)
        undated = next((item for item in children if item.data(0, _DMS_UNDATED_GROUP_ROLE)), None)
        timeline = {}
        for item in children + ([undated.child(i) for i in range(undated.childCount())] if undated else []):
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if (isinstance(payload, DmsNavigationDocument) and payload.chronology
                    and payload.source.profile_id == source.profile_id):
                timeline[payload.reference.identity] = item
        selected = self.tree.currentItem()
        selected_items = self.tree.selectedItems()
        for reference in source.references:
            payload = DmsNavigationDocument(state.model.folder_path, source, reference)
            item = existing.get(reference.identity)
            old_payload = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
            old_info = item.data(0, _DMS_ICON_INFO_ROLE) if item is not None else None
            file_format = (old_info[2] if isinstance(old_payload, DmsNavigationDocument)
                           and old_payload.reference == reference
                           and isinstance(old_info, tuple) and len(old_info) == 3
                           else _dms_reference_format(reference))
            icon_format = "Email" if file_format in ("MSG Email", "EML Email") else file_format
            icon = getDmsDocumentIcon(NavigatorNode(file_format=icon_format))
            icon_info = (source.name, source.repository_id, file_format)

            def set_appearance(target: QTreeWidgetItem) -> None:
                if target.icon(0).cacheKey() != icon.cacheKey():
                    target.setIcon(0, icon)
                if target.data(0, _DMS_ICON_INFO_ROLE) != icon_info:
                    target.setData(0, _DMS_ICON_INFO_ROLE, icon_info)

            if item is None:
                item = QTreeWidgetItem([reference.title])
                item.setData(0, Qt.ItemDataRole.UserRole, payload)
                set_appearance(item)
                source_item.addChild(item)
            else:
                if item.text(0) != reference.title:
                    item.setText(0, reference.title)
                if item.data(0, Qt.ItemDataRole.UserRole) != payload:
                    item.setData(0, Qt.ItemDataRole.UserRole, payload)
                set_appearance(item)
            if self.navigator_view_mode.currentIndex() != 0:
                continue
            if reference.earliest_date is None:
                if undated is None:
                    undated = QTreeWidgetItem(["Undated DMS Documents"])
                    undated.setData(0, _DMS_UNDATED_GROUP_ROLE, True)
                    root.addChild(undated)
                parent = undated
            else:
                parent = root
            item = timeline.get(reference.identity)
            payload = DmsNavigationDocument(state.model.folder_path, source, reference, True)
            if item is None:
                item = QTreeWidgetItem([reference.title + " [" + source.name + "]"])
                item.setData(0, Qt.ItemDataRole.UserRole, payload)
                set_appearance(item)
                parent.addChild(item)
            elif item.parent() is not parent:
                item.parent().removeChild(item)
                parent.addChild(item)
            title = reference.title + " [" + source.name + "]"
            if item.text(0) != title:
                item.setText(0, title)
            if item.data(0, Qt.ItemDataRole.UserRole) != payload:
                item.setData(0, Qt.ItemDataRole.UserRole, payload)
            set_appearance(item)
        if undated is not None and not undated.childCount():
            root.removeChild(undated)
        if selected is not None and self.tree.currentItem() is not selected:
            self.tree.setCurrentItem(selected)
            for selected_item in selected_items:
                selected_item.setSelected(True)
        selected_payload = selected.data(0, Qt.ItemDataRole.UserRole) if selected is not None else None
        if (isinstance(selected_payload, DmsNavigationDocument)
                and selected_payload.product_path == state.model.folder_path
                and selected_payload.source.profile_id == source.profile_id):
            self._show_selection(selected, None, update_viewer=False)

    @staticmethod
    def _estar_attachment_hidden_key(source: EStarAttachmentSource) -> str:
        return json.dumps([str(local_path(source.path)).casefold(), source.attachment.key], ensure_ascii=True)

    def _hidden_record_for_item(self, item: QTreeWidgetItem) -> Optional[HiddenRecord]:
        application = self._application_for_tree_item(item)
        if application is None:
            return None
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        name = item.text(0) or "(untitled)"
        if isinstance(payload, EStarAttachmentSelection):
            path = local_path(payload.event.source_document)
            key = self._estar_attachment_hidden_key(EStarAttachmentSource(path, payload.attachment))
            return new_hidden_record(application.folder_path, "embedded", key, name,
                                     "eSTAR attachment", path)
        if isinstance(payload, SubmissionSequence):
            return new_hidden_record(application.folder_path, "sequence", payload.number,
                                     name, "eCTD submission", payload.folder_path)
        if isinstance(payload, StudySelection):
            study = payload.study
            location = (study.revisions[0].record.document.document_path
                        if study.revisions else None) or application.folder_path
            return new_hidden_record(application.folder_path, "study", study.key,
                                     name, "Study", location)
        if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            path = payload.event.source_document
            if isinstance(payload, NonEctdFolder) and payload.is_unindexed_group:
                return None
            kind = "folder" if payload.event.is_folder else "file"
            return new_hidden_record(application.folder_path, kind,
                                     str(local_path(path)).casefold(), name,
                                     "Folder" if kind == "folder" else payload.event.record_format or "Record",
                                     path)
        if isinstance(payload, SubmissionNodeSelection):
            sequence = next((seq for seq in application.sequences
                             if seq.number == payload.sequence_number), None)
            location = sequence.backbone_path if sequence is not None else application.folder_path
            if isinstance(payload.node, SectionNode):
                return new_hidden_record(
                    application.folder_path, "section", section_key(payload.sequence_number, payload.section_context),
                    name, "eCTD section", location,
                )
            node = payload.node
            if node.document_path is not None and not node.path_error:
                path = local_path(node.document_path)
                return new_hidden_record(application.folder_path, "file", str(path).casefold(),
                                         name, record_format(path), path)
            key = unresolved_key(payload.sequence_number, payload.section_context, node)
            return new_hidden_record(application.folder_path, "unresolved", key,
                                     name, "Unresolved eCTD record", node.source_path or location)
        return None

    def _hidden_visibility(self, application: SubmissionModel) -> HiddenVisibility:
        key = self._application_key(application)
        if key not in self._hidden_visibility_cache:
            self._hidden_visibility_cache[key] = HiddenVisibility(
                application, self.hidden_records.for_application(application.folder_path))
        return self._hidden_visibility_cache[key]

    def _hidden_path(
        self, application: SubmissionModel, path: Path, sequence_number: str = "",
    ) -> bool:
        return self._hidden_visibility(application).path_hidden(path, sequence_number)

    def _search_hit_hidden(self, hit: SearchHit) -> bool:
        state = (self._loaded_applications.get(str(local_path(hit.application_path)).casefold())
                 if hit.application_path is not None else None)
        application = state.model if state is not None else self._application_for_path(hit.document_path)
        return (application is not None
                and self._hidden_path(application, hit.document_path, hit.sequence_number))

    def _hidden_document_for_open(self, application: SubmissionModel, path: Path) -> bool:
        records = self.hidden_records.for_application(application.folder_path)
        if not records:
            return False
        if self._hidden_path(application, path):
            return True
        path_key = str(local_path(path)).casefold()
        occurrences = []
        def visit(nodes: List[SubmissionNode], number: str) -> None:
            for node in nodes:
                if isinstance(node, SectionNode):
                    visit(node.children, number)
                elif node.document_path is not None and str(local_path(node.document_path)).casefold() == path_key:
                    occurrences.append(number)
        for sequence in application.sequences:
            visit(sequence.nodes, sequence.number)
        return bool(occurrences) and all(
            self._hidden_path(application, path, number) for number in occurrences
        )

    def _apply_hidden_records(self, application: SubmissionModel) -> None:
        for _ in self._apply_hidden_records_steps(application):
            pass

    def _apply_hidden_records_steps(
        self, application: SubmissionModel,
    ) -> Generator[None, None, None]:
        self._hidden_visibility_cache.pop(self._application_key(application), None)
        state = self._loaded_applications[self._application_key(application)]
        if state.tree_item is None:
            return
        records = self.hidden_records.for_application(application.folder_path)
        identities = {record.identity for record in records}
        hidden_sections = {record.key for record in records if record.kind == "section"}
        def visit(item: QTreeWidgetItem) -> Generator[None, None, None]:
            yield
            if isinstance(item.data(0, Qt.ItemDataRole.UserRole), SubmissionModel):
                return
            record = self._hidden_record_for_item(item) if records else None
            hidden = record is not None and record.identity in identities
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, SubmissionNodeSelection) and hidden_sections:
                hidden = hidden or any(
                    key in hidden_sections
                    for key in item.data(0, _REGIONAL_HIDDEN_ANCESTORS_ROLE) or ()
                )
            if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
                if payload.node.document_path is not None and not payload.node.path_error:
                    hidden = hidden or (bool(records) and self._hidden_path(
                        application, payload.node.document_path, payload.sequence_number))
            elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                if (bool(records) and isinstance(payload, LifecycleTreeItem)
                        and payload.event.estar is not None and payload.sequence is not None):
                    hidden = hidden or self._hidden_document_for_open(application, payload.event.source_document)
                else:
                    hidden = hidden or (bool(records) and self._hidden_path(
                        application, payload.event.source_document))
            item.setHidden(hidden)
            for index in range(item.childCount()):
                yield from visit(item.child(index))
        for index in range(state.tree_item.childCount()):
            yield from visit(state.tree_item.child(index))
        yield from self._apply_product_relevance_steps(application)
        if hasattr(self, "_navigator_refresh_timer"):
            self._schedule_navigator_refresh()

    @staticmethod
    def _relevance_item_path(item: QTreeWidgetItem) -> Optional[Path]:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            return None if payload.event.is_folder else payload.event.source_document
        if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            return payload.node.document_path if payload.node.has_reference and not payload.node.path_error else None
        return None

    def _apply_product_relevance(self, application: SubmissionModel) -> None:
        for _ in self._apply_product_relevance_steps(application):
            pass

    def _apply_product_relevance_steps(
        self, application: SubmissionModel,
    ) -> Generator[None, None, None]:
        state = self._loaded_applications.get(self._application_key(application))
        if state is None or state.tree_item is None:
            return
        flags = self._product_relevance_flags.get(self._application_key(application), {})
        pending = [state.tree_item]
        role = Qt.ItemDataRole.UserRole + 100
        while pending:
            yield
            item = pending.pop()
            pending.extend(item.child(i) for i in range(item.childCount())
                           if not application.workspace_product or
                           not isinstance(item.child(i).data(0, Qt.ItemDataRole.UserRole), SubmissionModel))
            original = item.data(0, role)
            if original is not None:
                item.setToolTip(0, original[0])
                item.setForeground(0, original[1])
                item.setFont(0, original[2])
                item.setData(0, role, None)
            path = self._relevance_item_path(item)
            matches = flags.get(self._document_key(path), []) if path is not None else []
            if matches:
                item.setData(0, role, (item.toolTip(0), item.foreground(0), item.font(0)))
                item.setForeground(0, QColor("#9a5700"))
                font = QFont(item.font(0))
                font.setBold(True)
                item.setFont(0, font)
                item.setToolTip(0, self._product_relevance_tooltip(matches))

    @staticmethod
    def _product_relevance_tooltip(matches: List[dict]) -> str:
        return _plain_tooltip(
            "Product relevance review suggested:\n" + "\n".join(
                "{} ({})".format(entry["excerpt"], entry["location"]) for entry in matches
            ) + "\nThis is not a determination of irrelevance."
        )

    def _navigator_product_appearance(
        self, product_index: QModelIndex, source_index: QModelIndex, role: int,
    ) -> Tuple[bool, object]:
        matches = self._navigator_relevance_matches.get((
            QPersistentModelIndex(product_index), QPersistentModelIndex(source_index),
        ))
        if not matches:
            return False, None
        if role == Qt.ItemDataRole.ForegroundRole:
            return True, QColor("#9a5700")
        if role == Qt.ItemDataRole.FontRole:
            item = self.tree.itemFromIndex(source_index)
            if item is None:
                return False, None
            font = QFont(item.font(0))
            font.setBold(True)
            return True, font
        return True, self._product_relevance_tooltip(matches)

    def _prepare_navigator_relevance(self) -> None:
        matches_by_item: Dict[Tuple[QPersistentModelIndex, QPersistentModelIndex], List[dict]] = {}
        for index in range(self.tree.topLevelItemCount()):
            root = self.tree.topLevelItem(index)
            product = root.data(0, Qt.ItemDataRole.UserRole)
            if not isinstance(product, SubmissionModel) or not product.workspace_product:
                continue
            flags = self._product_relevance_flags.get(self._application_key(product), {})
            if not flags:
                continue
            product_index = QPersistentModelIndex(self.tree.indexFromItem(root))
            pending = [root] + self._product_application_items(product)
            visited: set[QPersistentModelIndex] = set()
            while pending:
                item = pending.pop()
                source_index = QPersistentModelIndex(self.tree.indexFromItem(item))
                if source_index in visited:
                    continue
                visited.add(source_index)
                pending.extend(item.child(i) for i in range(item.childCount()))
                path = self._relevance_item_path(item)
                matches = flags.get(self._document_key(path), []) if path is not None else []
                if matches:
                    matches_by_item[(product_index, source_index)] = matches
        self._navigator_relevance_matches = matches_by_item

    def _set_product_relevance_flags(self, application: SubmissionModel, findings: list[dict]) -> None:
        flags: Dict[str, List[dict]] = {}
        for finding in findings:
            flags.setdefault(self._document_key(Path(finding["path"])), []).append(finding)
        self._product_relevance_flags[self._application_key(application)] = flags
        self._apply_product_relevance(application)
        self._schedule_navigator_refresh()
        current = self.tree.currentItem()
        if current is not None and self._application_for_tree_item(current) is application:
            self._show_selection(current, None, update_viewer=False)

    def _product_relevance_identity(self, application: SubmissionModel) -> tuple[list[str], list[str]]:
        values = self._summary_values(application)
        numbers = [values["application_id"]] if values["application_id"] else []
        for metadata in [application.metadata] + [seq.metadata for seq in application.sequences]:
            if metadata is not None:
                numbers.extend(record.application_number for record in metadata.applications
                               if record.application_number)
        numbers = list(dict.fromkeys(numbers))
        names = []
        for value in (values["product_name"], application.product_id):
            value = value.strip()
            if (value and value.casefold() not in {"unknown product", "not provided"}
                    and not is_application_number(value)):
                if value not in names:
                    names.append(value)
        return names, numbers

    def _review_product_relevance(self) -> None:
        application = self._application_for_tree_item(self.tree.currentItem()) or self.application
        if application is None:
            QMessageBox.information(self, "Product Relevance Review", "Select an application first.")
            return
        names, numbers = self._product_relevance_identity(application)
        candidates = (_submission_search_documents(application)
                      if self.display_preferences.enabled("ectd") else [])
        candidates += self._search_event_candidates(application)
        records: Dict[str, dict] = {}
        for candidate in candidates:
            path = candidate.document_path
            if (path.is_dir() or not self._path_display_enabled(path)
                    or self._hidden_path(application, path, candidate.sequence_number)):
                continue
            key = self._document_key(path)
            if key not in records:
                records[key] = {"path": str(path), "title": candidate.document_title,
                                "metadata": candidate.metadata_text,
                                "metadata_only": candidate.metadata_only}
            else:
                records[key]["metadata"] += "\n" + candidate.metadata_text
                records[key]["metadata_only"] = records[key]["metadata_only"] and candidate.metadata_only
        def publish(findings: list[dict]) -> bool:
            if self._product_relevance_identity(application) != (names, numbers):
                self._set_product_relevance_flags(application, [])
                return False
            self._set_product_relevance_flags(application, findings)
            return True

        try:
            dialog = ProductRelevanceDialog(
                list(records.values()), names, numbers,
                RelevanceSettings(self.settings, self._summary_key(application), self.entity_data, application.folder_path),
                publish,
                lambda path, title: self._open_document_from_tree(path, title), self,
            )
        except ValueError as error:
            QMessageBox.warning(self, "Product Relevance Review", str(error))
            return
        dialog.exec()

    def _hidden_records_changed(self) -> None:
        for index in reversed(range(self.document_tabs.count())):
            if isinstance(self.document_tabs.widget(index), (SequenceComparisonPane, PdfComparisonPane)):
                self._close_document_tab(index)
        self._search_generation += 1
        self._search_debounce.stop()
        self._pending_search = None
        self._cancel_application_search()
        self._search_render_timer.stop()
        self._search_render_iterator = None
        self._search_hits = []
        self._application_search_hits = []
        self.search_results.clear()
        self.search_progress.hide()
        self.search_summary.setText("Hidden records changed; run the search again.")
        for state in self._loaded_applications.values():
            self._apply_hidden_records(state.model)
            selected = state.last_selected_item
            while selected is not None and selected is not state.tree_item:
                if selected.isHidden():
                    state.last_selected_item = state.tree_item
                    break
                selected = selected.parent()
        self._schedule_navigator_refresh()
        panes = {self.document_tabs.widget(i) for i in range(self.document_tabs.count())}
        panes.update(self._separate_document_windows)
        for pane in panes:
            if isinstance(pane, DocumentViewerPane):
                pane.stf_preview._render()
        self._sync_dock_search(self._active_document_pane)

    def _manage_hidden_records(self) -> None:
        dialog = ManageHiddenRecordsDialog(self.hidden_records, self._hidden_records_changed, self)
        dialog.exec()

    def _hide_tree_record(self, item: QTreeWidgetItem) -> None:
        record = self._hidden_record_for_item(item)
        if record is None:
            return
        application = self._application_for_tree_item(item)
        if application is None:
            return
        paths = set()
        pending = [] if record.kind == "study" else [item]
        while pending:
            current = pending.pop()
            payload = current.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
                if payload.node.document_path is not None and not payload.node.path_error:
                    paths.add(local_path(payload.node.document_path))
            elif isinstance(payload, LifecycleTreeItem):
                paths.add(local_path(payload.event.source_document))
            pending.extend(current.child(i) for i in range(current.childCount()))
        panes = {self.document_tabs.widget(i) for i in range(self.document_tabs.count())}
        panes.update(self._separate_document_windows)
        affected = []
        for pane in panes:
            if not isinstance(pane, DocumentViewerPane) or pane.document_source is None:
                continue
            if self._application_for_pane(pane) is not application:
                continue
            path = local_path(pane.document_source.origin_path)
            if (path in paths
                    or (record.kind == "embedded"
                        and isinstance(pane.document_source, EStarAttachmentSource)
                        and self._estar_attachment_hidden_key(pane.document_source) == record.key)
                    or (record.kind == "file" and str(path).casefold() == record.key)
                    or (record.kind in {"folder", "sequence"}
                        and path.is_relative_to(local_path(Path(record.location))))
                    or (record.kind == "study" and pane is self._active_document_pane
                        and pane.viewer_stack.currentWidget() is pane.stf_preview)):
                affected.append(pane)
        draft = any(editor.pages.currentIndex() == 1
                    for editor in self.regulatory_summary.findChildren(UserNotesEditor))
        if draft or any(pane.has_unsaved_changes() for pane in affected):
            answer = QMessageBox.question(
                self, "Hide Record", "Hiding this record will discard unsaved changes. Continue?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                return
        try:
            self.hidden_records.hide(record)
        except (OSError, ValueError) as error:
            logger.exception("Unable to hide record")
            QMessageBox.warning(self, "Unable to Hide Record", str(error))
            return
        for pane in affected:
            detached = self._separate_document_windows.get(pane)
            if detached is not None:
                detached.close()
            index = self.document_tabs.indexOf(pane)
            if index >= 0:
                self._close_document_tab(index)
        self._hidden_records_changed()
        self.tree.setCurrentItem(self._loaded_applications[self._application_key(application)].tree_item)

    def _navigator_order_key(self, item: QTreeWidgetItem, application: SubmissionModel) -> tuple:
        if self.navigator_view_mode.currentIndex() != 0:
            return (0,)
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, SubmissionSequence):
            event = self._sequence_lifecycle_event(application.folder_path, payload)
        elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            event = payload.event
        else:
            return (True, date.max)
        return (event.event_date is None, event.event_date or date.max)

    def _navigator_application_label(self, application: SubmissionModel) -> str:
        number = self._summary_values(application)["application_id"].strip()
        if not number:
            return "eCTD Application: " + application.folder_path.name
        if number.isdigit():
            for metadata in [application.metadata] + [sequence.metadata for sequence in application.sequences]:
                if metadata is not None:
                    for record in metadata.applications:
                        if record.application_number == number and record.application_type:
                            return normalize_application_id("{} {}".format(record.application_type, number))
        return number

    def _navigator_product_suffix(self, product: SubmissionModel, rows: List[HistoryRow]) -> str:
        identifiers: dict[tuple[str, str], str] = {}
        known_owners: set[str] = set()

        def add_ids(value: str, owner: str) -> None:
            for part in value.split(";"):
                if not part.strip():
                    continue
                try:
                    identifier = normalize_application_id(part)
                except ValueError:
                    logger.warning("Unable to use invalid application ID in product navigator: %r", part)
                    continue
                kind, number = identifier.split(" ", 1)
                number_key = (number.lstrip("0") or "0") if number.isdecimal() else number.casefold()
                key = (kind.casefold(), number_key)
                previous = identifiers.get(key)
                if previous is None or (number.isdecimal() and len(number) < len(previous.split(" ", 1)[1])):
                    identifiers[key] = identifier
                known_owners.add(owner)

        for row in rows:
            owner = self._loaded_applications.get(row.application_key)
            if (row.is_sequence and owner is not None
                    and "application_id" in self._summary_overrides(owner.model)
                    and "application_id" not in row.event.user_override_values):
                continue
            add_ids(row.application_id, row.application_key)

        product_key = self._application_key(product)
        state = self._loaded_applications.get(product_key)
        owners = [product_key] + (state.ectd_children if state is not None else [])
        incomplete = False
        for key in owners:
            owner = self._loaded_applications.get(key)
            if owner is None:
                continue
            application = owner.model
            if "application_id" in self._summary_overrides(application):
                add_ids(self._summary_values(application)["application_id"], key)
            else:
                evidence = structured_application_ids(
                    (entry.application_type or "", entry.application_number or "")
                    for metadata in [application.metadata] + [seq.metadata for seq in application.sequences]
                    if metadata is not None for entry in metadata.applications
                )
                incomplete = incomplete or evidence.needs_review
                add_ids(evidence.identifier, key)

        if len(identifiers) > 1:
            return " (multiple)"
        if len(identifiers) == 1:
            if incomplete or (product.workspace_product and any(
                self._document_key(path) not in known_owners for path in product.ectd_sources
            )):
                return ""
            return " ({})".format(next(iter(identifiers.values())))
        return ""

    def _restore_navigator_columns(self) -> None:
        def parse_columns(raw: object) -> tuple[list[str], list[str], dict[str, int]]:
            return parse_navigator_columns(
                raw, set(ProductNavigatorModel.HEADERS), self.navigator_tree.header().maximumSectionSize())

        raw = self.preference_settings.value("navigator/columns", validator=parse_columns)
        if raw is None:
            return
        try:
            order, hidden, widths = parse_columns(raw)
        except (ValueError, TypeError) as error:
            logger.warning("Unable to restore navigator columns: %s", error)
            QTimer.singleShot(0, lambda: self.statusBar().showMessage(
                "Unable to restore navigator columns; using defaults.", 10000
            ))
            return
        self._navigator_column_order = order + [field for field in self._navigator_column_order if field not in order]
        self._navigator_hidden_columns = set(hidden)
        self._navigator_column_widths.update(widths)

    def _save_navigator_columns(self) -> None:
        value = json.dumps({
            "order": self._navigator_column_order,
            "hidden": [field for field in self._navigator_column_order if field in self._navigator_hidden_columns],
            "widths": self._navigator_column_widths,
        })
        if not self.preference_settings.set_values({"navigator/columns": value}):
            logger.error("Unable to save navigator columns.")
            self.statusBar().showMessage("Unable to save navigator columns. Check user settings permissions.", 10000)

    def _apply_navigator_columns(self) -> None:
        header = self.navigator_tree.header()
        model = self.navigator_model
        sort_field = model.columns[model.sort_column]
        visible = [field for field in self._navigator_column_order if field not in self._navigator_hidden_columns]
        hidden = [field for field in self._navigator_column_order if field in self._navigator_hidden_columns]
        model.columns = visible + hidden
        model.sn_visible = "sn" in visible
        model.sort_column = model.columns.index(sort_field)
        with QSignalBlocker(header):
            for logical in range(len(model.columns)):
                header.moveSection(header.visualIndex(logical), logical)
                header.setSectionHidden(logical, False)
                header.resizeSection(logical, self._navigator_column_widths[model.columns[logical]])
                header.setSectionHidden(logical, model.columns[logical] in self._navigator_hidden_columns)
            header.setSortIndicator(model.sort_column, model.sort_order)
        model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(model.columns) - 1)
        self._schedule_navigator_refresh()

    def _navigator_header_moved(self, *_args: object) -> None:
        header = self.navigator_tree.header()
        if isinstance(header, NavigatorHeader) and header.interacting:
            self._navigator_header_move_pending = True
            return
        self._finish_navigator_header_move()

    def _navigator_header_released(self) -> None:
        if self._navigator_header_move_pending:
            self._navigator_header_move_pending = False
            self._finish_navigator_header_move()

    def _finish_navigator_header_move(self) -> None:
        header = self.navigator_tree.header()
        model = self.navigator_model
        visible = iter(model.columns[header.logicalIndex(position)] for position in range(header.count())
                       if not header.isSectionHidden(header.logicalIndex(position)))
        self._navigator_column_order = [
            field if field in self._navigator_hidden_columns else next(visible)
            for field in self._navigator_column_order
        ]
        self._apply_navigator_columns()
        self._navigator_columns_save_timer.start()

    def _navigator_header_resized(self, logical: int, _old_size: int, new_size: int) -> None:
        if new_size > 0:
            self._navigator_column_widths[self.navigator_model.columns[logical]] = new_size
            self._navigator_columns_save_timer.start()

    def _set_navigator_column_visible(self, field: str, visible: bool) -> None:
        if visible:
            self._navigator_hidden_columns.discard(field)
        elif len(self._navigator_hidden_columns) < len(ProductNavigatorModel.HEADERS) - 1:
            self._navigator_hidden_columns.add(field)
        else:
            return
        self._apply_navigator_columns()
        self._navigator_columns_save_timer.start()

    def _reset_navigator_columns(self) -> None:
        self._navigator_columns_save_timer.stop()
        self._navigator_header_move_pending = False
        self._navigator_column_order = list(ProductNavigatorModel.HEADERS)
        self._navigator_hidden_columns.clear()
        self._navigator_column_widths = self._navigator_default_column_widths.copy()
        self.navigator_model.sort_column = self.navigator_model.columns.index("date")
        self.navigator_model.sort_order = Qt.SortOrder.AscendingOrder
        self._apply_navigator_columns()
        self._save_navigator_columns()

    def _set_navigator_filters(self, filters: HistoryFilters) -> None:
        self.navigator_model.filters = filters
        self.navigator_model.headerDataChanged.emit(
            Qt.Orientation.Horizontal, 0, len(self.navigator_model.columns) - 1
        )
        self._navigator_refresh_timer.stop()
        self._refresh_navigator_projection()

    def _clear_navigator_filters(self) -> None:
        self._set_navigator_filters(HistoryFilters())

    def _clear_navigator_filter(self, field: str) -> None:
        defaults = HistoryFilters()
        names = {
            "date": ("date_mode", "date_from", "date_to", "low_confidence"),
            "sn": ("sn",), "title": ("title", "title_mode"),
            "application_id": ("application_ids",), "region": ("regions",),
        }
        self._set_navigator_filters(replace(
            self.navigator_model.filters,
            **{name: getattr(defaults, name) for name in names[field]},
        ))

    def _edit_navigator_filter(self, field: str) -> None:
        regions = {record.region for record in self.navigator_model._records.values()}
        dialog = HistoryFilterDialog(field, self.navigator_model.filters, regions, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._set_navigator_filters(dialog.filters)

    def _create_navigator_columns_menu(self) -> QMenu:
        menu = QMenu(self.navigator_tree)
        menu.addSection("Show Columns")
        for field, title in ProductNavigatorModel.HEADERS.items():
            action = menu.addAction("Serial Number" if field == "sn" else title)
            action.setCheckable(True)
            action.setChecked(field not in self._navigator_hidden_columns)
            action.setEnabled(not action.isChecked()
                              or len(self._navigator_hidden_columns) < len(ProductNavigatorModel.HEADERS) - 1)
            action.triggered.connect(lambda checked, key=field: self._set_navigator_column_visible(key, checked))
        menu.addSeparator()
        filters = menu.addMenu("Filter Records")
        active = self.navigator_model.filters.active_fields()
        for field, title in ProductNavigatorModel.HEADERS.items():
            action = filters.addAction(("Serial Number" if field == "sn" else title) + (" *" if field in active else ""))
            action.triggered.connect(lambda _checked=False, key=field: self._edit_navigator_filter(key))
        if active:
            filters.addSeparator()
            for field, title in ProductNavigatorModel.HEADERS.items():
                if field in active:
                    action = filters.addAction("Clear " + ("Serial Number" if field == "sn" else title) + " Filter")
                    action.triggered.connect(lambda _checked=False, key=field: self._clear_navigator_filter(key))
        clear = menu.addAction("Clear Filters")
        clear.setEnabled(bool(active))
        clear.triggered.connect(self._clear_navigator_filters)
        menu.addAction("Reset Columns to Default Layout").triggered.connect(self._reset_navigator_columns)
        return menu

    def _show_navigator_columns_menu(self, position: QPoint) -> None:
        menu = self._create_navigator_columns_menu()
        menu.exec(self.navigator_tree.header().viewport().mapToGlobal(position))
        menu.deleteLater()

    def _schedule_navigator_refresh(self, *_args: object) -> None:
        if not self._closing and not self._navigator_refresh_timer.isActive():
            self._navigator_refresh_timer.start()

    @timed("navigator refresh")
    @profiled(NAVIGATOR_STEPS)
    def _refresh_navigator_projection(self) -> None:
        self._syncing_navigator = True
        updates_enabled = self.navigator_tree.updatesEnabled()
        vertical_position = self.navigator_tree.verticalScrollBar().value()
        horizontal_position = self.navigator_tree.horizontalScrollBar().value()
        self.navigator_tree.setUpdatesEnabled(False)
        try:
            self._prepare_navigator_relevance()
            with profile_step("navigator record retrieval"):
                rows = self._collect_history_rows()
            with profile_step("navigator model population"):
                self.navigator_model.rebuild(
                    rows,                     self.navigator_view_mode.currentIndex() == 0,
                    self.navigator_view_mode.currentIndex() in (1, 3),
                    self._product_order_ranks(),
                )
            rendering_started = time.perf_counter()
            timeline = self.navigator_view_mode.currentIndex() == 0
            active = bool(self.navigator_model.filters.active_fields())
            total = len(self.navigator_model._records)
            matched = total - len(self.navigator_model._filtered_records)
            pending = [(self.navigator_model.index(i, 0), False)
                       for i in reversed(range(self.navigator_model.rowCount()))]
            expanded = []
            with QSignalBlocker(self.navigator_tree):
                while pending:
                    index, ancestor_hidden = pending.pop()
                    source = self.navigator_model.mapToSource(index)
                    item = self.tree.itemFromIndex(source)
                    if item is None:
                        continue
                    hidden = ancestor_hidden or item.isHidden()
                    if index.isValid():
                        record = self.navigator_model._records.get(QPersistentModelIndex(source))
                        if record is None:
                            self.navigator_tree.setFirstColumnSpanned(index.row(), index.parent(), True)
                        if hidden:
                            self.navigator_tree.setRowHidden(index.row(), index.parent(), True)
                        if item.isExpanded():
                            expanded.append(index)
                    pending.extend((self.navigator_model.index(i, 0, index), hidden)
                                   for i in reversed(range(self.navigator_model.rowCount(index))))
                for index in expanded:
                    self.navigator_tree.setExpanded(index, True)
            self.navigator_filter_status.setVisible(active)
            self.navigator_clear_filters.setVisible(active)
            self.navigator_filter_status.setText(
                f"Showing {matched} of {total} records" if timeline
                else "Record filters apply in Chronology View"
            )
            profile_elapsed("navigator rendering preparation", rendering_started)
        finally:
            self._syncing_navigator = False
            self.navigator_tree.setUpdatesEnabled(updates_enabled)
        self._sync_navigator_selection()
        self.navigator_tree.verticalScrollBar().setValue(vertical_position)
        self.navigator_tree.horizontalScrollBar().setValue(horizontal_position)

    def _navigator_index_for_item(self, item: Optional[QTreeWidgetItem]) -> QModelIndex:
        while item is not None:
            index = self.navigator_model.mapFromSource(self.tree.indexFromItem(item))
            if index.isValid():
                return index
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, SubmissionModel):
                product = self._associated_product(payload)
                if product is not None:
                    state = self._loaded_applications[self._application_key(product)]
                    if state.tree_item is not None:
                        return self.navigator_model.mapFromSource(self.tree.indexFromItem(state.tree_item))
            item = item.parent()
        return QModelIndex()

    def _sync_navigator_selection(self, *_args: object) -> None:
        if self._syncing_navigator:
            return
        selection = self.navigator_tree.selectionModel()
        selected = QItemSelection()
        for item in self.tree.selectedItems():
            index = self._navigator_index_for_item(item)
            if index.isValid():
                selected.select(index, index)
        current = self._navigator_index_for_item(self.tree.currentItem())
        with QSignalBlocker(selection):
            selection.select(selected, QItemSelectionModel.SelectionFlag.ClearAndSelect
                             | QItemSelectionModel.SelectionFlag.Rows)
            selection.setCurrentIndex(current, QItemSelectionModel.SelectionFlag.NoUpdate)
        if current.isValid():
            self.navigator_model.preferred_product = QPersistentModelIndex(self.navigator_model.productIndex(current))
            self.navigator_tree.scrollTo(current)

    def _navigator_selection_changed(self, *_args: object) -> None:
        if self._syncing_navigator:
            return
        selected = QItemSelection()
        for index in self.navigator_tree.selectionModel().selectedRows():
            source = self.navigator_model.mapToSource(index)
            if source.isValid():
                selected.select(source, source)
        self._syncing_navigator = True
        try:
            self.tree.selectionModel().select(
                selected, QItemSelectionModel.SelectionFlag.ClearAndSelect
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        finally:
            self._syncing_navigator = False

    def _navigator_current_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if self._syncing_navigator:
            return
        item = self.tree.itemFromIndex(self.navigator_model.mapToSource(current))
        same_source = item is not None and self.tree.currentItem() is item
        self.navigator_model.preferred_product = QPersistentModelIndex(self.navigator_model.productIndex(current))
        self._syncing_navigator = True
        try:
            self.tree.setCurrentItem(item, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
        finally:
            self._syncing_navigator = False
        if same_source:
            self._update_navigator_context(item)

    def _update_navigator_context(self, item: QTreeWidgetItem) -> None:
        application = self._application_for_tree_item(item)
        if application is not None:
            self.setWindowTitle("URV - {}".format(self._product_display_name(application)))
        self._show_selection(item, None, update_viewer=False)

    def _sync_navigator_expansion(self, item: QTreeWidgetItem) -> None:
        if self._syncing_navigator:
            return
        index = self.navigator_model.mapFromSource(self.tree.indexFromItem(item))
        if index.isValid():
            with QSignalBlocker(self.navigator_tree):
                self.navigator_tree.setExpanded(index, item.isExpanded())

    def _navigator_expanded(self, index: QModelIndex) -> None:
        item = self.tree.itemFromIndex(self.navigator_model.mapToSource(index))
        if item is not None:
            item.setExpanded(True)

    def _navigator_collapsed(self, index: QModelIndex) -> None:
        item = self.tree.itemFromIndex(self.navigator_model.mapToSource(index))
        if item is not None:
            item.setExpanded(False)

    def _navigator_clicked(self, index: QModelIndex) -> None:
        item = self.tree.itemFromIndex(self.navigator_model.mapToSource(index))
        if item is not None:
            self._on_tree_item_clicked(item, index.column())

    def _show_navigator_context_menu(self, position: QPoint) -> None:
        index = self.navigator_tree.indexAt(position)
        item = self.tree.itemFromIndex(self.navigator_model.mapToSource(index))
        if index.isValid():
            selection = self.navigator_tree.selectionModel()
            if selection.isSelected(index) and len(selection.selectedRows()) > 1:
                selection.setCurrentIndex(index, QItemSelectionModel.SelectionFlag.NoUpdate)
            else:
                self.navigator_tree.setCurrentIndex(index)
        self._create_tree_context_menu(item).exec(self.navigator_tree.viewport().mapToGlobal(position))

    @staticmethod
    def _is_metadata_export_record(item: QTreeWidgetItem) -> bool:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        return (
            isinstance(payload, (SubmissionSequence, LifecycleTreeItem, EStarFormSelection,
                                 EStarAttachmentSelection, ContainedRecord, ZipEntrySource, StudySelection))
            or isinstance(payload, NonEctdFolder) and not payload.is_unindexed_group
            or isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode)
        )

    def _metadata_export_selection(self) -> list[QPersistentModelIndex]:
        def position(index: QModelIndex) -> tuple[int, ...]:
            rows = []
            while index.isValid():
                rows.append(index.row())
                index = index.parent()
            return tuple(reversed(rows))

        selected = sorted(self.navigator_tree.selectionModel().selectedRows(), key=position)
        result = []
        for index in selected:
            source = self.navigator_model.mapToSource(index)
            item = self.tree.itemFromIndex(source)
            if item is not None and not item.isHidden() and self._is_metadata_export_record(item):
                result.append(QPersistentModelIndex(source))
        return result

    def _metadata_export_record(self, index: QPersistentModelIndex, fields: tuple[str, ...]) -> ExportRecord:
        if not index.isValid():
            raise ValueError("A selected record is no longer available. Select the records again.")
        item = self.tree.itemFromIndex(QModelIndex(index))
        if item is None or item.isHidden() or not self._is_metadata_export_record(item):
            raise ValueError("A selected record is no longer available. Select the records again.")
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        application = self._application_for_tree_item(item)
        event = None
        path = None
        sequence_number = None
        title = item.text(0)
        file_format = None
        author = description = None
        if isinstance(payload, SubmissionSequence):
            if application is None:
                raise ValueError("A selected record's application is no longer loaded.")
            event = self._sequence_lifecycle_event(application.folder_path, payload)
            path = event.source_document
            sequence_number = payload.number
            file_format = "Folder"
        elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            event = payload.event
            path = event.source_document
            file_format = "Folder" if event.is_folder else event.record_format
        elif isinstance(payload, SubmissionNodeSelection):
            node = payload.node
            title = node.title
            path = node.document_path if node.has_reference and not node.path_error else None
            if path is not None:
                file_format = record_format(path)
                author = (payload.metadata.sponsor if payload.metadata is not None
                          and any(name == "admin" for name, _ in payload.section_context)
                          else node.metadata.attributes.get("author"))
                description = node.metadata.attributes.get("description")
        elif isinstance(payload, StudySelection):
            title = payload.study.title
            path = payload.study.revisions[-1].record.document.document_path
            file_format = "XML"
            description = "Study ID: " + payload.study.study_id
        elif isinstance(payload, EStarFormSelection):
            file_format = "eSTAR"
        elif isinstance(payload, EStarAttachmentSelection):
            title = payload.attachment.name
            file_format = record_format(Path(title))
            description = payload.attachment.description
        elif isinstance(payload, (ContainedRecord, ZipEntrySource)):
            title = payload.name
            file_format = record_format(Path(title))

        if (isinstance(payload, (SubmissionNodeSelection, StudySelection))
                and application is not None and path is not None):
            cached = self._record_metadata_cache.get((application.folder_path.absolute(), path.absolute()))
            if cached is not None:
                try:
                    if cached[0] == self._record_file_stamp(path, application.folder_path):
                        event = cached[1]
                except (OSError, ValueError) as error:
                    logger.warning("Unable to validate cached record metadata: %s", error)
        if event is not None:
            if not isinstance(payload, (SubmissionNodeSelection, StudySelection)):
                title = event.event_title
            author = author or event.author
            description = description or event.description
        record_date = event.event_date if event is not None else None
        if isinstance(payload, SubmissionNodeSelection) and application is not None and path is not None:
            prefix = self.metadata_store._event_key(application.folder_path, path)
            for name in ("title", "author", "description", "date"):
                key = prefix + "/" + name
                if not self.settings.contains(key):
                    continue
                value = str(self.settings.value(key, ""))
                if name == "title":
                    title = value
                elif name == "author":
                    author = value
                elif name == "description":
                    description = value
                else:
                    record_date = date.fromisoformat(value) if value else None
        status = notes = None
        if application is not None and path is not None and ("status" in fields or "user_notes" in fields):
            default_status = ("Planned" if sequence_number is None
                              and self._content_area_for_path(path) == "submissions_planning"
                              else "Completed")
            if "status" in fields:
                status = self.metadata_store.get_status(application.folder_path, path, sequence_number,
                                                        default_status=default_status)
            if "user_notes" in fields:
                notes = self.metadata_store.get_user_notes(application.folder_path, path, sequence_number)
        cached_text = (self._text_cache.get(self._document_key(path))
                       if path is not None and "parsed_text" in fields else None)
        return ExportRecord(
            title=title, file_format=file_format, status=status,
            record_date=record_date,
            author=author, description=description, file_path=str(path.absolute()) if path is not None else None,
            user_notes=notes, parsed_text=cached_text,
        )

    def _export_selected_metadata(self) -> None:
        try:
            selected = self._metadata_export_selection()
            if not selected:
                raise ValueError("Select one or more records in the navigator.")
            roots = tuple(self._export_roots())
        except (OSError, ValueError, CorrespondenceError) as error:
            QMessageBox.warning(self, "Export Metadata to JSON", str(error))
            return
        dialog = MetadataExportDialog(
            len(selected), lambda index, fields: self._metadata_export_record(selected[index], fields), roots, self,
        )
        dialog.exec()

    def _collect_history_rows(self) -> List[HistoryRow]:
        rows: List[HistoryRow] = []
        seen_sequences: set[tuple[str, str]] = set()
        content_roots: Dict[str, set[Path]] = {}
        application_keys: Dict[int, str] = {}

        def application_key(application: SubmissionModel) -> str:
            identity = id(application)
            if identity not in application_keys:
                application_keys[identity] = self._application_key(application)
            return application_keys[identity]

        def append_sequence(application: SubmissionModel, sequence: SubmissionSequence,
                            index: QPersistentModelIndex) -> None:
            key = application_key(application)
            identity = (key, sequence.number)
            if identity in seen_sequences or sequence.number in self._hidden_visibility(application).sequences:
                return
            seen_sequences.add(identity)
            metadata = sequence.metadata
            event = self._sequence_lifecycle_event(application.folder_path, sequence)
            region = "US" if metadata is not None and sequence.format_version == "3.2.2" else ""
            rows.append(HistoryRow(
                event, key, event.application_id, region, sequence.number, index, True,
            ))

        pending = [(self.tree.topLevelItem(i), None, False)
                   for i in reversed(range(self.tree.topLevelItemCount()))]
        while pending:
            item, application, in_record_folder = pending.pop()
            if item.isHidden():
                continue
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, NonEctdFolder) and payload.is_unindexed_group:
                continue
            if isinstance(payload, SubmissionModel):
                application = payload
                key = application_key(application)
                content_roots[key] = {local_path(path) for path in self._configured_content_roots(application)}
            if application is not None:
                key = application_key(application)
                index = QPersistentModelIndex(self.tree.indexFromItem(item))
                if isinstance(payload, SubmissionSequence):
                    append_sequence(application, payload, index)
                    continue
                elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                    event = payload.event
                    grouping_folder = (isinstance(payload, NonEctdFolder)
                                       and local_path(payload.path) in content_roots[key])
                    supporting_file = (isinstance(payload, LifecycleTreeItem) and in_record_folder
                                       and event.event_type in {"Document", "PDF Document", "Reference Document"}
                                       and "type" not in event.user_override_values)
                    if not grouping_folder and not supporting_file:
                        rows.append(HistoryRow(
                            event, key, event.application_id, "", event.associated_sequence or "", index,
                        ))
                    if isinstance(payload, LifecycleTreeItem):
                        continue
                    in_record_folder = in_record_folder or not grouping_folder
                elif isinstance(payload, DmsNavigationDocument) and payload.chronology:
                    evidence = payload.reference.earliest_date
                    if evidence is not None:
                        confidence = DateConfidence.__members__.get(evidence.confidence.upper(), DateConfidence.UNKNOWN)
                        status = (DateStatus.NEEDS_VERIFICATION if confidence is DateConfidence.LOW
                                  else DateStatus.HIGH_CONFIDENCE if confidence is DateConfidence.HIGH
                                  else DateStatus.UNKNOWN)
                        date_evidence = DateEvidence(evidence.day, confidence, payload.source.name,
                                                     evidence.field, evidence.provenance, status)
                        event = DmsHistoryEvent(payload.reference.title + " [" + payload.source.name + "]",
                                                evidence.day, date_evidence)
                        rows.append(HistoryRow(event, key, "", "", "", index))
                    continue
                elif isinstance(payload, SubmissionNodeSelection):
                    continue
            pending.extend((item.child(i), application, in_record_folder)
                           for i in reversed(range(item.childCount())))

        return rows

    def _update_history_notice(self) -> None:
        self.history_notice.setVisible(
            self.navigator_view_mode.currentIndex() != 0
            and (self.display_preferences.enabled("ectd") or self.display_preferences.enabled("estar"))
        )

    def _navigator_view_changed(self, _index: int) -> None:
        self._update_history_notice()
        selected_item = self.tree.currentItem()
        selected_application = self._application_for_tree_item(selected_item)
        selected_payload = selected_item.data(0, Qt.ItemDataRole.UserRole) if selected_item is not None else None
        selected_payloads = []
        for item in self.tree.selectedItems():
            application = self._application_for_tree_item(item)
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if application is not None and payload is not None:
                selected_payloads.append((self._application_key(application), payload))
        expanded = {
            key: {path for item, path in self._tree_items_by_path(state.tree_item) if item.isExpanded()}
            for key, state in self._loaded_applications.items() if state.tree_item is not None
        }
        vertical_position = self.navigator_tree.verticalScrollBar().value()
        horizontal_position = self.navigator_tree.horizontalScrollBar().value()
        self.tree.setCurrentItem(None)
        for state in self._loaded_applications.values():
            state.last_selected_item = None
            if self.navigator_view_mode.currentIndex() == 2:
                state.study_catalog = None
                state.study_error = ""
            self._refresh_lifecycle_tree(state.model, state.tree_item, reuse_content=True)
        with QSignalBlocker(self.tree):
            for key, state in self._loaded_applications.items():
                if state.tree_item is not None:
                    for item, path in self._tree_items_by_path(state.tree_item):
                        item.setExpanded(path in expanded.get(key, set()))

        def find_selection(state: LoadedApplicationState, wanted: object) -> Optional[QTreeWidgetItem]:
            fallback = None
            if state.tree_item is not None:
                for item, _path in self._tree_items_by_path(state.tree_item):
                    payload = item.data(0, Qt.ItemDataRole.UserRole)
                    if payload == wanted:
                        return item
                    if (isinstance(payload, DmsNavigationDocument)
                            and isinstance(wanted, DmsNavigationDocument)
                            and payload.reference.identity == wanted.reference.identity):
                        fallback = item
            return fallback

        if selected_application is not None:
            state = self._loaded_applications[self._application_key(selected_application)]
            selected = find_selection(state, selected_payload) if selected_payload is not None else None
            self.tree.setCurrentItem(selected or state.tree_item)
        with QSignalBlocker(self.tree):
            for key, payload in selected_payloads:
                state = self._loaded_applications.get(key)
                item = find_selection(state, payload) if state is not None else None
                if item is not None:
                    item.setSelected(True)
        self._sync_navigator_selection()
        self.navigator_tree.verticalScrollBar().setValue(vertical_position)
        self.navigator_tree.horizontalScrollBar().setValue(horizontal_position)
        self._update_lifecycle_warnings()
        self.tree.resizeColumnToContents(0)

    def _show_study_inventory_report(self) -> None:
        if not self.display_preferences.enabled("ectd") or not self._loaded_applications:
            QMessageBox.warning(self, "Study Inventory Unavailable", "Enable eCTD in Display and load an application first.")
            return
        applications = [
            (state.model.product_id, state.model)
            for state in self._loaded_applications.values()
        ]
        counts = Counter(name.casefold() for name, _ in applications)
        applications = [
            (name + " (" + str(model.folder_path) + ")" if counts[name.casefold()] > 1 else name, model)
            for name, model in applications
        ]
        dialog = StudyInventoryDialog(
            applications, self, self._export_roots(),
            self._application_for_tree_item(self.tree.currentItem()) or self.application,
            hidden_records={self._application_key(model): tuple(self.hidden_records.for_application(model.folder_path))
                            for _, model in applications},
        )
        dialog.exec()

    def _add_study_view(self, state: LoadedApplicationState, parent: QTreeWidgetItem) -> None:
        if state.study_catalog is not None:
            self._populate_study_nodes(state, parent)
            return
        state.study_loading_item = QTreeWidgetItem(["Loading study metadata..."])
        parent.addChild(state.study_loading_item)
        if state.study_task is None:
            task = StudyTask(state.model)
            state.study_task = task
            self._study_tasks.add(task)
            task.signals.completed.connect(self._study_catalog_loaded)
            QThreadPool.globalInstance().start(task)

    def _study_catalog_loaded(
        self, task: StudyTask, catalog: Optional[StudyCatalog], _metadata: object,
        _source: str, error: str,
    ) -> None:
        self._study_tasks.discard(task)
        if task.application is None:
            return
        state = self._loaded_applications.get(self._application_key(task.application))
        if state is None or state.model is not task.application or state.study_task is not task:
            return
        state.study_task = None
        state.study_catalog = catalog
        state.study_error = error
        if (self.navigator_view_mode.currentIndex() == 2
                and self.display_preferences.enabled("ectd") and state.tree_item is not None):
            if state.study_loading_item is not None:
                index = state.tree_item.indexOfChild(state.study_loading_item)
                if index >= 0:
                    state.tree_item.takeChild(index)
                state.study_loading_item = None
            # Insert studies only: do not detach plans/non-eCTD items or discard
            # an inline notes draft while the background catalog finishes.
            self._populate_study_nodes(state, state.tree_item)
            self._apply_hidden_records(state.model)
        self._update_lifecycle_warnings()

    def _populate_study_nodes(self, state: LoadedApplicationState, parent: QTreeWidgetItem) -> None:
        catalog = state.study_catalog
        if catalog is None or not catalog.studies:
            label = ("Unable to load studies: " + state.study_error if state.study_error
                     else "Study View unavailable; see findings."
                     if catalog and catalog.warnings and any(s.format_version == "4.0" for s in state.model.sequences)
                     else "No Study Tagging Files found.")
            parent.insertChild(0, QTreeWidgetItem([label]))
            return
        for index, study in enumerate(catalog.studies):
            item = QTreeWidgetItem([study.study_id + (" - " + study.title if study.title else "")])
            item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
            item.setData(0, Qt.ItemDataRole.UserRole, StudySelection(study))
            item.setToolTip(0, _plain_tooltip(study.key + (
                "\n" + "\n".join(study.findings) if study.findings else ""
            )))
            parent.insertChild(index, item)
            tag_groups: dict[str, QTreeWidgetItem] = {}
            for document in study.current_documents:
                record = document.record
                if record is None:
                    continue
                tags = tuple(dict.fromkeys(tag.name for tag in document.reference.tags if tag.name))
                for tag in tags or ("Untagged Documents",):
                    if tag not in tag_groups:
                        group = QTreeWidgetItem([tag])
                        group.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
                        item.addChild(group)
                        tag_groups[tag] = group
                    self._add_node(
                        tag_groups[tag], record.document, record.sequence.number,
                        [(section.label, section.metadata.attributes) for section in record.sections],
                        record.sequence.metadata,
                    )
            history = QTreeWidgetItem(["Document History"])
            history.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
            item.addChild(history)
            sequences: dict[str, QTreeWidgetItem] = {}
            for document in study.documents:
                record = document.record
                if record is None:
                    warning = QTreeWidgetItem([document.title + " - Unresolved"])
                    warning.setToolTip(0, _plain_tooltip("\n".join(document.findings)))
                    history.addChild(warning)
                    continue
                number = record.sequence.number
                if number not in sequences:
                    group = QTreeWidgetItem(["Sequence " + number])
                    group.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True, sequence_number=number)))
                    history.addChild(group)
                    sequences[number] = group
                group = sequences[number]
                previous_count = group.childCount()
                self._add_node(
                    group, record.document, number,
                    [(section.label, section.metadata.attributes) for section in record.sections],
                    record.sequence.metadata,
                )
                if group.childCount() > previous_count:
                    leaf = group.child(group.childCount() - 1)
                    leaf.setText(0, leaf.text(0) + " [" + (record.operation or "new") + " / " + record.status + "]")
            stfs = QTreeWidgetItem(["Study Tagging Files"])
            stfs.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
            item.addChild(stfs)
            for revision in study.revisions:
                record = revision.record
                self._add_node(
                    stfs, record.document, record.sequence.number,
                    [(section.label, section.metadata.attributes) for section in record.sections],
                    record.sequence.metadata,
                )

    def _update_lifecycle_warnings(self) -> None:
        if self.navigator_view_mode.currentIndex() == 2:
            count = sum(len(state.study_catalog.warnings) if state.study_catalog else bool(state.study_error)
                        for state in self._loaded_applications.values())
            self.lifecycle_warnings_button.setText("Study View: {} finding(s) - Details".format(count))
            self.lifecycle_warnings_button.setVisible(count > 0)
            return
        count = sum(
            len(state.lifecycle_result.warnings)
            for state in self._loaded_applications.values()
            if state.lifecycle_result is not None
        )
        mode = self.navigator_view_mode.currentIndex()
        self.lifecycle_warnings_button.setText(
            ("Current CMC View incomplete: {} warning(s) - Details"
             if mode == 3 else "Current View incomplete: {} warning(s) - Details").format(count)
        )
        self.lifecycle_warnings_button.setVisible(mode in (1, 3) and count > 0)

    def _show_lifecycle_warnings(self) -> None:
        if self.navigator_view_mode.currentIndex() == 2:
            messages = [
                state.model.product_id + ":\n" + (
                    "\n".join(state.study_catalog.warnings) if state.study_catalog else state.study_error
                )
                for state in self._loaded_applications.values()
                if (state.study_catalog and state.study_catalog.warnings) or state.study_error
            ]
            if messages:
                QMessageBox.warning(self, "Study View Findings",
                                    "Informational findings, not formal regulatory validation.\n\n" + "\n\n".join(messages))
            return
        messages = []
        for state in self._loaded_applications.values():
            result = state.lifecycle_result
            if result is not None and result.warnings:
                messages.append("{}:\n{}".format(
                    state.model.product_id, "\n".join(result.warnings)
                ))
        if messages:
            cmc = self.navigator_view_mode.currentIndex() == 3
            QMessageBox.warning(
                self,
                "Current CMC View Lifecycle Warnings" if cmc else "Current View Lifecycle Warnings",
                "Some lifecycle operations could not be resolved. "
                + ("Current CMC View may be incomplete or include superseded documents.\n\n"
                   if cmc else "Current View may be incomplete or include superseded documents.\n\n")
                + "\n\n".join(messages),
            )

    def _add_current_node(
        self, parent: QTreeWidgetItem, node: CurrentSection | LifecycleRecord,
        section_context: List[Tuple[str, Dict[str, str]]],
        hidden_ancestors: Tuple[str, ...] = (),
    ) -> None:
        for _ in self._add_current_node_steps(parent, node, section_context, hidden_ancestors):
            pass

    def _add_current_node_steps(
        self, parent: QTreeWidgetItem, node: CurrentSection | LifecycleRecord,
        section_context: List[Tuple[str, Dict[str, str]]],
        hidden_ancestors: Tuple[str, ...] = (),
    ) -> Generator[None, None, None]:
        if isinstance(node, LifecycleRecord):
            yield from self._add_node_steps(
                parent, node.document, node.sequence.number,
                section_context, node.sequence.metadata, hidden_ancestors,
            )
            return
        yield
        section = node.section
        context = section_context + [(section.label, section.metadata.attributes)]
        if _is_fda_regional_wrapper(context):
            ancestors = hidden_ancestors + (section_key(node.sequence.number, context),)
            for child in node.children:
                yield from self._add_current_node_steps(parent, child, context, ancestors)
            return
        item = QTreeWidgetItem([
            format_navigator_display_name(
                section.label, xml_title=section.xml_title
                or section.metadata.attributes.get("title"),
            )
        ])
        item.setIcon(0, getNodeIcon(NavigatorNode(
            is_folder=True, ectd_sections=tuple(label for label, _ in context),
        )))
        item.setData(
            0, Qt.ItemDataRole.UserRole,
            SubmissionNodeSelection(section, node.sequence.number, context, node.sequence.metadata),
        )
        if hidden_ancestors:
            item.setData(0, _REGIONAL_HIDDEN_ANCESTORS_ROLE, list(hidden_ancestors))
        parent.addChild(item)
        for child in node.children:
            yield from self._add_current_node_steps(item, child, context)

    @staticmethod
    def _sequence_submission_date(
        sequence: SubmissionSequence,
    ) -> Optional[date]:
        if sequence.metadata is None:
            return None
        for application_metadata in sequence.metadata.applications:
            if (
                application_metadata.sequence_number == sequence.number
                and application_metadata.submission_date
            ):
                try:
                    return date.fromisoformat(
                        application_metadata.submission_date
                    )
                except ValueError:
                    logger.warning(
                        "Invalid submission date %r for sequence %s",
                        application_metadata.submission_date,
                        sequence.number,
                    )
        return None

    @staticmethod
    def _lifecycle_date_label(
        event_date: Optional[date], evidence: Optional[DateEvidence] = None,
    ) -> str:
        if event_date is None:
            return "Date unavailable"
        return format_display_date(event_date) + (
            " \u26a0" if evidence is not None and evidence.date_status == DateStatus.NEEDS_VERIFICATION else ""
        )

    def _sequence_lifecycle_event(
        self,
        application_path: Path,
        sequence: SubmissionSequence,
    ) -> LifecycleEvent:
        original_date = self._sequence_submission_date(sequence)
        date_metadata = next((
            metadata for metadata in (sequence.metadata.applications if sequence.metadata else [])
            if metadata.sequence_number == sequence.number and original_date is not None
            and metadata.submission_date == original_date.isoformat()
        ), None)
        original_description = (
            sequence.metadata.submission_description
            if sequence.metadata is not None
            else None
        )
        original_author = (
            sequence.metadata.sponsor if sequence.metadata is not None else None
        )
        overrides = self.metadata_store.get_sequence_overrides(
            application_path, sequence.number
        )
        metadata_records = [
            record for record in (sequence.metadata.applications if sequence.metadata else [])
            if not record.sequence_number or record.sequence_number == sequence.number
        ]
        application_id_evidence = structured_application_ids(
            (record.application_type or "", record.application_number or "")
            for record in metadata_records
        )
        if not any(record.application_number for record in metadata_records):
            state = self._loaded_applications.get(str(application_path.resolve()).casefold())
            if state is not None:
                application = state.model
                if state.application_id_source_model is not application:
                    state.application_id_fallback = structured_application_ids(
                        (record.application_type or "", record.application_number or "")
                        for metadata in [application.metadata] + [item.metadata for item in application.sequences]
                        if metadata is not None for record in metadata.applications
                    )
                    state.application_id_source_model = application
                if len(state.application_id_fallback.candidates) == 1:
                    application_id_evidence = state.application_id_fallback
        submission_date = original_date
        if "date" in overrides:
            try:
                submission_date = (
                    date.fromisoformat(overrides["date"]) if overrides["date"] else None
                )
            except ValueError:
                logger.warning(
                    "Invalid saved display date %r for sequence %s",
                    overrides["date"],
                    sequence.number,
                )
        description = overrides.get(
            "descriptor", original_description
        )
        title = "{} {}".format(
            sequence.number, description or "Submission"
        ).strip()
        title = overrides.get("title", title)
        original_title = "{} {}".format(
            sequence.number, original_description or "Submission"
        ).strip()
        summary_overrides = {
            ("description" if key == "descriptor" else key): value
            for key, value in overrides.items()
        }
        original_date_source = (
            (date_metadata.date_source or "ectd_metadata") if date_metadata
            else "ectd_metadata" if original_date is not None else "unavailable"
        )
        return LifecycleEvent(
            event_date=submission_date,
            event_type="Submission Sequence",
            event_title=title,
            source_document=sequence.backbone_path,
            source_type=normalize_source_type(overrides.get("source_type", "eCTD")),
            associated_sequence=overrides.get("associated_sequence", sequence.number),
            author=overrides.get("author", original_author),
            description=description,
            user_notes=overrides.get("user_notes"),
            format_override="eCTD",
            original_extracted_values={
                "date": (
                    original_date.isoformat()
                    if original_date is not None
                    else None
                ),
                "date_source": original_date_source,
                "event_type": "Submission Sequence",
                "event_title": original_title,
                "description": original_description,
                "source_type": "eCTD",
                "associated_sequence": sequence.number,
                "author": original_author,
                "user_notes": None,
                "application_id": application_id_evidence.identifier,
            },
            user_override_values=summary_overrides,
            date_source=overrides.get("date_source", (
                "user_override"
                if "date" in overrides
                else original_date_source
            )),
            date_location=date_metadata.date_location if date_metadata else "",
            date_context=date_metadata.date_context if date_metadata else "",
            application_id_evidence=application_id_evidence,
        )

    @timed("document tree refresh")
    def _refresh_lifecycle_tree(
        self,
        application: SubmissionModel,
        application_item: Optional[QTreeWidgetItem] = None,
        *,
        reuse_content: bool = False,
    ) -> None:
        state = self._loaded_applications[self._application_key(application)]
        if not reuse_content or state.content_service is None:
            state.content_service = CorrespondenceService(
                self.settings, review_data=self.review_data, retain_loaded=True,
            )
            state.indexed_estar_sources = None
            state.indexed_estar_errors = []
        with state.content_service.loaded_snapshot(reuse_content):
            if self.navigator_view_mode.currentIndex() == 0:
                with timing("chronology generation"):
                    self._build_lifecycle_tree(application, application_item)
            else:
                self._build_lifecycle_tree(application, application_item)
        self._register_tree_identities(application, application_item)

    def _tree_content_service(self, application: SubmissionModel) -> CorrespondenceService:
        state = self._loaded_applications[self._application_key(application)]
        if state.content_service is None:
            state.content_service = CorrespondenceService(
                self.settings, review_data=self.review_data, retain_loaded=True,
            )
        return state.content_service

    def _register_tree_identities(
        self, application: SubmissionModel, application_item: Optional[QTreeWidgetItem],
    ) -> None:
        if self.identity_registry is None:
            return
        state = self._loaded_applications[self._application_key(application)]
        root = application_item or state.tree_item
        try:
            keys = _identity_model_keys([application], include_products=False)
            pending = [root] if root is not None else []
            while pending:
                item = pending.pop()
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if item is not root and isinstance(payload, SubmissionModel):
                    continue
                if isinstance(payload, LifecycleTreeItem):
                    keys["records"].append(_identity_record_path_key(
                        payload.application_path, payload.event.source_document))
                elif isinstance(payload, NonEctdFolder) and not payload.is_unindexed_group:
                    keys["records"].append(_identity_record_path_key(payload.application_path, payload.path))
                pending.extend(item.child(index) for index in range(item.childCount()))
        except (OSError, ValueError):
            logger.error("Unable to collect stable identity evidence.",
                         extra={"identity_event": "unavailable"})
            return
        _register_identity_keys(self.identity_registry, keys)

    def _build_lifecycle_tree(
        self,
        application: SubmissionModel,
        application_item: Optional[QTreeWidgetItem] = None,
    ) -> None:
        for _ in self._build_lifecycle_tree_steps(application, application_item):
            pass

    def _build_lifecycle_tree_steps(
        self,
        application: SubmissionModel,
        application_item: Optional[QTreeWidgetItem] = None,
        *,
        incremental: bool = False,
        defer_study: bool = False,
        background_inspection: bool = False,
    ) -> Generator[object, None, None]:
        application_key = self._application_key(application)
        state = self._loaded_applications[application_key]
        state.application_id_source_model = None
        application_item = application_item or state.tree_item
        if application_item is None:
            return

        application_item.takeChildren()
        state.study_loading_item = None
        application_item.setHidden(False)
        if not self.display_preferences.enabled("ectd"):
            state.lifecycle_result = None
            yield from self._build_non_ectd_content_steps(application, application_item, incremental)
            if self.navigator_view_mode.currentIndex() == 0:
                self._sort_application_timeline(application, application_item)
            application_item.setHidden(
                application_item.childCount() == 0
                and not (self.display_preferences.enabled("non_ectd")
                         and self._configured_content_roots(application))
                and not any(self._application_key(item) == application_key
                            for item in self.library_panel.workspace_applications.get())
            )
            self._update_lifecycle_warnings()
            yield from self._apply_hidden_records_steps(application)
            self._finish_product_tree(state)
            return

        if self.navigator_view_mode.currentIndex() == 2:
            state.lifecycle_result = None
            if defer_study and state.study_catalog is None:
                state.study_loading_item = QTreeWidgetItem(["Loading study metadata..."])
                application_item.addChild(state.study_loading_item)
            else:
                self._add_study_view(state, application_item)
            yield from self._build_non_ectd_content_steps(application, application_item, incremental)
            yield from self._add_unindexed_content_steps(application, application_item)
            self._update_lifecycle_warnings()
            yield from self._apply_hidden_records_steps(application)
            self._finish_product_tree(state)
            return
        if self.navigator_view_mode.currentIndex() == 3:
            state.lifecycle_result = build_current_view(application) if application.sequences else None
            if not application.sequences:
                application_item.setHidden(not application.workspace_product)
                self._update_lifecycle_warnings()
                yield from self._apply_hidden_records_steps(application)
                self._finish_product_tree(state)
                return
            for record in current_cmc_records(application, state.lifecycle_result):
                yield
                yield from self._add_node_steps(
                    application_item, record.document, record.sequence.number,
                    [(section.label, section.metadata.attributes) for section in record.sections],
                    record.sequence.metadata,
                )
            self._update_lifecycle_warnings()
            yield from self._apply_hidden_records_steps(application)
            self._finish_product_tree(state)
            return
        if self.navigator_view_mode.currentIndex() == 1:
            state.lifecycle_result = build_current_view(application)
            for node in state.lifecycle_result.nodes:
                yield from self._add_current_node_steps(application_item, node, [])
            yield from self._build_non_ectd_content_steps(application, application_item, incremental)
            yield from self._add_unindexed_content_steps(application, application_item)
            self._update_lifecycle_warnings()
            yield from self._apply_hidden_records_steps(application)
            self._finish_product_tree(state)
            return
        state.lifecycle_result = None
        self._update_lifecycle_warnings()

        entries: List[Tuple[LifecycleEvent, SubmissionSequence]] = []
        for sequence in application.sequences:
            yield
            entries.append((self._sequence_lifecycle_event(application.folder_path, sequence), sequence))
        for event, sequence in sorted(entries, key=lambda entry: (entry[0].event_date or date.max, entry[1].number)):
            yield
            submission_date = event.event_date.isoformat() if event.event_date is not None else None
            title = event.event_title
            if title == sequence.number:
                title = ""
            elif title.startswith(sequence.number + " "):
                title = title[len(sequence.number):].strip()
            item = QTreeWidgetItem([
                format_sequence_display_name(
                    sequence.number, submission_date=submission_date,
                    description=title or None,
                )
            ])
            item.setIcon(0, getNodeIcon(NavigatorNode(
                is_folder=True, sequence_number=sequence.number, is_ectd_sequence=True,
            )))
            self._mark_date_review(item, event)
            item.setData(0, Qt.ItemDataRole.UserRole, sequence)
            application_item.addChild(item)
            for node in sequence.nodes:
                yield from self._add_node_steps(item, node, sequence.number, [], sequence.metadata)
            self._add_regional_toc_tree_items(item, sequence)
            self._add_ectd_index_tree_item(item, sequence)
        yield from self._build_non_ectd_content_steps(application, application_item, incremental)
        yield from self._add_unindexed_content_steps(application, application_item)
        if self.display_preferences.enabled("estar"):
            if background_inspection:
                yield from self._add_indexed_estar_events_steps(application, application_item)
            else:
                self._add_indexed_estar_events(application, application_item)
        self._sort_application_timeline(application, application_item)
        yield from self._apply_hidden_records_steps(application)
        self._finish_product_tree(state)


    def _add_indexed_estar_events(
        self, application: SubmissionModel, parent: QTreeWidgetItem,
    ) -> None:
        for step in self._add_indexed_estar_events_steps(application, parent):
            if isinstance(step, IndexedPdfInspectionRequest):
                entries = [{"path": str(path), "cached": cached} for path, cached in step.paths]
                try:
                    step.results = inspect_indexed_pdf_entries(entries)
                except (OSError, ValueError, TypeError, RuntimeError) as error:
                    step.error = str(error)

    def _add_indexed_estar_event(
        self, application: SubmissionModel, parent: QTreeWidgetItem,
        service: CorrespondenceService, path: Path, sequence: SubmissionSequence,
    ) -> None:
        event = service._read_event(application.folder_path, path)
        if not event.associated_sequence and "associated_sequence" not in event.user_override_values:
            event.associated_sequence = sequence.number
        item = self._non_ectd_file_item(application, event)
        item.setData(0, Qt.ItemDataRole.UserRole, LifecycleTreeItem(application.folder_path, event, sequence))
        prefix = self._lifecycle_date_label(event.event_date, event.date_evidence) + ": "
        if item.text(0).startswith(prefix):
            item.setText(0, prefix[:-2] + " " + item.text(0)[len(prefix):])
        parent.addChild(item)

    def _add_indexed_estar_events_steps(
        self, application: SubmissionModel, parent: QTreeWidgetItem,
    ) -> Generator[object, None, None]:
        state = self._loaded_applications[self._application_key(application)]
        service = self._tree_content_service(application)
        state.indexed_estar_sources = []
        errors: List[str] = []
        existing: set[str] = set()
        pending = [parent]
        while pending:
            item = pending.pop()
            pending.extend(item.child(index) for index in range(item.childCount()))
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, LifecycleTreeItem) and payload.event.estar is not None:
                existing.add(self._document_key(payload.event.source_document))
            yield None
        candidates: List[Tuple[Path, SubmissionSequence]] = []
        for sequence in application.sequences:
            nodes = list(reversed(sequence.nodes))
            while nodes:
                node = nodes.pop()
                if isinstance(node, SectionNode):
                    nodes.extend(reversed(node.children))
                else:
                    path = node.document_path
                    if (node.has_reference and not node.path_error and path is not None
                            and path.suffix.casefold() == ".pdf" and self._path_display_enabled(path)):
                        key = self._document_key(path)
                        if key not in existing:
                            existing.add(key)
                            candidates.append((path, sequence))
                yield None
        if not candidates:
            state.indexed_estar_errors = errors
            return
        request = IndexedPdfInspectionRequest([
            (path, self._estar_index_cache.get(path)) for path, _sequence in candidates
        ])
        yield request
        if (request.error or not isinstance(request.results, list)
                or len(request.results) != len(candidates)):
            message = "Indexed PDF inspection unavailable: {}".format(
                request.error or "invalid inspection results")
            errors.append(message)
            state.indexed_estar_errors = errors
            state.content_scan_errors.append(message)
            logger.warning("%s", message)
            self.statusBar().showMessage(
                "Some indexed PDFs could not be checked for eSTAR; see the report.", 10000)
            return
        for (path, sequence), result in zip(candidates, request.results):
            try:
                status = result["status"]
                if status == "missing":
                    if self._restoring_workspace:
                        message = "Indexed PDF is unavailable: {}".format(path)
                        state.content_scan_errors.append(message)
                        errors.append(message)
                    continue
                if status == "error":
                    raise ValueError(result["error"])
                if status != "checked":
                    raise ValueError("Invalid PDF inspection result.")
                stamp = tuple(result["stamp"])
                if len(stamp) != 2 or not all(isinstance(value, int) for value in stamp):
                    raise ValueError("Invalid PDF inspection timestamp.")
                detected = result["detected"]
                if not isinstance(detected, bool):
                    raise ValueError("Invalid PDF inspection classification.")
                self._estar_index_cache[path] = (stamp, detected)
                if detected:
                    self._add_indexed_estar_event(application, parent, service, path, sequence)
                    state.indexed_estar_sources.append((path, sequence))
            except (OSError, RuntimeError, ValueError, CorrespondenceError, ET.ParseError,
                    KeyError, TypeError) as error:
                message = "{}: Unable to inspect PDF for eSTAR: {}".format(path, error)
                state.content_scan_errors.append(message)
                errors.append(message)
                logger.warning("%s", message)
            yield None
        state.indexed_estar_errors = errors
        if errors:
            self.statusBar().showMessage(
                "Some indexed PDFs could not be checked for eSTAR; see the report.", 10000)

    @timed("record scanning")
    def _scan_unindexed_content(
        self, application: SubmissionModel, include_application_root: bool,
    ) -> Tuple[Dict[Path, Tuple[Path, ...]], List[str]]:
        indexed: set[Path] = set(self.non_ectd_folders.files(application.folder_path))
        indexed.update(indexed_document_paths(
            application.sequences, self.regional_adapters,
        ))
        excluded = tuple(self._configured_content_roots(application))
        content: Dict[Path, Tuple[Path, ...]] = {}
        errors: List[str] = []
        sequence_roots = [local_path(sequence.folder_path) for sequence in application.sequences]
        roots = sequence_roots + ([local_path(application.folder_path)] if include_application_root else [])
        for root in roots:
            if not root.is_dir():
                continue
            paths: set[Path] = set()
            def onerror(error: OSError) -> None:
                errors.append("{}: {}".format(root, error))
            root_exclusions = excluded + (tuple(sequence_roots) if root == local_path(application.folder_path) else ())
            for directory, _folders, files in walk_content(root, onerror=onerror, excluded_roots=root_exclusions):
                current = Path(directory)
                for name in files:
                    path = current / name
                    try:
                        resolved = local_path(path)
                    except (OSError, ValueError) as error:
                        errors.append("{}: {}".format(path, error))
                        continue
                    if resolved in indexed:
                        continue
                    paths.add(path)
                    parent = path.parent
                    while parent != root and parent.is_relative_to(root):
                        paths.add(parent)
                        parent = parent.parent
            if paths:
                content[root] = tuple(paths)
        return content, errors

    def _add_unindexed_content(self, application: SubmissionModel, parent: QTreeWidgetItem) -> None:
        for _ in self._add_unindexed_content_steps(application, parent):
            pass

    def _add_unindexed_content_steps(
        self, application: SubmissionModel, parent: QTreeWidgetItem,
    ) -> Generator[None, None, None]:
        state = self._loaded_applications[self._application_key(application)]
        state.content_scan_errors.extend(state.unindexed_scan_errors)
        service = self._tree_content_service(application)
        excluded_roots = [local_path(path) for path in self._configured_content_roots(application)]
        linked_files = set(self.non_ectd_folders.files(application.folder_path))
        backbones: set[Path] = set()
        def collect_backbones(nodes: List[SubmissionNode]) -> None:
            for node in nodes:
                if isinstance(node, SectionNode):
                    collect_backbones(node.children)
                elif node.source_path is not None:
                    backbones.add(local_path(node.source_path))
        ectd_index_paths: set[Path] = set()
        regional_toc_paths: set[Path] = set()
        for sequence in application.sequences:
            backbones.add(local_path(sequence.backbone_path))
            if sequence.format_version != "4.0":
                ectd_index_paths.add(local_path(sequence.backbone_path))
            collect_backbones(sequence.nodes)
            for path, _label in self._sequence_regional_toc_entries(sequence):
                try:
                    regional_toc_paths.add(local_path(path))
                except (OSError, ValueError):
                    continue
        sequence_items: Dict[Path, QTreeWidgetItem] = {}
        if self.navigator_view_mode.currentIndex() == 0:
            for index in range(parent.childCount()):
                item = parent.child(index)
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, SubmissionSequence):
                    sequence_items[local_path(payload.folder_path)] = item
        for root, paths in state.unindexed_content.items():
            filtered_paths = set()
            for path in paths:
                yield
                if (local_path(path) not in linked_files
                        and local_path(path) not in ectd_index_paths
                        and local_path(path) not in regional_toc_paths
                        and not any(local_path(path).is_relative_to(excluded) for excluded in excluded_roots)
                        and (self.show_ectd_technical_files
                             or not self._is_ectd_technical_path(path, root, backbones))):
                    filtered_paths.add(path)
            paths = prune_unindexed_paths(
                filtered_paths, is_folder=service.source_is_folder,
            )
            if not paths or any(local_path(root).is_relative_to(excluded) for excluded in excluded_roots):
                continue
            try:
                event = service.read_folder_record(application.folder_path, root)
            except CorrespondenceError as error:
                state.content_scan_errors.append(str(error))
                continue
            sequence_name = root.name if root != local_path(application.folder_path) else ""
            group = QTreeWidgetItem(["Unindexed Files and Folders - " +
                                     ("Sequence " + sequence_name if sequence_name else "Application")])
            group.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
            group.setData(0, Qt.ItemDataRole.UserRole, NonEctdFolder(
                root, application.folder_path, event, is_unindexed_group=True))
            group.setToolTip(0, str(root))
            parent.addChild(group)
            folders: Dict[Path, QTreeWidgetItem] = {root: group}
            for path in sorted(paths, key=lambda value: (len(value.parts), str(value).casefold())):
                yield
                containing = folders.get(path.parent)
                if containing is None:
                    continue
                try:
                    if service.source_is_folder(path):
                        record = service.read_folder_record(application.folder_path, path)
                        if sequence_name and not record.associated_sequence and "associated_sequence" not in record.user_override_values:
                            record.associated_sequence = sequence_name
                        item = QTreeWidgetItem([
                            "{}: {}".format(self._lifecycle_date_label(record.event_date), record.event_title)
                        ])
                        item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
                        item.setToolTip(0, str(path))
                        self._mark_date_review(item, record)
                        item.setData(0, Qt.ItemDataRole.UserRole, NonEctdFolder(path, application.folder_path, record))
                        folders[path] = item
                    elif service.source_is_file(path):
                        record = service._read_event(application.folder_path, path)
                        if sequence_name and not record.associated_sequence and "associated_sequence" not in record.user_override_values:
                            record.associated_sequence = sequence_name
                        item = self._non_ectd_file_item(application, record)
                    else:
                        state.content_scan_errors.append("Unindexed source is unavailable: {}".format(path))
                        continue
                    containing.addChild(item)
                except (OSError, RuntimeError, ValueError, CorrespondenceError) as error:
                    state.content_scan_errors.append("{}: {}".format(path, error))
            for folder_item in reversed(list(folders.values())):
                yield
                self._sort_application_timeline(application, folder_item)
            if self.navigator_view_mode.currentIndex() == 0 and root in sequence_items:
                parent.removeChild(group)
                sequence_items[root].addChild(group)

    @staticmethod
    def _is_ectd_technical_path(path: Path, root: Path, backbones: set[Path]) -> bool:
        resolved = local_path(path)
        if resolved in backbones:
            return True
        parts = path.relative_to(root).parts
        if parts and (parts[0].casefold() == "util" or
                      (len(parts) > 1 and re.fullmatch(r"[0-9]{4}", parts[0])
                       and parts[1].casefold() == "util")):
            return True
        name = path.name.casefold()
        return (
            name in {"index.xml", "index-metadata.json", "index-md5.txt", "backbone.xml", "regional.xml"}
            or (name == "sha256.txt" and local_path(path.parent / "submissionunit.xml") in backbones)
            or name.endswith(("-regional.xml", "-backbone.xml"))
            or path.suffix.casefold() in {".md5", ".dtd", ".xsd", ".xsl", ".xslt"}
        )

    @timed("non-eCTD tree construction")
    @profiled(SCAN_STEPS)
    def _add_non_ectd_content(self, application: SubmissionModel, application_item: QTreeWidgetItem) -> None:
        for _ in self._add_non_ectd_content_steps(application, application_item):
            pass

    def _build_non_ectd_content_steps(
        self, application: SubmissionModel, application_item: QTreeWidgetItem, incremental: bool,
    ) -> Generator[None, None, None]:
        if not incremental:
            self._add_non_ectd_content(application, application_item)
            return
        steps = self._add_non_ectd_content_steps(application, application_item)
        elapsed = 0.0
        measurements: Dict[str, float] = {}
        try:
            while True:
                started = time.perf_counter()
                complete = False
                with collect_profile() as partial:
                    try:
                        next(steps)
                    except StopIteration:
                        complete = True
                    finally:
                        elapsed += (time.perf_counter() - started) * 1000
                        for operation, duration in partial.items():
                            measurements[operation] = measurements.get(operation, 0.0) + duration
                if complete:
                    break
                yield
        finally:
            steps.close()
            log_timing_ms("non-eCTD tree construction", elapsed)
            for operation in SCAN_STEPS:
                if operation in measurements:
                    log_timing_ms(operation, measurements[operation])
                else:
                    logger.info("Timing not performed: %s", operation, extra={"timing_skipped": operation})

    def _add_non_ectd_content_steps(
        self, application: SubmissionModel, application_item: QTreeWidgetItem,
    ) -> Generator[None, None, None]:
        state = self._loaded_applications[self._application_key(application)]
        state.content_scan_errors = []
        folders = self._enabled_content_folders(application)
        error = self._content_configuration_errors.get(self._application_key(application))
        if error:
            state.content_scan_errors.append(error)
            QMessageBox.warning(self, "Invalid Module Folders", error)
        sequence_view = self.navigator_view_mode.currentIndex() == 0
        estar_items: List[QTreeWidgetItem] = []
        for area, service, folder in folders:
            yield
            if area == "estar":
                errors: List[str] = []
                try:
                    events = service.estar_events(
                        application.folder_path, folder, errors,
                        excluded_roots=self._excluded_content_roots(application, folder),
                    )
                except (OSError, ValueError, CorrespondenceError) as error:
                    errors.append(str(error))
                    events = []
                for event in events:
                    yield
                    self._remember_estar_event(event)
                    item = self._non_ectd_file_item(application, event)
                    if sequence_view:
                        prefix = self._lifecycle_date_label(event.event_date, event.date_evidence) + ": "
                        if item.text(0).startswith(prefix):
                            item.setText(0, prefix[:-2] + " " + item.text(0)[len(prefix):])
                    estar_items.append(item)
                if errors:
                    state.content_scan_errors.extend(errors)
                    logger.warning("Unable to inspect some eSTAR folder content: %s", "; ".join(errors))
                    QMessageBox.warning(self, "Some eSTAR Files Could Not Be Read", "\n".join(errors))
                continue
            is_planning = area == "submissions_planning"
            root_item = yield from self._add_content_folder_steps(
                application, application_item, service, folder, is_planning=is_planning
            )
            if (is_planning or sequence_view) and root_item is not None:
                children = root_item.takeChildren()
                application_item.removeChild(root_item)
                for child in children:
                    yield
                    payload = child.data(0, Qt.ItemDataRole.UserRole)
                    if not isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                        raise TypeError("Unexpected Non-eCTD timeline item.")
                    event = payload.event
                    prefix = self._lifecycle_date_label(event.event_date, event.date_evidence) + ": "
                    if sequence_view and child.text(0).startswith(prefix):
                        child.setText(0, prefix[:-2] + " " + child.text(0)[len(prefix):])
                application_item.addChildren(children)
        estar_items.sort(key=lambda item: self._application_timeline_key(application, item))
        application_item.addChildren(estar_items)
        service = self._tree_content_service(application) if "non_ectd" in self._content_services else None
        if service is None and self.display_preferences.enabled("estar") and self.non_ectd_folders.files(application.folder_path):
            service = self._tree_content_service(application)
        if service is not None:
            roots = [local_path(folder) for _, _, folder in folders]
            roots.extend(local_path(folder.path) for folder in self._non_ectd_folders_for(application)
                         if folder.role == "submissions_planning")
            for path in self.non_ectd_folders.files(application.folder_path):
                yield
                if not service.source_is_file(path):
                    message = "Linked file is unavailable: {}".format(path)
                    state.content_scan_errors.append(message)
                    logger.warning("%s", message)
                    continue
                if any(path.is_relative_to(root) for root in roots):
                    continue
                if not self.display_preferences.enabled("non_ectd") and path.suffix.casefold() != ".pdf":
                    continue
                try:
                    if self.display_preferences.enabled("non_ectd"):
                        event = service._read_event(application.folder_path, path)
                    else:
                        with service.metadata_cache(application.folder_path, path.parent):
                            event = service._read_cached_source_event(path, metadata_only=True)
                        service._apply_overrides(application.folder_path, event)
                except (OSError, RuntimeError, ValueError) as error:
                    message = "{}: {}".format(path, error)
                    state.content_scan_errors.append(message)
                    logger.warning("Unable to load linked file: %s", message)
                    continue
                self._remember_estar_event(event)
                if ((event.estar is not None and not self.display_preferences.enabled("estar"))
                        or (event.estar is None and not self.display_preferences.enabled("non_ectd"))):
                    if event.extraction_error:
                        state.content_scan_errors.append("{}: {}".format(path, event.extraction_error))
                    continue
                item = self._non_ectd_file_item(application, event)
                if sequence_view:
                    prefix = self._lifecycle_date_label(event.event_date, event.date_evidence) + ": "
                    if item.text(0).startswith(prefix):
                        item.setText(0, prefix[:-2] + " " + item.text(0)[len(prefix):])
                application_item.addChild(item)
            if state.content_scan_errors:
                self.statusBar().showMessage("Some linked content could not be read; see the report or log.", 10000)
    def _application_timeline_key(
        self, application: SubmissionModel, item: QTreeWidgetItem,
    ) -> Tuple[bool, date, int, int | str]:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, SubmissionSequence):
            event = self._sequence_lifecycle_event(application.folder_path, payload)
            number = (int(payload.number) if any(s.format_version == "4.0" for s in application.sequences)
                      else payload.number)
            return (event.event_date is None, event.event_date or date.max, 0, number)
        if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            event = payload.event
            return (event.event_date is None, event.event_date or date.max, 1, item.text(0).casefold())
        raise TypeError("Unexpected application timeline item.")

    @timed("chronology sorting")
    def _sort_application_timeline(self, application: SubmissionModel, parent: QTreeWidgetItem) -> None:
        children = parent.takeChildren()
        children.sort(key=lambda item: self._application_timeline_key(application, item))
        parent.addChildren(children)

    def _non_ectd_folders_for(self, application: SubmissionModel) -> list[ContentFolder]:
        try:
            return self.non_ectd_folders.get(application.folder_path)
        except InvalidNonEctdConfiguration:
            logger.error("Invalid saved Non-eCTD folder configuration")
            self.non_ectd_folders.reset(application.folder_path)
            QMessageBox.warning(
                self, "Invalid Non-eCTD Folder Settings",
                "Non-eCTD folder settings could not be loaded because the saved "
                "configuration is invalid. Default settings have been restored. "
                "Exports are blocked until you re-add all folders and confirm the list "
                "is complete using the application folder's Navigator menu.",
            )
            return []

    def _enabled_content_folders(
        self, application: SubmissionModel,
    ) -> List[Tuple[str, CorrespondenceService, Path]]:
        key = self._application_key(application)
        folders = [
            ("estar" if folder.role == "non_ectd" and not self.display_preferences.enabled("non_ectd")
             else folder.role,
             self._tree_content_service(application), folder.path)
            for folder in self._non_ectd_folders_for(application)
            if folder.enabled and (self.display_preferences.enabled(folder.role)
                                   or (folder.role == "non_ectd" and self.display_preferences.enabled("estar")))
        ]
        if not folders:
            self._content_configuration_errors.pop(key, None)
            return []
        try:
            configured = [local_path(path) for path in self._configured_content_roots(application)]
        except (OSError, ValueError) as error:
            message = "Invalid Non-eCTD folder: {}".format(error)
            self._content_configuration_errors[key] = message
            logger.error("Invalid Non-eCTD folder configuration")
            return []
        for index, first in enumerate(configured):
            for second in configured[index + 1:]:
                if first.is_relative_to(second) or second.is_relative_to(first):
                    error = "Non-eCTD folders must be separate and must not contain each other."
                    self._content_configuration_errors[key] = error
                    logger.error("%s Application: %s", error, application.folder_path)
                    self.statusBar().showMessage(error, 10000)
                    return []
        self._content_configuration_errors.pop(key, None)
        return folders

    def _configured_content_roots(self, application: SubmissionModel) -> List[Path]:
        return [folder.path for folder in self._non_ectd_folders_for(application)]

    def _excluded_content_roots(self, application: SubmissionModel, root: Path) -> Tuple[Path, ...]:
        return tuple(path for path in self._configured_content_roots(application)
                     if local_path(path) != local_path(root))

    def _add_content_folder(
        self, application: SubmissionModel, application_item: QTreeWidgetItem,
        service: CorrespondenceService, folder: Path, *, is_planning: bool = False,
    ) -> Optional[QTreeWidgetItem]:
        steps = self._add_content_folder_steps(
            application, application_item, service, folder, is_planning=is_planning,
        )
        while True:
            try:
                next(steps)
            except StopIteration as result:
                return result.value

    def _add_content_folder_steps(
        self, application: SubmissionModel, application_item: QTreeWidgetItem,
        service: CorrespondenceService, folder: Path, *, is_planning: bool = False,
    ) -> Generator[None, None, Optional[QTreeWidgetItem]]:
        state = self._loaded_applications[self._application_key(application)]
        correspondence_events: List[LifecycleEvent] = []
        scan_errors: List[str] = []
        root = folder.resolve()
        try:
            with timing("record scanning"):
                correspondence_events, directories = service.correspondence_inventory(
                    application.folder_path, root, scan_errors,
                    excluded_roots=self._excluded_content_roots(application, root),
                )
        except CorrespondenceError as error:
            state.content_scan_errors.append(str(error))
            logger.exception(
                "Unable to load optional content for %s", application.folder_path,
            )
            QMessageBox.warning(self, "Unable to Load Content", str(error))
            return

        try:
            root_record = service.read_folder_record(application.folder_path, root)
        except CorrespondenceError as error:
            state.content_scan_errors.append(str(error))
            QMessageBox.warning(self, "Unable to Load Content", str(error))
            return
        root_item = QTreeWidgetItem([root.name or str(root)])
        root_item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
        root_item.setToolTip(0, str(root))
        root_item.setData(0, Qt.ItemDataRole.UserRole, NonEctdFolder(root, application.folder_path, root_record))
        application_item.addChild(root_item)
        folders: Dict[Path, QTreeWidgetItem] = {root: root_item}
        for directory, names in directories:
            yield
            parent = folders[directory]
            for name in names:
                yield
                path = directory / name
                try:
                    record = service.read_folder_record(application.folder_path, path)
                except CorrespondenceError as error:
                    logger.warning("Unable to load folder summary for %s: %s", path, error)
                    scan_errors.append("{}: {}".format(path, error))
                    record = LifecycleEvent(
                        event_date=None, event_type="Folder", event_title=name,
                        source_document=path.absolute(), source_type="Non-eCTD",
                        extraction_error=str(error), is_folder=True,
                    )
                if record.extraction_error:
                    scan_errors.append("{}: {}".format(path, record.extraction_error))
                item = QTreeWidgetItem(["{}: {}{}".format(
                    self._lifecycle_date_label(record.event_date), record.event_title,
                    " (Planned)" if is_planning else "",
                )])
                item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True, is_planned=is_planning)))
                item.setToolTip(0, str(path))
                self._mark_date_review(item, record)
                item.setData(0, Qt.ItemDataRole.UserRole, NonEctdFolder(path, application.folder_path, record))
                parent.addChild(item)
                folders[path] = item
        for event in correspondence_events:
            yield
            if not is_planning:
                self._remember_estar_event(event)
                if event.estar is not None and not self.display_preferences.enabled("estar"):
                    continue
            item = self._non_ectd_file_item(application, event, is_planning=is_planning)
            parent = folders.get(event.source_document.parent, root_item)
            parent.addChild(item)
        def sort_children(parent: QTreeWidgetItem) -> Generator[None, None, None]:
            yield
            children = parent.takeChildren()
            def sort_key(item: QTreeWidgetItem):
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, SubmissionSequence):
                    return (self._sequence_lifecycle_event(application.folder_path, payload).event_date or date.max, 0, payload.number)
                event_date = payload.event.event_date if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)) else None
                return (event_date or date.max, 1, item.text(0).casefold())
            children.sort(key=sort_key)
            parent.addChildren(children)
            for child in children:
                if isinstance(child.data(0, Qt.ItemDataRole.UserRole), NonEctdFolder):
                    yield from sort_children(child)
        yield from sort_children(root_item)
        if scan_errors:
            state.content_scan_errors.extend(dict.fromkeys(scan_errors))
            QMessageBox.warning(
                self, "Some Content Could Not Be Read",
                "\n".join(dict.fromkeys(scan_errors)),
            )
        return root_item

    def _remember_estar_event(self, event: LifecycleEvent) -> None:
        if event.source_document.suffix.casefold() != ".pdf":
            return
        try:
            with profile_step("scan cache writes"):
                path = local_path(event.source_document)
                stat = path.stat()
                self._estar_index_cache[path] = ((stat.st_mtime_ns, stat.st_size), event.estar is not None)
        except (OSError, ValueError) as error:
            logger.warning("Unable to record eSTAR source state: %s", error)

    def _non_ectd_file_item(
        self, application: SubmissionModel, event: LifecycleEvent, *, is_planning: bool = False,
    ) -> QTreeWidgetItem:
        event_label = event.event_title
        if event.estar is not None:
            if is_planning:
                event_label += " (Planned)"
            item = QTreeWidgetItem(["{}: {}".format(self._lifecycle_date_label(event.event_date), event_label)])
            item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True, file_format="eSTAR")))
            item.setToolTip(0, _plain_tooltip(
                "eSTAR: {}\n{}\nCompletion: {}\nDate source: {}".format(
                    event.estar.template, event.source_document, event.estar.completion, event.date_source)
            ))
            self._mark_date_review(item, event)
            item.setData(0, Qt.ItemDataRole.UserRole, LifecycleTreeItem(application.folder_path, event))
            label = ("Completed eSTAR Form.pdf" if event.estar.completion == "Reported complete"
                     else "eSTAR Form.pdf (completion not verified)")
            form = QTreeWidgetItem([label])
            form.setIcon(0, getNodeIcon(NavigatorNode("form.pdf")))
            form.setData(0, Qt.ItemDataRole.UserRole, EStarFormSelection(event))
            item.addChild(form)
            def attachment_order(attachment: EStarAttachment) -> tuple[int, int, str]:
                match = re.match(r"[0-9]+", attachment.name)
                if match is None:
                    return (1, 0, "")
                number = match.group().lstrip("0") or "0"
                return (0, len(number), number)

            for attachment in sorted(event.estar.attachments, key=attachment_order):
                child = QTreeWidgetItem([attachment.name])
                child.setIcon(0, getNodeIcon(NavigatorNode(attachment.name)))
                child.setToolTip(0, _plain_tooltip(
                    "{}\n{}\nEmbedded attachment in eSTAR.".format(
                        attachment.name, attachment.description)
                ))
                child.setData(0, Qt.ItemDataRole.UserRole, EStarAttachmentSelection(event, attachment))
                item.addChild(child)
            return item
        if event.source_document.suffix.casefold() != ".pdf":
            event_label += " ({})".format(event.source_document.name)
        if event.event_type:
            event_label = "{} — {}".format(event.event_type, event_label)
        if is_planning:
            event_label += " (Planned)"
        if event.children:
            event_label += " [{}]".format(len(event.children))
        item = QTreeWidgetItem([
            "{}: {}".format(self._lifecycle_date_label(event.event_date), event_label)
        ])
        item.setIcon(0, getNodeIcon(NavigatorNode(
            str(event.source_document), file_format=event.record_format)))
        item.setToolTip(0, _plain_tooltip("{}\n{}\n{}".format(
            event.event_type, event.source_type, event.source_document
        ) + ("\nMetadata extraction failed: " + event.extraction_error if event.extraction_error else "")))
        self._mark_date_review(item, event)
        item.setData(0, Qt.ItemDataRole.UserRole, LifecycleTreeItem(application.folder_path, event))
        self._add_contained_records(item, event.children)
        if event.source_document.suffix.casefold() == ".zip":
            self._mark_zip_container(item)
        return item

    @staticmethod
    def _mark_date_review(item: QTreeWidgetItem, event: LifecycleEvent) -> None:
        if event.event_date is None or event.date_evidence.date_status != DateStatus.NEEDS_VERIFICATION:
            return
        date_text = format_display_date(event.event_date)
        item.setText(0, item.text(0).replace(date_text, date_text + " \u26a0", 1))
        tooltip = item.toolTip(0)
        if tooltip.startswith("<qt>") and tooltip.endswith("</qt>"):
            item.setToolTip(0, tooltip[:-5] + "<br>" + DATE_VERIFICATION_MESSAGE + "</qt>")
        else:
            item.setToolTip(0, _plain_tooltip(
                (tooltip + "\n" if tooltip else "") + DATE_VERIFICATION_MESSAGE,
            ))

    @staticmethod
    def _mark_zip_container(item: QTreeWidgetItem) -> None:
        item.setData(0, Qt.ItemDataRole.UserRole + 1, "zip")
        item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)

    @staticmethod
    def _source_for_tree_item(item: QTreeWidgetItem) -> Optional[ContentSource]:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, ContentSource):
            return payload
        if isinstance(payload, ContainedRecord):
            return content_source(payload)
        if isinstance(payload, EStarAttachmentSelection):
            return EStarAttachmentSource(payload.event.source_document, payload.attachment)
        if isinstance(payload, LifecycleTreeItem):
            return DiskFileSource(payload.event.source_document)
        if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            return DiskFileSource(payload.node.document_path) if payload.node.document_path is not None else None
        return None

    @staticmethod
    def _zip_stamp(source: ContentSource) -> tuple[int, int]:
        stat = local_path(source.origin_path).stat()
        return stat.st_mtime_ns, stat.st_size

    def _populate_zip_children(self, item: QTreeWidgetItem, entries: tuple[ContentSource, ...]) -> None:
        item.setData(0, Qt.ItemDataRole.UserRole + 1, "zip-populating")
        index = QPersistentModelIndex(self.tree.indexFromItem(item))

        def append(offset: int) -> None:
            if not index.isValid():
                return
            parent = self.tree.itemFromIndex(QModelIndex(index))
            if parent is None:
                return
            for source in entries[offset:offset + 200]:
                child = QTreeWidgetItem([source.name])
                is_folder = isinstance(source, ZipFolderSource)
                child.setIcon(0, getNodeIcon(NavigatorNode(source.name, is_folder=is_folder)))
                child.setData(0, Qt.ItemDataRole.UserRole, source)
                child.setToolTip(0, _plain_tooltip("Contained in {}".format(source.parent.name)))
                parent.addChild(child)
                if is_folder:
                    child.setData(0, Qt.ItemDataRole.UserRole + 1, "zip-folder")
                    child.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
                elif Path(source.name).suffix.casefold() == ".zip":
                    self._mark_zip_container(child)
                elif Path(source.name).suffix.casefold() in {".eml", ".msg"}:
                    child.setData(0, Qt.ItemDataRole.UserRole + 1, "nested-email")
                    child.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
            offset += 200
            if offset < len(entries):
                QTimer.singleShot(0, lambda: append(offset))
            else:
                parent.setData(0, Qt.ItemDataRole.UserRole + 1, None)
                parent.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicatorWhenChildless)
                self._continue_source_reveal()

        append(0)

    def _zip_index_loaded(self, task: ZipIndexTask, result: Optional[ZipIndex], error: str,
                          item_index: QPersistentModelIndex, stamp: tuple[int, int]) -> None:
        self._zip_tasks.discard(task)
        if not item_index.isValid():
            return
        item = self.tree.itemFromIndex(QModelIndex(item_index))
        if item is None:
            return
        try:
            if not error and self._zip_stamp(task.source) != stamp:
                error = "The archive changed while it was being indexed. Refresh and try again."
        except (OSError, ValueError) as exc:
            error = str(exc)
        if error or result is None:
            item.setData(0, Qt.ItemDataRole.UserRole + 1, "zip")
            item.setToolTip(0, _plain_tooltip("Unable to read ZIP archive: " + error))
            self.statusBar().showMessage("Unable to read ZIP archive: " + error, 10000)
            if self._pending_source_reveal is not None:
                target = self._pending_source_reveal[0]
                try:
                    if any(source.identity == task.source.identity for source in source_chain(target)):
                        self._pending_source_reveal = None
                except ValueError as exc:
                    logger.warning("Unable to navigate contained record: %s", exc)
                    self._pending_source_reveal = None
            return
        self._zip_indexes[task.source.identity] = (stamp, result)
        self._populate_zip_children(item, result.children[""])
        if self.tree.currentItem() is item:
            self._show_selection(item, None, update_viewer=False)

    @staticmethod
    def _add_contained_records(item: QTreeWidgetItem, records: tuple[ContainedRecord, ...]) -> None:
        if records:
            item.setData(0, Qt.ItemDataRole.UserRole + 1, list(records))
            item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)

    def _populate_contained_records(self, item: QTreeWidgetItem) -> None:
        records = item.data(0, Qt.ItemDataRole.UserRole + 1)
        if records is None:
            return
        if records in ("zip-loading", "zip-populating"):
            return
        if records == "zip":
            source = self._source_for_tree_item(item)
            if source is None:
                self.statusBar().showMessage("Unable to identify this ZIP archive.", 8000)
                return
            try:
                stamp = self._zip_stamp(source)
            except (OSError, ValueError) as error:
                self.statusBar().showMessage("Unable to read ZIP archive: " + str(error), 10000)
                return
            cached = self._zip_indexes.get(source.identity)
            if cached is not None and cached[0] == stamp:
                self._populate_zip_children(item, cached[1].children[""])
                return
            item.setData(0, Qt.ItemDataRole.UserRole + 1, "zip-loading")
            task = ZipIndexTask(source)
            self._zip_tasks.add(task)
            index = QPersistentModelIndex(self.tree.indexFromItem(item))
            task.signals.completed.connect(
                lambda worker, result, error: self._zip_index_loaded(worker, result, error, index, stamp)
            )
            QThreadPool.globalInstance().start(task)
            return
        if records == "zip-folder":
            source = self._source_for_tree_item(item)
            if not isinstance(source, ZipFolderSource):
                return
            cached = self._zip_indexes.get(source.parent.identity)
            try:
                valid = cached is not None and cached[0] == self._zip_stamp(source)
            except (OSError, ValueError) as error:
                self.statusBar().showMessage("Unable to read ZIP archive: " + str(error), 10000)
                return
            if not valid or cached is None:
                self.statusBar().showMessage("The archive changed. Refresh the application.", 8000)
                return
            self._populate_zip_children(item, cached[1].children[source.entry_path])
            return
        item.setData(0, Qt.ItemDataRole.UserRole + 1, None)
        if records == "nested-email":
            record = item.data(0, Qt.ItemDataRole.UserRole)
            try:
                source_chain(record if isinstance(record, ContentSource) else content_source(record))
                records = read_email(record).children
                if records:
                    item.setText(0, "{} [{}]".format(record.name, len(records)))
            except (OSError, ValueError, RuntimeError, LookupError) as error:
                logger.warning("Unable to expand contained email: %s", error)
                self.statusBar().showMessage("Unable to expand contained email: " + str(error), 8000)
                item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicatorWhenChildless)
                return
        for record in records:
            child = QTreeWidgetItem([record.name])
            child.setIcon(0, getNodeIcon(NavigatorNode(record.name)))
            child.setData(0, Qt.ItemDataRole.UserRole, record)
            child.setToolTip(0, _plain_tooltip(record.limitation or "Contained in {}".format(record.parent.name)))
            item.addChild(child)
            if not record.limitation and Path(record.name).suffix.casefold() == ".zip":
                self._mark_zip_container(child)
            elif not record.limitation and Path(record.name).suffix.casefold() in {".eml", ".msg"}:
                child.setData(0, Qt.ItemDataRole.UserRole + 1, "nested-email")
                child.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
        item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicatorWhenChildless)

    def _on_tree_item_clicked(
        self, item: QTreeWidgetItem, _column: int
    ) -> None:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, DmsNavigationDocument):
            self._open_dms_reference(payload)
            return
        if isinstance(payload, DmsNavigationSource):
            parent = item.parent()
            if parent is not None and isinstance(parent.data(0, Qt.ItemDataRole.UserRole), DmsNavigationSource):
                self._browse_dms_source(payload)
            else:
                item.setExpanded(True)
            return
        if isinstance(payload, (ContainedRecord, ZipEntrySource)) and Path(payload.name).suffix.casefold() == ".zip":
            item.setExpanded(True)
            return
        if isinstance(payload, EStarFormSelection):
            self._open_correspondence_event(payload.event)
            return
        if isinstance(payload, EStarAttachmentSelection):
            self._open_estar_attachment(payload)
            return
        if isinstance(payload, LifecycleTreeItem):
            if payload.event.estar is not None:
                item.setExpanded(True)
                return
            if payload.event.source_document.suffix.casefold() == ".zip":
                item.setExpanded(True)
                return
            self._open_correspondence_event(payload.event)
            return

        sequence = None
        if isinstance(payload, SubmissionSequence):
            sequence = payload
        elif (
            isinstance(payload, SubmissionNodeSelection)
            and isinstance(payload.node, SectionNode)
            and re.match(r"^m1(?:-|$)", payload.node.label, re.IGNORECASE)
        ):
            if self.navigator_view_mode.currentIndex() == 1:
                self._open_current_cover_letter(item)
                return
            application = self._application_for_tree_item(item)
            if application is not None:
                sequence = next(
                    (
                        candidate
                        for candidate in application.sequences
                        if candidate.number == payload.sequence_number
                    ),
                    None,
                )

        if sequence is None:
            return

        cover_letter = self._cover_letter_in_sequence(sequence)
        if cover_letter is None:
            return
        document_path, document_title = cover_letter
        self.workspace.setCurrentWidget(self.viewer_page)
        self._open_document_from_tree(document_path, document_title)

    def _open_estar_attachment(self, selection: EStarAttachmentSelection) -> None:
        try:
            if Path(selection.attachment.name).suffix.casefold() != ".pdf":
                raise ValueError("Only embedded PDF attachments can currently be opened in URV.")
            source = EStarAttachmentSource(selection.event.source_document, selection.attachment)
            self._open_record_source(source, selection.attachment.name)
        except (OSError, RuntimeError, ValueError) as error:
            logger.warning("Unable to open eSTAR attachment: %s", error)
            QMessageBox.warning(self, "Unable to Open eSTAR Attachment", str(error))
            return
        if source.identity in self._document_panes:
            self._show_document_viewer_page(True)
            self.document_viewer_dock.show()
            self.document_viewer_dock.raise_()

    def _open_form_attachment(self, pane: DocumentViewerPane, attachment: ExtractedAttachment) -> None:
        viewer = pane.extracted_form_viewer
        try:
            if not isinstance(viewer.source, Path):
                raise ValueError("Opening attachments from contained forms is not supported.")
            stat = viewer.source.stat()
            if (stat.st_mtime_ns, stat.st_size) != viewer.source_stamp:
                raise ValueError("The source document changed. Reopen it before opening attachments.")
            source = EStarAttachmentSource(
                viewer.source,
                EStarAttachment(attachment.key, attachment.name, attachment.description, attachment.size),
            )
            self._open_record_source(source, attachment.name)
        except (OSError, RuntimeError, ValueError) as error:
            logger.warning("Unable to open form attachment: %s", error)
            QMessageBox.warning(pane, "Unable to Open Attachment", str(error))

    def _open_current_cover_letter(self, item: QTreeWidgetItem) -> None:
        def find(current: QTreeWidgetItem, in_cover: bool = False) -> Optional[DocumentNode]:
            payload = current.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, SubmissionNodeSelection):
                node = payload.node
                if isinstance(node, SectionNode):
                    in_cover = in_cover or bool(re.match(
                        r"^m1-2-cover-letters?(?:-|$)", node.label, re.IGNORECASE
                    ))
                elif in_cover and node.has_reference and node.document_path and not node.path_error:
                    return node
            for index in range(current.childCount()):
                result = find(current.child(index), in_cover)
                if result is not None:
                    return result
            return None

        document = find(item)
        if document is not None and document.document_path is not None:
            self.workspace.setCurrentWidget(self.viewer_page)
            self._open_document_from_tree(document.document_path, document.title or "(untitled)")

    @staticmethod
    def _cover_letter_in_sequence(
        sequence: SubmissionSequence,
    ) -> Optional[Tuple[Path, str]]:
        document = cover_letter(sequence)
        if document is None:
            return None
        if document.path_error:
            logger.warning(
                "Unable to open cover letter %s: %s",
                document.title,
                document.path_error,
            )
            return None
        if document.document_path is None:
            return None
        return document.document_path, document.title or "(untitled)"

    def _open_correspondence_event(self, event: LifecycleEvent) -> None:
        if not event.source_document.is_file():
            QMessageBox.warning(
                self,
                "Correspondence Document Missing",
                "The non-eCTD file no longer exists:\n\n{}".format(
                    event.source_document
                ),
            )
            return
        self.workspace.setCurrentWidget(self.viewer_page)
        self._open_document_from_tree(
            event.source_document, event.event_title
        )
        if event.source_document.name.casefold() == "define.xml":
            pane = self._document_panes[self._document_key(event.source_document)]
            pane.show_define_inventory()

    @staticmethod
    def _application_key(application: SubmissionModel) -> str:
        return str(application.folder_path.resolve()).casefold()

    @staticmethod
    def _application_for_tree_item(
        item: Optional[QTreeWidgetItem],
    ) -> Optional[SubmissionModel]:
        current = item
        while current is not None:
            payload = current.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, SubmissionModel):
                return payload
            current = current.parent()
        return None

    def _application_for_path(
        self, path: Optional[Path]
    ) -> Optional[SubmissionModel]:
        if path is None:
            return None
        resolved_path = path.resolve()
        matches: List[Tuple[int, SubmissionModel]] = []
        for state in self._loaded_applications.values():
            application = state.model
            if resolved_path in self.non_ectd_folders.files(application.folder_path):
                matches.append((len(resolved_path.parts), application))
            try:
                resolved_path.relative_to(
                    application.folder_path.resolve()
                )
            except ValueError:
                continue
            matches.append((len(application.folder_path.resolve().parts), application))
        if not matches:
            for state in self._loaded_applications.values():
                for _, _, folder in self._enabled_content_folders(state.model):
                    if resolved_path.is_relative_to(folder.resolve()):
                        matches.append((len(folder.resolve().parts), state.model))
        if not matches:
            return None
        longest = max(length for length, _ in matches)
        for length, application in matches:
            if length == longest and application is self.application:
                return application
        return next(application for length, application in matches if length == longest)

    def _application_for_pane(self, pane: DocumentViewerPane) -> Optional[SubmissionModel]:
        if pane.document_source is not None and not isinstance(pane.document_source, DiskFileSource):
            return pane.study_application or self._application_for_path(pane.document_source.origin_path)
        context = self._search_pane_context.get(pane)
        if context is not None and pane.document_path is not None:
            path_key, application_key = context
            if path_key == self._document_key(pane.document_path):
                state = self._loaded_applications.get(application_key)
                if state is not None:
                    return state.model
        return self._application_for_path(pane.document_path)

    def _on_tree_current_item_changed(
        self,
        current: Optional[QTreeWidgetItem],
        _previous: Optional[QTreeWidgetItem],
    ) -> None:
        if self._pending_source_reveal is not None and not self._syncing_document_tree:
            self._pending_source_reveal = None
        payload = current.data(0, Qt.ItemDataRole.UserRole) if current is not None else None
        if isinstance(payload, LoadingWorkspaceApplication):
            self.application = None
            self.setWindowTitle("URV")
            self._progressive_user_selected_key = payload.key
            self._pending_saved_selected = str(payload.path)
            self._prioritize_progressive_application(payload.key)
            self._show_selection(current, None, update_viewer=False)
            self.empty_product_message.setVisible(False)
            self._update_status_bar()
            return
        application = self._application_for_tree_item(current)
        if isinstance(payload, UnavailableWorkspaceApplication):
            self.application = None
            self.setWindowTitle("URV")
        if application is not None:
            self.application = application
            if self._progressive_user_selected_key is not None:
                self._progressive_user_selected_key = None
            if not self._preserve_application_selection and current is not None:
                state = self._loaded_applications.get(
                    self._application_key(application)
                )
                if state is not None:
                    state.last_selected_item = current
                    payload = current.data(
                        0, Qt.ItemDataRole.UserRole
                    )
                    if isinstance(payload, SubmissionSequence):
                        state.last_sequence_number = payload.number
                    elif isinstance(payload, SubmissionNodeSelection):
                        state.last_sequence_number = payload.sequence_number
            self.setWindowTitle(
                "URV - {}".format(
                    self._product_display_name(application)
                )
            )
        self._show_selection(
            current, None, update_viewer=not self._syncing_document_tree
        )
        self.empty_product_message.setVisible(
            current is not None
            and isinstance(current.data(0, Qt.ItemDataRole.UserRole), SubmissionModel)
            and current.data(0, Qt.ItemDataRole.UserRole).workspace_product
            and current.childCount() == 0
        )
        self._update_status_bar()

    def _show_tree_context_menu(self, position: QPoint) -> None:
        item = self.tree.itemAt(position)
        if item is not None:
            if item.isSelected() and len(self.tree.selectedItems()) > 1:
                self.tree.setCurrentItem(item, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
            else:
                self.tree.setCurrentItem(item)
        self._create_tree_context_menu(item).exec(
            self.tree.viewport().mapToGlobal(position)
        )

    def _create_tree_context_menu(
        self, item: Optional[QTreeWidgetItem], product: Optional[SubmissionModel] = None,
    ) -> QMenu:
        menu = QMenu(self.tree)
        payload = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if (item is not None and item.parent() is None
                and isinstance(payload, (SubmissionModel, UnavailableWorkspaceApplication))):
            index = self._navigator_index_for_item(item)
            available = (self.entity_data.manager is not None and self.identity_registry is not None
                         and not getattr(self, "_product_order_error", "") and index.isValid())
            up = menu.addAction("Move Product Up")
            up.setEnabled(available and index.row() > 0)
            up.triggered.connect(lambda _checked=False, selected=item: self._move_product(selected, -1))
            down = menu.addAction("Move Product Down")
            down.setEnabled(available and index.row() + 1 < self.navigator_model.rowCount())
            down.triggered.connect(lambda _checked=False, selected=item: self._move_product(selected, 1))
            menu.addSeparator()
        if isinstance(payload, LoadingWorkspaceApplication):
            queue = self._progressive_load_queue
            status = queue.status(payload.key) if queue is not None else None
            if status is not None and status.state is ApplicationLoadState.QUEUED:
                menu.addAction("Load Sooner").triggered.connect(
                    lambda _checked=False, key=payload.key:
                    self._prioritize_progressive_application(key))
            menu.addAction("Remove Product...").triggered.connect(
                lambda _checked=False, loading=payload:
                self._remove_loading_workspace_application(loading))
            return menu
        if isinstance(payload, UnavailableWorkspaceApplication):
            queue = self._progressive_load_queue
            status = queue.status(self._application_key(payload.model)) if queue is not None else None
            if status is not None and status.state is ApplicationLoadState.FAILED:
                menu.addAction("Retry Loading").triggered.connect(
                    lambda _checked=False, unavailable=payload:
                    self._retry_unavailable_workspace_application(unavailable))
                menu.addSeparator()
            menu.addAction("Remove Product...").triggered.connect(
                lambda _checked=False, unavailable=payload:
                self._remove_unavailable_workspace_application(unavailable))
            return menu
        expansion_scopes = (
            ("Branch", "branch"),
            ("Module", "module"),
            ("Submission", "submission"),
            ("Application", "application"),
        )
        for label, scope in expansion_scopes:
            expand_action = menu.addAction("Expand {}".format(label))
            expand_action.setEnabled(
                self._tree_scope_item(item, scope) is not None
            )
            expand_action.triggered.connect(
                self._tree_scope_action_handler(item, scope, True)
            )
            collapse_action = menu.addAction("Collapse {}".format(label))
            collapse_action.setEnabled(
                self._tree_scope_item(item, scope) is not None
            )
            collapse_action.triggered.connect(
                self._tree_scope_action_handler(item, scope, False)
            )
            if scope != "application":
                menu.addSeparator()

        if item is not None:
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, DmsNavigationSource):
                menu.addAction("Browse / Reconnect DMS...").triggered.connect(
                    lambda _checked=False, source=payload: self._browse_dms_source(source)
                )
            elif isinstance(payload, DmsNavigationDocument):
                menu.addAction("Open DMS Document").triggered.connect(
                    lambda _checked=False, document=payload: self._open_dms_reference(document)
                )
            if (self._is_metadata_export_record(item)
                    or item.isSelected() and any(self._is_metadata_export_record(selected)
                                                 for selected in self.tree.selectedItems())):
                menu.addAction("Export Metadata to JSON").triggered.connect(self._export_selected_metadata)
            if not isinstance(payload, (EStarFormSelection, EStarAttachmentSelection, ContainedRecord)):
                menu.addAction(COMBINED_PDF_ACTION_LABEL).triggered.connect(
                    lambda _checked=False, selected=item:
                    self._create_combined_pdf(
                        self.tree.selectedItems() if selected in self.tree.selectedItems() else [selected])
                )
            if self._hidden_record_for_item(item) is not None:
                menu.addAction("Hide Record").triggered.connect(
                    lambda _checked=False, selected=item: self._hide_tree_record(selected)
                )
            if isinstance(payload, EStarAttachmentSelection):
                menu.addAction("Open").triggered.connect(
                    lambda _checked=False, selected=payload: self._open_estar_attachment(selected)
                )
            if isinstance(payload, SubmissionModel):
                if not self._loaded_applications[self._application_key(payload)].product_parent:
                    menu.addAction("Rename Product...").triggered.connect(
                        lambda _checked=False, product=payload: self._rename_product(product)
                    )
                association_product = product or self._associated_product(payload)
                menu.addAction("Remove Product..." if association_product is None
                               else "Remove eCTD Application...").triggered.connect(
                    lambda _checked=False, application=payload, parent=association_product:
                    self._remove_workspace_application(application, parent))
                menu.addAction("Edit Application Regulatory Information...").triggered.connect(
                    lambda _checked=False, application=payload:
                    self._edit_application_information(application)
                )
                if payload.workspace_product:
                    menu.addAction("Add Connected DMS Source...").triggered.connect(
                        lambda _checked=False, selected=payload: self._associate_dms_source(selected)
                    )
                    menu.addAction("Associate Existing Application...").triggered.connect(
                        lambda _checked=False, product=payload: self._associate_existing_application(product)
                    )
                if payload.workspace_product and self.display_preferences.enabled("ectd"):
                    menu.addAction("Add eCTD Folder...").triggered.connect(
                        lambda _checked=False, product=payload: self._select_product_ectd_folder(product)
                    )
                    state = self._loaded_applications[self._application_key(payload)]
                    applications = menu.addMenu("eCTD Application Actions")
                    for key in state.ectd_children:
                        child = self._loaded_applications.get(key)
                        if child is None or child.tree_item is None:
                            continue
                        child_menu = self._create_tree_context_menu(child.tree_item, payload)
                        child_menu.setTitle(child.model.folder_path.name)
                        details = QAction("Show Application Details", child_menu)
                        details.triggered.connect(lambda _checked=False, target=child.tree_item, owner=payload:
                                                  self._select_application_occurrence(target, owner))
                        child_menu.insertAction(child_menu.actions()[0], details)
                        applications.addMenu(child_menu)
                    applications.setEnabled(bool(applications.actions()))
                if self.display_preferences.enabled("non_ectd"):
                    file_action = menu.addAction("Add Files...")
                    file_action.triggered.connect(
                        lambda _checked=False, application=payload:
                        self._select_non_ectd_files(application)
                    )
                    for path in self.non_ectd_folders.files(payload.folder_path):
                        file_menu = menu.addMenu(str(path))
                        file_menu.addAction("Remove Linked File").triggered.connect(
                            lambda _checked=False, application=payload, file_path=path:
                            self._remove_non_ectd_file(application, file_path)
                        )
                    folder_action = menu.addAction("Add Folder...")
                    folder_action.triggered.connect(
                        lambda _checked=False, application=payload:
                        self._select_correspondence_folder(application)
                    )
                if self.display_preferences.enabled("folders"):
                    for folder in self._non_ectd_folders_for(payload):
                        if not self.display_preferences.enabled(folder.role):
                            continue
                        folder_menu = menu.addMenu(str(folder.path))
                        enabled_action = folder_menu.addAction("Show Folder")
                        enabled_action.setCheckable(True)
                        enabled_action.setChecked(folder.enabled)
                        enabled_action.triggered.connect(
                            lambda checked, application=payload, path=folder.path:
                            self._set_non_ectd_folder_enabled(application, path, checked)
                        )
                        folder_menu.addAction("Remove Folder").triggered.connect(
                            lambda _checked=False, application=payload, path=folder.path:
                            self._remove_non_ectd_folder(application, path)
                        )
                if self.non_ectd_folders.needs_recovery(payload.folder_path):
                    menu.addAction("Confirm Non-eCTD Folder Recovery...").triggered.connect(
                        lambda _checked=False, application=payload:
                        self._confirm_non_ectd_folder_recovery(application)
                    )
                menu.addSeparator()
            elif isinstance(payload, SubmissionSequence):
                application = self._application_for_tree_item(item)
                previous = previous_sequence(application, payload) if application is not None else None
                compare_action = menu.addAction("Compare to Previous Sequence")
                compare_action.setEnabled(previous is not None)
                if previous is None:
                    compare_action.setToolTip("No previous loaded sequence is available.")
                else:
                    compare_action.triggered.connect(
                        lambda _checked=False, application_model=application,
                        earlier=previous, current=payload:
                        self._open_sequence_comparison(application_model, earlier, current)
                    )
                overrides = (
                    self.metadata_store.get_sequence_overrides(
                        application.folder_path, payload.number
                    )
                    if application is not None
                    else {}
                )
                menu.addAction("Edit...").triggered.connect(
                    lambda _checked=False, sequence=payload, application_model=application:
                    self._edit_sequence_summary(application_model, sequence)
                )
                menu.addAction("Edit Submission Date...").triggered.connect(
                    lambda _checked=False, sequence=payload,
                    application_model=application:
                    self._edit_sequence_value(
                        application_model, sequence, "date"
                    )
                )
                menu.addAction(
                    "Edit Submission Descriptor..."
                ).triggered.connect(
                    lambda _checked=False, sequence=payload,
                    application_model=application:
                    self._edit_sequence_value(
                        application_model, sequence, "descriptor"
                    )
                )
                reset_menu = menu.addMenu("Reset Submission Value")
                for field_name, label in (
                    ("date", "Date"),
                    ("descriptor", "Descriptor"),
                ):
                    reset_action = reset_menu.addAction(label)
                    reset_action.setEnabled(field_name in overrides)
                    reset_action.triggered.connect(
                        lambda _checked=False, sequence=payload,
                        application_model=application,
                        override_field=field_name:
                        self._reset_sequence_value(
                            application_model, sequence, override_field
                        )
                    )
                menu.addSeparator()
            elif isinstance(payload, NonEctdFolder) or (
                isinstance(payload, LifecycleTreeItem) and payload.sequence is None
            ):
                event = payload.event
                menu.addAction("Edit...").triggered.connect(
                    lambda _checked=False, event_payload=payload:
                    self._edit_non_ectd_record(event_payload)
                )
                if self._can_confirm_record_date(payload):
                    confirm = menu.addAction("Confirm Date")
                    confirm.setEnabled(event.event_date is not None
                                       and event.date_evidence.date_status != DateStatus.VERIFIED)
                    confirm.triggered.connect(
                        lambda _checked=False, record=payload: self._confirm_record_date(record))
                if isinstance(payload, LifecycleTreeItem):
                    menu.addAction("Open Source Document").triggered.connect(
                        lambda _checked=False, source_event=event:
                        self._open_correspondence_event(source_event)
                    )
                menu.addSeparator()
            elif isinstance(payload, SubmissionNodeSelection):
                node = payload.node
                menu.addSeparator()
                if isinstance(node, DocumentNode):
                    document_available = (
                        node.has_reference
                        and node.document_path is not None
                        and node.path_error is None
                    )
                    open_action = menu.addAction("Open")
                    open_action.setEnabled(document_available)
                    open_action.triggered.connect(
                        lambda: self._open_document_in_viewer(item)
                    )
                    new_tab_action = menu.addAction("Open In New Tab")
                    new_tab_action.setEnabled(document_available)
                    new_tab_action.triggered.connect(
                        lambda: self._open_document_in_new_tab(item)
                    )
                    new_window_action = menu.addAction("Open in Separate Window")
                    new_window_action.setEnabled(document_available)
                    new_window_action.triggered.connect(
                        lambda: self._open_document_in_separate_window(item)
                    )
                    menu.addSeparator()
                    copy_path_action = menu.addAction("Copy File Path")
                    copy_path_action.setEnabled(document_available)
                    copy_path_action.triggered.connect(
                        lambda: self._copy_document_path(item)
                    )
                    copy_relative_action = menu.addAction(
                        "Copy Relative eCTD Path"
                    )
                    copy_relative_action.setEnabled(document_available)
                    copy_relative_action.triggered.connect(
                        lambda: self._copy_relative_ectd_path(item)
                    )
                    reveal_action = menu.addAction(
                        "Reveal in Finder" if sys.platform == "darwin" else "Reveal In Explorer"
                    )
                    reveal_action.setEnabled(document_available)
                    reveal_action.triggered.connect(
                        lambda: self._reveal_document_in_explorer(item)
                    )
                    menu.addSeparator()
                    menu.addAction("View Metadata").triggered.connect(
                        lambda: self._view_document_metadata(item)
                    )
                    menu.addSeparator()
                    menu.addAction("Copy Document Title").triggered.connect(
                        lambda: QApplication.clipboard().setText(item.text(0))
                    )

        if item is not None:
            pdf_path = self._pdf_record_path(item)
            if pdf_path is not None:
                menu.addSeparator()
                menu.addAction("Compare PDF Versions...").triggered.connect(
                    lambda _checked=False, path=pdf_path: self._select_pdf_comparison(path)
                )
                selected = self.tree.selectedItems()
                if len(selected) == 2 and item in selected:
                    paths = [self._pdf_record_path(selected_item) for selected_item in selected]
                    if all(path is not None for path in paths):
                        menu.addAction("Compare PDFs").triggered.connect(
                            lambda _checked=False, first=paths[0], second=paths[1]:
                            self._choose_pdf_order(first, second)
                        )

        self.link_controller.run(
            lambda: self.link_controller.tree_menu(menu, self._link_record_for_item(item))
        )
        return menu

    def _edit_sequence_value(
        self,
        application: Optional[SubmissionModel],
        sequence: SubmissionSequence,
        field_name: str,
    ) -> None:
        if application is None:
            return
        overrides = self.metadata_store.get_sequence_overrides(
            application.folder_path, sequence.number
        )
        if field_name == "date":
            current_value = overrides.get("date")
            if current_value is None:
                original_date = self._sequence_submission_date(sequence)
                current_value = (
                    original_date.isoformat() if original_date else ""
                )
            value, accepted = QInputDialog.getText(
                self,
                "Edit Submission Date",
                "Submission date (YYYY MMM DD):",
                QLineEdit.EchoMode.Normal,
                format_known_date(current_value),
            )
            if not accepted:
                return
            value = value.strip()
            if not value:
                QMessageBox.warning(
                    self,
                    "Invalid Submission Date",
                    "Enter a date in YYYY MMM DD format. Use Reset Submission Value to restore the eCTD date.",
                )
                return
            try:
                value = parse_date_input(value).isoformat()
            except ValueError:
                QMessageBox.warning(
                    self,
                    "Invalid Submission Date",
                    "Enter a valid date in YYYY MMM DD format.",
                )
                return
        else:
            current_value = overrides.get("descriptor")
            if current_value is None:
                current_value = (
                    sequence.metadata.submission_description
                    if sequence.metadata is not None
                    else ""
                ) or ""
            value, accepted = QInputDialog.getText(
                self,
                "Edit Submission Descriptor",
                "Submission descriptor:",
                QLineEdit.EchoMode.Normal,
                current_value,
            )
            if not accepted:
                return
            value = value.strip()
            if not value:
                QMessageBox.warning(
                    self,
                    "Invalid Submission Descriptor",
                    "Enter a descriptor. Use Reset Submission Value to restore the eCTD descriptor.",
                )
                return

        try:
            self.metadata_store.save_sequence_override(
                application.folder_path, sequence.number, field_name, value
            )
        except CorrespondenceError as error:
            logger.exception("Unable to save sequence metadata")
            QMessageBox.warning(self, "Unable to Save", str(error))
            return
        self._refresh_lifecycle_for_application(application, reuse_content=True)

    def _edit_sequence_summary(
        self, application: Optional[SubmissionModel], sequence: SubmissionSequence,
    ) -> None:
        if application is None:
            return
        event = self._sequence_lifecycle_event(application.folder_path, sequence)
        dialog = RegulatorySummaryEditDialog(event, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = {
            ("descriptor" if key == "description" else key): value
            for key, value in dialog.overrides().items()
        }
        if not values:
            return
        try:
            self.metadata_store.save_sequence_overrides(
                application.folder_path, sequence.number, values
            )
        except CorrespondenceError as error:
            logger.exception("Unable to save sequence metadata")
            QMessageBox.warning(self, "Unable to Save", str(error))
            return
        self._refresh_lifecycle_for_application(application, reuse_content=True)
        state = self._loaded_applications.get(self._application_key(application))
        if state is not None and state.tree_item is not None:
            for index in range(state.tree_item.childCount()):
                item = state.tree_item.child(index)
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(payload, SubmissionSequence) and payload.number == sequence.number:
                    self.tree.setCurrentItem(item)
                    break

    def _reset_sequence_value(
        self,
        application: Optional[SubmissionModel],
        sequence: SubmissionSequence,
        field_name: str,
    ) -> None:
        if application is None:
            return
        try:
            self.metadata_store.clear_sequence_override(
                application.folder_path, sequence.number, field_name
            )
        except CorrespondenceError as error:
            logger.exception("Unable to reset sequence metadata")
            QMessageBox.warning(self, "Unable to Save", str(error))
            return
        self._refresh_lifecycle_for_application(application, reuse_content=True)

    def _add_display_folder(self, area: str) -> None:
        application = self._application_for_tree_item(self.tree.currentItem()) or self.application
        if application is not None:
            product = self._associated_product(application)
            if product is not None:
                application = product
        if area == "ectd":
            if application is not None and application.workspace_product:
                self._select_product_ectd_folder(application)
            else:
                self._open_submission()
            return
        if application is None:
            if area == "folders" and QMessageBox.question(
                    self, "Create a Product",
                    "Create a product before adding this folder?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Yes) == QMessageBox.StandardButton.Yes:
                application = self._new_product()
            if application is None:
                return
        if area == "folders":
            self._select_correspondence_folder(application)

    def _select_correspondence_folder(
        self, application: SubmissionModel
    ) -> None:
        if not self.feature_flags.enable_non_ectd:
            raise CorrespondenceError("Non-eCTD is disabled by internal configuration.")
        selected = QFileDialog.getExistingDirectory(
            self,
            "Add Folder",
            str(application.folder_path) if application.folder_path.is_dir() else "",
            QFileDialog.Option.ShowDirsOnly,
        )
        if not selected:
            return
        self._add_selected_product_folder(application, Path(selected))

    def _add_selected_product_folder(self, application: SubmissionModel, selected: Path) -> None:
        try:
            path = local_path(selected)
            is_ectd = is_ectd_folder(path)
            if is_ectd and application.workspace_product:
                self._add_product_ectd_folder(application, path)
                return
            self.license_manager.require_folder(
                is_ectd=is_ectd,
                existing_submissions=int(is_ectd),
            )
            if is_ectd:
                self.license_manager.require_folder(is_ectd=False)
            if not self.feature_flags.enable_non_ectd:
                raise ValueError("Non-eCTD is disabled by internal configuration.")
            self._non_ectd_folders_for(application)
            self._check_product_folder_overlap(application, path)
            self.non_ectd_folders.add(application.folder_path, path)
        except LicenseRequiredError as error:
            show_license_required(self, error)
            return
        except (OSError, ValueError, ET.ParseError) as error:
            QMessageBox.warning(self, "Unable to Add Folder", str(error))
            return
        self._non_ectd_folders_changed(application)

    @staticmethod
    def _check_product_folder_overlap(application: SubmissionModel, folder: Path) -> None:
        if not application.workspace_product:
            return
        path = local_path(folder)
        if any(path.is_relative_to(source) or source.is_relative_to(path)
               for source in application.ectd_sources):
            raise ValueError("eCTD and other linked folders must not overlap.")

    def _select_product_ectd_folder(self, product: SubmissionModel) -> None:
        if self._submission_parse_dialog is not None:
            return
        selected = QFileDialog.getExistingDirectory(
            self, "Add eCTD Application Folder", "", QFileDialog.Option.ShowDirsOnly)
        if not selected:
            return
        def resolve_existing(path: Path) -> Optional[SubmissionModel]:
            state = self._loaded_applications.get(self._document_key(path))
            return state.model if state is not None else None

        dialog = SubmissionParseDialog(
            self, selected, True, self._prepare_open_submission_discovery,
            lambda application, scan: self._prepare_product_ectd_source(product, application, scan),
            require_ectd=True,
            existing_keys=frozenset(self._loaded_applications),
            resolve_existing=resolve_existing,
        )
        self._submission_parse_dialog = dialog
        try:
            dialog.start()
            dialog.exec()
            if not dialog.completed:
                dialog.abandoned = True
                dialog.loading_finished.connect(lambda: self._finish_interrupted_submission_parse(dialog))
                logger.warning("Application loading was interrupted while work was still running.")
                return
            if dialog.error == "__not_ectd__":
                self._add_selected_product_folder(product, Path(selected))
            elif dialog.application is None:
                if isinstance(dialog.exception, LicenseRequiredError):
                    show_license_required(self, dialog.exception)
                else:
                    QMessageBox.warning(self, "Unable to Add eCTD Folder",
                                        dialog.error or "Application loading failed.")
        finally:
            if dialog.completed:
                self._submission_parse_dialog = None
                dialog.deleteLater()

    def _prepare_product_ectd_source(
        self, product: SubmissionModel, parsed: SubmissionModel,
        scan: Optional[UnindexedScanResult],
    ) -> Generator[object, None, None]:
        path = local_path(parsed.folder_path)
        registered = next((item for item in self.library_panel.workspace_applications.get()
                           if item.workspace_product and item.folder_path == product.folder_path), None)
        if registered is None:
            raise ValueError("The product is no longer registered.")
        self.license_manager.require_folder(is_ectd=True, existing_submissions=len(registered.ectd_sources))
        if any(path.is_relative_to(local_path(folder.path)) or
               local_path(folder.path).is_relative_to(path)
               for folder in self._non_ectd_folders_for(product)):
            raise ValueError("eCTD and other linked folders must not overlap.")
        product_key = self._application_key(product)
        product_state = self._loaded_applications.get(product_key)
        if product_state is None or product_state.tree_item is None:
            raise ValueError("The product is no longer loaded.")
        key = self._document_key(path)
        existing = self._loaded_applications.get(key)
        if existing is not None:
            self._associate_product_application(product, existing.model)
            return

        if not parsed.sequences:
            raise ValueError("The selected folder contains no eCTD submissions.")
        model = parsed
        if not self.display_preferences.enabled("ectd"):
            model = replace(parsed, sequences=[], metadata=None, identifier="Not provided",
                            records_loaded=False)
        self.library_panel.product_id_store.initialize(model)
        self._non_ectd_folders_for(model)
        self.non_ectd_folders.files(model.folder_path)
        state = LoadedApplicationState(
            model=model, scan_ectd_physical=True,
            unindexed_content=scan.content if scan is not None else {},
            unindexed_scan_errors=scan.errors if scan is not None else [],
            product_parent=product_key,
        )
        staging = QTreeWidget()
        item = QTreeWidgetItem(["eCTD Application: " + path.name])
        item.setIcon(0, getNodeIcon(NavigatorNode(is_folder=True)))
        item.setData(0, Qt.ItemDataRole.UserRole, model)
        item.setToolTip(0, str(path))
        staging.addTopLevelItem(item)
        state.tree_item = item
        state.content_service = CorrespondenceService(self.settings, review_data=self.review_data, retain_loaded=True)
        steps = self._build_lifecycle_tree_steps(
            model, item, incremental=True, defer_study=True, background_inspection=True,
        )
        try:
            with state.content_service.loaded_snapshot(False):
                while True:
                    if key in self._loaded_applications:
                        raise RuntimeError("This application was loaded while navigation was being built.")
                    self._loaded_applications[key] = state
                    try:
                        step = next(steps)
                    except StopIteration:
                        break
                    finally:
                        self._loaded_applications.pop(key, None)
                    yield step
            self._loaded_applications[key] = state
            try:
                self._register_tree_identities(model, item)
            finally:
                self._loaded_applications.pop(key, None)
            if self._submission_parse_dialog is not None:
                self._submission_parse_dialog.label.setText("Finalizing application {}...".format(path.name))
            original_sources = product.ectd_sources
            original_state_sources = product_state.model.ectd_sources
            original_children = [(associated, list(associated.ectd_children))
                                 for associated in self._loaded_applications.values()
                                 if associated.model.workspace_product]
            unavailable = []
            finalizing_started = time.perf_counter()
            try:
                product.ectd_sources = (*original_sources, path)
                product_state.model.ectd_sources = (*original_state_sources, path)
                self._loaded_applications[key] = state
                for associated, _children in original_children:
                    if (any(self._document_key(source) == key for source in associated.model.ectd_sources)
                            and key not in associated.ectd_children):
                        associated.ectd_children.append(key)
                staging.takeTopLevelItem(0)
                product_state.tree_item.addChild(item)
                item.setHidden(not self.display_preferences.enabled("ectd"))
                for unavailable_key, unavailable_item in list(self._unavailable_workspace_items.items()):
                    payload = unavailable_item.data(0, Qt.ItemDataRole.UserRole)
                    if (isinstance(payload, UnavailableWorkspaceApplication)
                            and self._application_key(payload.model) == key):
                        parent = unavailable_item.parent()
                        index = (parent.indexOfChild(unavailable_item) if parent is not None
                                 else self.tree.indexOfTopLevelItem(unavailable_item))
                        unavailable.append((unavailable_key, unavailable_item, parent, index))
                        self._unavailable_workspace_items.pop(unavailable_key)
                        if parent is not None:
                            parent.removeChild(unavailable_item)
                        elif index >= 0:
                            self.tree.takeTopLevelItem(index)
                if state.study_loading_item is not None:
                    item.removeChild(state.study_loading_item)
                    state.study_loading_item = None
                    self._add_study_view(state, item)
                self._navigator_refresh_timer.stop()
                self._refresh_navigator_projection()
                updated = self.library_panel.workspace_applications.associate_application(product, parsed)
            except Exception:
                product.ectd_sources = original_sources
                product_state.model.ectd_sources = original_state_sources
                for associated, children in original_children:
                    associated.ectd_children = children
                self._loaded_applications.pop(key, None)
                product_state.tree_item.removeChild(item)
                for unavailable_key, unavailable_item, parent, index in unavailable:
                    self._unavailable_workspace_items[unavailable_key] = unavailable_item
                    if parent is not None:
                        parent.insertChild(index, unavailable_item)
                    elif index >= 0:
                        self.tree.insertTopLevelItem(index, unavailable_item)
                self._schedule_navigator_refresh()
                log_timing("application finalization", finalizing_started)
                raise
            product.ectd_sources = updated.ectd_sources
            product_state.model.ectd_sources = updated.ectd_sources
            if hasattr(self, "empty_product_message"):
                self.empty_product_message.setVisible(False)
            log_timing("application finalization", finalizing_started)
        finally:
            steps.close()

    def _select_application_occurrence(self, item: QTreeWidgetItem, product: SubmissionModel) -> None:
        state = self._loaded_applications.get(self._application_key(product))
        if state is not None and state.tree_item is not None:
            self.navigator_model.preferred_product = QPersistentModelIndex(self.tree.indexFromItem(state.tree_item))
        same_source = self.tree.currentItem() is item
        self.tree.setCurrentItem(item)
        self._sync_navigator_selection()
        if same_source:
            self._update_navigator_context(item)

    def _associate_existing_application(self, product: SubmissionModel) -> None:
        applications = [state.model for state in self._loaded_applications.values() if not state.model.workspace_product]
        if not applications:
            QMessageBox.information(self, "No Loaded Applications",
                                    "Open an application in URV first, or use Add eCTD Folder.")
            return
        dialog = AssociateApplicationDialog(applications, product, self)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            application = dialog.selected_application()
            if application is None:
                QMessageBox.warning(self, "Choose Application", "Select an application that is not already associated.")
                return
            self._associate_product_application(product, application)
        finally:
            dialog.deleteLater()

    def _associate_product_application(self, product: SubmissionModel, application: SubmissionModel) -> None:
        try:
            if self._application_key(application) not in self._loaded_applications:
                raise ValueError("The selected application is no longer loaded.")
            self._check_product_folder_overlap(product, application.folder_path)
            if any(application.folder_path.is_relative_to(local_path(folder.path))
                   or local_path(folder.path).is_relative_to(application.folder_path)
                   for folder in self._non_ectd_folders_for(product)):
                raise ValueError("Application and other linked folders must not overlap.")
            updated = self.library_panel.workspace_applications.associate_application(product, application)
        except LicenseRequiredError as error:
            show_license_required(self, error)
            return
        except (OSError, ValueError) as error:
            logger.warning("Unable to associate application: %s", error)
            QMessageBox.warning(self, "Unable to Associate Application", str(error))
            return
        state = self._loaded_applications[self._application_key(product)]
        state.model.ectd_sources = updated.ectd_sources
        self._load_product_sources(state)
        self._refresh_lifecycle_for_application(state.model, reuse_content=True)
        self._schedule_navigator_refresh()

    def _add_product_ectd_folder(self, product: SubmissionModel, path: Path) -> None:
        try:
            registered = next((item for item in self.library_panel.workspace_applications.get()
                               if item.workspace_product and item.folder_path == product.folder_path), None)
            if registered is None:
                raise ValueError("The product is no longer registered.")
            self.license_manager.require_folder(is_ectd=True, existing_submissions=len(registered.ectd_sources))
            if any(path.is_relative_to(local_path(folder.path)) or
                   local_path(folder.path).is_relative_to(path)
                   for folder in self._non_ectd_folders_for(product)):
                raise ValueError("eCTD and other linked folders must not overlap.")
            existing = self._loaded_applications.get(self._document_key(path))
            updated = (self.library_panel.workspace_applications.associate_application(product, existing.model)
                       if existing is not None else
                       self.library_panel.workspace_applications.add_ectd_source(product, path))
        except LicenseRequiredError as error:
            show_license_required(self, error)
            return
        except (OSError, ValueError, ET.ParseError) as error:
            logger.warning("Unable to add eCTD application: %s", error)
            QMessageBox.warning(self, "Unable to Add eCTD Folder", str(error))
            return
        product.ectd_sources = updated.ectd_sources
        state = self._loaded_applications[self._application_key(product)]
        state.model.ectd_sources = updated.ectd_sources
        self._load_product_sources(state)
        self._refresh_lifecycle_for_application(product, reuse_content=True)

    def _confirm_planning_change(self) -> bool:
        if not any(editor.pages.currentIndex() == 1
                   for editor in self.regulatory_summary.findChildren(UserNotesEditor)):
            return True
        return QMessageBox.question(
            self, "Change Folders",
            "Changing folders will discard the unsaved User Notes draft. Continue?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Discard

    def _select_non_ectd_files(self, application: SubmissionModel) -> None:
        selected, _ = QFileDialog.getOpenFileNames(
            self, "Add Files", str(application.folder_path), "All Files (*)",
        )
        if not selected:
            return
        try:
            self.non_ectd_folders.add_files(application.folder_path, [Path(path) for path in selected])
        except (OSError, ValueError) as error:
            logger.exception("Unable to link files")
            QMessageBox.warning(self, "Unable to Add Files", str(error))
            return
        self._non_ectd_folders_changed(application)

    def _remove_non_ectd_file(self, application: SubmissionModel, path: Path) -> None:
        if not self._prepare_non_ectd_folder_removal(application, path):
            return
        try:
            self.non_ectd_folders.remove_file(application.folder_path, path)
        except (OSError, ValueError) as error:
            logger.exception("Unable to remove linked file")
            QMessageBox.warning(self, "Unable to Remove File", str(error))
            return
        self._non_ectd_folders_changed(application)

    def _confirm_non_ectd_folder_recovery(self, application: SubmissionModel) -> None:
        try:
            folders = self._non_ectd_folders_for(application)
            lines = [
                "{}{}".format(folder.path, " (hidden)" if not folder.enabled else "")
                for folder in folders
            ]
            answer = QMessageBox.question(
                self, "Confirm Non-eCTD Folder Recovery",
                "The original folder list could not be verified. Exports remain blocked "
                "until you confirm that the following list contains every Non-eCTD source "
                "folder that must be protected, including hidden folders:\n\n{}\n\n"
                "Have you restored and checked the complete list?".format(
                    "\n".join(lines) if lines else "(No folders configured)"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            self.non_ectd_folders.confirm_recovery(application.folder_path)
        except (OSError, ValueError) as error:
            logger.exception("Unable to confirm Non-eCTD folder recovery")
            QMessageBox.warning(self, "Recovery Failed", str(error))
            return
        self.statusBar().showMessage("Non-eCTD folder recovery confirmed.", 10000)

    def _prepare_non_ectd_folder_removal(self, application: SubmissionModel, path: Path) -> bool:
        panes = {
            self.document_tabs.widget(index) for index in range(self.document_tabs.count())
        } | set(self._separate_document_windows)
        affected = [
            pane for pane in panes if isinstance(pane, DocumentViewerPane)
            and (pane.document_path is not None
                 and pane.document_path.resolve().is_relative_to(path.resolve())
                 or isinstance(pane.document_source, EStarAttachmentSource)
                 and pane.document_source.origin_path.resolve().is_relative_to(path.resolve()))
            and self._application_for_pane(pane) is application
        ]
        if any(pane.has_unsaved_changes() for pane in affected):
            answer = QMessageBox.question(
                self, "Change Non-eCTD Folders",
                "Some affected Viewer tabs have unsaved changes. Discard them and close these records?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                return False
        for pane in affected:
            detached = self._separate_document_windows.get(pane)
            if detached is not None:
                detached.close()
            index = self.document_tabs.indexOf(pane)
            if index >= 0:
                self._close_document_tab(index)
        return True

    def _remove_non_ectd_folder(self, application: SubmissionModel, path: Path) -> None:
        folder = next((entry for entry in self._non_ectd_folders_for(application)
                       if local_path(entry.path) == local_path(path)), None)
        if folder is not None and not self.display_preferences.enabled(folder.role):
            raise CorrespondenceError("This content area is disabled.")
        if folder is not None and folder.role == "submissions_planning" and not self._confirm_planning_change():
            return
        if not self._prepare_non_ectd_folder_removal(application, path):
            return
        try:
            self._non_ectd_folders_for(application)
            self.non_ectd_folders.remove(application.folder_path, path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Unable to Remove Non-eCTD Folder", str(error))
            return
        self._non_ectd_folders_changed(application)

    def _set_non_ectd_folder_enabled(
        self, application: SubmissionModel, path: Path, enabled: bool,
    ) -> None:
        folder = next((entry for entry in self._non_ectd_folders_for(application)
                       if local_path(entry.path) == local_path(path)), None)
        if folder is not None and not self.display_preferences.enabled(folder.role):
            raise CorrespondenceError("This content area is disabled.")
        if folder is not None and folder.role == "submissions_planning" and not enabled and not self._confirm_planning_change():
            return
        if not enabled and not self._prepare_non_ectd_folder_removal(application, path):
            return
        try:
            self._non_ectd_folders_for(application)
            self.non_ectd_folders.set_enabled(application.folder_path, path, enabled)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Unable to Change Non-eCTD Folder", str(error))
            return
        self._non_ectd_folders_changed(application)

    def _non_ectd_folders_changed(self, application: SubmissionModel) -> None:
        self._reset_display_search()
        self.settings.remove(self._summary_key(application) + "/non_ectd_v2")
        self._refresh_lifecycle_for_application(application, reuse_content=False)

    @staticmethod
    def _tree_items_by_path(
        root: QTreeWidgetItem,
    ) -> Iterable[tuple[QTreeWidgetItem, tuple[tuple[str, int], ...]]]:
        pending = [(root, ())]
        while pending:
            item, path = pending.pop()
            yield item, path
            counts: Dict[str, int] = {}
            for index in range(item.childCount()):
                child = item.child(index)
                label = child.text(0)
                occurrence = counts.get(label, 0)
                counts[label] = occurrence + 1
                pending.append((child, path + ((label, occurrence),)))

    def _refresh_application(self) -> None:
        application = self._application_for_tree_item(self.tree.currentItem()) or self.application
        if application is None:
            return
        state = self._loaded_applications.get(self._application_key(application))
        if state is None or state.tree_item is None:
            QMessageBox.warning(self, "Refresh Failed", "The selected application is no longer loaded.")
            return
        expanded = {path for item, path in self._tree_items_by_path(state.tree_item) if item.isExpanded()}
        if any(editor.pages.currentIndex() == 1
               for editor in self.regulatory_summary.findChildren(UserNotesEditor)):
            answer = QMessageBox.question(
                self, "Refresh Application",
                "Refreshing will discard the unsaved User Notes draft. Continue?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                return
        try:
            refreshed = refresh_submission(application)
            if application.workspace_product and not self._load_product_sources(state, refresh=True):
                return
            self.library_panel.product_id_store.initialize(refreshed)
            configured_folders = self.non_ectd_folders.get(application.folder_path)
            linked_files = self.non_ectd_folders.files(application.folder_path)
            scan_ectd_physical = state.scan_ectd_physical or bool(refreshed.sequences) or bool(application.sequences)
            unindexed_content, unindexed_errors = self._scan_unindexed_content(refreshed, scan_ectd_physical)
        except (OSError, ValueError, ET.ParseError) as error:
            logger.exception("Unable to refresh application")
            QMessageBox.warning(self, "Refresh Failed", str(error))
            return

        hidden_errors: list[str] = []
        service = CorrespondenceService(self.settings, review_data=self.review_data)
        non_ectd_visible = self.display_preferences.enabled("non_ectd")
        for folder in configured_folders:
            if self.display_preferences.enabled(folder.role) and folder.enabled:
                continue
            try:
                service.correspondence_events(
                    application.folder_path, local_path(folder.path), hidden_errors,
                    excluded_roots=self._excluded_content_roots(application, folder.path),
                )
            except (OSError, ValueError, CorrespondenceError) as error:
                hidden_errors.append(str(error))
        if not non_ectd_visible:
            for path in linked_files:
                if not path.is_file():
                    hidden_errors.append("Linked file is unavailable: {}".format(path))

        missing: list[str] = []
        def find_missing(nodes: List[SubmissionNode]) -> None:
            for node in nodes:
                if isinstance(node, SectionNode):
                    find_missing(node.children)
                elif node.has_reference and node.document_path is not None and not node.document_path.is_file():
                    missing.append(str(node.document_path))
        for sequence in refreshed.sequences:
            find_missing(sequence.nodes)

        selected = self.tree.currentItem()
        payload = selected.data(0, Qt.ItemDataRole.UserRole) if selected is not None else None
        selected_path = None
        if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
            selected_path = payload.event.source_document
        elif isinstance(payload, SubmissionSequence):
            selected_path = payload.folder_path
        elif isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            selected_path = payload.node.document_path
        if not self.display_preferences.enabled("ectd"):
            refreshed = replace(refreshed, sequences=[], metadata=None, identifier="Not provided",
                                records_loaded=not refreshed.sequences)

        self._reset_display_search()
        self._define_tree_cache.clear()
        self._record_metadata_cache.clear()
        self._product_relevance_flags.pop(self._application_key(application), None)
        self.settings.remove(self._summary_key(application) + "/non_ectd_v2")
        self._changing_display = True
        try:
            self.tree.setCurrentItem(None)
            state.model = refreshed
            state.study_catalog = None
            state.study_task = None
            state.study_error = ""
            state.unindexed_content = unindexed_content
            state.unindexed_scan_errors = unindexed_errors
            state.scan_ectd_physical = scan_ectd_physical
            state.last_selected_item = None
            state.last_sequence_number = None
            state.tree_item.setData(0, Qt.ItemDataRole.UserRole, refreshed)
            self.application = refreshed
            self._refresh_lifecycle_tree(refreshed, state.tree_item)
            for item, path in self._tree_items_by_path(state.tree_item):
                item.setExpanded(path in expanded)
            if self.navigator_view_mode.currentIndex() == 0:
                count = state.tree_item.childCount()
                logger.info("Chronology nodes created: %d", count,
                            extra={"chronology_node_count": count})
            target = self._find_document_tree_item(selected_path, refreshed) if selected_path else None
            self.tree.setCurrentItem(target or (None if state.tree_item.isHidden() else state.tree_item))
        finally:
            self._changing_display = False
        if self.tree.currentItem() is not None:
            self._show_selection(self.tree.currentItem(), None, update_viewer=False)
        else:
            self._clear_record_details()
            self._clear_form(self.advanced_properties)
        self.tree.resizeColumnToContents(0)
        key = self._application_key(refreshed)
        if key in self.library_panel._applications:
            self.library_panel._applications[key] = refreshed
            for index in range(self.library_panel.applications_list.topLevelItemCount()):
                item = self.library_panel.applications_list.topLevelItem(index)
                if item.data(0, Qt.ItemDataRole.UserRole) == key:
                    item.setText(1, application_display_id(refreshed))
                    item.setText(2, submission_type(refreshed))
                    item.setText(4, str(len(refreshed.sequences)))
                    item.setText(5, refreshed.sequences[-1].number if refreshed.sequences else "--")
                    break
        panes = [self.document_tabs.widget(i) for i in range(self.document_tabs.count())] + list(self._separate_document_windows)
        for pane in panes:
            if isinstance(pane, DocumentViewerPane):
                if pane.study_application is application:
                    pane.study_application = refreshed
                pane._refresh_document_availability()
        issues = list(dict.fromkeys(state.content_scan_errors + hidden_errors + unindexed_errors))
        if missing:
            issues.append("Indexed eCTD files are missing:\n" + "\n".join(dict.fromkeys(missing)))
        if issues:
            QMessageBox.warning(self, "Application Refreshed with Issues", "\n\n".join(issues))
        self.statusBar().showMessage(
            "Application refreshed." if not issues else "Application refreshed; some source content is unavailable.",
            10000,
        )
        self._update_status_bar()

    def _refresh_lifecycle_for_application(
        self, application: SubmissionModel, *, reuse_content: bool = False,
    ) -> None:
        state = self._loaded_applications.get(
            self._application_key(application)
        )
        if state is not None:
            self._refresh_lifecycle_tree(application, state.tree_item, reuse_content=reuse_content)
            if state.tree_item is not None:
                state.last_selected_item = state.tree_item
                self.tree.setCurrentItem(state.tree_item)
            self.tree.resizeColumnToContents(0)

    def _edit_non_ectd_record(self, payload: LifecycleTreeItem | NonEctdFolder) -> None:
        dialog = RegulatorySummaryEditDialog(payload.event, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        overrides = dialog.overrides()
        if not overrides:
            return
        try:
            self.metadata_store.save_overrides(
                payload.application_path, payload.event, overrides
            )
        except CorrespondenceError as error:
            logger.exception("Unable to save correspondence metadata")
            QMessageBox.warning(self, "Unable to Save Correspondence", str(error))
            return
        self._refresh_lifecycle_for_path(payload.application_path)
        state = self._loaded_applications.get(
            str(payload.application_path.resolve()).casefold()
        )
        if state is not None and state.tree_item is not None:
            def find_event(parent: QTreeWidgetItem) -> Optional[QTreeWidgetItem]:
                for index in range(parent.childCount()):
                    item = parent.child(index)
                    value = item.data(0, Qt.ItemDataRole.UserRole)
                    if (isinstance(value, (LifecycleTreeItem, NonEctdFolder))
                            and value.event.source_document == payload.event.source_document):
                        return item
                    found = find_event(item)
                    if found is not None:
                        return found
                return None
            item = find_event(state.tree_item)
            if item is not None:
                self.tree.setCurrentItem(item)

    def _can_confirm_record_date(self, payload: LifecycleTreeItem | NonEctdFolder) -> bool:
        return (not isinstance(payload, LifecycleTreeItem) or payload.sequence is None) and (
            self._content_area_for_path(payload.event.source_document) in ("non_ectd", "estar", "submissions_planning")
        )

    def _confirm_record_date(self, payload: LifecycleTreeItem | NonEctdFolder) -> None:
        event = payload.event
        if not self._can_confirm_record_date(payload) or event.event_date is None:
            QMessageBox.warning(self, "Unable to Confirm Date", "An eligible record with a date is required.")
            return
        answer = QMessageBox.question(
            self, "Confirm Date",
            "Have you independently verified {} for this record?\n\n"
            "The confirmed date is saved locally and will not follow changes to the source date. "
            "Source files are not changed.".format(format_display_date(event.event_date)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.metadata_store.confirm_record_date(payload.application_path, event)
        except CorrespondenceError as error:
            logger.warning("Unable to confirm record date: %s", error)
            QMessageBox.warning(self, "Unable to Confirm Date", str(error))
            return
        self._refresh_lifecycle_for_path(payload.application_path)
        state = self._loaded_applications.get(self._document_key(payload.application_path))
        if state is not None:
            item = self._find_document_tree_item(event.source_document, state.model)
            if item is not None:
                self.tree.setCurrentItem(item)
        self.statusBar().showMessage("Record date confirmed locally.", 5000)

    def _refresh_lifecycle_for_path(self, application_path: Path) -> None:
        for state in self._loaded_applications.values():
            if state.model.folder_path.resolve() == application_path.resolve():
                self._refresh_lifecycle_for_application(state.model, reuse_content=True)
                return

    def _tree_scope_action_handler(
        self,
        item: Optional[QTreeWidgetItem],
        scope: str,
        expanded: bool,
    ) -> Callable[[], None]:
        def apply_scope() -> None:
            self._set_tree_scope_expanded(item, scope, expanded)

        return apply_scope

    @staticmethod
    def _submission_tree_item(
        item: Optional[QTreeWidgetItem],
    ) -> Optional[QTreeWidgetItem]:
        current = item
        while current is not None:
            if isinstance(
                current.data(0, Qt.ItemDataRole.UserRole),
                SubmissionSequence,
            ):
                return current
            current = current.parent()
        return None

    @staticmethod
    def _application_tree_item(
        item: Optional[QTreeWidgetItem],
    ) -> Optional[QTreeWidgetItem]:
        current = item
        while current is not None:
            if isinstance(
                current.data(0, Qt.ItemDataRole.UserRole),
                SubmissionModel,
            ):
                return current
            current = current.parent()
        return None

    @classmethod
    def _module_tree_item(
        cls, item: Optional[QTreeWidgetItem]
    ) -> Optional[QTreeWidgetItem]:
        submission_item = cls._submission_tree_item(item)
        if submission_item is None:
            submission_item = cls._application_tree_item(item)
        if submission_item is None:
            return None

        current = item
        while current is not None and current.parent() is not submission_item:
            current = current.parent()
        if current is None or current.parent() is not submission_item:
            return None

        payload = current.data(0, Qt.ItemDataRole.UserRole)
        if (
            isinstance(payload, SubmissionNodeSelection)
            and isinstance(payload.node, SectionNode)
            and re.match(r"^m[1-5](?:-|$)", payload.node.label, re.IGNORECASE)
        ):
            return current
        return None

    @classmethod
    def _tree_scope_item(
        cls,
        item: Optional[QTreeWidgetItem],
        scope: str,
    ) -> Optional[QTreeWidgetItem]:
        if item is None:
            return None
        if scope == "branch":
            return item
        if scope == "module":
            return cls._module_tree_item(item)
        if scope == "submission":
            return cls._submission_tree_item(item)
        if scope == "application":
            return cls._application_tree_item(item)
        raise ValueError("Unsupported tree expansion scope: {}".format(scope))

    @classmethod
    def _set_branch_expanded(
        cls, item: QTreeWidgetItem, expanded: bool
    ) -> None:
        item.setExpanded(expanded)
        for index in range(item.childCount()):
            cls._set_branch_expanded(item.child(index), expanded)

    def _set_tree_scope_expanded(
        self,
        item: Optional[QTreeWidgetItem],
        scope: str,
        expanded: bool,
    ) -> None:
        target = self._tree_scope_item(item, scope)
        if target is not None:
            type(self)._set_branch_expanded(target, expanded)

    def _open_document_in_viewer(self, item: QTreeWidgetItem) -> None:
        if self.tree.currentItem() == item:
            self._show_selection(item, None)
        else:
            self.tree.setCurrentItem(item)

    def _open_document_in_new_tab(self, item: QTreeWidgetItem) -> None:
        try:
            document = self._get_document_for_item(item)
        except ValueError as error:
            QMessageBox.warning(self, "Unable to Open Document", str(error))
            return
        if document is None:
            QMessageBox.warning(
                self,
                "Unable to Open Document",
                "The selected tree item is not a document.",
            )
            return

        node = document[1]
        document_path = document[2]
        application = self._application_for_tree_item(item)
        if application is not None and self._hidden_document_for_open(application, document_path):
            self.statusBar().showMessage(HIDDEN_RECORD_MESSAGE, 8000)
            return
        if self.tree.currentItem() != item:
            self.tree.setCurrentItem(item)
        pane = self._add_document_tab()
        key = self._document_key(document_path)
        self._document_panes[key] = pane
        self.document_tabs.setTabText(
            self.document_tabs.indexOf(pane), node.title or "(untitled)"
        )
        pane.set_document(document_path)
        self._update_status_bar()

    def _open_document_in_separate_window(self, item: QTreeWidgetItem) -> None:
        try:
            document = self._get_document_for_item(item)
        except ValueError as error:
            QMessageBox.warning(self, "Unable to Open Document", str(error))
            return
        if document is None:
            QMessageBox.warning(
                self,
                "Unable to Open Document",
                "The selected tree item is not a document.",
            )
            return
        node, document_path = document[1], document[2]
        self._open_document_from_tree(document_path, node.title)
        pane = self._document_panes.get(self._document_key(document_path))
        if pane is not None and pane not in self._separate_document_windows:
            self._toggle_separate_document_window(pane)

    def _copy_document_path(self, item: QTreeWidgetItem) -> None:
        try:
            document = self._get_document_for_item(item)
        except ValueError as error:
            QMessageBox.warning(self, "Unable to Copy File Path", str(error))
            return
        if document is None:
            QMessageBox.warning(
                self,
                "Unable to Copy File Path",
                "The selected tree item is not a document.",
            )
            return
        QApplication.clipboard().setText(str(document[2]))

    def _copy_relative_ectd_path(self, item: QTreeWidgetItem) -> None:
        try:
            document = self._get_document_for_item(item)
        except ValueError as error:
            QMessageBox.warning(
                self, "Unable to Copy Relative eCTD Path", str(error)
            )
            return
        if document is None:
            QMessageBox.warning(
                self,
                "Unable to Copy Relative eCTD Path",
                "The selected tree item is not a document.",
            )
            return
        sequence = document[0]
        document_path = document[2]
        try:
            relative_path = document_path.resolve().relative_to(
                sequence.folder_path.resolve()
            )
        except ValueError:
            QMessageBox.warning(
                self,
                "Unable to Copy Relative eCTD Path",
                "The document is outside its eCTD sequence folder.",
            )
            return
        QApplication.clipboard().setText(
            str(PurePosixPath(*relative_path.parts))
        )

    def _reveal_document_in_explorer(self, item: QTreeWidgetItem) -> None:
        try:
            document = self._get_document_for_item(item)
        except ValueError as error:
            QMessageBox.warning(self, "Unable to Reveal Document", str(error))
            return
        if document is None:
            QMessageBox.warning(
                self,
                "Unable to Reveal Document",
                "The selected tree item is not a document.",
            )
            return
        document_path = document[2]
        if not document_path.is_file():
            QMessageBox.warning(
                self,
                "Unable to Reveal Document",
                "The document file does not exist:\n\n{}".format(document_path),
            )
            return
        # Finder's -R selects the file without opening it in its associated application.
        program, arguments = (
            ("/usr/bin/open", ["-R", str(document_path)])
            if sys.platform == "darwin" else
            ("explorer.exe", ["/select,", str(document_path)])
        )
        started = QProcess.startDetached(program, arguments)[0]
        if not started:
            logger.error("Unable to reveal document for %s", document_path)
            QMessageBox.warning(
                self,
                "Unable to Reveal Document",
                "Finder could not be started." if sys.platform == "darwin"
                else "File Explorer could not be started.",
            )

    def _view_document_metadata(self, item: QTreeWidgetItem) -> None:
        self.tree.setCurrentItem(item)
        self.metadata_dock.show()
        self.metadata_dock.raise_()

    def _sequence_regional_toc_entries(
        self, sequence: SubmissionSequence,
    ) -> List[Tuple[Path, str]]:
        """Return adapter and generic regional TOC entries for one sequence."""
        if sequence.format_version == "4.0":
            return []
        try:
            references = find_sequence_regional_xmls(
                sequence.nodes, self.regional_adapters
            )
        except (OSError, ValueError, RuntimeError) as error:
            logger.warning(
                "Unable to identify regional XML for sequence %s: %s",
                sequence.number, error,
            )
            references = ()
        entries: List[Tuple[Path, str]] = []
        seen: set[str] = set()
        adapter_paths: List[Path] = []
        for reference in references:
            try:
                key = str(local_path(reference.path)).casefold()
            except (OSError, ValueError):
                continue
            if key in seen:
                continue
            seen.add(key)
            adapter_paths.append(reference.path)
            entries.append((
                reference.path,
                regional_toc_title(reference.detection, reference.adapter),
            ))
        try:
            candidates = find_generic_regional_xml_candidates(
                sequence.folder_path,
                sequence.nodes,
                exclude_paths=adapter_paths,
            )
        except (OSError, ValueError, RuntimeError) as error:
            logger.warning(
                "Unable to discover generic regional XML for sequence %s: %s",
                sequence.number, error,
            )
            candidates = ()
        for candidate in candidates:
            try:
                key = str(local_path(candidate.path)).casefold()
            except (OSError, ValueError):
                continue
            if key in seen:
                continue
            try:
                candidate_result, _candidate_adapter = self.regional_adapters.detect(
                    candidate.path
                )
            except (OSError, ValueError, RuntimeError):
                candidate_result = None
            if (candidate_result is not None
                    and candidate_result.status == RecognitionStatus.CONFLICTING):
                format_registry = getattr(
                    self.regional_adapters, "format_registry", None
                )
                registered = True
                if format_registry is not None:
                    try:
                        registered = format_registry.format_for_signature(
                            candidate_result.root_local_name or "",
                            candidate_result.namespace or "",
                        ) is not None
                    except (AttributeError, TypeError, ValueError):
                        registered = True
                if registered:
                    continue
            seen.add(key)
            entries.append((candidate.path, GENERIC_REGIONAL_TOC_TITLE))
        return entries

    def _remove_duplicate_regional_xml_items(
        self, sequence_item: QTreeWidgetItem, candidate_keys: set[str],
    ) -> None:
        """Hide ordinary XML presentation nodes for dedicated TOC files."""
        def visit(parent: QTreeWidgetItem) -> None:
            for index in range(parent.childCount() - 1, -1, -1):
                item = parent.child(index)
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if (isinstance(payload, SubmissionNodeSelection)
                        and isinstance(payload.node, DocumentNode)
                        and payload.node.document_path is not None
                        and not payload.node.path_error
                        and (payload.node.metadata.attributes or {}).get("ID")
                        != "regional-toc"):
                    try:
                        key = str(
                            local_path(payload.node.document_path)
                        ).casefold()
                    except (OSError, ValueError):
                        key = ""
                    if key in candidate_keys:
                        parent.removeChild(item)
                        continue
                visit(item)
        visit(sequence_item)

    def _add_regional_toc_tree_items(
        self, sequence_item: QTreeWidgetItem, sequence: SubmissionSequence,
    ) -> None:
        """Add regional and generic TOC items as first children of Module 1."""
        entries = self._sequence_regional_toc_entries(sequence)
        if not entries:
            return
        module_one_item = None
        for index in range(sequence_item.childCount()):
            payload = sequence_item.child(index).data(0, Qt.ItemDataRole.UserRole)
            if (isinstance(payload, SubmissionNodeSelection)
                    and isinstance(payload.node, SectionNode)
                    and re.match(r"^m1(?:-|$)", payload.node.label, re.IGNORECASE)):
                module_one_item = sequence_item.child(index)
                break
        if module_one_item is None:
            return
        candidate_keys: set[str] = set()
        for path, _base_label in entries:
            try:
                candidate_keys.add(str(local_path(path)).casefold())
            except (OSError, ValueError):
                continue
        self._remove_duplicate_regional_xml_items(sequence_item, candidate_keys)
        labels = [base_label for _path, base_label in entries]
        counts = {label: labels.count(label) for label in labels}
        for position, ((path, base_label), label) in enumerate(zip(entries, labels)):
            display_label = label
            if counts[base_label] > 1:
                try:
                    relative = path.relative_to(
                        local_path(sequence.folder_path)
                    ).as_posix()
                except ValueError:
                    relative = path.name
                display_label = "{} - {}".format(base_label, relative)
            node = DocumentNode(
                title=display_label,
                document_path=path,
                has_reference=True,
                path_error=None,
                metadata=NodeMetadata(attributes={"ID": "regional-toc"}),
                source_context=[],
                source_path=path,
            )
            item = QTreeWidgetItem([display_label])
            item.setIcon(0, getNodeIcon(_navigator_file_node(path)))
            item.setToolTip(0, str(path))
            item.setData(0, Qt.ItemDataRole.UserRole, SubmissionNodeSelection(
                node, sequence.number, [], sequence.metadata,
            ))
            module_one_item.insertChild(position, item)

    def _add_ectd_index_tree_item(
        self, sequence_item: QTreeWidgetItem, sequence: SubmissionSequence,
    ) -> None:
        """Add the sequence's index.xml as a direct child after Module 1."""
        if sequence.format_version == "4.0":
            return
        try:
            index_path = local_path(sequence.backbone_path)
        except (OSError, ValueError) as error:
            logger.warning("Unable to resolve eCTD index.xml for sequence %s: %s",
                           sequence.number, error)
            return
        if index_path.name.casefold() != "index.xml" or not index_path.is_file():
            return
        node = DocumentNode(
            title=ECTD_INDEX_DOCUMENT_LABEL,
            document_path=index_path,
            has_reference=True,
            path_error=None,
            metadata=NodeMetadata(attributes={"ID": "index"}),
            source_context=[],
            source_path=index_path,
        )
        item = QTreeWidgetItem([ECTD_INDEX_DOCUMENT_LABEL])
        item.setIcon(0, getNodeIcon(_navigator_file_node(index_path)))
        item.setToolTip(0, str(index_path))
        item.setData(0, Qt.ItemDataRole.UserRole, SubmissionNodeSelection(
            node, sequence.number, [], sequence.metadata,
        ))
        last_module_one = None
        first_later_module = None
        for index in range(sequence_item.childCount()):
            payload = sequence_item.child(index).data(0, Qt.ItemDataRole.UserRole)
            if not isinstance(payload, SubmissionNodeSelection) or not isinstance(
                payload.node, SectionNode
            ):
                continue
            label = payload.node.label.casefold()
            if re.match(r"^m1(?:-|$)", label):
                last_module_one = index
            elif first_later_module is None and re.match(r"^m[2-5](?:-|$)", label):
                first_later_module = index
        if last_module_one is not None:
            position = last_module_one + 1
        elif first_later_module is not None:
            position = first_later_module
        else:
            position = sequence_item.childCount()
        sequence_item.insertChild(position, item)

    def _add_node(
        self,
        parent: QTreeWidgetItem,
        node: SubmissionNode,
        sequence_number: str,
        section_context: List[Tuple[str, Dict[str, str]]],
        metadata: Optional[SubmissionMetadata],
        hidden_ancestors: Tuple[str, ...] = (),
    ) -> None:
        for _ in self._add_node_steps(parent, node, sequence_number, section_context, metadata, hidden_ancestors):
            pass

    def _add_node_steps(
        self,
        parent: QTreeWidgetItem,
        node: SubmissionNode,
        sequence_number: str,
        section_context: List[Tuple[str, Dict[str, str]]],
        metadata: Optional[SubmissionMetadata],
        hidden_ancestors: Tuple[str, ...] = (),
    ) -> Generator[None, None, None]:
        yield
        if isinstance(node, DocumentNode) and node.document_path is not None:
            if not self._path_display_enabled(node.document_path):
                return
            application = self._application_for_tree_item(parent)
            path = local_path(node.document_path)
            if (not self.show_ectd_technical_files and application is not None
                    and path.is_relative_to(local_path(application.folder_path))
                    and self._is_ectd_technical_path(path, local_path(application.folder_path), set())
                    and self._content_area_for_path(path) == "ectd"):
                return
        if isinstance(node, SectionNode):
            current_context = section_context + [
                (node.label, node.metadata.attributes)
            ]
            if _is_fda_regional_wrapper(current_context):
                ancestors = hidden_ancestors + (section_key(sequence_number, current_context),)
                for child in node.children:
                    yield from self._add_node_steps(parent, child, sequence_number, current_context, metadata, ancestors)
                return
            item = QTreeWidgetItem(
                [
                    format_navigator_display_name(
                        node.label,
                        xml_title=node.xml_title
                        or node.metadata.attributes.get("title"),
                    )
                ]
            )
            item.setIcon(0, getNodeIcon(NavigatorNode(
                is_folder=True,
                ectd_sections=tuple(label for label, _ in current_context),
            )))
            item.setData(
                0,
                Qt.ItemDataRole.UserRole,
                SubmissionNodeSelection(
                    node, sequence_number, current_context, metadata
                ),
            )
            if hidden_ancestors:
                item.setData(0, _REGIONAL_HIDDEN_ANCESTORS_ROLE, list(hidden_ancestors))
            parent.addChild(item)
            for child in node.children:
                yield from self._add_node_steps(
                    item,
                    child,
                    sequence_number,
                    current_context,
                    metadata,
                )
            return

        title = node.title or "(untitled)"
        item = QTreeWidgetItem([title])
        if node.path_error:
            item.setToolTip(0, _plain_tooltip(node.path_error))
        item.setIcon(0, getNodeIcon(_navigator_file_node(node.document_path)))
        item.setData(
            0,
            Qt.ItemDataRole.UserRole,
            SubmissionNodeSelection(
                node,
                sequence_number,
                (
                    node.source_context
                    if node.source_context is not None
                    else section_context
                ),
                metadata,
            ),
        )
        if hidden_ancestors:
            item.setData(0, _REGIONAL_HIDDEN_ANCESTORS_ROLE, list(hidden_ancestors))
        parent.addChild(item)
        if (node.document_path is not None and not node.path_error
                and node.document_path.suffix.casefold() == ".zip"):
            self._mark_zip_container(item)
        if (node.document_path is not None and not node.path_error
                and node.document_path.suffix.casefold() in {".eml", ".msg"}):
            try:
                children = read_email(node.document_path).children
                if children:
                    item.setText(0, "{} [{}]".format(title, len(children)))
                    self._add_contained_records(item, children)
            except (OSError, RuntimeError, ValueError, UnicodeError, LookupError) as error:
                logger.warning("Unable to read email attachments for %s: %s", node.document_path, error)
                item.setToolTip(0, _plain_tooltip("Unable to read email attachments: {}".format(error)))
                self.statusBar().showMessage("Some email attachments could not be listed; see the log.", 10000)

    def _add_property(self, name: str, value: str) -> QLabel:
        return self._add_form_property(self.properties, name, value)

    def _add_zip_details(self, source: ContentSource) -> None:
        self._add_property("Archive name", source.name)
        cached = self._zip_indexes.get(source.identity)
        try:
            index = cached[1] if cached is not None and cached[0] == self._zip_stamp(source) else None
        except (OSError, ValueError) as error:
            logger.warning("Unable to check ZIP metadata: %s", error)
            self._add_property("Archive metadata", "Unable to read: " + str(error))
            index = None
        if isinstance(source, DiskFileSource):
            try:
                stat = local_path(source.path).stat()
                self._add_property("Archive size", "{} bytes".format(stat.st_size))
                self._add_property("Modified", datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"))
            except (OSError, ValueError, OverflowError) as error:
                logger.warning("Unable to read ZIP metadata: %s", error)
                self._add_property("Archive metadata", "Unable to read: " + str(error))
        elif isinstance(source, ZipEntrySource):
            self._add_property("Archive size", "{} bytes".format(source.size))
            try:
                modified = datetime(*source.modified).strftime("%Y-%m-%d %H:%M") if source.modified else "Not available"
            except ValueError:
                modified = "Invalid archive date"
            self._add_property("Modified", modified)
        else:
            self._add_property("Archive size", "{} bytes".format(index.archive_size) if index is not None
                               else "Expand archive to load")
            self._add_property("Modified", "Not available")
        self._add_property("Contained files", str(index.file_count) if index is not None else "Expand archive to load")
        self._add_property("Contained folders", str(index.folder_count) if index is not None else "Expand archive to load")

    def _add_record_summary(
        self, *, title: str, file_format: str = "", record_date: Optional[date] = None,
        date_evidence: Optional[DateEvidence] = None,
        documents: Optional[int] = None, author: Optional[str] = None,
        description: Optional[str] = None,
        notes_target: Optional[Tuple[Path, Path, Optional[str]]] = None,
        notes_editor: Optional[UserNotesEditor] = None,
        status_target: Optional[Tuple[Path, Path, Optional[str]]] = None,
        source_file: Optional[Path] = None,
        source_size: Optional[int] = None,
        pdf_page_count: Optional[int] = None,
        source_is_pdf: Optional[bool] = None,
        source_is_folder: bool = False,
        date_confirmation_payload: Optional[LifecycleTreeItem | NonEctdFolder] = None,
        published_sequence: Optional[SubmissionSequence] = None,
    ) -> None:
        self._add_property("Title", title if title.strip() else "Not Available")
        self._add_property("File Format", file_format if file_format.strip() else "Not Available")
        size_text, exact_size = self._record_file_size_details(
            source_file, source_size, source_is_folder=source_is_folder
        )
        size_label = self._add_property("File Size", size_text)
        if exact_size is not None:
            size_label.setToolTip("{} bytes".format(exact_size))
        self._add_property(
            "Page Count",
            self._record_page_count_details(
                source_file, source_is_pdf, pdf_page_count, source_is_folder=source_is_folder
            ),
        )
        self._add_status(status_target or notes_target)
        date_text = format_display_date(record_date) if record_date else "Not Available"
        needs_review = date_evidence is not None and date_evidence.date_status == DateStatus.NEEDS_VERIFICATION
        date_label = self._add_property("Record Date", date_text + (" \u26a0" if needs_review else ""))
        if needs_review:
            date_label.setToolTip(DATE_VERIFICATION_MESSAGE)
        for label, value in (
            ("Documents", str(documents) if documents is not None else ""),
            ("Author", author or ""),
            ("Description", description or ""),
            ("File Path", str(source_file.absolute()) if source_file is not None else ""),
        ):
            self._add_property(label, value if value.strip() else "Not Available")
        if notes_editor is not None:
            editor = notes_editor
        elif notes_target is None:
            editor = UserNotesEditor("", None)
        else:
            application_path, record_path, sequence_number = notes_target
            editor = UserNotesEditor(
                self.metadata_store.get_user_notes(application_path, record_path, sequence_number),
                lambda notes: self._save_user_notes(
                    application_path, record_path, notes, sequence_number,
                ),
            )
        self.properties.addRow("User Notes:", editor)
        self._add_record_actions(source_file, date_confirmation_payload, published_sequence)

    @staticmethod
    def _record_file_size_details(
        source_file: Optional[Path], source_size: Optional[int], *, source_is_folder: bool = False,
    ) -> Tuple[str, Optional[int]]:
        if source_is_folder:
            return "Unable to determine", None
        if source_file is not None:
            try:
                target = local_path(source_file)
                if target.is_dir() or not target.is_file():
                    return "Unable to determine", None
                size = target.stat().st_size
            except (OSError, ValueError):
                return "Unable to determine", None
            if type(size) is not int or size < 0:
                return "Unable to determine", None
            return human_size(size), size
        if source_size is not None:
            if type(source_size) is not int or source_size < 0:
                return "Unable to determine", None
            return human_size(source_size), source_size
        return "Unable to determine", None

    @staticmethod
    def _record_page_count_details(
        source_file: Optional[Path], source_is_pdf: Optional[bool],
        pdf_page_count: Optional[int], *, source_is_folder: bool = False,
    ) -> str:
        if source_is_folder:
            return "Not applicable"
        is_pdf = source_is_pdf
        if is_pdf is None and source_file is not None:
            try:
                target = local_path(source_file)
                is_pdf = target.suffix.casefold() == ".pdf" and not target.is_dir()
            except (OSError, ValueError):
                is_pdf = Path(source_file).suffix.casefold() == ".pdf"
        if not is_pdf:
            return "Not applicable"
        if type(pdf_page_count) is int and pdf_page_count >= 0:
            return str(pdf_page_count)
        return "Unable to determine"

    def _add_record_actions(
        self, source_file: Optional[Path],
        date_confirmation_payload: Optional[LifecycleTreeItem | NonEctdFolder] = None,
        published_sequence: Optional[SubmissionSequence] = None,
    ) -> None:
        available = False
        if source_file is not None:
            try:
                available = local_path(source_file).exists()
            except (OSError, ValueError):
                logger.warning("Unable to access record file for actions", exc_info=True)
        field = QWidget()
        layout = QVBoxLayout(field)
        layout.setContentsMargins(0, 0, 0, 0)
        for text, open_location in (("Copy File Path", False), ("Open File Location", True)):
            button = QPushButton(text)
            button.setEnabled(available)
            if not available:
                button.setToolTip("No associated physical file is available.")
            if source_file is not None:
                button.clicked.connect(
                    lambda _checked=False, path=source_file, open_folder=open_location:
                    self._record_file_action(path, open_folder)
                )
            layout.addWidget(button)
        if published_sequence is not None:
            button = QPushButton("eCTD Published Output Check")
            button.setToolTip("Read-only review of this published US FDA eCTD 3.2.2 sequence.")
            button.clicked.connect(
                lambda _checked=False, sequence=published_sequence: self._check_published_sequence(sequence))
            layout.addWidget(button)
        if date_confirmation_payload is not None and self._can_confirm_record_date(date_confirmation_payload):
            event = date_confirmation_payload.event
            confirmed = event.date_evidence.date_status == DateStatus.VERIFIED
            button = QPushButton("Date Confirmed" if confirmed else "Confirm Date")
            button.setEnabled(event.event_date is not None and not confirmed)
            button.setToolTip(
                "Date confirmed locally." if confirmed else
                "Verify the displayed date against the source before confirming."
                if event.event_date is not None else "No date is available to confirm.")
            button.clicked.connect(
                lambda _checked=False, record=date_confirmation_payload: self._confirm_record_date(record))
            layout.addWidget(button)
        current = self.tree.currentItem()
        if current is not None and self._hidden_record_for_item(current) is not None:
            hide = QPushButton("Hide Record")
            hide.clicked.connect(lambda _checked=False, item=current: self._hide_tree_record(item))
            layout.addWidget(hide)
        self.properties.addRow("Actions:", field)

    def _record_file_action(self, source_file: Path, open_location: bool) -> None:
        title = "Unable to Open File Location" if open_location else "Unable to Copy File Path"
        try:
            target = local_path(source_file)
            if not target.exists():
                raise FileNotFoundError("The source file or folder is no longer available.")
        except (OSError, ValueError) as error:
            logger.warning("Unable to access source file for record action", exc_info=True)
            QMessageBox.warning(self, title, str(error))
            return
        if open_location:
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target if target.is_dir() else target.parent))):
                logger.error("Unable to open source file location")
                QMessageBox.warning(self, title, "The file location could not be opened.")
        else:
            clipboard = QApplication.clipboard()
            clipboard.setText(str(target))
            if clipboard.text() != str(target):
                logger.error("Unable to copy source file path to clipboard")
                QMessageBox.warning(self, title, "The file path could not be copied.")
                return
            self.statusBar().showMessage("File path copied to clipboard.", 5000)

    def _add_status(
        self, notes_target: Optional[Tuple[Path, Path, Optional[str]]],
    ) -> None:
        if notes_target is not None:
            application_path, record_path, sequence_number = notes_target
        else:
            application_path = record_path = sequence_number = None
        default_status = (
            "Planned" if record_path is not None and sequence_number is None
            and self._content_area_for_path(record_path) == "submissions_planning" else "Completed"
        )
        status = (
            self.metadata_store.get_status(
                application_path, record_path, sequence_number, default_status=default_status
            ) if application_path is not None else default_status
        )
        field = QWidget()
        layout = QHBoxLayout(field)
        layout.setContentsMargins(0, 0, 0, 0)
        display = QLabel(status)
        display.setWordWrap(True)
        layout.addWidget(display, 1)
        button = QPushButton("Edit Status")
        button.setEnabled(application_path is not None)
        button.setToolTip("Status is stored locally in URV; source files are not changed.")
        layout.addWidget(button)

        def edit_status() -> None:
            if application_path is None:
                return
            self._editing_record_status = True
            try:
                value, accepted = QInputDialog.getText(
                    self, "Edit Status", "Status (leave blank to restore the default):",
                    QLineEdit.EchoMode.Normal, display.text(),
                )
                if not accepted:
                    return
                try:
                    self.metadata_store.save_status(
                        application_path, value.strip(), record_path, sequence_number,
                    )
                except CorrespondenceError as error:
                    logger.exception("Unable to save status")
                    QMessageBox.warning(self, "Unable to Save Status", str(error))
                    return
                display.setText(self.metadata_store.get_status(
                    application_path, record_path, sequence_number, default_status=default_status,
                ))
                self._queue_leafy_context()
            finally:
                self._editing_record_status = False
                if self._deferred_record_refresh:
                    self._deferred_record_refresh = False
                    current = self.tree.currentItem()
                    if current is self._summary_selection:
                        self._show_selection(current, None, update_viewer=False)

        button.clicked.connect(edit_status)
        self.properties.addRow("Status:", field)

    @staticmethod
    def _tree_document_count(parent: QTreeWidgetItem) -> int:
        count = 0
        for index in range(parent.childCount()):
            child = parent.child(index)
            payload = child.data(0, Qt.ItemDataRole.UserRole)
            if (isinstance(payload, SubmissionNodeSelection)
                    and isinstance(payload.node, DocumentNode)
                    and "context-status" in payload.node.metadata.attributes
                    and not payload.node.has_reference):
                continue
            if (isinstance(payload, LifecycleTreeItem)
                    or isinstance(payload, (EStarFormSelection, EStarAttachmentSelection))
                    or isinstance(payload, SubmissionNodeSelection)
                    and isinstance(payload.node, DocumentNode)):
                count += 1
            else:
                count += EctdWindow._tree_document_count(child)
        return count

    def _save_user_notes(
        self, application_path: Path, record_path: Path, notes: str,
        sequence_number: Optional[str],
    ) -> bool:
        try:
            # Reuse the existing local record/sequence note keys; never write
            # notes into a source submission or rebuild the active editor.
            self.metadata_store.save_user_notes(application_path, record_path, notes, sequence_number)
        except CorrespondenceError as error:
            logger.exception("Unable to save user notes")
            QMessageBox.warning(self, "Unable to Save Notes", str(error))
            return False
        pending = [self.tree.topLevelItem(index) for index in range(self.tree.topLevelItemCount())]
        while pending:
            item = pending.pop()
            pending.extend(item.child(index) for index in range(item.childCount()))
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if (sequence_number is None and isinstance(payload, (LifecycleTreeItem, NonEctdFolder))
                    and payload.application_path.resolve() == application_path.resolve()
                    and payload.event.source_document.resolve() == record_path.resolve()):
                payload.event.user_notes = notes or None
                if notes:
                    payload.event.user_override_values["user_notes"] = notes
                else:
                    payload.event.user_override_values.pop("user_notes", None)
        return True

    def _save_product_notes(self, product_path: Path, notes: str) -> bool:
        try:
            self.metadata_store.save_product_notes(product_path, notes)
        except CorrespondenceError as error:
            logger.exception("Unable to save product notes")
            QMessageBox.warning(self, "Unable to Save Notes", str(error))
            return False
        return True

    @staticmethod
    def _define_tree_path(item: QTreeWidgetItem) -> Optional[Path]:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, LifecycleTreeItem):
            return payload.event.source_document
        if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            return payload.node.document_path if payload.node.has_reference and not payload.node.path_error else None
        return None

    @staticmethod
    def _record_metadata_path(item: QTreeWidgetItem) -> Optional[Path]:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, StudySelection):
            return payload.study.revisions[-1].record.document.document_path
        if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            return payload.node.document_path if payload.node.has_reference and not payload.node.path_error else None
        return None

    @staticmethod
    def _record_file_stamp(path: Path, application_path: Path) -> Tuple[int, int]:
        target = local_path(path)
        if not target.is_relative_to(local_path(application_path)):
            raise ValueError("The document is outside its application folder.")
        if not target.is_file():
            raise FileNotFoundError("The source file is not available.")
        stat = target.stat()
        return stat.st_mtime_ns, stat.st_size

    def _record_file_metadata(
        self, application: SubmissionModel, path: Path,
    ) -> Tuple[Optional[LifecycleEvent], str]:
        path = path.absolute()
        key = (application.folder_path.absolute(), path)
        try:
            stamp = self._record_file_stamp(path, key[0])
        except (OSError, ValueError) as error:
            logger.warning("Unable to access record metadata source: %s", error)
            return None, str(error)
        cached = self._record_metadata_cache.get(key)
        if cached is not None and cached[0] == stamp:
            return cached[1], cached[2]
        if key not in self._record_metadata_tasks:
            task = RecordMetadataTask(path, key[0], stamp)
            self._record_metadata_tasks[key] = task
            task.signals.completed.connect(self._record_metadata_loaded)
            QThreadPool.globalInstance().start(task)
        return None, ""

    def _record_metadata_loaded(
        self, task: RecordMetadataTask, event: Optional[LifecycleEvent], error: str,
    ) -> None:
        key = (task.application_path, task.path)
        self._record_metadata_tasks.pop(key, None)
        if self._closing:
            return
        try:
            stamp = self._record_file_stamp(task.path, task.application_path)
        except (OSError, ValueError):
            stamp = None
        if task.stamp != stamp:
            current = self.tree.currentItem()
            if current is not None and self._record_metadata_path(current) == task.path:
                self._show_selection(current, None, update_viewer=False)
            return
        self._record_metadata_cache[key] = (task.stamp, event, error)
        current = self.tree.currentItem()
        application = self._application_for_tree_item(current)
        if (current is not None and application is not None
                and application.folder_path.absolute() == task.application_path
                and self._record_metadata_path(current) == task.path):
            self._show_selection(current, None, update_viewer=False)

    @staticmethod
    def _define_stamp(path: Path) -> Tuple[int, int]:
        try:
            stat = path.stat()
            return stat.st_mtime_ns, stat.st_size
        except OSError:
            return (0, 0)

    def _request_define_metadata(self, path: Path) -> None:
        path = path.absolute()
        if path in self._define_tree_tasks:
            return
        task = DefineTask(path)
        task.stamp = self._define_stamp(path)
        self._define_tree_tasks[path] = task
        task.signals.completed.connect(self._define_tree_loaded)
        QThreadPool.globalInstance().start(task)

    def _define_tree_loaded(
        self, task: DefineTask, metadata: Optional[DefineMetadata], error: str, _source: object,
    ) -> None:
        path = task.path
        self._define_tree_tasks.pop(path, None)
        if self._closing or not self._path_display_enabled(path):
            return
        if task.stamp != self._define_stamp(path):
            self._request_define_metadata(path)
            return
        self._define_tree_cache[path] = (task.stamp, metadata, error)
        current = self.tree.currentItem()
        if current is not None:
            source = self._define_tree_path(current)
            if source is not None and source.absolute() == path:
                self._show_selection(current, None, update_viewer=False)

    def _add_define_metadata(self, path: Path) -> None:
        if path.name.casefold() != "define.xml":
            return
        path = path.absolute()
        cached = self._define_tree_cache.get(path)
        if cached is None or cached[0] != self._define_stamp(path):
            self._request_define_metadata(path)
            self._add_advanced_property("Define-XML", "Loading define.xml...")
            return
        metadata = cached[1]
        if metadata is None:
            self._add_advanced_property("Define-XML", "Unable to parse define.xml")
            return
        if metadata.versions:
            self._add_advanced_property("Define Version", ", ".join(metadata.versions))
        if metadata.study_names:
            self._add_advanced_property("Study Name", ", ".join(metadata.study_names))
        if metadata.dataset_count is not None:
            self._add_advanced_property("Number of Datasets", str(metadata.dataset_count))

    def _summary_key(self, application: SubmissionModel) -> str:
        return "application_summary/{}".format(
            self.metadata_store._identity(application.folder_path)
        )

    def _summary_suggestions_key(self, application: SubmissionModel) -> str:
        profile = "".join(
            "1" if self.display_preferences.enabled(key) else "0"
            for key in ("ectd", "non_ectd")
        )
        if self.display_preferences.enabled("estar") != self.display_preferences.enabled("non_ectd"):
            profile += "_estar{}".format(int(self.display_preferences.enabled("estar")))
        return self._summary_key(application) + (
            "/non_ectd_v2/display_{}/suggestions".format(profile)
        )

    def _summary_data(self, application: SubmissionModel) -> dict:
        raw = self.settings.value(self._summary_suggestions_key(application), "")
        if not raw:
            return {"values": {}, "sources": {}, "errors": []}
        try:
            data = json.loads(str(raw))
            if not isinstance(data, dict) or not isinstance(data.get("values"), dict) or not isinstance(data.get("sources"), dict):
                raise ValueError("Invalid saved summary")
            data = dict(data,
                        values={key: value for key, value in data["values"].items() if key in FIELDS},
                        sources={key: value for key, value in data["sources"].items() if key in FIELDS})
            visibility = self._hidden_visibility(application)
            if visibility.records:
                values = dict(data["values"])
                sources = dict(data["sources"])
                for key, source in list(sources.items()):
                    source = str(source)
                    hidden = False
                    for prefix in ("FDA form: ", "FDA correspondence: ", "DSUR: "):
                        if source.startswith(prefix):
                            hidden = self._hidden_document_for_open(application, Path(source[len(prefix):]))
                            break
                    match = re.match(r"^Sequence (\d+)(?:\b|$)", source)
                    if match:
                        hidden = hidden or match.group(1) in visibility.sequences
                    if hidden:
                        values.pop(key, None)
                        sources.pop(key, None)
                data = dict(data, values=values, sources=sources)
                if data.get("errors"):
                    data["errors"] = ["Some source warnings are omitted while records are hidden."]
            return data
        except (ValueError, TypeError) as error:
            logger.error("Unable to read saved application summary: %s", error)
            self.statusBar().showMessage("Unable to read saved application summary; refresh suggested values.", 10000)
            return {"values": {}, "sources": {}, "errors": [str(error)]}

    def _summary_values(self, application: SubmissionModel) -> dict:
        suggestions = self._summary_data(application)["values"]
        overrides = self._summary_overrides(application)
        values = {
            key: overrides[key] if key in overrides
            else str(suggestions.get(key, ""))
            for key in FIELDS
        }
        values["product_id"] = application.product_id
        if application.workspace_product and "product_name" not in overrides:
            values["product_name"] = application.product_name
        if "application_id" not in overrides:
            values["application_id"] = application_display_id(application)
        else:
            value = values["application_id"].strip()
            detected = application_display_id(application)
            if value and value == application_number(application) and detected:
                values["application_id"] = detected
            else:
                try:
                    values["application_id"] = normalize_application_ids(value)
                except ValueError:
                    values["application_id"] = ""
        return values

    def _summary_overrides(self, application: SubmissionModel) -> dict[str, str]:
        prefix = self._summary_key(application) + "/overrides/"
        product_fields = {"product_name": "product_name", "product_id": "product_id"}
        app_fields = {"application_id": "display_application_id", "sponsor": "sponsor",
                      "country": "country", "indication": "indication", "current_status": "status"}
        app_authoritative = (
            self.entity_data.product_only_applications_authoritative()
            if application.workspace_product else self.entity_data.is_authoritative("applications")
        )
        legacy = {key: str(self.settings.value(prefix + key, ""))
                  for key in FIELDS
                  if not (key in product_fields and self.entity_data.is_authoritative("products"))
                  and not (key in app_fields and app_authoritative)
                  and self.settings.contains(prefix + key)}
        product = self.entity_data.read(
            "products", application.folder_path,
            {target: legacy[key] for key, target in product_fields.items() if key in legacy},
        )
        for key, target in product_fields.items():
            if target in product:
                legacy[key] = product[target]
        if not application.workspace_product or app_authoritative:
            data = self.entity_data.read(
                "applications", application.folder_path,
                {target: legacy[key] for key, target in app_fields.items() if key in legacy},
            )
            for key, target in app_fields.items():
                if target in data:
                    legacy[key] = data[target]
        return legacy

    def _edit_current_application_information(self) -> None:
        application = self._application_for_tree_item(self.tree.currentItem()) or self.application
        if application is not None:
            self._edit_application_information(application)

    def _edit_application_information(self, application: SubmissionModel) -> None:
        data = self._summary_data(application)
        overrides = self._summary_overrides(application)
        dialog = ApplicationRegulatoryEditor(
            application.product_id,
            self._summary_values(application), data["sources"],
            set(overrides), self,
            high_confidence_id=("application_id" not in overrides
                                and bool(application_display_id(application))),
        )

        def update_editor(refreshed: SubmissionModel) -> None:
            if self._application_key(refreshed) == self._application_key(application):
                dialog.update_suggestions(
                    self._summary_values(application), self._summary_data(application)["sources"],
                    set(self._summary_overrides(application)),
                )

        self.application_summary_refreshed.connect(update_editor)
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:
                if self._save_summary_changes(application, dialog.changes):
                    current = self.tree.currentItem()
                    if current is not None and current.data(0, Qt.ItemDataRole.UserRole) is application:
                        self._show_selection(current, None, update_viewer=False)
                    break
        finally:
            self.application_summary_refreshed.disconnect(update_editor)
            dialog.deleteLater()

    def _save_summary_changes(self, application: SubmissionModel, changes: Dict[str, str]) -> bool:
        if not changes:
            return True
        if set(changes) - set(FIELDS):
            QMessageBox.warning(self, "Unable to Save", "The application summary contains unsupported fields.")
            return False
        if "application_id" in changes:
            try:
                changes = dict(changes, application_id=normalize_application_ids(changes["application_id"]))
            except ValueError as error:
                QMessageBox.warning(self, "Invalid Application ID", str(error))
                return False
        prefix = self._summary_key(application) + "/overrides/"
        previous = {
            key: (self.settings.contains(prefix + key), self.settings.value(prefix + key))
            for key in changes
        }
        product_fields = {"product_name": "product_name", "product_id": "product_id"}
        app_fields = {"application_id": "display_application_id", "sponsor": "sponsor",
                      "country": "country", "indication": "indication", "current_status": "status"}
        try:
            with ExitStack() as transactions:
                transactions.enter_context(self.entity_data.write(
                    "products", application.folder_path,
                    {target: changes[key] for key, target in product_fields.items() if key in changes},
                ))
                if (not application.workspace_product
                        or self.entity_data.product_only_applications_authoritative()):
                    transactions.enter_context(self.entity_data.write(
                        "applications", application.folder_path,
                        {target: changes[key] for key, target in app_fields.items() if key in changes},
                    ))
                for key, value in changes.items():
                    self.settings.setValue(prefix + key, value)
                self.settings.sync()
                if self.settings.status() != QSettings.Status.NoError:
                    for key, (existed, value) in previous.items():
                        if existed:
                            self.settings.setValue(prefix + key, value)
                        else:
                            self.settings.remove(prefix + key)
                    self.settings.sync()
                    raise OSError("Unable to save application summary edits.")
        except OSError:
            logger.error("Unable to save application summary edits.")
            QMessageBox.warning(
                self, "Unable to Save",
                "The application summary edits could not be saved. Check settings storage and try again.",
            )
            return False
        if ({"product_name", "application_id"} & changes.keys()
                and self._product_relevance_flags.get(self._application_key(application))):
            self._set_product_relevance_flags(application, [])
        if "application_id" in changes:
            self._schedule_navigator_refresh()
        return True

    def _show_application_summary(self, application: SubmissionModel) -> None:
        self._add_property("Detected Application Number", application_display_id(application) or "Not provided")
        if application.workspace_product and application.product_type:
            product_type = application.product_type
            if product_type.strip().casefold() in {"submission planning", "other regulatory submissions"}:
                product_type = "Folder"
            self._add_property("Product Type", product_type)
        if application.workspace_description:
            self._add_property("Description", application.workspace_description)
        data = self._summary_data(application)
        values = self._summary_values(application)
        overrides = self._summary_overrides(application)
        note = QLabel("Suggested values should be reviewed. User edits are saved and take precedence.")
        note.setWordWrap(True)
        self.properties.addRow(note)
        if ("application_id" in overrides
                and overrides["application_id"].strip()
                and not values["application_id"]):
            warning = QLabel("The saved Application ID needs an application type. Edit it to display the ID.")
            warning.setWordWrap(True)
            self.properties.addRow(warning)
        for heading, fields in FIELD_GROUPS:
            label = QLabel(heading)
            label.setStyleSheet("font-weight: bold;")
            self.properties.addRow(label)
            for key, title in fields:
                value = values[key]
                source = data["sources"].get(key, "")
                label = self._add_property(title, value)
                label.setObjectName("applicationSummary_" + key)
                label.setToolTip(_application_summary_tooltip(key in overrides, source))
        refresh = QPushButton("Refresh Suggested Values")
        refresh.clicked.connect(lambda: self._start_summary_refresh(application))
        self.properties.addRow(refresh)
        export = QPushButton("Export Report")
        export.clicked.connect(lambda: self._export_application_summary(application))
        self.properties.addRow(export)
        issues = data.get("errors", [])
        if issues:
            warning = QLabel("Some sources could not be checked: " + "; ".join(issues))
            warning.setWordWrap(True)
            self.properties.addRow(warning)
        self._add_record_actions(None)
        self._add_advanced_metadata(application.metadata)
        if not application.workspace_product:
            self._add_advanced_property("Application folder", str(application.folder_path))
        if not self._restoring_workspace and not self.settings.contains(self._summary_suggestions_key(application)):
            self._start_summary_refresh(application)

    def _edit_product_dsur(self, product: SubmissionModel) -> None:
        value, accepted = QInputDialog.getText(
            self, "Edit DSUR Due Date", "Date (YYYY MMM DD; leave blank to clear):",
            QLineEdit.EchoMode.Normal, format_known_date(self._summary_values(product)["next_dsur_due_date"]),
        )
        if not accepted:
            return
        value = value.strip()
        if value:
            try:
                value = parse_date_input(value).isoformat()
            except ValueError:
                QMessageBox.warning(self, "Invalid Date", "Enter a valid date in YYYY MMM DD format, or leave it blank.")
                return
        if self._save_summary_changes(product, {"next_dsur_due_date": value}):
            current = self.tree.currentItem()
            if current is not None and current.data(0, Qt.ItemDataRole.UserRole) is product:
                self._show_selection(current, None, update_viewer=False)

    @timed("product detail generation")
    def _show_product_summary(
        self, product: SubmissionModel, notes_editor: Optional[UserNotesEditor] = None,
    ) -> None:
        values = self._summary_values(product)
        product_id = self._add_property("Product ID", product.product_id or "Not Available")
        product_id.setObjectName("productDetails_product_id")
        try:
            due_date = format_month_day(values["next_dsur_due_date"])
        except ValueError:
            logger.warning("Product DSUR due date is not a recognizable date")
            due_date = "Needs review"
        due = self._add_property("DSUR Due Date", due_date or "Not Available")
        due.setObjectName("productDetails_dsur")

        if notes_editor is None:
            notes_editor = UserNotesEditor(
                self.metadata_store.get_product_notes(product.folder_path),
                lambda notes: self._save_product_notes(product.folder_path, notes),
            )
        notes_editor.setObjectName("productDetails_notes")
        self.properties.addRow("Notes:", notes_editor)

        edit_due = QPushButton("Edit DSUR Due Date")
        edit_due.clicked.connect(lambda: self._edit_product_dsur(product))
        self.properties.addRow(edit_due)
        edit = QPushButton("Edit Product Information")
        edit.clicked.connect(lambda: self._edit_application_information(product))
        self.properties.addRow(edit)
        refresh = QPushButton("Refresh Suggested Values")
        refresh.clicked.connect(lambda: self._start_summary_refresh(product))
        self.properties.addRow(refresh)
        export = QPushButton("Export Report")
        export.clicked.connect(lambda: self._export_application_summary(product))
        self.properties.addRow(export)
        if not self._restoring_workspace and not self.settings.contains(self._summary_suggestions_key(product)):
            self._start_summary_refresh(product)

        heading = QLabel("Applications")
        heading.setStyleSheet("font-weight: bold;")
        self.properties.addRow(heading)
        if not product.ectd_sources:
            self.properties.addRow(QLabel("No applications associated with this product."))
            return

        note = QLabel("Application values use saved edits and available suggestions. "
                      "Select an application to refresh its suggested values.")
        note.setWordWrap(True)
        self.properties.addRow(note)
        tree = QTreeWidget()
        tree.setObjectName("productDetails_applications")
        tree.setColumnCount(2)
        tree.setHeaderLabels(["Application / Field", "Value"])
        tree.setMinimumHeight(220)
        tree.setMaximumHeight(420)
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        tree.setColumnWidth(0, 180)
        tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.properties.addRow(tree)
        pending = iter(enumerate(product.ectd_sources, 1))
        timer = QTimer(tree)
        timer.setInterval(0)

        @timed("application association calculations")
        def append_batch() -> None:
            for _ in range(20):
                entry = next(pending, None)
                if entry is None:
                    timer.stop()
                    return
                index, path = entry
                state = self._loaded_applications.get(self._document_key(path))
                item = QTreeWidgetItem(tree, ["Application {}".format(index)])
                item.setToolTip(0, _plain_tooltip(str(path)))
                if state is None or self._application_key(product) not in self._application_product_keys(state.model):
                    item.setText(0, "Application {}: {} (source unavailable)".format(index, path.name))
                    app_values = {}
                else:
                    application = state.model
                    app_values = self._summary_values(application)
                    overrides = self._summary_overrides(application)
                    if not app_values["sponsor"] and "sponsor" not in overrides:
                        metadata = next((entry for entry in
                                         [application.metadata] + [seq.metadata for seq in application.sequences]
                                         if entry is not None and entry.sponsor), None)
                        if metadata is not None:
                            app_values["sponsor"] = metadata.sponsor or ""
                for label, key in (("Application ID", "application_id"), ("Sponsor/Applicant", "sponsor"),
                                   ("Indication", "indication"), ("Country", "country"),
                                   ("Current Status", "current_status")):
                    QTreeWidgetItem(item, [label, app_values.get(key, "") or "Not Available"])
                item.setExpanded(True)

        timer.timeout.connect(append_batch)
        append_batch()
        timer.start()

    def _start_summary_refresh(self, application: SubmissionModel) -> None:
        if self._summary_process is not None:
            if self._summary_application is application:
                self.statusBar().showMessage("Application summary refresh is already running.", 5000)
                return
            self._cancel_summary_refresh()
        enabled_folders = self._enabled_content_folders(application)
        folders = [folder for area, _, folder in enabled_folders if area != "estar"]
        estar_roots = [local_path(folder) for area, _, folder in enabled_folders if area == "estar"]
        try:
            temporary = private_temporary_directory("freectd-summary-", self._export_roots())
        except (OSError, ValueError) as error:
            logger.exception("Unable to prepare application summary workspace")
            QMessageBox.warning(self, "Refresh Failed", "Unable to prepare summary temporary files:\n{}".format(error))
            return
        request = Path(temporary.name) / "request.json"
        result = Path(temporary.name) / "report.json"
        try:
            summary_model = application if self.display_preferences.enabled("ectd") else replace(
                application, sequences=[], metadata=None, identifier="Not provided",
            )
            summary_request = build_request(summary_model, None)
            summary_request["content_folders"] = [str(folder) for folder in folders]
            summary_request["content_files"] = (
                [str(path) for path in self.non_ectd_folders.files(application.folder_path)
                 if self._path_display_enabled(path)]
                if (self.display_preferences.enabled("non_ectd") or self.display_preferences.enabled("estar")) else []
            )
            summary_request["content_files"].extend(
                str(candidate.document_path)
                for candidate in self._search_event_candidates(application)
                if candidate.record_type == "eSTAR" and any(
                    local_path(candidate.document_path).is_relative_to(root) for root in estar_roots)
            )
            summary_request["excluded_document_roots"] = [
                str(path) for path in self._configured_content_roots(application)
            ]
            summary_request["content_exclusions"] = {
                str(folder): [str(path) for path in self._excluded_content_roots(application, folder)]
                for folder in folders
            }
            summary_request["content_excluded_files"] = [
                str(path) for path, (_stamp, is_estar) in self._estar_index_cache.items()
                if is_estar and not self._path_display_enabled(path)
            ]
            request.write_text(json.dumps(summary_request), encoding="utf-8")
        except (OSError, ValueError, TypeError) as error:
            temporary.cleanup()
            QMessageBox.warning(self, "Refresh Failed", "Unable to prepare summary refresh:\n{}".format(error))
            return
        process = QProcess(self)
        _limit_worker_lifetime(process)
        self._summary_process = process
        self._summary_temp = temporary
        self._summary_application = application
        process.finished.connect(lambda code, status: self._summary_finished(process, application, result, code, status))
        process.errorOccurred.connect(lambda error: self._summary_error(process, error))
        args = ["--summary-worker", str(request), str(result)]
        if not getattr(sys, "frozen", False):
            args.insert(0, str(Path(__file__).resolve()))
        self.statusBar().showMessage("Refreshing application summary suggestions...")
        process.start(sys.executable, args)

    def _cancel_summary_refresh(self) -> None:
        process = self._summary_process
        temporary = self._summary_temp
        self._summary_process = None
        self._summary_temp = None
        self._summary_application = None
        if process is not None:
            if process.state() != QProcess.ProcessState.NotRunning:
                process.kill()
                process.waitForFinished(1000)
            process.deleteLater()
        if temporary is not None:
            temporary.cleanup()

    def _summary_error(self, process: QProcess, error: QProcess.ProcessError) -> None:
        if process is self._summary_process and error == QProcess.ProcessError.FailedToStart:
            message = process.errorString()
            self._cancel_summary_refresh()
            QMessageBox.warning(
                self, "Refresh Failed",
                "Unable to start summary refresh. Check application-control policy and access to the URV executable:\n{}".format(message),
            )

    def _summary_finished(
        self, process: QProcess, application: SubmissionModel, result: Path,
        exit_code: int, exit_status: QProcess.ExitStatus,
    ) -> None:
        if process is not self._summary_process:
            return
        try:
            if exit_code != 0 or exit_status != QProcess.ExitStatus.NormalExit:
                detail = bytes(process.readAllStandardError()).decode("utf-8", errors="replace").strip()
                if process.property("urv_timed_out"):
                    raise ValueError("Summary refresh exceeded its 120-second limit.")
                raise ValueError(detail or
                                 "Summary worker exited unexpectedly (code {}). Check application-control "
                                 "policy, temporary-folder access and available resources.".format(exit_code))
            data = json.loads(result.read_text(encoding="utf-8"))
            if not isinstance(data.get("values"), dict) or not isinstance(data.get("sources"), dict) or not isinstance(data.get("errors"), list):
                raise ValueError("Invalid summary response.")
            self.settings.setValue(self._summary_suggestions_key(application), json.dumps(data))
            self.settings.sync()
            if self.settings.status() != QSettings.Status.NoError:
                raise OSError("Unable to save suggested values.")
        except (OSError, ValueError, TypeError, KeyError) as error:
            self._cancel_summary_refresh()
            QMessageBox.warning(self, "Refresh Failed", "Unable to refresh suggested values:\n{}".format(error))
            return
        self._cancel_summary_refresh()
        if self._product_relevance_flags.get(self._application_key(application)):
            self._set_product_relevance_flags(application, [])
        self.application_summary_refreshed.emit(application)
        current = self.tree.currentItem()
        selected = current.data(0, Qt.ItemDataRole.UserRole) if current is not None else None
        state = self._loaded_applications.get(self._application_key(application))
        if current is not None and selected is application:
            self._show_selection(current, None, update_viewer=not application.workspace_product)
        elif current is not None and (
                isinstance(selected, SubmissionModel) and selected.workspace_product
                and state is not None and self._application_key(selected) in self._application_product_keys(state.model)):
            self._show_selection(current, None, update_viewer=False)
        self.statusBar().showMessage(
            "Summary refreshed." if not data["errors"] else "Summary refreshed with source errors; see Record Details.",
            10000,
        )

    def _export_application_summary(self, application: SubmissionModel) -> None:
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export Application Summary", "application-summary.txt", "Text files (*.txt)"
        )
        if not filename:
            return
        values = self._summary_values(application)
        data = self._summary_data(application)
        overrides = self._summary_overrides(application)
        lines = ["Application Regulatory Summary", application.product_id,
                 "Detected Application Number: " + (application_display_id(application) or "Not provided"),
                 "Suggested values require review; user-entered values take precedence.", ""]
        for heading, fields in FIELD_GROUPS:
            lines.append(heading)
            for key, label in fields:
                value = values[key]
                lines.append("{}: {}".format(label, value))
                source = ("User-entered" if key in overrides
                          else data["sources"].get(key, ""))
                if source:
                    lines.append("  Source: " + source)
            lines.append("")
        if data.get("errors"):
            lines.append("Sources requiring attention:")
            lines.extend("- " + error for error in data["errors"])
        try:
            with atomic_export(Path(filename), self._export_roots()) as destination:
                destination.write_text("\n".join(lines), encoding="utf-8")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Export Failed", "Unable to export report:\n{}".format(error))

    def _add_advanced_property(self, name: str, value: str) -> None:
        self._add_form_property(self.advanced_properties, name, value)

    @staticmethod
    def _add_form_property(form: QFormLayout, name: str, value: str) -> QLabel:
        value_label = QLabel(value or "(none)")
        value_label.setTextFormat(Qt.TextFormat.PlainText)
        value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        value_label.setWordWrap(True)
        value_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        value_label.setMinimumWidth(0)
        form.addRow("{}:".format(name), value_label)
        return value_label

    def _add_fda1571_summary(self, document_path: Path) -> None:
        try:
            fields = extract_fda_1571_xfa_fields(document_path)
        except (OSError, RuntimeError, ET.ParseError, ValueError):
            logger.exception(
                "Unable to extract FDA Form 1571 XFA data: %s", document_path
            )
            self._add_advanced_property(
                "FDA Form 1571 data", "Unable to extract embedded form data"
            )
            return

        if fields is None:
            return

        primary_fields = set(FDA_1571_SUMMARY_FIELDS)
        displayed_values = set()
        for field_name in FDA_1571_SUMMARY_FIELDS:
            value = fields.get(field_name, "").strip()
            if field_name in ("db_sbmsn_date", "db_sig_date"):
                value = format_known_date(value)
            if not value or value.casefold() in {"off", "false", "null"}:
                continue
            if field_name.startswith("db_clin_inves_phases_"):
                label = "Clinical investigation phase"
            elif field_name.startswith("db_sbmsn_contains_"):
                label = "Submission includes"
            else:
                label = FDA_1571_FIELD_LABELS[field_name]
            row = (label, value)
            if row in displayed_values:
                continue
            displayed_values.add(row)
            self._add_advanced_property(label, value)

        for field_name, label in (
            ("db_DHT_n", "Drug-human tissue product"),
            ("db_comb_prod_n", "Combination product"),
        ):
            if fields.get(field_name) == "On":
                self._add_advanced_property(label, "No")

        for field_name, label in FDA_1571_FIELD_LABELS.items():
            if field_name in primary_fields:
                continue
            value = fields.get(field_name, "").strip()
            if field_name in ("db_sbmsn_date", "db_sig_date"):
                value = format_known_date(value)
            if not value or value.casefold() in {"off", "false", "null", "on"}:
                continue
            if field_name.startswith("db_clin_inves_phases_"):
                continue
            if field_name.startswith("db_sbmsn_contains_") and value == "Other":
                label = "Submission includes"
            self._add_advanced_property(label, value)

    @staticmethod
    def _clear_form(form: QFormLayout) -> None:
        while form.rowCount():
            form.removeRow(0)

    def _clear_record_details(self) -> None:
        self._clear_form(self.properties)

    def _set_advanced_visible(self, visible: bool) -> None:
        self.advanced_scroll.setVisible(visible)
        self.advanced_toggle.setArrowType(
            Qt.ArrowType.DownArrow if visible else Qt.ArrowType.RightArrow
        )

    def _get_document_for_item(
        self, item: QTreeWidgetItem
    ) -> Optional[Tuple[SubmissionSequence, DocumentNode, Path]]:
        application = self._application_for_tree_item(item)
        if application is None:
            return None
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(payload, SubmissionNodeSelection):
            return None

        node = payload.node
        sequence_number = payload.sequence_number
        if not isinstance(node, DocumentNode) or not node.has_reference:
            return None

        for sequence in application.sequences:
            if sequence.number == sequence_number:
                if node.path_error:
                    raise ValueError(node.path_error)
                if node.document_path is None:
                    raise ValueError("The selected document has no resolved file path.")
                return (sequence, node, node.document_path)
        raise ValueError(
            "The sequence for this document could not be found."
        )

    @timed("detail panel refresh")
    def _show_selection(
        self,
        current: Optional[QTreeWidgetItem],
        _previous: Optional[QTreeWidgetItem],
        update_viewer: bool = True,
    ) -> None:
        if self._changing_display:
            return
        if self._editing_record_status and not update_viewer and current is self._summary_selection:
            self._deferred_record_refresh = True
            return
        notes_editor = None
        if not update_viewer and current is self._summary_selection:
            for row in range(self.properties.rowCount()):
                field = self.properties.itemAt(row, QFormLayout.ItemRole.FieldRole)
                widget = field.widget() if field is not None else None
                if isinstance(widget, UserNotesEditor) and widget.pages.currentIndex() == 1:
                    # Async metadata refresh must not discard an inline draft.
                    taken = self.properties.takeRow(row)
                    if taken.labelItem is not None:
                        taken.labelItem.widget().deleteLater()
                    notes_editor = widget
                    break
        self._summary_selection = current
        self._clear_record_details()
        self._clear_form(self.advanced_properties)
        with timing("record lookup"):
            payload = current.data(0, Qt.ItemDataRole.UserRole) if current is not None else None
        title = ("Product Details" if isinstance(payload, SubmissionModel) and payload.workspace_product
                 else "Application Details" if isinstance(payload, SubmissionModel)
                 else "Record Details")
        self.regulatory_summary.setTitle(title)
        self.regulatory_summary_dock.setWindowTitle(title)
        if current is None:
            return

        if isinstance(payload, DmsNavigationSource):
            self._add_property("DMS Source", payload.source.name)
            self._add_property("Repository", payload.source.repository_id)
            self._add_property("Profile", payload.source.profile_id)
            self._add_property("Status", current.text(0).rsplit(" - ", 1)[-1])
            self._add_property("Browse", "Right-click the source to browse, refresh, or reconnect.")
            return
        if isinstance(payload, DmsNavigationDocument):
            reference = payload.reference
            self._add_record_summary(title=reference.title,
                                     record_date=reference.earliest_date.day if reference.earliest_date else None)
            self._add_property("DMS Source", payload.source.name)
            self._add_property("Repository", payload.source.repository_id)
            self._add_property("Document ID", reference.identity.document_id)
            if reference.identity.version_id:
                self._add_property("Version ID", reference.identity.version_id)
            for name, value in reference.metadata.items():
                self._add_advanced_property(name, str(value))
            for item in reference.dates:
                self._add_advanced_property(
                    "Source date",
                    "{}; field: {}; role: {}; confidence: {}; provenance: {}".format(
                        item.original, item.field, item.role, item.confidence, item.provenance),
                )
            return

        if isinstance(payload, (ContainedRecord, ZipEntrySource, ZipFolderSource)):
            source = content_source(payload) if isinstance(payload, ContainedRecord) else payload
            is_folder = isinstance(source, ZipFolderSource)
            self._add_record_summary(
                title=source.name, file_format=record_format(Path(source.name), is_folder=is_folder),
                source_size=source.size if isinstance(source, ZipEntrySource) else None,
                source_is_pdf=(not is_folder and Path(source.name).suffix.casefold() == ".pdf"),
                source_is_folder=is_folder,
            )
            self._add_property("Parent Record", payload.parent.name)
            if isinstance(source, (ZipEntrySource, ZipFolderSource)):
                self._add_property("Archive Path", source.entry_name if isinstance(source, ZipEntrySource)
                                   else source.entry_path)
            if isinstance(payload, ContainedRecord) and payload.limitation:
                self._add_property("Preview", payload.limitation)
            is_zip = not is_folder and Path(source.name).suffix.casefold() == ".zip"
            if is_zip:
                self._add_zip_details(source)
            if update_viewer and not is_folder and not is_zip:
                self.workspace.setCurrentWidget(self.viewer_page)
                self._open_record_source(source, source.name)
            return
        if isinstance(payload, LoadingWorkspaceApplication):
            self._add_property("Source", str(payload.path))
            self._add_property(
                "Status",
                "Loading..." if payload.state is ApplicationLoadState.LOADING
                else "Queued. Select to load sooner.",
            )
            return
        if isinstance(payload, UnavailableWorkspaceApplication):
            self._add_property("Source", str(payload.model.folder_path))
            self._add_property("Status", "Unavailable: " + payload.error)
            return
        if isinstance(payload, (EStarFormSelection, EStarAttachmentSelection)):
            event = payload.event
            if isinstance(payload, EStarFormSelection):
                self._add_record_summary(
                    title=current.text(0), file_format="eSTAR", source_file=event.source_document,
                    pdf_page_count=event.pdf_page_count,
                )
                self._add_advanced_property("Completion", event.estar.completion if event.estar else "Unknown")
            else:
                attachment = payload.attachment
                self._add_record_summary(
                    title=attachment.name, file_format=record_format(Path(attachment.name)),
                    description=attachment.description,
                    source_size=attachment.size,
                    source_is_pdf=Path(attachment.name).suffix.casefold() == ".pdf",
                )
                self._add_property("Embedded in", str(event.source_document))
                self._add_property("Size", "{} bytes".format(attachment.size)
                                   if attachment.size is not None else "Not Available")
                self._add_property(
                    "Preview", "Open in URV" if Path(attachment.name).suffix.casefold() == ".pdf"
                    else "This embedded file type cannot currently be opened in URV."
                )
            return
        application = self._application_for_tree_item(current)
        relevance_path = self._relevance_item_path(current)
        if application is not None and relevance_path is not None:
            findings = self._product_relevance_flags.get(
                self._application_key(application), {}
            ).get(self._document_key(relevance_path), [])
            if findings:
                self._add_property(
                    "Product relevance",
                    "Review suggested (not a determination of irrelevance):\n" + "\n".join(
                        "{} ({})".format(entry["excerpt"], entry["location"]) for entry in findings
                    ),
                )
                review_button = QPushButton("Review Product Flags")
                review_button.clicked.connect(self._review_product_relevance)
                self.properties.addRow(review_button)
        if isinstance(payload, StudySelection):
            study = payload.study
            path = study.revisions[-1].record.document.document_path
            application = self._application_for_tree_item(current)
            extracted, error = (
                self._record_file_metadata(application, path)
                if application is not None and path is not None else (None, "")
            )
            self._add_record_summary(
                title=study.title, file_format="XML", documents=len(study.current_documents),
                description="Study ID: " + study.study_id,
                record_date=extracted.event_date if extracted is not None else None,
                date_evidence=extracted.date_evidence if extracted is not None else None,
                author=extracted.author if extracted is not None else None,
                notes_target=(application.folder_path, path, None)
                if application is not None and path is not None else None,
                notes_editor=notes_editor,
                source_file=path,
                pdf_page_count=extracted.pdf_page_count if extracted is not None else None,
            )
            if error or (extracted is not None and extracted.extraction_error):
                self._add_advanced_property("Metadata extraction", error or extracted.extraction_error)
            if extracted is not None and extracted.event_type == "Structured Product Labeling":
                self._add_advanced_property("Record Type", "Structured Product Labeling")
            self._add_advanced_property("Study ID", study.study_id)
            self._add_advanced_property("Study categories", "; ".join(tag.display for tag in study.categories))
            self._add_advanced_property("STF sequences", ", ".join(
                revision.record.sequence.number for revision in study.revisions
            ))
            if study.findings:
                self._add_advanced_property("Study findings", "\n".join(study.findings))
            if update_viewer and path is not None:
                self._open_document_from_tree(path, study.title or study.study_id)
                pane = self._document_panes.get(self._document_key(path))
                if pane is not None:
                    pane.stf_preview.show_study(study)
                    pane.viewer_stack.setCurrentWidget(pane.stf_preview)
            return
        if isinstance(payload, SubmissionModel):
            if payload.workspace_product:
                self._show_product_summary(payload, notes_editor)
            else:
                self._show_application_summary(payload)
            return

        sequence_event = None
        if isinstance(payload, SubmissionSequence):
            application = self._application_for_tree_item(current)
            if application is not None:
                sequence_event = self._sequence_lifecycle_event(application.folder_path, payload)

        if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)) or sequence_event is not None:
            event = sequence_event if sequence_event is not None else payload.event
            application = self._application_for_tree_item(current)
            self._add_record_summary(
                title=event.event_title,
                file_format="Folder" if sequence_event is not None or event.is_folder else event.record_format,
                record_date=event.event_date,
                date_evidence=event.date_evidence,
                documents=(payload.document_count if isinstance(payload, SubmissionSequence)
                           else sum(not current.child(i).isHidden() for i in range(current.childCount()))
                           if event.estar is not None else self._tree_document_count(current)
                           if event.is_folder else None),
                author=event.author,
                description=event.description,
                notes_target=(
                    (application.folder_path, event.source_document,
                     payload.number if isinstance(payload, SubmissionSequence) else None)
                    if application is not None else None
                ),
                notes_editor=notes_editor,
                source_file=event.source_document if sequence_event is None else None,
                pdf_page_count=(None if event.is_folder or sequence_event is not None
                                else event.pdf_page_count),
                source_is_folder=sequence_event is not None or event.is_folder,
                date_confirmation_payload=payload if isinstance(payload, (LifecycleTreeItem, NonEctdFolder))
                and sequence_event is None else None,
                published_sequence=payload if isinstance(payload, SubmissionSequence) else None,
            )
            if event.extraction_error:
                self._add_advanced_property("Metadata extraction", "Unable to read content: " + event.extraction_error)
            evidence = event.application_id_evidence
            if "application_id" not in event.user_override_values and evidence.needs_review:
                self._add_property("Application ID", _application_id_review_message(evidence))
            elif event.application_id:
                self._add_property("Application ID", event.application_id)
            if not event.is_folder and event.source_document.suffix.casefold() == ".zip":
                self._add_zip_details(DiskFileSource(event.source_document))
            if event.estar is not None:
                self._add_property("eSTAR completion", event.estar.completion)
                self._add_property("eSTAR template", "{} {}".format(event.estar.template, event.estar.version))
                self._add_property("Date source", event.date_source)
            if isinstance(payload, LifecycleTreeItem):
                self._add_define_metadata(event.source_document)
            self._add_advanced_property(
                "Source document", str(event.source_document)
            )
            self._add_advanced_property(
                "Original extracted values",
                "\n".join(
                    "{} = {}".format(key, format_known_date(value or "") if key == "date" else value or "")
                    for key, value in sorted(
                        event.original_extracted_values.items()
                    )
                ),
            )
            self._add_advanced_property(
                "User override values",
                "\n".join(
                    "{} = {}".format(key, format_known_date(value) if key == "date" else value)
                    for key, value in sorted(
                        event.user_override_values.items()
                    )
                )
                or "None",
            )
            if (update_viewer and isinstance(payload, LifecycleTreeItem)
                    and event.source_document.suffix.casefold() in {".eml", ".msg"}):
                self._open_correspondence_event(event)
            if sequence_event is None:
                return

        if isinstance(payload, SubmissionSequence):
            if payload.metadata and payload.metadata.applicant_id:
                self._add_advanced_property("Applicant ID", payload.metadata.applicant_id)
            self._add_advanced_metadata(payload.metadata)
            self._add_advanced_property(
                "Sequence folder", str(payload.folder_path)
            )
            return

        if not isinstance(payload, SubmissionNodeSelection):
            return
        node = payload.node
        section_context = payload.section_context
        metadata = payload.metadata
        attributes: Dict[str, str] = {}
        if isinstance(node, DocumentNode):
            title = node.title
            attributes = node.metadata.attributes
            section_attributes = section_context
        else:
            title = node.label
            attributes = {}
            section_attributes = section_context

        application = self._application_for_tree_item(current)
        document_path = (
            node.document_path if isinstance(node, DocumentNode)
            and node.document_path is not None and not node.path_error else None
        )
        extracted, error = (
            self._record_file_metadata(application, document_path)
            if application is not None and document_path is not None else (None, "")
        )
        self._add_record_summary(
            title=title or (extracted.event_title if extracted is not None else "")
                  or (document_path.name if document_path is not None else ""),
            file_format=(extracted.record_format if extracted is not None else
                         record_format(document_path) if document_path is not None else ""),
            record_date=extracted.event_date if extracted is not None else None,
            date_evidence=extracted.date_evidence if extracted is not None else None,
            documents=self._tree_document_count(current) if isinstance(node, SectionNode) else None,
            author=(metadata.sponsor if any(name == "admin" for name, _ in section_context)
                    and metadata is not None and metadata.sponsor else node.metadata.attributes.get("author"))
                    or (extracted.author if extracted is not None else None),
            description=node.metadata.attributes.get("description")
                        or (extracted.description if extracted is not None else None),
            notes_target=(
                (application.folder_path, document_path, None)
                if application is not None and document_path is not None else None
            ),
            notes_editor=notes_editor,
            source_file=document_path,
            pdf_page_count=extracted.pdf_page_count if extracted is not None else None,
        )
        if document_path is not None and document_path.suffix.casefold() == ".zip":
            self._add_zip_details(DiskFileSource(document_path))
        if error or (extracted is not None and extracted.extraction_error):
            self._add_advanced_property("Metadata extraction", error or extracted.extraction_error)
        if isinstance(node, DocumentNode) and node.path_error:
            self._add_advanced_property("Document reference", node.path_error)
        if attributes:
            self._add_advanced_property(
                "Selected item attributes",
                "\n".join(
                    "{} = {}".format(key, value)
                    for key, value in sorted(attributes.items())
                ),
            )
        for section_name, section_values in section_attributes:
            if section_values:
                self._add_advanced_property(
                    "{} attributes".format(section_name),
                    "\n".join(
                        "{} = {}".format(key, value)
                        for key, value in sorted(section_values.items())
                    ),
                )
        if any(name == "admin" for name, _ in section_context):
            if metadata and metadata.applicant_id:
                self._add_advanced_property("Applicant ID", metadata.applicant_id)
            self._add_advanced_metadata(metadata)

        if isinstance(node, DocumentNode) and node.has_reference:
            if node.path_error:
                logger.warning(
                    "Unable to open selected document %s: %s",
                    node.title,
                    node.path_error,
                )
            elif (node.document_path is not None and update_viewer
                  and node.document_path.suffix.casefold() != ".zip"):
                if node.document_path.name.casefold() == "1571.pdf":
                    self._add_fda1571_summary(node.document_path)
                self._add_define_metadata(node.document_path)
                self._open_document_from_tree(
                    node.document_path, node.title or "(untitled)"
                )
                if node.document_path.name.casefold() == "define.xml":
                    pane = self._document_panes[self._document_key(node.document_path)]
                    pane.show_define_inventory()
            elif node.document_path is not None:
                self._add_define_metadata(node.document_path)

    def _add_advanced_metadata(
        self, metadata: Optional[SubmissionMetadata]
    ) -> None:
        if metadata is None or not metadata.raw_attributes:
            return
        self._add_advanced_property(
            "Raw XML attributes",
            "\n".join(
                "{} = {}".format(name, value)
                for name, value in sorted(metadata.raw_attributes.items())
            ),
        )


def _validate_startup_settings(
    settings: QSettings, user_data_manager: Optional[UserDataManager] = None,
) -> None:
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise ValueError("The saved settings cannot be read or written.")
    if settings.property("urv_temporary_defaults"):
        user_data_manager = None
    preferences = PreferenceSettings(settings, user_data_manager)
    FeatureFlags.from_settings(settings)
    LicenseManager(settings).get_license_tier()
    for area in CONTENT_AREAS:
        read_boolean_setting(settings, "display/" + area.key, area.default)
    read_boolean_setting(settings, "display/folders", True)
    read_boolean_setting(settings, "display/show_ectd_technical_files", False)
    parse_boolean_setting(preferences.value("display/panel_expanded", True), "display/panel_expanded")
    read_boolean_setting(settings, AUTO_SEARCH_COMMON_FOLDERS_SETTING, False)
    _read_ui_zoom(preferences)
    window_state, state_version, _ = preferences.window_state()
    try:
        int(state_version)
    except (TypeError, ValueError) as error:
        raise ValueError("Invalid saved window state version.") from error
    for key, value in (
        ("window/geometry", preferences.value("window/geometry")),
        ("window/state", window_state),
        ("window/document_viewer_state", preferences.value("window/document_viewer_state")),
    ):
        if value is not None and not isinstance(value, (QByteArray, bytes)):
            raise ValueError("Invalid saved window setting: " + key)
    HiddenRecordStore(settings, ReviewDataBridge(settings, user_data_manager, migrate=False))
    read_session(settings)
    WorkspaceApplications(settings).get()


def _startup_recovery_choice(error: Exception) -> str:
    dialog = QMessageBox(
        QMessageBox.Icon.Warning, "Unable to Load URV Settings",
        "URV could not load its saved settings:\n\n{}\n\n"
        "Reset Settings permanently removes saved products and other URV settings; "
        "review data already in the user store is retained. Source files are unchanged.\n\n"
        "Continue with Defaults leaves saved settings unchanged, but uses a temporary "
        "workspace: changes will be lost when URV closes and hidden records may be visible.".format(error),
    )
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    reset = dialog.addButton("Reset Settings", QMessageBox.ButtonRole.DestructiveRole)
    defaults = dialog.addButton("Continue with Defaults", QMessageBox.ButtonRole.ActionRole)
    exit_button = dialog.addButton("Exit", QMessageBox.ButtonRole.RejectRole)
    dialog.setDefaultButton(exit_button)
    dialog.exec()
    if dialog.clickedButton() is reset:
        return "reset"
    if dialog.clickedButton() is defaults:
        return "defaults"
    return "exit"


def _prepare_startup_settings(
    settings: QSettings, temporary_files: ExitStack, error: Exception | None = None,
    user_data_manager: Optional[UserDataManager] = None,
) -> QSettings | None:
    while True:
        if error is None:
            try:
                _validate_startup_settings(settings, user_data_manager)
                return settings
            except (OSError, ValueError) as caught:
                error = caught
        logger.error("Unable to load startup settings: %s", error)
        choice = _startup_recovery_choice(error)
        if choice == "exit":
            return None
        if choice == "reset":
            if not settings.property("urv_temporary_defaults"):
                bridge = ReviewDataBridge(settings, user_data_manager)
                try:
                    if bridge.manager is None:
                        if bridge.has_legacy_review_data():
                            raise OSError("Unable to preserve review data before resetting settings.")
                    else:
                        hidden = HiddenRecordStore(settings, bridge)
                        if hidden._invalid_stored or not bridge.legacy_is_preserved():
                            raise OSError("Unable to preserve review data before resetting settings.")
                except (OSError, ValueError) as caught:
                    error = caught
                    continue
            preferences = PreferenceSettings(
                settings, None if settings.property("urv_temporary_defaults") else user_data_manager
            )
            if not preferences.reset():
                error = OSError("Unable to reset saved layout preferences. Check user data storage.")
                continue
            settings.clear()
            settings.sync()
            if settings.status() != QSettings.Status.NoError:
                error = OSError("Unable to reset the saved settings. Check your settings permissions.")
                continue
        elif choice == "defaults":
            try:
                directory = temporary_files.enter_context(tempfile.TemporaryDirectory(prefix="urv-default-settings-"))
                settings = QSettings(str(Path(directory) / "settings.ini"), QSettings.Format.IniFormat)
                settings.setFallbacksEnabled(False)
                settings.setProperty("urv_temporary_defaults", True)
            except OSError as caught:
                error = OSError("Unable to create temporary settings. Check your temporary directory: {}".format(caught))
                continue
        else:
            raise ValueError("Invalid startup recovery choice.")
        error = None


def _validate_runtime_resources() -> None:
    from ectd_v4 import _context_labels

    icon = Path(__file__).with_name("assets") / "urv.ico"
    if not icon.is_file():
        raise OSError("The application icon is missing: {}".format(icon))
    labels = _context_labels()
    if not isinstance(labels, dict):
        raise ValueError("The eCTD v4 context configuration is invalid.")


class StartupSplash(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.SplashScreen)
        self.setWindowTitle("URV")
        self.setFont(QFont("Tahoma", 9))
        self.setStyleSheet(
            "QWidget { background-color: #d4d0c8; color: #000000; }"
            "QProgressBar { background-color: #ffffff; border: 1px solid #808080; "
            "text-align: center; }"
            "QProgressBar::chunk { background-color: #0a246a; }"
        )
        self.setFixedWidth(380)
        layout = QVBoxLayout(self)
        heading = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QIcon(str(Path(__file__).with_name("assets") / "urv.ico")).pixmap(48, 48))
        heading.addWidget(logo)
        names = QVBoxLayout()
        title = QLabel("URV")
        title.setFont(QFont("Tahoma", 14, QFont.Weight.Bold))
        names.addWidget(title)
        names.addWidget(QLabel("Universal Regulatory Viewer"))
        names.addWidget(QLabel("Version " + URV_VERSION))
        heading.addLayout(names, 1)
        layout.addLayout(heading)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        layout.addWidget(self.progress)
        self.status = QLabel()
        layout.addWidget(self.status)
        self.update_progress(0, "Starting URV...")

    def update_progress(self, value: int, message: str) -> None:
        self.progress.setValue(value)
        self.status.setText(message)
        self.progress.repaint()
        self.status.repaint()


def _release_user_data_session(manager: SessionManager) -> None:
    try:
        manager.release_session()
    except SessionManagerError:
        pass  # The session manager logs the failure and preserves the lease.


def main(argv: Optional[List[str]] = None) -> int:
    startup_started = time.perf_counter()
    parser = argparse.ArgumentParser(
        description="Browse a library of eCTD applications."
    )
    parser.add_argument(
        "library_root",
        nargs="?",
        help="Optional folder to add to the configured library roots",
    )
    parser.add_argument(
        "--library-root",
        action="append",
        dest="library_roots",
        default=[],
        help="Additional library root folder; may be supplied more than once",
    )
    args = parser.parse_args(argv)

    qt_application = QApplication(sys.argv[:1])
    splash = StartupSplash()
    try:
        splash.show()
        qt_application.processEvents()
        splash.update_progress(10, "Checking application resources...")
        try:
            _validate_runtime_resources()
        except (OSError, ValueError) as error:
            splash.hide()
            logger.error("Unable to load required application resources: %s", error)
            QMessageBox.critical(
                None, "Missing or Invalid Application Resources",
                "URV cannot load its required resources:\n\n{}\n\n"
                "Use a complete, verified URV installation or contact your administrator.".format(error),
            )
            return 1
        qt_application.setWindowIcon(QIcon(str(Path(__file__).with_name("assets") / "urv.ico")))
        try:
            user_data_manager = UserDataManager(register_session=True)
        except (OSError, ValueError, SessionManagerError, RestoreTransactionError) as error:
            logger.warning("Unable to initialize user data store: %s", error,
                           extra={"user_store_event": "unavailable"})
            splash.hide()
            message = (
                "Both ~/Library/Application Support/URV and ~/.local/share/URV exist. "
                "Back up both stores and resolve the conflict before restarting URV."
                if isinstance(error, UserDataLocationConflict) else
                "URV cannot safely open the user data store or coordinate recovery. "
                "Check local application data access and the application log before restarting URV."
            )
            QMessageBox.critical(
                None, "Unable to Load User Data", message,
            )
            return 1
        with ExitStack() as temporary_files:
            temporary_files.callback(_release_user_data_session, user_data_manager.session_manager)
            splash.update_progress(20, "Loading settings...")
            with timing("configuration loading"), timing("settings loading"):
                settings = _prepare_startup_settings(
                    QSettings("eCTD Viewer", "eCTD Viewer"), temporary_files,
                    user_data_manager=user_data_manager,
                )
            if settings is None:
                return 1
            return _run_gui(
                qt_application, settings, args, temporary_files, splash, startup_started, user_data_manager
            )
    finally:
        splash.close()


def _run_gui(
    qt_application: QApplication, settings: QSettings, args: argparse.Namespace,
    temporary_files: ExitStack, splash: StartupSplash,
    startup_started: Optional[float] = None,
    user_data_manager: Optional[UserDataManager] = None,
) -> int:
    if startup_started is None:
        startup_started = time.perf_counter()
    startup_origin = startup_started
    logger.info("URV test environment verification successful.", extra={"startup_event": "verification_successful"})
    splash.update_progress(25, "Waiting for startup confirmation...")
    startup_notice = QMessageBox(
        QMessageBox.Icon.Information,
        "URV Beta " + URV_VERSION,
        "Welcome to URV Beta {}<br><br>"
        "Built by a regulatory professional, for regulatory professionals.<br><br>"
        "URV (Universal Regulatory Viewer) helps users review regulatory records while preserving the original source content.<br><br>"
        "Key principles:<br><br>"
        "• Read-only review and navigation<br>"
        "• Local-first access to records<br>"
        "• Preservation of source files<br>"
        "• User-controlled analysis and search<br><br>"
        "URV does not create, modify, or validate submission content.<br><br>"
        "For evaluation and testing purposes.<br><br>"
        '&quot;URV - Where you are valued.&quot;<br><br>'
        "<small>Copyright © 2026 Michael Matthews</small>".format(URV_VERSION),
        QMessageBox.StandardButton.Ok,
    )
    startup_notice.setStyleSheet("QLabel#qt_msgbox_label { min-width: 380px; }")
    startup_notice.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    notice_started = time.perf_counter()
    startup_notice.raise_()
    startup_notice.activateWindow()
    startup_notice.exec()
    checkpoint_t0 = time.perf_counter()
    log_timing_ms(checkpoint_timing_operation("T0"),
                  max(0.0, (checkpoint_t0 - startup_origin) * 1000.0))
    startup_started += checkpoint_t0 - notice_started
    roots = list(args.library_roots)
    if args.library_root:
        roots.insert(0, args.library_root)
    while True:
        try:
            window = EctdWindow(
                roots, settings=settings, startup_progress=splash.update_progress,
                user_data_manager=user_data_manager, startup_t0=checkpoint_t0,
            )
            break
        except (OSError, ValueError) as error:
            splash.update_progress(20, "Recovering startup settings...")
            recovered = _prepare_startup_settings(
                settings, temporary_files, error, user_data_manager=user_data_manager
            )
            if recovered is None:
                return 1
            settings = recovered
    if settings.property("urv_temporary_defaults"):
        window.setWindowTitle(window.windowTitle() + " [Temporary workspace]")
        window.statusBar().showMessage("Temporary workspace: changes will be lost when URV closes.")
    splash.update_progress(95, "Starting the user interface...")
    window.show()
    log_timing_ms(checkpoint_timing_operation("T1"),
                  max(0.0, (time.perf_counter() - checkpoint_t0) * 1000.0))
    log_timing("startup", startup_started)
    splash.update_progress(100, "Main window shown.")
    splash.close()
    return qt_application.exec()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--release-smoke":
        from release_smoke import main as release_smoke_main
        raise SystemExit(release_smoke_main(sys.argv[2]))
    if sys.argv[1:2] in (["--search-worker"], ["--summary-worker"],
                          ["--pdf-comparison-worker"], ["--product-relevance-worker"], ["--docx-render-worker"],
                          ["--published-output-worker"]):
        from worker_security import restrict_worker
        restrict_worker()
    if sys.argv[1:] in (["--indexed-pdf-inspection-worker"],
                        ["--indexed-pdf-inspection-worker", "--persistent"]):
        from worker_security import restrict_worker
        restrict_worker(cpu_seconds=3600)
        raise SystemExit(_indexed_pdf_inspection_worker(
            persistent=len(sys.argv) == 3))
    if sys.argv[1:] == ["--published-output-worker"]:
        from published_output_check import published_output_worker
        raise SystemExit(published_output_worker())
    if sys.argv[1:] == ["--search-worker"]:
        raise SystemExit(_search_worker())
    if sys.argv[1:] == ["--docx-render-worker"]:
        from docx_renderer import docx_render_worker
        raise SystemExit(docx_render_worker())
    if sys.argv[1:] == ["--product-relevance-worker"]:
        from product_relevance import relevance_worker
        raise SystemExit(relevance_worker())
    if sys.argv[1:] == ["--pdf-comparison-worker"]:
        from pdf_comparison import pdf_comparison_worker
        raise SystemExit(pdf_comparison_worker())
    if sys.argv[1:] == ["--combined-pdf-worker"]:
        from combined_pdf_ui import combined_pdf_worker
        raise SystemExit(combined_pdf_worker())
    if len(sys.argv) == 4 and sys.argv[1] == "--summary-worker":
        raise SystemExit(_summary_worker(sys.argv[2], sys.argv[3]))
    raise SystemExit(main())
