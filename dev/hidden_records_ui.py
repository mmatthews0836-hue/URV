"""Dialog for reviewing and unhiding hidden records.

The dialog calls the store it receives and the changed callback. It does not
import desktop_app.
"""

from datetime import datetime
import logging
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from hidden_records import HiddenRecordStore

logger = logging.getLogger(__name__)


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
