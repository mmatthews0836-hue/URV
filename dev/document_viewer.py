"""Document viewer pane, PDF view, content tasks, and separate viewer window.

This module does not import desktop_app. EctdWindow connects to pane signals
and passes settings and callbacks.
"""

import logging
import sys
import time
import zipfile
import xml.etree.ElementTree as ET
from functools import wraps
from html import escape
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote, urlsplit

from PySide6.QtCore import (
    QBuffer, QByteArray, QCoreApplication, QEvent, QFileSystemWatcher, QIODevice, QModelIndex,
    QPoint, QPointF, QRectF, QRunnable, QSettings, QThreadPool, QTimer, QUrl, Qt, Signal,
)
from PySide6.QtGui import (
    QCloseEvent, QColor, QDesktopServices, QImage, QImageReader, QKeyEvent, QKeySequence,
    QMouseEvent, QPaintEvent, QPainter, QPixmap, QShortcut, QShowEvent, QTextCursor,
)
from PySide6.QtPdf import (
    QPdfBookmarkModel, QPdfDocument, QPdfLink, QPdfLinkModel, QPdfSearchModel, QPdfSelection,
)
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel as QtLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSplitter, QStackedWidget, QTabWidget,
    QTableWidget, QTableWidgetItem, QTextBrowser, QTextEdit, QToolBar, QToolButton, QTreeView,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)
from xml.parsers.expat import ExpatError

from content_sources import ContentSource, DiskFileSource, EStarAttachmentSource, EmailAttachmentSource, zip_index
from dataset_ui import DatasetPreview
from date_display import format_known_date
from define_metadata import DefineDataset, DefineDocument, DefineMetadata, read_define_metadata
from dms_integration_ui import DmsMemoryContentSource, DmsRetrievedDocument, format_dms_metadata
from ectd_toc import EctdTocPreview
from email_records import read_email
from excel_viewer import ExcelViewer
from extracted_form_viewer import WARNING as EXTRACTED_FORM_WARNING, ExtractedFormViewer
from file_security import local_path, relative_reference
from form_extractors import ExtractedForm, extract_xfa
from icsr_reader import SafetyCase, is_icsr, parse_icsr, read_xml_source
from input_limits import InputLimitError, MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT_BYTES, checked_file
from non_ectd_content import (
    PreviewBookmark, TEXT_SUFFIXES, extract_non_pdf_text, extract_word_preview,
    has_displayable_html, record_format, xml_preview_bookmarks,
)
from pdf_search import (
    PdfDocumentProcessingError, PdfFormType, PdfStructureError, inspect_pdf_structure,
)
from performance_metrics import metrics_manager
from privacy_logging import timed, timing
from regional_adapters import (
    default_regional_adapter_registry, regional_filename_looks_regional, regional_reference_boundary,
)
from regional_detection import RecognitionStatus
from regional_toc_view import GENERIC_REGIONAL_TOC_TITLE, RegionalTocPreview
from regional_xml_discovery import generic_regional_xml_candidate
from spl_reader import is_spl
from spl_viewer import SplViewer
from study_tagging import is_stf
from study_ui import StfPreview
from submission_model import SubmissionModel
from task_contracts import (
    ContentReadSignals, DefineTaskSignals, DocxRenderSignals, ExtractedFormSignals, IcsrTaskSignals,
    ImageTaskSignals, ZipIndexSignals,
)
from user_preferences import PreferenceSettings
from xml_source_view import XmlSourceEdit

logger = logging.getLogger(__name__)


class QLabel(QtLabel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setTextFormat(Qt.TextFormat.PlainText)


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
