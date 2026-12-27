"""Reusable report table presentation and Regulatory Submissions Report dialog."""

import logging
from datetime import date
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QGroupBox,
    QFileDialog, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
    QMenu, QMessageBox, QPushButton, QTableView, QVBoxLayout, QWidget,
)
from openpyxl.utils.exceptions import IllegalCharacterError

from correspondence import SOURCE_TYPES
from date_display import format_display_date
from reports import Report, ReportRecord, build_record_date_report, build_regulatory_submissions_report
from report_export import export_report

logger = logging.getLogger(__name__)


class ReportTableModel(QAbstractTableModel):
    def __init__(self, report: Report, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.report = report

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.report.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.report.columns)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.report.rows) or index.column() >= len(self.report.columns):
            return None
        row = self.report.rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return row.values[index.column()]
        if role == Qt.ItemDataRole.ToolTipRole:
            return "Product ID: {}\n{}".format(row.application_name, row.values[index.column()])
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.report.columns):
            return self.report.columns[section]
        if orientation == Qt.Orientation.Vertical and 0 <= section < len(self.report.rows):
            return self.report.rows[section].application_name
        return None


class _ReportSignals(QObject):
    completed = Signal(object)
    failed = Signal(str)


class _ReportTask(QRunnable):
    def __init__(self, names: List[str], records: List[ReportRecord],
                 source_types: List[str], warnings: List[str], include_user_notes: bool,
                 record_date_report: bool = False) -> None:
        super().__init__()
        self.names = names
        self.records = records
        self.source_types = source_types
        self.warnings = warnings
        self.include_user_notes = include_user_notes
        self.record_date_report = record_date_report
        self.signals = _ReportSignals()

    def run(self) -> None:
        try:
            if self.record_date_report:
                report = build_record_date_report(
                    self.names, self.records, self.source_types, date.today(), self.warnings,
                )
            else:
                report = build_regulatory_submissions_report(
                    self.names, self.records, self.source_types, date.today(), self.warnings,
                    include_user_notes=self.include_user_notes,
                )
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            logger.exception("Unable to generate report")
            self.signals.failed.emit(str(error))
            return
        self.signals.completed.emit(report)


class _ExportSignals(QObject):
    completed = Signal(str)
    failed = Signal(str)


class _ExportTask(QRunnable):
    def __init__(self, report: Report, path: Path, file_format: str,
                 protected_roots: Iterable[Path] = ()) -> None:
        super().__init__()
        self.report = report
        self.path = path
        self.file_format = file_format
        self.protected_roots = protected_roots
        self.signals = _ExportSignals()

    def run(self) -> None:
        try:
            export_report(self.report, self.path, self.file_format, protected_roots=self.protected_roots)
        except (OSError, RuntimeError, TypeError, ValueError, IllegalCharacterError) as error:
            logger.exception("Unable to export regulatory submissions report")
            self.signals.failed.emit(str(error))
            return
        self.signals.completed.emit(str(self.path))


class RegulatorySubmissionsReportDialog(QDialog):
    def __init__(
        self,
        applications: List[Tuple[str, str]],
        collect_records: Callable[[List[str], bool], Tuple[List[ReportRecord], List[str]]],
        parent: Optional[QWidget] = None,
        protected_roots: Iterable[Path] = (),
        *,
        record_date_report: bool = False,
    ) -> None:
        super().__init__(parent)
        self.record_date_report = record_date_report
        self.setWindowTitle("Record Date Report" if record_date_report else "Regulatory Submissions Report")
        self.resize(1050, 700)
        self.collect_records = collect_records
        self.protected_roots = protected_roots
        self._task: Optional[_ReportTask] = None
        self._export_task: Optional[_ExportTask] = None
        self.report: Optional[Report] = None
        layout = QVBoxLayout(self)
        selection = QHBoxLayout()
        applications_box = QGroupBox("Applications")
        applications_layout = QVBoxLayout(applications_box)
        self.applications = QListWidget()
        for key, name in applications:
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setToolTip(key)
            self.applications.addItem(item)
        applications_layout.addWidget(self.applications)
        selection.addWidget(applications_box, 2)
        types_box = QGroupBox("Source Types")
        types_layout = QVBoxLayout(types_box)
        self.source_types = {}
        for name in SOURCE_TYPES:
            checkbox = QCheckBox(name)
            checkbox.setChecked(True)
            self.source_types[name] = checkbox
            types_layout.addWidget(checkbox)
        selection.addWidget(types_box, 1)
        layout.addLayout(selection)
        self.include_user_notes = QCheckBox("Include User Notes")
        self.include_user_notes.setChecked(True)
        layout.addWidget(self.include_user_notes)
        if record_date_report:
            self.include_user_notes.setChecked(False)
            self.include_user_notes.hide()
        self.validation = QLabel()
        self.validation.setTextFormat(Qt.TextFormat.PlainText)
        self.validation.setWordWrap(True)
        layout.addWidget(self.validation)
        self.generate_button = QPushButton("Generate Report")
        self.generate_button.clicked.connect(self._generate)
        layout.addWidget(self.generate_button)
        self.export_button = QPushButton("Export")
        export_menu = QMenu(self.export_button)
        self.export_excel_action = export_menu.addAction("Export to Excel")
        self.export_excel_action.triggered.connect(lambda: self._export("xlsx"))
        self.export_csv_action = export_menu.addAction("Export to CSV")
        self.export_csv_action.triggered.connect(lambda: self._export("csv"))
        self.export_pdf_action = export_menu.addAction("Export to PDF")
        self.export_pdf_action.triggered.connect(lambda: self._export("pdf"))
        self.export_button.setMenu(export_menu)
        self.export_button.setEnabled(False)
        layout.addWidget(self.export_button)
        self.export_status = QLabel()
        self.export_status.setWordWrap(True)
        self.export_status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.export_status)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setStyleSheet("font-weight: bold; font-size: 16px;")
        layout.addWidget(self.title)
        self.header = QLabel()
        self.header.setTextFormat(Qt.TextFormat.PlainText)
        self.header.setWordWrap(True)
        self.header.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.header)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        self.notice.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.notice)
        self.table = QTableView()
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setWordWrap(True)
        self._resized_note_rows: set[int] = set()
        self._measured_note_rows: set[int] = set()
        self._notes_width: Optional[int] = None
        self._note_resize_timer = QTimer(self)
        self._note_resize_timer.setSingleShot(True)
        self._note_resize_timer.setInterval(100)
        self._note_resize_timer.timeout.connect(self._resize_note_rows)
        self.table.horizontalHeader().sectionResized.connect(self._report_column_resized)
        self.table.verticalScrollBar().valueChanged.connect(lambda _value: self._note_resize_timer.start())
        self.table.viewport().installEventFilter(self)
        layout.addWidget(self.table, 1)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.applications.itemChanged.connect(self._update_validation)
        self.include_user_notes.toggled.connect(self._notes_setting_changed)
        self._update_validation()

    def _selected_applications(self) -> List[Tuple[str, str]]:
        return [
            (self.applications.item(index).data(Qt.ItemDataRole.UserRole),
             self.applications.item(index).text())
            for index in range(self.applications.count())
            if self.applications.item(index).checkState() == Qt.CheckState.Checked
        ]

    def _update_validation(self) -> None:
        has_selection = bool(self._selected_applications())
        self.generate_button.setEnabled(has_selection and self._task is None and self._export_task is None)
        self.validation.setText("" if has_selection else "Select at least one application to generate a report.")

    def _clear_report(self) -> None:
        self._note_resize_timer.stop()
        self._resized_note_rows.clear()
        self._measured_note_rows.clear()
        self._notes_width = None
        self.report = None
        self.export_button.setEnabled(False)
        self.export_status.clear()
        self.title.clear()
        self.header.clear()
        self.notice.clear()
        self.table.setModel(None)

    def _notes_setting_changed(self) -> None:
        had_report = self.report is not None
        self._clear_report()
        if had_report:
            self.validation.setText("Generate the report again to apply the User Notes setting.")

    def _generate(self) -> None:
        applications = self._selected_applications()
        if not applications or self._task is not None or self._export_task is not None:
            self._update_validation()
            return
        self._clear_report()
        try:
            records, warnings = self.collect_records(
                [key for key, _ in applications], self.include_user_notes.isChecked(),
            )
        except (OSError, ValueError, RuntimeError) as error:
            logger.exception("Unable to collect report records")
            self.validation.setText("Unable to collect report records: {}".format(error))
            return
        self.applications.setEnabled(False)
        self.include_user_notes.setEnabled(False)
        for checkbox in self.source_types.values():
            checkbox.setEnabled(False)
        self._task = _ReportTask(
            [name for _, name in applications], records,
            [name for name, checkbox in self.source_types.items() if checkbox.isChecked()],
            warnings, self.include_user_notes.isChecked(), self.record_date_report,
        )
        self._task.signals.completed.connect(self._completed)
        self._task.signals.failed.connect(self._failed)
        self.generate_button.setEnabled(False)
        self.validation.setText("Generating report...")
        QThreadPool.globalInstance().start(self._task)

    def _finish(self) -> None:
        self._task = None
        self.applications.setEnabled(True)
        self.include_user_notes.setEnabled(True)
        for checkbox in self.source_types.values():
            checkbox.setEnabled(True)
        self._update_validation()

    def _completed(self, report: Report) -> None:
        self._finish()
        self.report = report
        self.export_button.setEnabled(True)
        self.title.setText(report.title)
        self.header.setText(
            "Applications: {}\nReport Date: {}\nTotal Records: {}".format(
                ", ".join(report.applications), format_display_date(report.generated_date), len(report.rows),
            )
        )
        messages = [
            "Row labels identify the associated application. " + report.notice
        ]
        if not report.rows:
            messages.append("No records match the selected source types.")
        if report.warnings:
            messages.append("Report may be incomplete:\n" + "\n".join(report.warnings))
        self.notice.setText("\n".join(messages))
        self.table.setModel(ReportTableModel(report, self.table))
        metrics = self.table.fontMetrics()
        limits = (160, 260, 200, 500, 140, 500, 160)
        for column, heading in enumerate(report.columns):
            texts = [heading] + [row.values[column] for row in report.rows[:100]]
            width = max(metrics.horizontalAdvance(text) for text in texts) + 32
            limit = limits[column] if column < len(limits) else 260
            self.table.setColumnWidth(column, min(limit, max(85, width)))
        if report.applications:
            width = max(metrics.horizontalAdvance(name) for name in report.applications) + 24
            self.table.verticalHeader().setFixedWidth(min(300, max(100, width)))
        self._note_resize_timer.stop()
        self._resize_note_rows()

    def _report_column_resized(self, column: int, _old: int, _new: int) -> None:
        if (self.report is not None and 0 <= column < len(self.report.columns)
                and self.report.columns[column] == "User Notes"):
            self._note_resize_timer.start()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.table.viewport() and event.type() == QEvent.Type.Resize:
            self._note_resize_timer.start()
        return super().eventFilter(watched, event)

    def _resize_note_rows(self) -> None:
        if self.report is None or "User Notes" not in self.report.columns:
            return
        column = self.report.columns.index("User Notes")
        width = max(1, self.table.columnWidth(column) - 16)
        if width != self._notes_width:
            for row in self._resized_note_rows:
                self.table.setRowHeight(row, self.table.verticalHeader().defaultSectionSize())
            self._resized_note_rows.clear()
            self._measured_note_rows.clear()
            self._notes_width = width
        first = self.table.rowAt(0)
        if first < 0:
            return
        last = self.table.rowAt(self.table.viewport().height() - 1)
        if last < 0:
            last = len(self.report.rows) - 1
        metrics = self.table.fontMetrics()
        for row in range(first, last + 1):
            if row in self._measured_note_rows:
                continue
            notes = self.report.rows[row].values[column]
            if notes and ("\n" in notes or metrics.horizontalAdvance(notes) > width):
                self.table.resizeRowToContents(row)
                self._resized_note_rows.add(row)
            self._measured_note_rows.add(row)

    def _failed(self, message: str) -> None:
        self._finish()
        self.validation.setText("Unable to generate report: {}".format(message))

    def _export(self, file_format: str) -> None:
        if self.report is None or self._task is not None or self._export_task is not None:
            return
        extension, file_filter = {
            "xlsx": (".xlsx", "Excel files (*.xlsx)"),
            "csv": (".csv", "CSV files (*.csv)"),
            "pdf": (".pdf", "PDF files (*.pdf)"),
        }[file_format]
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export " + self.windowTitle(),
            ("record-date-report" if self.record_date_report else "regulatory-submissions-report") + extension,
            file_filter,
        )
        if not filename:
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(extension)
        elif path.suffix.casefold() != extension:
            QMessageBox.warning(self, "Invalid Filename", "Choose a filename ending in {}.".format(extension))
            return
        self._export_task = _ExportTask(self.report, path, file_format, self.protected_roots)
        self._export_task.signals.completed.connect(self._export_completed)
        self._export_task.signals.failed.connect(self._export_failed)
        self.export_button.setEnabled(False)
        self.generate_button.setEnabled(False)
        self.include_user_notes.setEnabled(False)
        self.buttons.button(QDialogButtonBox.StandardButton.Close).setEnabled(False)
        self.export_status.setText("Exporting report...")
        QThreadPool.globalInstance().start(self._export_task)

    def _finish_export(self) -> None:
        self._export_task = None
        self.include_user_notes.setEnabled(True)
        self.export_button.setEnabled(self.report is not None)
        self.buttons.button(QDialogButtonBox.StandardButton.Close).setEnabled(True)
        self._update_validation()

    def _export_completed(self, filename: str) -> None:
        self._finish_export()
        self.export_status.setText("Report exported to: {}".format(filename))

    def _export_failed(self, message: str) -> None:
        self._finish_export()
        self.export_status.setText("Export failed.")
        QMessageBox.warning(self, "Export Failed", "Unable to export report:\n{}".format(message))

    def reject(self) -> None:
        if self._export_task is None:
            super().reject()
        else:
            self.export_status.setText("Export in progress; wait for it to finish.")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._export_task is not None:
            event.ignore()
            self.export_status.setText("Export in progress; wait for it to finish.")
            return
        super().closeEvent(event)
