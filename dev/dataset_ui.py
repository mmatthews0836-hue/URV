"""Informational SAS dataset summary and a lazy, read-only observation table."""

import logging
from html import escape
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QFont, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFormLayout, QGroupBox, QHeaderView,
    QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit,
    QScrollArea, QSizePolicy, QSplitter, QTableView, QVBoxLayout, QWidget,
)

from dataset_summary import DatasetContext, RelatedDatasetDocument, human_size, read_dataset_contexts
from record_links import RecordAnchor
from xport_reader import XportDataset, XportFile, read_xport

logger = logging.getLogger(__name__)


def _label(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class DatasetTaskSignals(QObject):
    completed = Signal(object, object, object, str)


class DatasetTask(QRunnable):
    def __init__(self, path: Path, root: Path | None, content: bytes | None = None) -> None:
        super().__init__()
        self.path, self.root = path, root
        self.content = content
        self.signals = DatasetTaskSignals()

    def run(self) -> None:
        source = None
        contexts = ()
        error = ""
        try:
            source = read_xport(self.path, content=self.content)
            contexts = (read_dataset_contexts(source, self.root) if self.root is not None
                        else tuple(DatasetContext(warnings=("Container metadata references are not available.",))
                                   for _ in source.datasets))
        except (OSError, ValueError) as exc:
            logger.warning("Unable to preview SAS dataset: %s", exc)
            error = str(exc)
        self.signals.completed.emit(self, source, contexts, error)


class DatasetTableModel(QAbstractTableModel):
    def __init__(self, source: XportFile, dataset: XportDataset, context: DatasetContext,
                 parent: QObject) -> None:
        super().__init__(parent)
        self.source, self.dataset = source, dataset
        self.labels = context.variable_labels

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else self.dataset.maximum_records

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.dataset.variables)

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        return (Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                if index.isValid() else Qt.ItemFlag.NoItemFlags)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if (not index.isValid() or not 0 <= index.row() < self.rowCount()
                or not 0 <= index.column() < self.columnCount()):
            return None
        uncertain = index.row() >= self.dataset.minimum_records
        if role == Qt.ItemDataRole.DisplayRole:
            value = self.dataset.value(self.source.content, index.row(), index.column())
            return "." if value is None else str(value)
        if role == Qt.ItemDataRole.FontRole and uncertain:
            font = QFont()
            font.setItalic(True)
            return font
        if role == Qt.ItemDataRole.ToolTipRole and uncertain:
            return "Uncertain observation: these bytes may be XPORT padding rather than a trailing blank row."
        return None

    def headerData(self, section: int, orientation: Qt.Orientation,
                   role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if orientation == Qt.Orientation.Vertical and 0 <= section < self.rowCount():
            if role == Qt.ItemDataRole.DisplayRole:
                return "{}{}".format(section + 1, " ?" if section >= self.dataset.minimum_records else "")
            if role == Qt.ItemDataRole.ToolTipRole and section >= self.dataset.minimum_records:
                return "Possible trailing observation or XPORT padding; not a confirmed record."
        if orientation == Qt.Orientation.Horizontal and 0 <= section < self.columnCount():
            variable = self.dataset.variables[section]
            if role == Qt.ItemDataRole.DisplayRole:
                return variable.name
            if role == Qt.ItemDataRole.ToolTipRole:
                return "<qt>{}</qt>".format(escape(self.labels.get(variable.name.casefold()) or variable.label or variable.name))
        return None


class DatasetSummary(QGroupBox):
    document_requested = Signal(object, object)
    anchor_requested = Signal(object)

    def __init__(self) -> None:
        super().__init__("Dataset Summary")
        self.grid = QGridLayout(self)
        self.form_widget = QWidget()
        form = QFormLayout(self.form_widget)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.fields: dict[str, QLabel] = {}
        for title in ("Title", "Description", "Dataset Type", "File Format", "File Size",
                      "Records", "Variables", "Character Variables", "Numeric Variables", "Metadata Status"):
            field = _label()
            field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            field.setMinimumWidth(0)
            self.fields[title] = field
            form.addRow(title + ":", field)
        self.grid.addWidget(self.form_widget, 0, 0)
        self.side_widget = QWidget()
        side = QVBoxLayout(self.side_widget)
        side.addWidget(_label("Key Variables"))
        self.key_variables = QPlainTextEdit()
        self.key_variables.setReadOnly(True)
        self.key_variables.setMinimumHeight(110)
        self.key_variables.setMaximumHeight(210)
        side.addWidget(self.key_variables, 2)
        side.addWidget(_label("Related Records"))
        self.related_records = QListWidget()
        self.related_records.setMinimumHeight(55)
        self.related_records.setMaximumHeight(100)
        self.related_records.itemActivated.connect(self._activate_related)
        self.related_records.itemClicked.connect(self._activate_related)
        side.addWidget(self.related_records, 1)
        self.grid.addWidget(self.side_widget, 0, 1)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)
        self._compact = False
        self.documents: tuple[RelatedDatasetDocument, ...] = ()
        self.user_links: list[tuple[str, RecordAnchor]] = []

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        compact = self.width() < 620
        if compact != self._compact:
            self._compact = compact
            self.grid.removeWidget(self.side_widget)
            self.grid.addWidget(self.side_widget, 1 if compact else 0, 0 if compact else 1)
            self.grid.setColumnStretch(1, 0 if compact else 1)

    def clear_summary(self) -> None:
        for field in self.fields.values():
            field.clear()
        self.key_variables.clear()
        self.documents = ()
        self.set_user_links([])

    def show_dataset(self, source: XportFile, dataset: XportDataset, context: DatasetContext) -> None:
        numeric = sum(variable.numeric for variable in dataset.variables)
        records = ("{:,}".format(dataset.record_count) if dataset.record_count is not None else
                   "{:,}-{:,} (XPT padding ambiguous)".format(dataset.minimum_records, dataset.maximum_records))
        values = {
            "Title": dataset.name,
            "Description": context.metadata.label if context.metadata and context.metadata.label else "Description not available",
            "Dataset Type": context.dataset_type, "File Format": "XPT",
            "File Size": human_size(len(source.content)), "Records": records,
            "Variables": str(len(dataset.variables)), "Character Variables": str(len(dataset.variables) - numeric),
            "Numeric Variables": str(numeric), "Metadata Status": context.status,
        }
        for title, value in values.items():
            self.fields[title].setText(value)
        labels = context.variable_labels
        keys = {name.casefold(): index for index, name in enumerate(context.metadata.keys)} if context.metadata else {}
        ordered = sorted(enumerate(dataset.variables),
                         key=lambda item: (keys.get(item[1].name.casefold(), len(keys)), item[0]))
        self.key_variables.setPlainText("\n".join(
            "{} - {}".format(variable.name, labels.get(variable.name.casefold()) or variable.label)
            if labels.get(variable.name.casefold()) or variable.label else variable.name
            for _, variable in ordered[:12]))
        self.documents = context.documents
        self.set_user_links(self.user_links)

    def set_user_links(self, links: list[tuple[str, RecordAnchor]]) -> None:
        self.user_links = links
        self.related_records.clear()
        for document in self.documents:
            item = QListWidgetItem(document.title or document.path.name)
            item.setData(Qt.ItemDataRole.UserRole, document)
            self.related_records.addItem(item)
        for title, anchor in links:
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, anchor)
            self.related_records.addItem(item)
        if not self.related_records.count():
            item = QListWidgetItem("No related records available")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.related_records.addItem(item)

    def _activate_related(self, item: QListWidgetItem) -> None:
        value = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(value, RelatedDatasetDocument):
            self.document_requested.emit(value.path, value.page)
        elif isinstance(value, RecordAnchor):
            self.anchor_requested.emit(value)


class DatasetPreview(QWidget):
    document_requested = Signal(object, object)
    anchor_requested = Signal(object)
    loaded = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.source: XportFile | None = None
        self.contexts: tuple[DatasetContext, ...] = ()
        self.table_model: DatasetTableModel | None = None
        self._tasks: set[DatasetTask] = set()
        self._active_task: DatasetTask | None = None
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        controls.addWidget(_label("Dataset:"))
        self.members = QComboBox()
        self.members.currentIndexChanged.connect(self._select_dataset)
        controls.addWidget(self.members, 1)
        layout.addLayout(controls)
        self.status = _label()
        layout.addWidget(self.status)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.summary = DatasetSummary()
        self.summary.document_requested.connect(self.document_requested.emit)
        self.summary.anchor_requested.connect(self.anchor_requested.emit)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.summary)
        splitter.addWidget(scroll)
        self.table = QTableView()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setDefaultSectionSize(140)
        splitter.addWidget(self.table)
        splitter.setSizes([380, 300])
        layout.addWidget(splitter, 1)

    def clear_preview(self) -> None:
        self._active_task = None
        self.source = None
        self.contexts = ()
        self._clear_table()
        self.members.clear()
        self.summary.clear_summary()
        self.status.clear()

    def _clear_table(self) -> None:
        self.table.setModel(None)
        if self.table_model is not None:
            self.table_model.deleteLater()
        self.table_model = None

    def set_file(self, path: Path, root: Path | None, content: bytes | None = None) -> None:
        self.clear_preview()
        self.status.setText("Loading SAS dataset...")
        task = DatasetTask(path, root, content)
        self._tasks.add(task)
        self._active_task = task
        task.signals.completed.connect(self._loaded)
        QThreadPool.globalInstance().start(task)

    def _loaded(self, task: DatasetTask, source: XportFile | None,
                contexts: tuple[DatasetContext, ...], error: str) -> None:
        self._tasks.discard(task)
        if task is not self._active_task:
            return
        self._active_task = None
        if error or source is None:
            self.status.setText("Unable to preview SAS dataset: " + error)
        else:
            self.source, self.contexts = source, contexts
            self.members.addItems([dataset.name for dataset in source.datasets])
        self.loaded.emit()

    def _select_dataset(self, index: int) -> None:
        if self.source is None or not 0 <= index < len(self.source.datasets):
            return
        dataset, context = self.source.datasets[index], self.contexts[index]
        self._clear_table()
        self.table_model = DatasetTableModel(self.source, dataset, context, self)
        self.table.setModel(self.table_model)
        self.summary.show_dataset(self.source, dataset, context)
        notices = ["Text encoding: Windows-1252 (not declared by XPT); undefined bytes appear as \\xNN."]
        if dataset.record_count is None:
            notices.append("XPT does not store an observation count. Italic rows marked '?' may be padding or "
                           "trailing blank observations; they are not confirmed records.")
        notices.extend(context.warnings)
        self.status.setText("\n".join(notices))
