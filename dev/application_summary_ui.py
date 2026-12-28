"""Application summary and record metadata edit dialogs.

These dialogs receive values, sources, and parent widgets from the caller.
They do not import desktop_app; stores, override logic, and saving stay in
their existing modules and in EctdWindow.
"""

from typing import Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from application_identifiers import ApplicationIdConfidence, normalize_application_ids
from application_summary import FIELD_GROUPS
from correspondence import LifecycleEvent
from date_display import format_known_date, parse_date_input
from navigator_display import _application_summary_tooltip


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
