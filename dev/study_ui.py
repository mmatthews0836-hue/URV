"""Study previews and inventory reporting using the existing document viewer."""

from datetime import date
from html import escape
import logging
from dataclasses import replace
from pathlib import Path
from typing import Callable, Iterable, Optional
import xml.etree.ElementTree as ET

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QHeaderView,
    QLabel, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit,
    QPushButton, QTableView, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from file_security import local_path
from icsr_reader import read_xml_source
from report_ui import ReportTableModel, _ExportTask
from reports import Report
from hidden_records import HiddenRecord, HiddenVisibility
from document_lifecycle import LifecycleRecord
from study_tagging import (
    STUDY_NOTICE, Study, StudyCatalog, StudyDocument, StudyMetadata,
    build_study_catalog, build_study_inventory_report, read_stf,
)
from submission_model import SubmissionModel

logger = logging.getLogger(__name__)


class StudyTaskSignals(QObject):
    completed = Signal(object, object, object, str, str)


class StudyTask(QRunnable):
    def __init__(self, application: Optional[SubmissionModel], path: Optional[Path | bytes] = None) -> None:
        super().__init__()
        self.application = application
        self.path = path
        self.signals = StudyTaskSignals()

    def run(self) -> None:
        catalog = metadata = None
        source = error = ""
        try:
            if self.path is not None:
                source = read_xml_source(self.path)
                metadata = read_stf(self.path)
            if self.application is not None:
                catalog = build_study_catalog(self.application)
        except (OSError, ValueError, ET.ParseError, UnicodeError, LookupError) as exc:
            logger.warning("Unable to load study metadata")
            error = str(exc)
        self.signals.completed.emit(self, catalog, metadata, source, error)


class StfPreview(QTabWidget):
    document_requested = Signal(object, object)
    loaded = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.overview = QTextBrowser()
        self.overview.setOpenLinks(False)
        self.overview.setOpenExternalLinks(False)
        self.overview.anchorClicked.connect(self._open_link)
        self.source = QPlainTextEdit()
        self.source.setReadOnly(True)
        self.addTab(self.overview, "Study Overview")
        self.addTab(self.source, "XML Source")
        self._tasks: set[StudyTask] = set()
        self._active_task: Optional[StudyTask] = None
        self._study: Optional[Study] = None
        self._metadata: Optional[StudyMetadata] = None
        self._documents: tuple[StudyDocument, ...] = ()
        self._history: tuple[StudyDocument, ...] = ()
        self.record_hidden: Optional[Callable[[LifecycleRecord], bool]] = None
        self._visible_links: tuple[StudyDocument, ...] = ()
        self._root: Optional[Path] = None
        self._pending_search: Optional[tuple[str, bool]] = None

    def clear_preview(self) -> None:
        self._active_task = None
        self._study = self._metadata = None
        self._documents = self._history = ()
        self._visible_links = ()
        self._pending_search = None
        self._root = None
        self.overview.clear()
        self.source.clear()

    def set_file(self, path: Path | bytes, application: Optional[SubmissionModel]) -> None:
        self.clear_preview()
        self._root = application.folder_path if application is not None else None
        self.setCurrentIndex(0)
        self.overview.setPlainText("Loading Study Tagging File...")
        task = StudyTask(application, path)
        self._tasks.add(task)
        self._active_task = task
        task.signals.completed.connect(self._loaded)
        QThreadPool.globalInstance().start(task)

    def _loaded(
        self, task: StudyTask, catalog: Optional[StudyCatalog],
        metadata: Optional[StudyMetadata], source: str, error: str,
    ) -> None:
        self._tasks.discard(task)
        if task is not self._active_task:
            return
        self._active_task = None
        self.source.setPlainText(source)
        if error or metadata is None:
            self.overview.setPlainText("Unable to load STF: " + (error or "Study metadata is unavailable."))
            self.loaded.emit()
            return
        self._metadata = metadata
        revision = catalog.revision_for_path(task.path) if catalog is not None and isinstance(task.path, Path) else None
        if self._study is not None:
            self.show_study(self._study)
        else:
            self._documents = revision.documents if revision is not None else tuple(
                StudyDocument(ref, None, ("Load the containing application to resolve this reference.",))
                for ref in metadata.references
            )
            study = next((study for study in catalog.studies if revision in study.revisions), None) if catalog else None
            self._history = study.documents if study is not None else ()
            self._render()
        if self._pending_search is not None:
            query, in_source = self._pending_search
            self._pending_search = None
            self.find_match(query, in_source)
        self.loaded.emit()

    def show_study(self, study: Study) -> None:
        self._study = study
        self._metadata = study.revisions[-1].metadata
        self._documents = study.current_documents
        self._history = study.documents
        self.setCurrentIndex(0)
        self._render()

    def _render(self) -> None:
        metadata = self._metadata
        if metadata is None:
            return
        parts = [
            "<h2>{}</h2><p><b>Study ID:</b> {}<br><b>STF version:</b> {}</p>".format(
                escape(metadata.title or "Not Available"), escape(metadata.study_id), escape(metadata.version or "Not Available")),
            "<p>{}</p>".format(escape(STUDY_NOTICE)),
            "<p><b>Categories:</b> {}</p>".format(escape("; ".join(tag.display for tag in metadata.categories) or "Not Available")),
            "<h3>{}</h3>".format("Current Study Documents" if self._study else "Documents Tagged by This STF"),
        ]
        def visible(document: StudyDocument) -> bool:
            return (document.record is None or self.record_hidden is None
                    or not self.record_hidden(document.record))
        documents = tuple(document for document in self._documents if visible(document))
        history = tuple(document for document in self._history if visible(document))
        if not documents:
            parts.append("<p>No current documents.</p>" if self._study else "<p>No documents are tagged by this STF.</p>")
        self._visible_links = (*documents, *history)
        for heading, items, offset in (
            ("", documents, 0),
            ("Document History", history, len(documents)),
        ):
            if heading:
                parts.append("<h3>{}</h3>".format(heading))
            parts.append("<table border='1' cellspacing='0' cellpadding='5'><tr>"
                         "<th>Document</th><th>File Tags</th><th>Sequence</th><th>Operation / Status</th><th>Findings</th></tr>")
            for index, document in enumerate(items, offset):
                record = document.record
                label = escape(document.title)
                if document.path is not None and record is not None and record.operation != "delete" and not record.document.path_error:
                    label = '<a href="study-document:{}">{}</a>'.format(index, label)
                values = (
                    label, escape("; ".join(tag.display for tag in document.reference.tags) or "Not Available"),
                    escape(record.sequence.number if record is not None else ""),
                    escape((record.operation or "new") + " / " + record.status if record is not None else "Unresolved"),
                    escape("; ".join(document.findings)),
                )
                parts.append("<tr>" + "".join("<td>" + value + "</td>" for value in values) + "</tr>")
            parts.append("</table>")
        filtered = len(documents) != len(self._documents) or len(history) != len(self._history)
        findings = tuple(dict.fromkeys(
            (() if filtered else metadata.warnings + (self._study.findings if self._study else ()))
            + tuple(finding for document in self._visible_links for finding in document.findings)
        ))
        if findings:
            parts.append("<h3>Findings</h3><p>" + "<br>".join(escape(value) for value in findings) + "</p>")
        if self._study is not None:
            parts.append("<h3>STF Lifecycle History</h3><p>" + "<br>".join(
                escape("Sequence {}: {} / {}".format(event.sequence.number, event.operation or "new", event.status))
                for event in self._study.lifecycle_events
                if self.record_hidden is None or not self.record_hidden(event)
            ) + "</p>")
        self.overview.setHtml("".join(parts))

    def _open_link(self, url: QUrl) -> None:
        try:
            if url.scheme() != "study-document" or not url.path().isdigit():
                raise ValueError("Invalid study document link.")
            index = int(url.path())
            if index >= len(self._visible_links):
                raise ValueError("This study document link is no longer available.")
            document = self._visible_links[index]
            if document.path is None or self._root is None:
                raise ValueError("No resolved application document is available.")
            path = local_path(document.path)
            if not path.is_relative_to(local_path(self._root)):
                raise ValueError("Document resolves outside the application folder.")
            if not path.is_file():
                raise ValueError("The referenced study document was not found.")
        except (OSError, ValueError) as error:
            logger.warning("Unable to open STF document link")
            QMessageBox.warning(self, "Unable to Open Study Document", str(error))
            return
        self.document_requested.emit(path, None)

    def find_match(self, query: str, in_source: bool = False) -> None:
        self.setCurrentIndex(1 if in_source else 0)
        if self._active_task is not None:
            self._pending_search = (query, in_source)
            return
        widget = self.source if in_source else self.overview
        widget.moveCursor(QTextCursor.MoveOperation.Start)
        widget.find(query)


class _InventorySignals(QObject):
    completed = Signal(object, str)


class _InventoryTask(QRunnable):
    def __init__(self, applications: tuple[tuple[str, SubmissionModel], ...],
                 hidden_records: dict[str, tuple[HiddenRecord, ...]]) -> None:
        super().__init__()
        self.applications = applications
        self.hidden_records = hidden_records
        self.signals = _InventorySignals()

    def run(self) -> None:
        try:
            catalogs = []
            for name, model in self.applications:
                catalog = build_study_catalog(model)
                records = list(self.hidden_records.get(str(model.folder_path.resolve()).casefold(), ()))
                if records:
                    visibility = HiddenVisibility(model, records)
                    def visible(record):
                        context = [(section.label, section.metadata.attributes) for section in record.sections]
                        return not visibility.document_hidden(record.document, record.sequence.number, context)
                    studies = tuple(
                        replace(
                            study,
                            revisions=tuple(revision for revision in study.revisions if visible(revision.record)),
                            documents=tuple(document for document in study.documents
                                            if document.record is not None and visible(document.record)),
                            current_documents=tuple(document for document in study.current_documents
                                                    if document.record is None or visible(document.record)),
                            lifecycle_events=tuple(event for event in study.lifecycle_events if visible(event)),
                            findings=(),
                        )
                        for study in catalog.studies
                        if study.key not in visibility.studies
                        and all(visible(revision.record) for revision in study.revisions)
                    )
                    catalog = replace(catalog, studies=studies, warnings=(
                        "Hidden records, studies with hidden STF revisions, unresolved references, "
                        "and some study findings are excluded.",
                    ))
                catalogs.append((name, catalog))
            report = build_study_inventory_report(tuple(catalogs), date.today())
        except (OSError, ValueError, ET.ParseError) as error:
            logger.warning("Unable to generate Study Inventory Report")
            self.signals.completed.emit(None, str(error))
            return
        self.signals.completed.emit(report, "")


class StudyInventoryDialog(QDialog):
    def __init__(
        self, applications: list[tuple[str, SubmissionModel]], parent: Optional[QWidget] = None,
        protected_roots: Iterable[Path] = (), current_application: Optional[SubmissionModel] = None,
        hidden_records: Optional[dict[str, tuple[HiddenRecord, ...]]] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Study Inventory Report")
        self.resize(1100, 700)
        self._applications = applications
        self._hidden_records = hidden_records or {}
        self.protected_roots = protected_roots
        self.report: Optional[Report] = None
        self._task: Optional[_InventoryTask] = None
        self._export_task: Optional[_ExportTask] = None
        layout = QVBoxLayout(self)
        self.applications = QListWidget()
        for index, (name, model) in enumerate(applications):
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if model is current_application else Qt.CheckState.Unchecked)
            self.applications.addItem(item)
        layout.addWidget(self.applications)
        self.generate_button = QPushButton("Generate Report")
        self.generate_button.clicked.connect(self._generate)
        layout.addWidget(self.generate_button)
        self.export_button = QPushButton("Export")
        menu = QMenu(self.export_button)
        for label, file_format in (("Excel", "xlsx"), ("CSV", "csv"), ("PDF", "pdf")):
            menu.addAction("Export to " + label, lambda checked=False, fmt=file_format: self._export(fmt))
        self.export_button.setMenu(menu)
        self.export_button.setEnabled(False)
        layout.addWidget(self.export_button)
        self.status = QLabel("Select applications, then generate the study inventory.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableView()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        layout.addWidget(self.table, 1)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.applications.itemChanged.connect(self._invalidate)

    def _invalidate(self) -> None:
        self.report = None
        self.table.setModel(None)
        self.export_button.setEnabled(False)
        self.status.setText("Generate the report to apply the application selection.")

    def _generate(self) -> None:
        if self._task is not None or self._export_task is not None:
            self.status.setText("Wait for the current operation to finish.")
            return
        selected = tuple(self._applications[index] for index in range(self.applications.count())
                         if self.applications.item(index).checkState() == Qt.CheckState.Checked)
        if not selected:
            self.status.setText("Select at least one application.")
            return
        self._invalidate()
        self._task = _InventoryTask(selected, self._hidden_records)
        self._task.signals.completed.connect(self._completed)
        self.generate_button.setEnabled(False)
        self.applications.setEnabled(False)
        self.status.setText("Generating study inventory...")
        QThreadPool.globalInstance().start(self._task)

    def _completed(self, report: Optional[Report], error: str) -> None:
        self._task = None
        self.generate_button.setEnabled(True)
        self.applications.setEnabled(True)
        if report is None:
            self.status.setText("Unable to generate report: " + error)
            return
        self.report = report
        self.table.setModel(ReportTableModel(report, self.table))
        for column, heading in enumerate(report.columns):
            self.table.setColumnWidth(column, 180 if heading in (
                "Study Title", "Document", "Reference", "Findings", "STF References",
            ) else 130)
        self.export_button.setEnabled(True)
        self.status.setText("{}\n{} rows. {}{}".format(
            report.title, len(report.rows), report.notice,
            "\nReport may be incomplete:\n" + "\n".join(report.warnings) if report.warnings else "",
        ))

    def _export(self, file_format: str) -> None:
        if self.report is None or self._export_task is not None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export Study Inventory Report", "study-inventory-report." + file_format,
            file_format.upper() + " files (*." + file_format + ")",
        )
        if not filename:
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix("." + file_format)
        elif path.suffix.casefold() != "." + file_format:
            QMessageBox.warning(self, "Invalid Filename", "Choose a filename ending in ." + file_format)
            return
        self._export_task = _ExportTask(self.report, path, file_format, self.protected_roots)
        self._export_task.signals.completed.connect(lambda filename: self._export_finished(filename, ""))
        self._export_task.signals.failed.connect(lambda error: self._export_finished("", error))
        self.generate_button.setEnabled(False)
        self.applications.setEnabled(False)
        self.export_button.setEnabled(False)
        self.status.setText("Exporting study inventory...")
        QThreadPool.globalInstance().start(self._export_task)

    def _export_finished(self, filename: str, error: str) -> None:
        self._export_task = None
        self.generate_button.setEnabled(True)
        self.applications.setEnabled(True)
        self.export_button.setEnabled(self.report is not None)
        self.status.setText("Export failed: " + error if error else "Report exported to: " + filename)
        if error:
            QMessageBox.warning(self, "Export Failed", error)

    def reject(self) -> None:
        if self._task is not None or self._export_task is not None:
            self.status.setText("Wait for the current operation to finish before closing.")
            return
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._task is not None or self._export_task is not None:
            event.ignore()
            self.status.setText("Wait for the current operation to finish before closing.")
            return
        super().closeEvent(event)
