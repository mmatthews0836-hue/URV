"""Read-only, bounded spreadsheet preview."""

import logging
import io
import zipfile
from dataclasses import dataclass
from pathlib import Path
import xml.etree.ElementTree as ET
import zlib

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet._read_only import ReadOnlyWorksheet
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QTableView, QVBoxLayout, QWidget

from input_limits import MAX_FILE_BYTES, MAX_TEXT_BYTES, checked_file

logger = logging.getLogger(__name__)
MAX_WORKBOOK_XML_BYTES = 256 * 1024 * 1024
MAX_PREVIEW_CELLS = 1_000_000


@dataclass(frozen=True)
class Sheet:
    name: str
    rows: tuple[tuple[object, ...], ...]
    columns: int
    message: str = ""


def read_workbook(path: Path | bytes) -> tuple[Sheet, ...]:
    if isinstance(path, bytes):
        if len(path) > MAX_FILE_BYTES:
            raise ValueError("Workbook exceeds the safe processing size limit.")
        source = io.BytesIO(path)
        before = None
    else:
        path = checked_file(path)
        source = path
        before = path.stat()
    with zipfile.ZipFile(source) as archive:
        xml_entries = [entry for entry in archive.infolist() if entry.filename.casefold().endswith((".xml", ".rels"))]
        if (any(entry.file_size > MAX_TEXT_BYTES for entry in xml_entries)
                or sum(entry.file_size for entry in xml_entries) > MAX_WORKBOOK_XML_BYTES):
            raise ValueError("Workbook XML exceeds the safe preview size limit.")
    sheets = []
    cells = 0
    workbook = load_workbook(source, read_only=True, data_only=False, keep_links=False, keep_vba=False)
    try:
        for name in workbook.sheetnames:
            worksheet = workbook[name]
            if not isinstance(worksheet, ReadOnlyWorksheet):
                sheets.append(Sheet(name, (), 0, "This sheet type cannot be displayed as a spreadsheet."))
                continue
            worksheet.reset_dimensions()
            rows = []
            columns = 0
            for row in worksheet.iter_rows(values_only=True):
                cells += max(1, len(row))
                if cells > MAX_PREVIEW_CELLS:
                    raise ValueError("Workbook exceeds the safe preview cell limit.")
                columns = max(columns, len(row))
                rows.append(tuple(row))
            sheets.append(Sheet(name, tuple(rows), columns))
    finally:
        workbook.close()
    if isinstance(path, Path) and before is not None:
        after = path.stat()
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
            raise ValueError("The workbook changed while it was being read. Open it again.")
    return tuple(sheets)


class WorkbookTableModel(QAbstractTableModel):
    def __init__(self, sheet: Sheet, parent: QObject) -> None:
        super().__init__(parent)
        self.sheet = sheet

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.sheet.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else self.sheet.columns

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        return (Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                if index.isValid() else Qt.ItemFlag.NoItemFlags)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if (role != Qt.ItemDataRole.DisplayRole or not index.isValid()
                or not 0 <= index.row() < self.rowCount()
                or not 0 <= index.column() < self.columnCount()):
            return None
        row = self.sheet.rows[index.row()]
        value = row[index.column()] if index.column() < len(row) else None
        return "" if value is None else str(value)

    def headerData(self, section: int, orientation: Qt.Orientation,
                   role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if role != Qt.ItemDataRole.DisplayRole or section < 0:
            return None
        if orientation == Qt.Orientation.Horizontal and section < self.columnCount():
            return get_column_letter(section + 1)
        if orientation == Qt.Orientation.Vertical and section < self.rowCount():
            return str(section + 1)
        return None


class WorkbookTaskSignals(QObject):
    completed = Signal(object, object, str)


class WorkbookTask(QRunnable):
    def __init__(self, path: Path | bytes) -> None:
        super().__init__()
        self.path = path
        self.signals = WorkbookTaskSignals()

    def run(self) -> None:
        sheets = ()
        error = ""
        try:
            sheets = read_workbook(self.path)
        except (OSError, ValueError, TypeError, KeyError, IndexError, EOFError,
                RuntimeError, OverflowError, SyntaxError,
                ET.ParseError, DefusedXmlException, InvalidFileException,
                zipfile.BadZipFile, zlib.error) as exc:
            logger.warning("Unable to preview workbook: %s", exc)
            error = str(exc)
        self.signals.completed.emit(self, sheets, error)


class ExcelViewer(QWidget):
    loaded = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._tasks: set[WorkbookTask] = set()
        self._active_task: WorkbookTask | None = None
        self.sheets: tuple[Sheet, ...] = ()
        self.table_model: WorkbookTableModel | None = None
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("Sheet:"))
        self.sheet_selector = QComboBox()
        self.sheet_selector.currentIndexChanged.connect(self._select_sheet)
        controls.addWidget(self.sheet_selector, 1)
        layout.addLayout(controls)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableView()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

    def clear_preview(self) -> None:
        self._active_task = None
        self.sheets = ()
        self.sheet_selector.clear()
        self._clear_table()
        self.status.clear()

    def _clear_table(self) -> None:
        self.table.setModel(None)
        if self.table_model is not None:
            self.table_model.deleteLater()
        self.table_model = None

    def set_file(self, path: Path | bytes) -> None:
        self.clear_preview()
        self.status.setText("Loading workbook...")
        task = WorkbookTask(path)
        self._tasks.add(task)
        self._active_task = task
        task.signals.completed.connect(self._loaded)
        QThreadPool.globalInstance().start(task)

    def _loaded(self, task: WorkbookTask, sheets: tuple[Sheet, ...], error: str) -> None:
        self._tasks.discard(task)
        if task is not self._active_task:
            return
        self._active_task = None
        if error:
            self.status.setText("Unable to preview workbook: " + error)
        elif not sheets:
            self.status.setText("The workbook contains no sheets.")
        else:
            self.sheets = sheets
            self.sheet_selector.addItems([sheet.name for sheet in sheets])
        self.loaded.emit()

    def _select_sheet(self, index: int) -> None:
        self._clear_table()
        if not 0 <= index < len(self.sheets):
            return
        sheet = self.sheets[index]
        self.table_model = WorkbookTableModel(sheet, self)
        self.table.setModel(self.table_model)
        self.status.setText(sheet.message or "Read-only. Formulas are shown without recalculation.")
