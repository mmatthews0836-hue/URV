"""On-screen user data report and CSV/XLSX export."""

import logging
from pathlib import Path
from typing import Iterable

from openpyxl.utils.exceptions import IllegalCharacterError
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from user_data_report import NOTICE, SECTIONS, export_user_data_report


logger = logging.getLogger(__name__)


class UserDataReportDialog(QDialog):
    def __init__(self, report: dict[str, list[tuple[str, ...]]], parent=None,
                 *, protected_roots: Iterable[Path] = ()) -> None:
        super().__init__(parent)
        self.report = report
        self.protected_roots = tuple(protected_roots)
        self.setWindowTitle("User Data Report")
        self.resize(1100, 700)
        layout = QVBoxLayout(self)
        notice = QLabel(NOTICE)
        notice.setWordWrap(True)
        notice.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(notice)
        self.tabs = QTabWidget()
        for section, columns in SECTIONS.items():
            table = QTableWidget(len(report[section]), len(columns))
            table.setHorizontalHeaderLabels(columns)
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setAlternatingRowColors(True)
            for row_index, row in enumerate(report[section]):
                for column_index, value in enumerate(row):
                    table.setItem(row_index, column_index, QTableWidgetItem(value))
            self.tabs.addTab(table, section)
        layout.addWidget(self.tabs)
        actions = QHBoxLayout()
        for label, file_format in (("Export CSV", "csv"), ("Export XLSX", "xlsx")):
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, fmt=file_format: self._export(fmt))
            actions.addWidget(button)
        layout.addLayout(actions)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _export(self, file_format: str) -> None:
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export User Data Report", "URV_User_Data_Report." + file_format,
            "CSV files (*.csv)" if file_format == "csv" else "Excel workbooks (*.xlsx)",
        )
        if not filename:
            return
        try:
            export_user_data_report(self.report, Path(filename), file_format,
                                    protected_roots=self.protected_roots)
        except (OSError, ValueError, RuntimeError, IllegalCharacterError) as error:
            logger.exception("Unable to export user data report")
            QMessageBox.warning(self, "Export Failed", str(error))
            return
        QMessageBox.information(self, "Export Complete", "User data report exported.")
