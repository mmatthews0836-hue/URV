"""Inline User Notes editing with an injected persistence callback."""

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialogButtonBox, QLabel, QPlainTextEdit, QPushButton, QSizePolicy,
    QStackedWidget, QVBoxLayout, QWidget,
)

LOCAL_NOTES_NOTICE = "User Notes are stored locally in URV; source files are not changed."


class UserNotesEditor(QWidget):
    def __init__(
        self, notes: str, save_notes: Callable[[str], bool] | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._notes = notes
        self._save_notes = save_notes
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setToolTip("User Notes are stored locally and do not modify source records.")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.notice = QLabel(LOCAL_NOTES_NOTICE)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        self.notice.setMinimumWidth(0)
        layout.addWidget(self.notice)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages)
        read_page = QWidget()
        read_layout = QVBoxLayout(read_page)
        read_layout.setContentsMargins(0, 0, 0, 0)
        self.display = QLabel()
        self.display.setTextFormat(Qt.TextFormat.PlainText)
        self.display.setWordWrap(True)
        self.display.setMinimumWidth(0)
        self.display.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        read_layout.addWidget(self.display)
        self.edit_button = QPushButton("Edit Notes")
        self.edit_button.setEnabled(save_notes is not None)
        if save_notes is None:
            self.edit_button.setToolTip("Notes require an available record path.")
        self.edit_button.clicked.connect(self.begin_edit)
        read_layout.addWidget(self.edit_button)
        self.pages.addWidget(read_page)
        edit_page = QWidget()
        edit_layout = QVBoxLayout(edit_page)
        edit_layout.setContentsMargins(0, 0, 0, 0)
        self.editor = QPlainTextEdit()
        self.editor.setAccessibleName("User Notes")
        self.editor.setMinimumWidth(0)
        self.editor.setMinimumHeight(100)
        edit_layout.addWidget(self.editor)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Save Local Notes")
        self.buttons.accepted.connect(self.save)
        self.buttons.rejected.connect(self.cancel)
        edit_layout.addWidget(self.buttons)
        self.pages.addWidget(edit_page)
        self.cancel()

    def begin_edit(self) -> None:
        self.editor.setPlainText(self._notes)
        self.pages.setCurrentIndex(1)
        self.editor.setFocus()

    def save(self) -> None:
        if self._save_notes is not None and self._save_notes(self.editor.toPlainText()):
            self._notes = self.editor.toPlainText()
            self.cancel()

    def cancel(self) -> None:
        self.editor.setPlainText(self._notes)
        self.display.setText(self._notes if self._notes.strip() else "No notes added.")
        self.pages.setCurrentIndex(0)
