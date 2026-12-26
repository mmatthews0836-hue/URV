"""Review-only display and export for extracted form data."""

import csv
import json
import logging
import re
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Iterable

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QTableView,
    QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from file_security import atomic_export
from form_extractors import ExtractedAttachment, ExtractedField, ExtractedForm, read_attachment
from spreadsheet_safety import spreadsheet_safe_text

logger = logging.getLogger(__name__)

WARNING = (
    "This view was generated from extracted form data and may not reflect the exact "
    "appearance, calculations, scripting, or behavior of the original document. "
    "Use the original PDF for authoritative review."
)

_FDA_LABELS = {
    "db_ind_id": "IND number",
    "db_sponsor_name": "Sponsor organization",
    "db_sbmsn_date": "Submission date",
    "db_purpose": "Submission purpose",
    "db_drug_names": "Investigational product",
    "db_indication": "Proposed indication",
    "db_serial_no": "Sequence/serial number",
    "db_sponsor_firstname": "Sponsor contact first name",
    "db_sponsor_lastname": "Sponsor contact last name",
    "db_sponsor_email": "Sponsor contact email",
    "db_sig_date": "Signature date",
}
_ESTAR_LABELS = {"Version": "Template version", "CompletionCheck": "Completion check (stored)"}


class _FieldModel(QAbstractTableModel):
    def __init__(self, form: ExtractedForm, parent: QWidget) -> None:
        super().__init__(parent)
        self.form = form
        self.show_internal = False
        self.show_empty = False
        self.rows: list[tuple[int, str | None, str | None]] = []
        self.set_options(False, False)

    @staticmethod
    def _implementation_field(field: ExtractedField) -> bool:
        names = {"datanode", "datagroup", "instancemanager", "template", "subform", "metadata"}
        return (field.name.lstrip("@").casefold() in names or
                any(re.sub(r"\[\d+\]$", "", part).lstrip("@").casefold() in names
                    for part in field.source.split("/")[2:]))

    def set_options(self, show_internal: bool, show_empty: bool) -> None:
        self.beginResetModel()
        self.show_internal = show_internal
        self.show_empty = show_empty
        self.rows = []
        for index, field in enumerate(self.form.fields):
            if not show_internal and self._implementation_field(field):
                continue
            if not show_empty and not field.value.strip():
                continue
            if field.choice_kind != "list" and field.choices and field.value in {value for _, value in field.choices}:
                self.rows.extend((index, label, value) for label, value in field.choices)
            else:
                self.rows.append((index, None, None))
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else 3

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return ("Section", "Field name", "Stored value")[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        field_index, option_label, option_value = self.rows[index.row()]
        field = self.form.fields[field_index]
        if role == Qt.ItemDataRole.DisplayRole:
            if index.column() == 0:
                if option_label is not None and field.label:
                    return field.label
                path = field.source.rsplit("/", 1)[0].removeprefix("xfa.datasets/data/")
                if self.show_internal:
                    return path
                parts = [re.sub(r"\[\d+\]$", "", part) for part in path.split("/")]
                parts = [part for part in parts if part.casefold() != "root"]
                return " / ".join(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", part).replace("_", " ")
                                  for part in parts)
            if index.column() == 1:
                labels = (_FDA_LABELS if self.form.title.startswith("FDA Form 1571") else
                          _ESTAR_LABELS if self.form.title.startswith("eSTAR") else {})
                label = option_label or field.label or labels.get(field.name, field.name)
                field_id = field.field_id or field.name
                return f"{label} ({field_id})" if self.show_internal and label != field_id else label
            if option_label is not None:
                return "☑" if field.value == option_value else "☐"
            if field.label and field.checked_value is not None and field.value == field.checked_value:
                return "☑"
            if field.label and field.unchecked_value is not None and field.value == field.unchecked_value:
                return "☐"
            return field.value
        if role == Qt.ItemDataRole.ToolTipRole and self.show_internal:
            return f"Source: {field.source}\nMethod: {field.method}\nConfidence: {field.confidence}"
        return None


def _humanize(name: str) -> str:
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name.replace("_", " "))
    return re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", name).strip()


def _section_label(name: str) -> str:
    labels = {"subanddevice": "Submission and Device", "ddcheckboxgroups": "General Characteristics"}
    return labels.get(re.sub(r"[^a-z0-9]", "", name.casefold()), _humanize(name))


def _section_path(field: ExtractedField) -> tuple[str, ...]:
    path = field.source.rsplit("/", 1)[0].removeprefix("xfa.datasets/data/")
    parts = [re.sub(r"\[\d+\]$", "", part) for part in path.split("/") if part]
    if parts and parts[0].casefold() == "root":
        parts.pop(0)
    if "/text()[" in field.source and parts and parts[-1] == field.name:
        parts.pop()
    return tuple(parts) or ("General",)


def _field_label(field: ExtractedField) -> str:
    if field.label.strip():
        return field.label.strip()
    if field.name in _FDA_LABELS:
        return _FDA_LABELS[field.name]
    if field.name in _ESTAR_LABELS:
        return _ESTAR_LABELS[field.name]
    if field.name.startswith("@") or re.search(
        r"(?:textfield|checkbox|radiobutton|dropdownlist|button|subform)\d", field.name, re.I
    ):
        return "Unlabeled field"
    return _humanize(field.name) or "Unlabeled field"


def _field_value(field: ExtractedField) -> str:
    value = field.value.strip()
    for label, stored in field.choices:
        if value == stored:
            if label.casefold() in ("true", "false", "yes", "no"):
                return "Yes" if label.casefold() in ("true", "yes") else "No"
            return label
    if field.checked_value is not None and value == field.checked_value:
        return "Yes"
    if field.unchecked_value is not None and value == field.unchecked_value:
        return "No"
    if value.casefold() in ("true", "false", "yes", "no"):
        return "Yes" if value.casefold() in ("true", "yes") else "No"
    return value


def _summary_rows(form: ExtractedForm) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    applicant_names: dict[str, dict[str, list[str]]] = {}
    for field in form.fields:
        if not field.value.strip() or _FieldModel._implementation_field(field):
            continue
        path = " ".join(_humanize(part).casefold() for part in _section_path(field))
        label = " ".join(_field_label(field).casefold().split())
        value = _field_value(field)
        if not value.strip():
            continue
        summary_label = ""
        if label in ("submission type", "application type", "submission category"):
            summary_label = "Submission Type"
        elif (("application type" in path or "submission type" in path)
              and any(field.value.strip() == stored for _, stored in field.choices)):
            if any(re.search(r"\b(?:510|513g?|premarket|de novo|pre-sub|q-sub|pma|ide)\b",
                             choice, re.I) for choice, _ in field.choices):
                summary_label = "Submission Type"
        elif label in ("company", "company name", "applicant", "applicant name",
                       "sponsor", "sponsor name", "sponsor organization"):
            is_company = label in ("company", "company name")
            if (not is_company or path == "general" or "applicant" in path or "sponsor" in path) and not any(
                term in path for term in ("correspondent", "predicate", "contact")
            ):
                summary_label = "Company" if label in ("company", "company name") else "Applicant"
        elif ("applicant" in path or "sponsor" in path) and label in ("first name", "last name"):
            names = applicant_names.setdefault(field.source.rsplit("/", 1)[0], {})
            names.setdefault(label, []).append(value)
        elif label in ("device name", "product name", "trade name", "investigational product"):
            if not any(term in path for term in ("predicate", "reference", "comparison")):
                summary_label = "Device/Product"
        elif label in ("product code", "regulation", "medical specialty"):
            if not any(term in path for term in ("predicate", "reference", "comparison")):
                summary_label = label.title()
                if "proposed" in path and label != "medical specialty":
                    summary_label = "Proposed " + summary_label
        elif label.startswith("predicate submission number"):
            summary_label = "Predicate Number"
        if summary_label and (summary_label, value) not in seen:
            rows.append((summary_label, value))
            seen.add((summary_label, value))
    for parts in applicant_names.values():
        if all(len(values) == 1 for values in parts.values()):
            name = " ".join(parts.get(part, [""])[0] for part in ("first name", "last name")).strip()
            if name and ("Applicant", name) not in seen:
                rows.append(("Applicant", name))
                seen.add(("Applicant", name))
        else:
            for label, values in parts.items():
                for value in values:
                    entry = ("Applicant " + label.title(), value)
                    if entry not in seen:
                        rows.append(entry)
                        seen.add(entry)
    rows.append(("Attachment Count", str(len(form.attachments))))
    order = {
        "Submission Type": 0, "Company": 1, "Applicant": 2, "Applicant First Name": 2,
        "Applicant Last Name": 2, "Device/Product": 3, "Product Code": 4, "Proposed Product Code": 4,
        "Regulation": 5, "Proposed Regulation": 5, "Medical Specialty": 6, "Predicate Number": 7,
        "Attachment Count": 8,
    }
    rows.sort(key=lambda row: order[row[0]])
    return rows


class _SectionFieldModel(QAbstractTableModel):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.rows: list[tuple[str, str]] = []

    def set_rows(self, rows: list[tuple[str, str]]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else 2

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return ("Label", "Value")[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role == Qt.ItemDataRole.DisplayRole:
            return self.rows[index.row()][index.column()]
        return None


def export_form(form: ExtractedForm, path: Path, format_name: str,
                protected_roots: Iterable[Path] = ()) -> None:
    with atomic_export(path, protected_roots) as temporary:
        with temporary.open("w", encoding="utf-8", newline="") as output:
            if format_name == "JSON":
                json.dump({"warning": WARNING, **asdict(form)}, output, ensure_ascii=False, indent=2)
            elif format_name == "CSV":
                writer = csv.writer(output)
                writer.writerow(("Review warning", WARNING))
                writer.writerow(())
                writer.writerow(("Field name", "Value", "Source", "Method", "Confidence"))
                for field in form.fields:
                    writer.writerow([spreadsheet_safe_text(value) for value in (
                        field.name, field.value, field.source, field.method, field.confidence,
                    )])
                writer.writerow(())
                writer.writerow(("Attachment name", "Description", "Size", "Key"))
                for attachment in form.attachments:
                    writer.writerow([spreadsheet_safe_text(str(value) if value is not None else "")
                                     for value in (attachment.name, attachment.description,
                                                   attachment.size, attachment.key)])
            elif format_name == "Text":
                output.write(form.title + "\n\n" + WARNING + "\n\n")
                for field in form.fields:
                    output.write(f"{field.source}: {field.value}\n")
                if form.attachments:
                    output.write("\nAttachments:\n")
                    for attachment in form.attachments:
                        output.write(f"{attachment.name} ({attachment.key})\n")
            else:
                raise ValueError("Unsupported extracted form export format.")


class ExtractedFormViewer(QWidget):
    attachment_open_requested = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.form: ExtractedForm | None = None
        self.source: Path | bytes | None = None
        self.source_stamp: tuple[int, int] | None = None
        self._section_rows: dict[tuple[str, ...], list[tuple[str, str]]] = {}
        self._section_nodes: dict[tuple[str, ...], QTreeWidgetItem] = {}
        self._attachment_tasks: set[AttachmentExportTask] = set()
        self.protected_roots: Callable[[], Iterable[Path]] = lambda: ()
        layout = QVBoxLayout(self)
        self.title = QLabel()
        layout.addWidget(self.title)
        warning = QLabel("Review View Only\n" + WARNING)
        warning.setWordWrap(True)
        layout.addWidget(warning)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, 1)
        navigation = QWidget()
        navigation_layout = QVBoxLayout(navigation)
        navigation_layout.setContentsMargins(0, 0, 0, 0)
        navigation_buttons = QHBoxLayout()
        self.expand_sections = QPushButton("Expand All")
        self.collapse_sections = QPushButton("Collapse All")
        navigation_buttons.addWidget(self.expand_sections)
        navigation_buttons.addWidget(self.collapse_sections)
        navigation_layout.addLayout(navigation_buttons)
        self.sections = QTreeWidget()
        self.sections.setHeaderHidden(True)
        self.sections.currentItemChanged.connect(self._select_section)
        self.expand_sections.clicked.connect(self.sections.expandAll)
        self.collapse_sections.clicked.connect(self.sections.collapseAll)
        navigation_layout.addWidget(self.sections)
        splitter.addWidget(navigation)
        self.pages = QStackedWidget()
        splitter.addWidget(self.pages)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([220, 700])
        section_page = QWidget()
        section_layout = QVBoxLayout(section_page)
        section_layout.setContentsMargins(0, 0, 0, 0)
        self.section_show_empty = QCheckBox("Show Empty Fields")
        self.section_show_empty.toggled.connect(self._update_section_visibility)
        section_layout.addWidget(self.section_show_empty)
        self.section_table = QTableView()
        self.section_table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.section_table.setWordWrap(True)
        self.section_table.horizontalHeader().setStretchLastSection(True)
        self.section_model = _SectionFieldModel(self.section_table)
        self.section_table.setModel(self.section_model)
        self.section_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.section_table.setColumnWidth(0, 300)
        self.section_table.horizontalHeader().sectionResized.connect(self.section_table.resizeRowsToContents)
        section_layout.addWidget(self.section_table)
        self.pages.addWidget(section_page)
        raw_page = QWidget()
        raw_layout = QVBoxLayout(raw_page)
        raw_layout.setContentsMargins(0, 0, 0, 0)
        self.pages.addWidget(raw_page)
        options = QHBoxLayout()
        self.show_internal_names = QCheckBox("Show Internal Field Names")
        self.show_empty_fields = QCheckBox("Show Empty Fields")
        options.addWidget(self.show_internal_names)
        options.addWidget(self.show_empty_fields)
        options.addStretch()
        raw_layout.addLayout(options)
        self.show_internal_names.toggled.connect(self._update_options)
        self.show_empty_fields.toggled.connect(self._update_options)
        self.table = QTableView()
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        raw_layout.addWidget(self.table, 1)
        self.details = QLabel("Select a field to see its source details.")
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setVisible(False)
        raw_layout.addWidget(self.details)
        self.attachment_table = QTableWidget(0, 3)
        self.attachment_table.setHorizontalHeaderLabels(("Name", "Description", "Size"))
        self.attachment_table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.attachment_table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.attachment_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.attachment_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.attachment_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.attachment_table.currentCellChanged.connect(
            lambda row, _column, _previous_row, _previous_column: self.attachments.setCurrentIndex(row)
            if 0 <= row < self.attachments.count() else None
        )
        self.attachment_table.cellDoubleClicked.connect(self._open_attachment)
        self.pages.addWidget(self.attachment_table)
        attachment_row = QHBoxLayout()
        attachment_row.addWidget(QLabel("Embedded attachments:"))
        self.attachments = QComboBox()
        attachment_row.addWidget(self.attachments, 1)
        self.save_attachment = QPushButton("Save Attachment")
        self.save_attachment.clicked.connect(self._save_attachment)
        attachment_row.addWidget(self.save_attachment)
        layout.addLayout(attachment_row)
        buttons = QHBoxLayout()
        buttons.addStretch()
        for label in ("JSON", "CSV", "Text"):
            button = QPushButton("Export " + label)
            button.clicked.connect(lambda _checked=False, fmt=label: self._export(fmt))
            buttons.addWidget(button)
        layout.addLayout(buttons)

    def set_form(self, form: ExtractedForm, source: Path | bytes,
                 source_stamp: tuple[int, int] | None = None) -> None:
        self.clear_form()
        self.form = form
        self.source = source
        self.source_stamp = source_stamp
        self.title.setText(form.title)
        model = _FieldModel(form, self.table)
        model.set_options(self.show_internal_names.isChecked(), self.show_empty_fields.isChecked())
        self.table.setModel(model)
        self.table.selectionModel().currentRowChanged.connect(self._selection_changed)
        self.details.setText("Select a field to see its source details.")
        self.attachments.clear()
        for item in form.attachments:
            self.attachments.addItem(item.name, item)
        self.attachment_table.setRowCount(len(form.attachments))
        for row, item in enumerate(form.attachments):
            for column, value in enumerate((item.name, item.description,
                                            f"{item.size:,} bytes" if item.size is not None else "Unknown")):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                self.attachment_table.setItem(row, column, cell)
        self.save_attachment.setEnabled(bool(form.attachments))
        self.sections.clear()
        summary = QTreeWidgetItem(self.sections, ["Summary"])
        summary.setData(0, Qt.ItemDataRole.UserRole, "summary")
        group = QTreeWidgetItem(self.sections, ["Form Sections"])
        group.setFlags(group.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        for field in form.fields:
            if _FieldModel._implementation_field(field):
                continue
            path = _section_path(field)
            self._section_rows.setdefault(path, []).append((_field_label(field), _field_value(field)))
            for depth, name in enumerate(path, 1):
                prefix = path[:depth]
                if prefix not in self._section_nodes:
                    parent = self._section_nodes.get(prefix[:-1], group)
                    node = QTreeWidgetItem(parent, [_section_label(name)])
                    node.setData(0, Qt.ItemDataRole.UserRole, prefix)
                    self._section_nodes[prefix] = node
        self._update_section_visibility()
        group.setExpanded(True)
        attachments = QTreeWidgetItem(self.sections, ["Attachments"])
        attachments.setData(0, Qt.ItemDataRole.UserRole, "attachments")
        raw = QTreeWidgetItem(self.sections, ["Raw Form Data"])
        raw.setData(0, Qt.ItemDataRole.UserRole, "raw")
        self.sections.setCurrentItem(summary)

    def clear_form(self) -> None:
        self.form = None
        self.source = None
        self.source_stamp = None
        self._section_rows = {}
        self._section_nodes = {}
        self.sections.clear()
        self.section_model.set_rows([])
        model = self.table.model()
        self.table.setModel(None)
        if model is not None:
            model.deleteLater()
        self.attachments.clear()
        self.attachment_table.setRowCount(0)
        self.details.clear()
        self.save_attachment.setEnabled(False)

    def _select_section(self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None) -> None:
        if current is None:
            return
        section_id = current.data(0, Qt.ItemDataRole.UserRole)
        if section_id == "raw":
            self.pages.setCurrentIndex(1)
            return
        if section_id == "attachments":
            self.pages.setCurrentIndex(2)
            return
        if self.form is None:
            return
        if section_id == "summary":
            rows = _summary_rows(self.form)
        else:
            rows = self._section_rows.get(tuple(section_id), []) if section_id else []
            if not self.section_show_empty.isChecked():
                rows = [(label, value) for label, value in rows if value.strip()]
        self.section_model.set_rows(rows)
        self.pages.setCurrentIndex(0)
        self.section_table.resizeRowsToContents()

    def _update_section_visibility(self) -> None:
        show_empty = self.section_show_empty.isChecked()
        visible = {path for path, rows in self._section_rows.items()
                   if show_empty or any(value.strip() for _, value in rows)}
        visible_nodes = {path[:depth] for path in visible for depth in range(1, len(path) + 1)}
        for path, node in self._section_nodes.items():
            node.setHidden(path not in visible_nodes)
            flags = node.flags()
            node.setFlags(flags | Qt.ItemFlag.ItemIsSelectable if path in visible
                          else flags & ~Qt.ItemFlag.ItemIsSelectable)
        current = self.sections.currentItem()
        if current is not None:
            section_id = current.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(section_id, (tuple, list)):
                if tuple(section_id) not in visible:
                    self.sections.setCurrentItem(self.sections.topLevelItem(0))
                else:
                    self._select_section(current, None)

    def _open_attachment(self, row: int, _column: int) -> None:
        if self.form is None or not 0 <= row < len(self.form.attachments):
            return
        self.attachments.setCurrentIndex(row)
        attachment = self.form.attachments[row]
        if Path(attachment.name).suffix.casefold() != ".pdf":
            QMessageBox.information(self, "Open Attachment", "Only embedded PDF attachments can be opened in URV.")
        elif not isinstance(self.source, Path):
            QMessageBox.information(
                self, "Open Attachment", "Opening attachments from contained forms is not supported. "
                "Use Save Attachment to save a copy."
            )
        else:
            self.attachment_open_requested.emit(attachment)

    def _selection_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        model = self.table.model()
        if self.form is not None and current.isValid() and isinstance(model, _FieldModel):
            field = self.form.fields[model.rows[current.row()][0]]
            self.details.setText(
                f"Field ID: {field.field_id or field.name}\nDataset field: {field.name}\nSource: {field.source}\n"
                f"Extraction method: {field.method}\nConfidence: {field.confidence}"
            )

    def _update_options(self) -> None:
        self.details.setVisible(self.show_internal_names.isChecked())
        model = self.table.model()
        if isinstance(model, _FieldModel):
            model.set_options(self.show_internal_names.isChecked(), self.show_empty_fields.isChecked())
            self.details.setText("Select a field to see its source details.")

    def find(self, query: str, ordinal: int = 0) -> bool:
        if self.form is None or not query:
            return False
        folded = query.casefold()
        title_count = self.form.title.casefold().count(folded)
        if ordinal < title_count:
            return False
        ordinal -= title_count
        for field_index, field in enumerate(self.form.fields):
            text = field.search_text().casefold()
            count = text.count(folded)
            if ordinal < count:
                model = self.table.model()
                if not isinstance(model, _FieldModel):
                    return False
                if model._implementation_field(field):
                    self.show_internal_names.setChecked(True)
                if not field.value.strip():
                    self.show_empty_fields.setChecked(True)
                row = next((row for row, entry in enumerate(model.rows) if entry[0] == field_index), None)
                if row is not None:
                    self.sections.setCurrentItem(self.sections.topLevelItem(self.sections.topLevelItemCount() - 1))
                    self.table.selectRow(row)
                    self.table.scrollTo(model.index(row, 0))
                    return True
                return False
            ordinal -= count
        return False

    def _export(self, format_name: str) -> None:
        if self.form is None:
            return
        suffix, file_filter = {
            "JSON": ("json", "JSON files (*.json)"),
            "CSV": ("csv", "CSV files (*.csv)"),
            "Text": ("txt", "Text files (*.txt)"),
        }[format_name]
        filename, _ = QFileDialog.getSaveFileName(self, "Export Extracted Data", "extracted-form." + suffix, file_filter)
        if not filename:
            return
        try:
            roots = tuple(self.protected_roots())
            if isinstance(self.source, Path):
                roots += (self.source,)
            export_form(self.form, Path(filename), format_name, roots)
        except (OSError, ValueError) as error:
            logger.warning("Unable to export extracted form data: %s", error)
            QMessageBox.warning(self, "Unable to Export Extracted Data", str(error))

    def _save_attachment(self) -> None:
        attachment = self.attachments.currentData()
        if not isinstance(attachment, ExtractedAttachment) or self.source is None:
            return
        filename, _ = QFileDialog.getSaveFileName(self, "Save Embedded Attachment", Path(attachment.name).name)
        if not filename:
            return
        try:
            roots = tuple(self.protected_roots())
            if isinstance(self.source, Path):
                roots += (self.source,)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Unable to Save Attachment", str(error))
            return
        task = AttachmentExportTask(self.source, self.source_stamp, attachment, Path(filename), roots)
        self._attachment_tasks.add(task)
        self.save_attachment.setEnabled(False)
        task.signals.completed.connect(self._attachment_saved)
        QThreadPool.globalInstance().start(task)

    def _attachment_saved(self, task: "AttachmentExportTask", error: str) -> None:
        self._attachment_tasks.discard(task)
        self.save_attachment.setEnabled(bool(self.form and self.form.attachments))
        if error:
            QMessageBox.warning(self, "Unable to Save Attachment", error)


class AttachmentExportSignals(QObject):
    completed = Signal(object, str)


class AttachmentExportTask(QRunnable):
    def __init__(self, source: Path | bytes, source_stamp: tuple[int, int] | None,
                 attachment: ExtractedAttachment, destination: Path, roots: tuple[Path, ...]) -> None:
        super().__init__()
        self.source = source
        self.source_stamp = source_stamp
        self.attachment = attachment
        self.destination = destination
        self.roots = roots
        self.signals = AttachmentExportSignals()

    def run(self) -> None:
        error = ""
        try:
            if isinstance(self.source, Path):
                stat = self.source.stat()
                if (stat.st_mtime_ns, stat.st_size) != self.source_stamp:
                    raise ValueError("The source document changed. Reopen it before saving attachments.")
            data = read_attachment(self.source, self.attachment)
            if isinstance(self.source, Path):
                stat = self.source.stat()
                if (stat.st_mtime_ns, stat.st_size) != self.source_stamp:
                    raise ValueError("The source document changed while reading the attachment.")
            with atomic_export(self.destination, self.roots) as output:
                output.write_bytes(data)
        except (OSError, ValueError, RuntimeError) as exc:
            logger.warning("Unable to save embedded attachment: %s", exc)
            error = str(exc)
        self.signals.completed.emit(self, error)
