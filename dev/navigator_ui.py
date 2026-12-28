"""Navigator proxy model, header, delegate, and display data types.

This module does not import desktop_app. EctdWindow passes tree data and
callbacks into ProductNavigatorModel and keeps chronology and lifecycle tree
building in desktop_app.py.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape
from pathlib import Path
import time
from typing import Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import (
    QAbstractProxyModel, QEvent, QModelIndex, QObject, QPersistentModelIndex, QSize, Qt, Signal,
)
from PySide6.QtGui import QHelpEvent, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolTip,
    QTreeWidget, QTreeWidgetItem, QWidget,
)

from application_identifiers import ApplicationIdEvidence, normalize_application_id
from correspondence import LifecycleEvent
from date_display import format_display_date
from date_evidence import DateEvidence, DateStatus
from identity_keys import _identity_path_key
from navigator_display import _plain_tooltip
from privacy_logging import profile_elapsed, profile_step
from product_identity import application_display_id
from submission_model import DocumentNode, SubmissionModel, SubmissionNodeSelection, SubmissionSequence
from user_preferences import NAVIGATOR_HEADERS

_DMS_ICON_INFO_ROLE = Qt.ItemDataRole.UserRole + 103


@dataclass(frozen=True)
class UnavailableWorkspaceApplication:
    model: SubmissionModel
    error: str
    parent_key: str = ""


@dataclass(frozen=True)
class LifecycleTreeItem:
    application_path: Path
    event: LifecycleEvent
    sequence: Optional[SubmissionSequence] = None


@dataclass(frozen=True)
class NonEctdFolder:
    path: Path
    application_path: Path
    event: LifecycleEvent
    is_unindexed_group: bool = False


@dataclass(frozen=True)
class DmsHistoryEvent:
    event_title: str
    event_date: date
    date_evidence: DateEvidence
    application_id_evidence: ApplicationIdEvidence = field(default_factory=ApplicationIdEvidence)
    user_override_values: frozenset[str] = frozenset()


@dataclass(frozen=True)
class HistoryRow:
    event: LifecycleEvent | DmsHistoryEvent
    application_key: str
    application_id: str
    region: str
    sequence_number: str
    tree_index: QPersistentModelIndex
    is_sequence: bool = False


def _application_id_review_message(evidence: ApplicationIdEvidence) -> str:
    candidates = "; ".join(candidate.identifier for candidate in evidence.candidates)
    if len(evidence.candidates) > 1:
        return "Multiple application IDs found; review manually: " + candidates
    return "Application ID extraction was incomplete; review manually: " + candidates


@dataclass(frozen=True)
class HistoryFilters:
    date_mode: str = "all"
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    low_confidence: bool = False
    sn: str = ""
    title: str = ""
    title_mode: str = "contains"
    application_ids: Tuple[str, ...] = ()
    regions: Tuple[str, ...] = ()

    def active_fields(self) -> set[str]:
        fields = set()
        if self.date_mode != "all" or self.low_confidence:
            fields.add("date")
        if self.sn:
            fields.add("sn")
        if self.title:
            fields.add("title")
        if self.application_ids:
            fields.add("application_id")
        if self.regions:
            fields.add("region")
        return fields


@dataclass(frozen=True)
class NavigatorOccurrence:
    source: QPersistentModelIndex
    product: QPersistentModelIndex


class ProductNavigatorModel(QAbstractProxyModel):
    """Project record metadata and linked application children onto one tree."""

    HEADERS = NAVIGATOR_HEADERS

    def __init__(self, tree: QTreeWidget, order_key: Callable, schedule_refresh: Callable,
                 application_label: Callable[[SubmissionModel], str],
                 product_suffix: Callable[[SubmissionModel, List[HistoryRow]], str], parent: QObject,
                 application_items: Optional[Callable[[SubmissionModel], List[QTreeWidgetItem]]] = None,
                 product_appearance: Optional[Callable[[QModelIndex, QModelIndex, int], Tuple[bool, object]]] = None) -> None:
        super().__init__(parent)
        self.tree = tree
        self.order_key = order_key
        self.schedule_refresh = schedule_refresh
        self.application_label = application_label
        self.product_suffix = product_suffix
        self.application_items = application_items
        self.product_appearance = product_appearance
        self.preferred_product = QPersistentModelIndex()
        self.columns = list(self.HEADERS)
        self.sn_visible = True
        self.current_view = False
        self.filters = HistoryFilters()
        self._filtered_records: set[QPersistentModelIndex] = set()
        self.sort_column = 0
        self.sort_order = Qt.SortOrder.AscendingOrder
        self._nodes: Dict[NavigatorOccurrence, NavigatorOccurrence] = {}
        self._product_children: Dict[NavigatorOccurrence, List[QPersistentModelIndex]] = {}
        self._flattened: Dict[NavigatorOccurrence, Tuple[QPersistentModelIndex, int]] = {}
        self._containers: set[QPersistentModelIndex] = set()
        self._application_labels: Dict[QPersistentModelIndex, str] = {}
        self._product_suffixes: Dict[QPersistentModelIndex, str] = {}
        self._records: Dict[QPersistentModelIndex, HistoryRow] = {}
        self._record_displays: Dict[Tuple[QPersistentModelIndex, str, bool, bool], str] = {}
        self._roots: List[QPersistentModelIndex] = []
        self._root_rows: Dict[QPersistentModelIndex, int] = {}
        self.setSourceModel(tree.model())

    def rebuild(self, rows: List[HistoryRow], timeline: bool, group_applications: bool,
                product_ranks: Dict[str, int]) -> None:
        self.beginResetModel()
        self.current_view = group_applications
        old_nodes = self._nodes
        self._nodes = {}
        self._product_children = {}
        self._flattened = {}
        self._containers = set()
        self._application_labels = {}
        self._product_suffixes = {}
        self._records = {row.tree_index: row for row in rows if row.tree_index.isValid()}
        self._record_displays = {}
        roots = [self.tree.topLevelItem(index) for index in range(self.tree.topLevelItemCount())]
        def rank(item: QTreeWidgetItem) -> float:
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            model = payload.model if isinstance(payload, UnavailableWorkspaceApplication) else payload
            return product_ranks.get(_identity_path_key(model.folder_path), float("inf")) \
                if isinstance(model, SubmissionModel) else float("inf")
        roots.sort(key=rank)
        self._roots = [QPersistentModelIndex(self.tree.indexFromItem(item)) for item in roots]
        self._root_rows = {index: row for row, index in enumerate(self._roots)}
        today = date.today()
        filtering = timeline and bool(self.filters.active_fields())
        with profile_step("navigator filtering"):
            self._filtered_records = {
                source for source, record in self._records.items()
                if filtering and not self.matches_filters(record, today)
            }
        tree_started = time.perf_counter()
        records_by_application: Dict[str, List[QPersistentModelIndex]] = {}
        records_by_root: Dict[QPersistentModelIndex, List[QPersistentModelIndex]] = {}
        for source, record in self._records.items():
            records_by_application.setdefault(record.application_key, []).append(source)
            root = QModelIndex(source)
            while root.parent().isValid():
                root = root.parent()
            records_by_root.setdefault(QPersistentModelIndex(root), []).append(source)
        for root_index in range(self.tree.topLevelItemCount()):
            product_item = self.tree.topLevelItem(root_index)
            product = product_item.data(0, Qt.ItemDataRole.UserRole)
            if not isinstance(product, SubmissionModel):
                continue
            parent_index = QPersistentModelIndex(self.tree.indexFromItem(product_item))
            applications = (self.application_items(product) if product.workspace_product and self.application_items
                            else [product_item.child(i) for i in range(product_item.childCount())
                                  if isinstance(product_item.child(i).data(0, Qt.ItemDataRole.UserRole), SubmissionModel)])
            applications = list(dict.fromkeys(applications)) if product.workspace_product else []
            owners = [product] + [item.data(0, Qt.ItemDataRole.UserRole) for item in applications]
            sources = [source for owner in owners for source in
                       records_by_application.get(str(owner.folder_path.resolve()).casefold(), [])]
            if not product.workspace_product:
                sources = records_by_root.get(parent_index, [])
            self._product_suffixes[parent_index] = self.product_suffix(
                product, [self._records[source] for source in sources]
            )
            entries: List[QPersistentModelIndex] = []
            for i in range(product_item.childCount()):
                item = product_item.child(i)
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if product.workspace_product and isinstance(payload, SubmissionModel):
                    continue
                entries.append(QPersistentModelIndex(self.tree.indexFromItem(item)))
            for item in applications:
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                if not group_applications:
                    self._containers.add(QPersistentModelIndex(self.tree.indexFromItem(item)))
                    for j in range(item.childCount()):
                        entries.append(QPersistentModelIndex(self.tree.indexFromItem(item.child(j))))
                else:
                    source = QPersistentModelIndex(self.tree.indexFromItem(item))
                    entries.append(source)
                    self._application_labels[source] = self.application_label(payload)
            entries = list(dict.fromkeys(entries))
            if timeline:
                entry_set = set(entries)
                removed: Dict[QPersistentModelIndex, set[QPersistentModelIndex]] = {}
                for source in sources:
                    if source in entry_set or self._source_nested_in_folder(source, parent_index):
                        continue
                    entries.append(source)
                    source_parent = QPersistentModelIndex(QModelIndex(source).parent())
                    removed.setdefault(source_parent, set()).add(source)
                for source_parent, removed_children in removed.items():
                    parent_item = self.tree.itemFromIndex(QModelIndex(source_parent))
                    if parent_item is not None:
                        self._product_children[NavigatorOccurrence(source_parent, parent_index)] = [
                            child for i in range(parent_item.childCount())
                            if (child := QPersistentModelIndex(self.tree.indexFromItem(parent_item.child(i))))
                            not in removed_children
                        ]
                with profile_step("navigator filtering"):
                    entries = [entry for entry in entries if entry not in self._filtered_records]
                def key(source: QPersistentModelIndex):
                    record = self._records.get(source)
                    if record is None:
                        return None
                    field = self.columns[self.sort_column]
                    if field == "date":
                        return record.event.event_date.toordinal() if record.event.event_date else None
                    value = self._display_title(record) if field == "title" else self._record_value(record, field)
                    return value.casefold() if value else None
                with profile_step("navigator sorting"):
                    present = [entry for entry in entries if key(entry) is not None]
                    missing = [entry for entry in entries if key(entry) is None]
                    present.sort(key=key, reverse=self.sort_order == Qt.SortOrder.DescendingOrder)
                    entries = present + missing
            elif product.workspace_product:
                with profile_step("navigator sorting"):
                    entries.sort(key=lambda source: self.order_key(
                        self.tree.itemFromIndex(QModelIndex(source)),
                        (self.tree.itemFromIndex(QModelIndex(source).parent()).data(0, Qt.ItemDataRole.UserRole)
                         if QPersistentModelIndex(QModelIndex(source).parent()) in self._containers else product),
                    ))
            self._product_children[NavigatorOccurrence(parent_index, parent_index)] = entries
        for occurrence, children in self._product_children.items():
            for row, child_index in enumerate(children):
                self._flattened[NavigatorOccurrence(child_index, occurrence.product)] = (occurrence.source, row)
        profile_elapsed("navigator tree creation", tree_started)
        self.endResetModel()
        del old_nodes

    def _source_nested_in_folder(
        self, source: QPersistentModelIndex, application_index: QPersistentModelIndex,
    ) -> bool:
        """Keep content below a folder node attached to that folder in the tree."""
        parent = QPersistentModelIndex(QModelIndex(source).parent())
        while parent.isValid() and parent != application_index:
            item = self.tree.itemFromIndex(QModelIndex(parent))
            if item is not None and isinstance(
                item.data(0, Qt.ItemDataRole.UserRole), NonEctdFolder,
            ):
                return True
            parent = QPersistentModelIndex(QModelIndex(parent).parent())
        return False

    def _proxy_index(self, source: QModelIndex, row: int, column: int = 0,
                     product: Optional[QPersistentModelIndex] = None) -> QModelIndex:
        if not source.isValid():
            return QModelIndex()
        persistent = QPersistentModelIndex(source)
        occurrence = NavigatorOccurrence(persistent, product if product is not None else persistent)
        node = self._nodes.setdefault(occurrence, occurrence)
        return self.createIndex(row, column, node)

    def mapToSource(self, proxy_index: QModelIndex) -> QModelIndex:
        if not proxy_index.isValid():
            return QModelIndex()
        return QModelIndex(proxy_index.internalPointer().source)

    def productIndex(self, index: QModelIndex) -> QModelIndex:
        return QModelIndex(index.internalPointer().product) if index.isValid() else QModelIndex()

    def mapFromSource(self, source_index: QModelIndex) -> QModelIndex:
        if not source_index.isValid():
            return QModelIndex()
        source = QPersistentModelIndex(source_index)
        if source in self._root_rows:
            return self.mapFromSourceInProduct(source_index, source_index)
        candidates = [self.preferred_product] + self._roots
        for product in dict.fromkeys(candidates):
            if product.isValid():
                index = self.mapFromSourceInProduct(source_index, QModelIndex(product))
                if index.isValid():
                    return index
        return QModelIndex()

    def mapFromSourceInProduct(self, source_index: QModelIndex, product_index: QModelIndex) -> QModelIndex:
        if not source_index.isValid():
            return QModelIndex()
        persistent = QPersistentModelIndex(source_index)
        product = QPersistentModelIndex(product_index)
        if product not in self._root_rows:
            return QModelIndex()
        if persistent in self._containers:
            return QModelIndex()
        ancestor = source_index
        belongs = False
        while ancestor.isValid():
            candidate = QPersistentModelIndex(ancestor)
            if candidate in self._filtered_records:
                return QModelIndex()
            if candidate == product:
                belongs = True
                break
            projected_parent = self._flattened.get(NavigatorOccurrence(candidate, product))
            ancestor = QModelIndex(projected_parent[0]) if projected_parent is not None else ancestor.parent()
        if not belongs:
            return QModelIndex()
        entry = self._flattened.get(NavigatorOccurrence(persistent, product))
        if entry is None and QPersistentModelIndex(source_index.parent()) in self._containers:
            return QModelIndex()
        row = (self._root_rows[persistent] if persistent == product
               else entry[1] if entry is not None else source_index.row())
        return self._proxy_index(source_index, row, product=product)

    def index(self, row: int, column: int, parent: QModelIndex = QModelIndex()) -> QModelIndex:
        if row < 0 or not 0 <= column < len(self.HEADERS) or (parent.isValid() and parent.column() != 0):
            return QModelIndex()
        if not parent.isValid():
            return self._proxy_index(QModelIndex(self._roots[row]), row, column) if row < len(self._roots) else QModelIndex()
        source_parent = self.mapToSource(parent)
        product = parent.internalPointer().product
        children = self._product_children.get(NavigatorOccurrence(QPersistentModelIndex(source_parent), product))
        if children is not None:
            return self._proxy_index(QModelIndex(children[row]), row, column, product) if row < len(children) else QModelIndex()
        return self._proxy_index(self.sourceModel().index(row, 0, source_parent), row, column, product)

    def parent(self, index: QModelIndex) -> QModelIndex:
        if not index.isValid():
            return QModelIndex()
        source = self.mapToSource(index)
        product = index.internalPointer().product
        if QPersistentModelIndex(source) == product:
            return QModelIndex()
        entry = self._flattened.get(NavigatorOccurrence(QPersistentModelIndex(source), product))
        source_parent = QModelIndex(entry[0]) if entry is not None else source.parent()
        return self.mapFromSourceInProduct(source_parent, QModelIndex(product))

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid() and parent.column() != 0:
            return 0
        if not parent.isValid():
            return len(self._roots)
        source_parent = self.mapToSource(parent)
        children = self._product_children.get(NavigatorOccurrence(
            QPersistentModelIndex(source_parent), parent.internalPointer().product))
        return len(children) if children is not None else self.sourceModel().rowCount(source_parent)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self.HEADERS)

    def hasChildren(self, parent: QModelIndex = QModelIndex()) -> bool:
        if parent.isValid() and parent.column() != 0:
            return False
        if not parent.isValid():
            return bool(self._roots)
        source_parent = self.mapToSource(parent)
        if NavigatorOccurrence(QPersistentModelIndex(source_parent), parent.internalPointer().product) in self._product_children:
            return self.rowCount(parent) > 0
        return self.sourceModel().hasChildren(source_parent)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        source = self.mapToSource(index)
        if self.product_appearance is not None and role in (
            Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole.FontRole,
        ):
            present, appearance = self.product_appearance(self.productIndex(index), source, role)
            if present:
                return appearance
        record = self._records.get(QPersistentModelIndex(source))
        field = self.columns[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            if record is not None:
                display_key = (QPersistentModelIndex(source), field, self.sn_visible, self.current_view)
                if display_key in self._record_displays:
                    return self._record_displays[display_key]
                if field == "date":
                    value = (format_display_date(record.event.event_date) + (
                        " \u26a0" if record.event.date_evidence.date_status == DateStatus.NEEDS_VERIFICATION else ""
                    )) if record.event.event_date is not None else ""
                elif field == "title":
                    value = self._display_file_name(source, self._display_title(record))
                elif field == "application_id" and "application_id" not in record.event.user_override_values and record.event.application_id_evidence.needs_review:
                    value = "\u26a0"
                else:
                    value = self._record_value(record, field)
                self._record_displays[display_key] = value
                return value
            if index.column() == 0:
                label = self._application_labels.get(QPersistentModelIndex(source))
                if label is not None:
                    return label
                label = self.sourceModel().data(source, role)
                return self._display_file_name(
                    source, str(label or "") + self._product_suffixes.get(QPersistentModelIndex(source), "")
                )
            return ""
        if role == Qt.ItemDataRole.ToolTipRole and field == "date" and record is not None:
            if record.event.date_evidence.date_status == DateStatus.NEEDS_VERIFICATION:
                return "Date confidence is low. Please verify manually."
        if (role == Qt.ItemDataRole.ToolTipRole and field == "application_id" and record is not None
                and "application_id" not in record.event.user_override_values
                and record.event.application_id_evidence.needs_review):
            return _application_id_review_message(record.event.application_id_evidence)
        if role in (Qt.ItemDataRole.DecorationRole, _DMS_ICON_INFO_ROLE) and (
            (record is not None and field != "title") or (record is None and index.column() != 0)
        ):
            return None
        value = self.sourceModel().data(source, role)
        if (role == Qt.ItemDataRole.ToolTipRole
                and QPersistentModelIndex(source.parent()) in self._containers):
            owner = self.tree.itemFromIndex(source.parent())
            application = owner.data(0, Qt.ItemDataRole.UserRole) if owner is not None else None
            if isinstance(application, SubmissionModel):
                number = application_display_id(application)
                details = "eCTD application source: {}".format(application.folder_path)
                if number:
                    details += "\nApplication ID: " + number
                if isinstance(value, str) and value.startswith("<qt>") and value.endswith("</qt>"):
                    return value[:-5] + "<br>" + escape(details).replace("\n", "<br>") + "</qt>"
                return _plain_tooltip((str(value) + "\n" if value else "") + details)
        return value

    def _display_file_name(self, source: QModelIndex, title: str) -> str:
        if not self.current_view:
            return title
        payload = self.sourceModel().data(source, Qt.ItemDataRole.UserRole)
        if isinstance(payload, SubmissionNodeSelection) and isinstance(payload.node, DocumentNode):
            sequence = payload.sequence_number
        elif isinstance(payload, (LifecycleTreeItem, NonEctdFolder)) and not payload.event.is_folder:
            sequence = (payload.sequence.number
                        if isinstance(payload, LifecycleTreeItem) and payload.sequence is not None
                        else payload.event.associated_sequence)
        else:
            return title
        if not sequence or not sequence.isdecimal():
            return title
        suffix = " (SN {})".format(sequence)
        return title if title.endswith(suffix) else title + suffix

    def flags(self, index: QModelIndex):
        return self.sourceModel().flags(self.mapToSource(index))

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.HEADERS):
            field = self.columns[section]
            return self.HEADERS[field] + (" *" if field in self.filters.active_fields() else "")
        return None

    @staticmethod
    def _record_value(record: HistoryRow, field: str) -> str:
        return {
            "sn": record.sequence_number,
            "title": record.event.event_title,
            "application_id": record.application_id,
            "region": record.region,
        }[field]

    @staticmethod
    def _sequence_title_without_number(record: HistoryRow) -> str:
        title = record.event.event_title
        number = record.sequence_number
        if record.is_sequence and number and (title == number or (
            title.startswith(number) and title[len(number):len(number) + 1].isspace()
        )):
            return title[len(number):].lstrip()
        return title

    def _display_title(self, record: HistoryRow) -> str:
        title = self._sequence_title_without_number(record)
        if record.is_sequence and record.sequence_number and not self.sn_visible:
            if title != record.event.event_title:
                return record.event.event_title
            return "{} {}".format(record.sequence_number, title).rstrip()
        return title

    def matches_filters(self, record: HistoryRow, today: date) -> bool:
        filters = self.filters
        value = record.event.event_date
        if filters.date_mode != "all":
            if value is None:
                return False
            if filters.date_mode == "exact" and value != filters.date_from:
                return False
            if filters.date_mode == "range" and (
                (filters.date_from is not None and value < filters.date_from)
                or (filters.date_to is not None and value > filters.date_to)
            ):
                return False
            if filters.date_mode == "last30" and not today - timedelta(days=30) <= value <= today:
                return False
            if filters.date_mode == "lastyear" and not today - timedelta(days=365) <= value <= today:
                return False
        if filters.low_confidence and record.event.date_evidence.date_status != DateStatus.NEEDS_VERIFICATION:
            return False
        if filters.sn and filters.sn.casefold() not in record.sequence_number.casefold():
            return False
        if filters.title:
            title, query = self._sequence_title_without_number(record).casefold(), filters.title.casefold()
            if filters.title_mode == "contains" and query not in title:
                return False
            if filters.title_mode == "starts" and not title.startswith(query):
                return False
            if filters.title_mode == "exact" and title != query:
                return False
        if filters.application_ids:
            values = {value.strip().casefold() for value in record.application_id.split(";")}
            queries = set()
            for value in filters.application_ids:
                try:
                    queries.add(normalize_application_id(value).casefold())
                except ValueError:
                    queries.add(value.strip().casefold())
            numbers = {value.rsplit(" ", 1)[-1] for value in values}
            if not values.intersection(queries) and not numbers.intersection(
                    query for query in queries if query.isdigit()):
                return False
        if filters.regions and record.region.casefold() not in {value.casefold() for value in filters.regions}:
            return False
        return True

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        if 0 <= column < len(self.HEADERS):
            self.sort_column, self.sort_order = column, order
            self.schedule_refresh()


class NavigatorItemDelegate(QStyledItemDelegate):
    def initStyleOption(self, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        size = option.decorationSize.height()
        super().initStyleOption(option, index)
        if index.data(_DMS_ICON_INFO_ROLE) is not None:
            if size <= 0:
                size = 16
            option.decorationSize = QSize(2 * size + max(1, round(size / 8)), size)

    def helpEvent(
        self, event: QHelpEvent, view: QAbstractItemView,
        option: QStyleOptionViewItem, index: QModelIndex,
    ) -> bool:
        info = index.data(_DMS_ICON_INFO_ROLE)
        if event.type() == QEvent.Type.ToolTip and isinstance(info, tuple) and len(info) == 3:
            styled = QStyleOptionViewItem(option)
            self.initStyleOption(styled, index)
            decoration = view.style().subElementRect(
                QStyle.SubElement.SE_ItemViewItemDecoration, styled, view,
            )
            if decoration.contains(event.pos()):
                offset = event.pos().x() - decoration.left()
                size = styled.decorationSize.height()
                gap = max(1, round(size / 8))
                if offset < size:
                    text = "DMS: {}\nRepository: {}".format(info[0], info[1])
                elif offset >= size + gap:
                    text = "Format: {}".format(info[2])
                else:
                    return super().helpEvent(event, view, option, index)
                QToolTip.showText(event.globalPos(), _plain_tooltip(text), view)
                return True
        return super().helpEvent(event, view, option, index)


class NavigatorHeader(QHeaderView):
    interactionFinished = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.interacting = False

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.interacting = True
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        self.interacting = False
        self.interactionFinished.emit()
