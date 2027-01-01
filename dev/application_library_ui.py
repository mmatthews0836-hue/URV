"""Application library panel, scan task and dialog, and library dialogs.

This module does not import desktop_app. EctdWindow passes settings and a
registry, connects to the panel signal, and supplies product/application
dialogs through their public methods.
"""

import logging
from copy import deepcopy
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
import xml.etree.ElementTree as ET

from PySide6.QtCore import (
    QEventLoop, QRunnable, QSettings, QStandardPaths, QThreadPool, QTimer, Qt, Signal,
)
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLineEdit, QListWidget, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from document_viewer import QLabel
from file_security import local_path
from identity_keys import _identity_model_keys, _register_identity_keys
from identity_registry import IdentityRegistry
from navigator_display import _plain_tooltip, format_application_display_name
from non_ectd_content import walk_content
from performance_metrics import metrics_manager
from privacy_logging import timed, timing
from product_identity import ProductIdentityStore, application_display_id, submission_type
from progressive_loading import ApplicationLoadState
from startup import AUTO_SEARCH_COMMON_FOLDERS_SETTING
from submission_model import SubmissionModel, load_submission, refresh_submission
from task_contracts import LibraryScanSignals
from user_entity_data import EntityDataBridge
from feature_flags import read_boolean_setting
from user_config import get_bridge
from workspace_applications import WorkspaceApplications

logger = logging.getLogger(__name__)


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
        bridge = get_bridge(self.settings)
        configured = (bridge.value("library/root_folders", [])
                      if bridge is not None else self.settings.value("library/root_folders", []))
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
        values = [str(path) for path in self._root_paths]
        bridge = get_bridge(self.settings)
        if bridge is not None:
            try:
                bridge.set_values({"library/root_folders": values})
            except OSError:
                logger.warning("Unable to save application library roots.")
            return
        self.settings.setValue("library/root_folders", values)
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
        include_records = read_boolean_setting(self.settings, "display/ectd", True)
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
        include_records = read_boolean_setting(self.settings, "display/ectd", True)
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
