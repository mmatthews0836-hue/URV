"""Standalone persistence for loaded workspace snapshots.

Snapshots are local, unencrypted metadata. Experimental startup restoration does
not validate their contents against sources.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, field, fields, is_dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
import hashlib
import hmac
import json
from pathlib import Path, PureWindowsPath
import sqlite3
import types
from typing import Union, get_args, get_origin, get_type_hints

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTreeWidgetItem

from application_identifiers import ApplicationIdCandidate, ApplicationIdConfidence, ApplicationIdEvidence
from container_records import ContainedRecord
from content_sources import ContentSource, DiskFileSource, EmailAttachmentSource, EStarAttachmentSource, ZipEntrySource, ZipFolderSource
from correspondence import RegulatorySummaryRecord
from desktop_app import (
    EctdWindow, EStarAttachmentSelection, EStarFormSelection, HistoryFilters, LifecycleTreeItem,
    NonEctdFolder, StudySelection, UnavailableWorkspaceApplication, _REGIONAL_HIDDEN_ANCESTORS_ROLE,
)
from document_lifecycle import CurrentSection, LifecycleRecord, LifecycleResult
from estar import EStarAttachment, EStarInfo
from file_security import export_destination, local_path
from hidden_records import HiddenRecord
from non_ectd_folders import ContentFolder
from study_tagging import Study, StudyCatalog, StudyDocument, StudyMetadata, StudyRevision, StudyTag, StfReference
from submission_model import (
    DocumentNode, NodeMetadata, SectionNode, SubmissionApplicationMetadata, SubmissionContact,
    SubmissionMetadata, SubmissionModel, SubmissionNodeSelection, SubmissionSequence,
)


SCHEMA_VERSION = 2
MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024
MAX_OBJECTS = 1_000_000
MAX_DEPTH = 256


class SnapshotError(ValueError):
    """Snapshot data is unsupported, incomplete, or invalid."""


class SnapshotStorageError(OSError):
    """Snapshot storage could not be accessed."""


@dataclass
class SnapshotApplication:
    model: SubmissionModel
    product_parent: str
    ectd_children: list[str]
    folders: list[ContentFolder]
    linked_files: list[Path]
    unindexed_content: dict[Path, tuple[Path, ...]]
    unindexed_scan_errors: list[str]
    content_scan_errors: list[str]
    scan_ectd_physical: bool
    last_sequence_number: str | None
    study_catalog: StudyCatalog | None
    study_error: str


@dataclass
class SnapshotTreeNode:
    node_id: str
    payload: object
    text: str
    tooltip: str
    hidden: bool
    expanded: bool
    selected: bool
    current: bool
    child_indicator: int
    container_marker: str | None
    pending_children: list[ContainedRecord]
    regional_hidden_ancestors: list[str]
    children: list[SnapshotTreeNode]


@dataclass
class WorkspaceSnapshot:
    created_at: str
    capture_scope: str
    applications: dict[str, SnapshotApplication]
    roots: list[SnapshotTreeNode]
    library_applications: dict[str, SubmissionModel]
    library_roots: list[str]
    hidden_records: list[HiddenRecord]
    local_applications: list[str]
    unrestored_paths: list[str]
    unrestored_local_applications: list[dict[str, str]]
    navigator_view: int
    navigator_filters: HistoryFilters
    navigator_sort_column: int
    navigator_sort_order: int
    startup_settings: str = ""
    startup_icons: dict[str, str] = field(default_factory=dict)
    active_application: str = ""


_CLASSES = (
    SnapshotApplication, SnapshotTreeNode, WorkspaceSnapshot,
    ApplicationIdCandidate, ApplicationIdEvidence, ContainedRecord,
    DiskFileSource, EmailAttachmentSource, EStarAttachmentSource, ZipEntrySource, ZipFolderSource,
    RegulatorySummaryRecord, EStarAttachmentSelection, EStarFormSelection, HistoryFilters,
    LifecycleTreeItem, NonEctdFolder, StudySelection, UnavailableWorkspaceApplication,
    CurrentSection, LifecycleRecord, LifecycleResult, EStarAttachment, EStarInfo,
    HiddenRecord, ContentFolder, Study, StudyCatalog, StudyDocument, StudyMetadata,
    StudyRevision, StudyTag, StfReference, DocumentNode, NodeMetadata, SectionNode,
    SubmissionApplicationMetadata, SubmissionContact, SubmissionMetadata, SubmissionModel,
    SubmissionNodeSelection, SubmissionSequence,
)
_TYPES = {cls.__name__: cls for cls in _CLASSES}
_PAYLOAD_TYPES = (
    SubmissionModel, SubmissionSequence, SubmissionNodeSelection, LifecycleTreeItem,
    NonEctdFolder, EStarFormSelection, EStarAttachmentSelection, ContainedRecord,
    ContentSource, StudySelection, UnavailableWorkspaceApplication,
)
_MARKERS = frozenset({"zip", "zip-folder", "nested-email"})


def capture_workspace(window: EctdWindow) -> WorkspaceSnapshot:
    """Capture a loaded window on the GUI thread without changing its loading path."""
    applications = {}
    for key, state in window._loaded_applications.items():
        if state.study_task is not None:
            raise SnapshotError("Cannot capture a workspace while study loading is in progress.")
        applications[key] = SnapshotApplication(
            state.model, state.product_parent, list(state.ectd_children),
            window.non_ectd_folders.get(state.model.folder_path),
            window.non_ectd_folders.files(state.model.folder_path),
            dict(state.unindexed_content), list(state.unindexed_scan_errors),
            list(state.content_scan_errors), state.scan_ectd_physical,
            state.last_sequence_number, state.study_catalog, state.study_error,
        )

    def capture_item(item: QTreeWidgetItem, node_id: str, depth: int) -> SnapshotTreeNode:
        if depth > MAX_DEPTH:
            raise SnapshotError("Workspace tree exceeds the supported nesting depth.")
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if payload is not None and not isinstance(payload, _PAYLOAD_TYPES):
            raise SnapshotError("Unsupported workspace tree payload: {}.".format(type(payload).__name__))
        auxiliary = item.data(0, Qt.ItemDataRole.UserRole + 1)
        marker = None
        pending: list[ContainedRecord] = []
        if isinstance(auxiliary, str):
            if auxiliary not in _MARKERS:
                raise SnapshotError("Cannot capture a container while it is being populated.")
            marker = auxiliary
        elif isinstance(auxiliary, (list, tuple)):
            if any(not isinstance(value, ContainedRecord) for value in auxiliary):
                raise SnapshotError("Invalid pending contained records.")
            pending = list(auxiliary)
        elif auxiliary is not None:
            raise SnapshotError("Unsupported workspace tree state.")
        ancestors = item.data(0, _REGIONAL_HIDDEN_ANCESTORS_ROLE) or []
        if not isinstance(ancestors, (list, tuple)) or any(not isinstance(value, str) for value in ancestors):
            raise SnapshotError("Invalid regional hidden ancestor state.")
        return SnapshotTreeNode(
            node_id, payload, item.text(0), item.toolTip(0), item.isHidden(),
            item.isExpanded(), item.isSelected(), item is window.tree.currentItem(),
            item.childIndicatorPolicy().value, marker, pending, list(ancestors),
            [capture_item(item.child(index), "{}.{}".format(node_id, index), depth + 1)
             for index in range(item.childCount())],
        )

    snapshot = WorkspaceSnapshot(
        datetime.now(timezone.utc).isoformat(), "loaded_current_view",
        applications,
        [capture_item(window.tree.topLevelItem(index), str(index), 0)
         for index in range(window.tree.topLevelItemCount())],
        dict(window.library_panel._applications),
        [str(path) for path in window.library_panel._root_paths],
        list(window.hidden_records.records), sorted(window._workspace_local_applications),
        list(window._unrestored_workspace_paths), list(window._unrestored_local_applications),
        window.navigator_view_mode.currentIndex(), window.navigator_model.filters,
        window.navigator_model.sort_column, window.navigator_model.sort_order.value,
        active_application=(window._application_key(window.application) if window.application is not None else ""),
    )
    _validate_workspace(snapshot)
    return snapshot


def _validate_workspace(snapshot: WorkspaceSnapshot) -> None:
    if snapshot.capture_scope != "loaded_current_view":
        raise SnapshotError("Unsupported snapshot capture scope.")
    try:
        captured_at = datetime.fromisoformat(snapshot.created_at)
    except ValueError as error:
        raise SnapshotError("Invalid snapshot creation time.") from error
    if captured_at.tzinfo is None:
        raise SnapshotError("Snapshot creation time must include a timezone.")
    if snapshot.navigator_view not in (0, 1, 2):
        raise SnapshotError("Invalid navigator view.")
    if snapshot.active_application and snapshot.active_application not in snapshot.applications:
        raise SnapshotError("Invalid active application.")
    if not 0 <= snapshot.navigator_sort_column < 5 or snapshot.navigator_sort_order not in (0, 1):
        raise SnapshotError("Invalid navigator sorting.")
    for key, application in snapshot.applications.items():
        if not key:
            raise SnapshotError("Invalid application identity.")
        if application.product_parent and application.product_parent not in snapshot.applications:
            raise SnapshotError("Missing product parent.")
        if len(set(application.ectd_children)) != len(application.ectd_children):
            raise SnapshotError("Duplicate product/application relationship.")
        for child in application.ectd_children:
            if child == key:
                raise SnapshotError("Cyclic product/application relationship.")
            if (child not in snapshot.applications or not application.model.workspace_product
                    or snapshot.applications[child].model.workspace_product
                    or snapshot.applications[child].model.folder_path not in application.model.ectd_sources):
                raise SnapshotError("Invalid product/application relationship.")
        if application.product_parent:
            parent = snapshot.applications[application.product_parent]
            if key not in parent.ectd_children:
                raise SnapshotError("Missing product/application relationship.")
        visited = {key}
        parent_key = application.product_parent
        while parent_key:
            if parent_key not in snapshot.applications:
                raise SnapshotError("Missing product parent.")
            if parent_key in visited:
                raise SnapshotError("Cyclic product/application relationship.")
            visited.add(parent_key)
            parent_key = snapshot.applications[parent_key].product_parent
    seen = set()
    current = 0
    pending = list(snapshot.roots)
    while pending:
        node = pending.pop()
        if not node.node_id or node.node_id in seen:
            raise SnapshotError("Invalid or duplicate tree node identity.")
        seen.add(node.node_id)
        current += int(node.current)
        if node.payload is not None and not isinstance(node.payload, _PAYLOAD_TYPES):
            raise SnapshotError("Invalid tree payload.")
        if node.container_marker is not None and node.container_marker not in _MARKERS:
            raise SnapshotError("Invalid container marker.")
        if node.child_indicator not in (0, 1, 2):
            raise SnapshotError("Invalid child indicator.")
        pending.extend(node.children)
    if current > 1:
        raise SnapshotError("Multiple current navigator nodes.")


def _matches_type(value: object, expected: object) -> bool:
    if expected is object:
        return True
    origin = get_origin(expected)
    args = get_args(expected)
    if origin in (Union, types.UnionType):
        return any(_matches_type(value, part) for part in args)
    if origin is list:
        return isinstance(value, list) and all(_matches_type(item, args[0]) for item in value)
    if origin is dict:
        return isinstance(value, dict) and all(
            _matches_type(key, args[0]) and _matches_type(item, args[1])
            for key, item in value.items()
        )
    if origin is tuple:
        if not isinstance(value, tuple):
            return False
        if len(args) == 2 and args[1] is Ellipsis:
            return all(_matches_type(item, args[0]) for item in value)
        return len(value) == len(args) and all(_matches_type(item, part) for item, part in zip(value, args))
    if expected is type(None):
        return value is None
    if expected in (str, bool, int):
        return type(value) is expected
    if isinstance(expected, type):
        return isinstance(value, expected)
    raise SnapshotError("Unsupported snapshot field type.")


@lru_cache(maxsize=None)
def _field_types(cls: type) -> dict:
    return get_type_hints(cls, localns={"ContentSource": ContentSource})


def _check_fields(value: object) -> None:
    hints = _field_types(type(value))
    for entry in fields(value):
        if entry.name not in hints or not _matches_type(getattr(value, entry.name), hints[entry.name]):
            raise SnapshotError("Invalid {}.{}.".format(type(value).__name__, entry.name))


class _Encoder:
    def __init__(self) -> None:
        self.objects: list[dict] = []
        self.identities: dict[int, int] = {}
        self.active: set[int] = set()

    def encode(self, value: object, depth: int = 0):
        if depth > MAX_DEPTH:
            raise SnapshotError("Snapshot exceeds the supported nesting depth.")
        if value is None or type(value) in (str, bool, int):
            return value
        if isinstance(value, ApplicationIdConfidence):
            return {"enum": value.value}
        if isinstance(value, Path):
            _validate_path(value)
            return {"path": str(value)}
        if type(value) is date:
            return {"date": value.isoformat()}
        if isinstance(value, list):
            return [self.encode(item, depth + 1) for item in value]
        if isinstance(value, tuple):
            return {"tuple": [self.encode(item, depth + 1) for item in value]}
        if isinstance(value, dict):
            return {"dict": [[self.encode(key, depth + 1), self.encode(item, depth + 1)]
                             for key, item in value.items()]}
        if is_dataclass(value) and type(value) in _CLASSES:
            identity = id(value)
            if identity in self.identities:
                if identity in self.active:
                    raise SnapshotError("Cyclic snapshot object graph.")
                return {"ref": self.identities[identity]}
            if len(self.objects) >= MAX_OBJECTS:
                raise SnapshotError("Snapshot contains too many objects.")
            index = len(self.objects)
            self.identities[identity] = index
            self.objects.append({})
            self.active.add(identity)
            try:
                _check_fields(value)
                self.objects[index] = {
                    "type": type(value).__name__,
                    "fields": {entry.name: self.encode(getattr(value, entry.name), depth + 1)
                               for entry in fields(value)},
                }
            finally:
                self.active.remove(identity)
            return {"ref": index}
        raise SnapshotError("Unsupported snapshot value: {}.".format(type(value).__name__))


class _Decoder:
    def __init__(self, objects: list) -> None:
        self.objects = objects
        self.decoded: dict[int, object] = {}
        self.active: set[int] = set()

    def decode(self, value: object, depth: int = 0):
        if depth > MAX_DEPTH:
            raise SnapshotError("Snapshot exceeds the supported nesting depth.")
        if value is None or type(value) in (str, bool, int):
            return value
        if isinstance(value, list):
            return [self.decode(item, depth + 1) for item in value]
        if not isinstance(value, dict) or len(value) != 1:
            raise SnapshotError("Invalid snapshot value.")
        tag, content = next(iter(value.items()))
        if tag == "path" and isinstance(content, str):
            path = Path(content)
            _validate_path(path)
            return path
        if tag == "date" and isinstance(content, str):
            try:
                return date.fromisoformat(content)
            except ValueError as error:
                raise SnapshotError("Invalid snapshot date.") from error
        if tag == "enum" and isinstance(content, str):
            try:
                return ApplicationIdConfidence(content)
            except ValueError as error:
                raise SnapshotError("Invalid application ID confidence.") from error
        if tag == "tuple" and isinstance(content, list):
            return tuple(self.decode(item, depth + 1) for item in content)
        if tag == "dict" and isinstance(content, list):
            result = {}
            for pair in content:
                if not isinstance(pair, list) or len(pair) != 2:
                    raise SnapshotError("Invalid snapshot dictionary.")
                key = self.decode(pair[0], depth + 1)
                try:
                    if key in result:
                        raise SnapshotError("Duplicate snapshot dictionary key.")
                    result[key] = self.decode(pair[1], depth + 1)
                except TypeError as error:
                    raise SnapshotError("Invalid snapshot dictionary key.") from error
            return result
        if tag == "ref" and type(content) is int and 0 <= content < len(self.objects):
            if content in self.decoded:
                return self.decoded[content]
            if content in self.active:
                raise SnapshotError("Cyclic snapshot object graph.")
            entry = self.objects[content]
            if not isinstance(entry, dict) or set(entry) != {"type", "fields"}:
                raise SnapshotError("Invalid snapshot object.")
            name, values = entry["type"], entry["fields"]
            if not isinstance(name, str) or name not in _TYPES or not isinstance(values, dict):
                raise SnapshotError("Unsupported snapshot object type.")
            cls = _TYPES[name]
            if set(values) != {field.name for field in fields(cls)}:
                raise SnapshotError("Invalid snapshot object fields.")
            self.active.add(content)
            try:
                result = cls(**{name: self.decode(item, depth + 1) for name, item in values.items()})
                _check_fields(result)
                self.decoded[content] = result
                return result
            finally:
                self.active.remove(content)
        raise SnapshotError("Invalid snapshot tag.")


def serialize_snapshot(snapshot: WorkspaceSnapshot) -> bytes:
    if not isinstance(snapshot, WorkspaceSnapshot):
        raise SnapshotError("Invalid snapshot root.")
    encoder = _Encoder()
    root = encoder.encode(snapshot)
    _validate_workspace(snapshot)
    payload = json.dumps(
        {"version": SCHEMA_VERSION, "root": root, "objects": encoder.objects},
        ensure_ascii=True, separators=(",", ":"), sort_keys=True,
    ).encode("utf-8")
    if len(payload) > MAX_SNAPSHOT_BYTES:
        raise SnapshotError("Snapshot exceeds the supported size.")
    return payload


def _validate_path(path: Path) -> None:
    value = str(path)
    windows = PureWindowsPath(value)
    if (not path.is_absolute() or "\0" in value or ".." in path.parts
            or value.startswith(("\\\\", "//")) or windows.drive.startswith("\\\\")):
        raise SnapshotError("Snapshot contains an unsafe path.")


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise SnapshotError("Duplicate snapshot JSON key.")
        result[key] = value
    return result


def deserialize_snapshot(payload: bytes) -> WorkspaceSnapshot:
    if not isinstance(payload, bytes) or len(payload) > MAX_SNAPSHOT_BYTES:
        raise SnapshotError("Invalid snapshot size.")
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise SnapshotError("Invalid snapshot JSON.") from error
    if not isinstance(data, dict) or set(data) != {"version", "root", "objects"}:
        raise SnapshotError("Invalid snapshot envelope.")
    if type(data["version"]) is not int or data["version"] != SCHEMA_VERSION:
        raise SnapshotError("Unsupported snapshot version.")
    objects = data["objects"]
    if not isinstance(objects, list) or len(objects) > MAX_OBJECTS:
        raise SnapshotError("Invalid snapshot object table.")
    decoder = _Decoder(objects)
    result = decoder.decode(data["root"])
    if not isinstance(result, WorkspaceSnapshot) or len(decoder.decoded) != len(objects):
        raise SnapshotError("Invalid snapshot root or unreferenced objects.")
    _validate_workspace(result)
    return result


class SnapshotStore:
    """Store one snapshot atomically; callers must supply all protected source roots."""

    def __init__(self, path: Path, protected_roots: tuple[Path, ...]) -> None:
        if not protected_roots:
            raise ValueError("Protected source roots are required.")
        self.path = export_destination(path, protected_roots)
        self.protected_roots = tuple(local_path(root) for root in protected_roots)

    def save(self, snapshot: WorkspaceSnapshot) -> None:
        payload = serialize_snapshot(snapshot)
        digest = hashlib.sha256(payload).hexdigest()
        roots = list(self.protected_roots)
        for state in snapshot.applications.values():
            roots.append(state.model.folder_path)
            roots.extend(state.model.ectd_sources)
            roots.extend(folder.path for folder in state.folders)
            roots.extend(state.linked_files)
            roots.extend(state.unindexed_content)
        roots.extend(model.folder_path for model in snapshot.library_applications.values())
        roots.extend(Path(root) for root in snapshot.library_roots)
        roots.extend(Path(root) for root in snapshot.unrestored_paths)
        target = export_destination(self.path, roots)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target = export_destination(target, roots)
            with closing(sqlite3.connect(str(target), timeout=1)) as connection:
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS workspace_snapshot "
                        "(id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, "
                        "digest TEXT NOT NULL, payload BLOB NOT NULL)"
                    )
                    existing = connection.execute(
                        "SELECT version FROM workspace_snapshot WHERE id=1"
                    ).fetchone()
                    if existing is not None and existing[0] != SCHEMA_VERSION:
                        raise SnapshotError("Unsupported snapshot version.")
                    connection.execute(
                        "INSERT OR REPLACE INTO workspace_snapshot VALUES (1, ?, ?, ?)",
                        (SCHEMA_VERSION, digest, payload),
                    )
        except (OSError, sqlite3.Error) as error:
            raise SnapshotStorageError("Unable to save workspace snapshot.") from error

    def load(self) -> WorkspaceSnapshot | None:
        target = export_destination(self.path, self.protected_roots)
        if not target.exists():
            return None
        try:
            with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True, timeout=1)) as connection:
                row = connection.execute(
                    "SELECT version, digest, CASE WHEN length(payload) <= ? THEN payload ELSE NULL END "
                    "FROM workspace_snapshot WHERE id=1", (MAX_SNAPSHOT_BYTES,),
                ).fetchone()
        except (OSError, sqlite3.Error) as error:
            raise SnapshotStorageError("Unable to read workspace snapshot.") from error
        if row is None:
            raise SnapshotError("Snapshot database contains no snapshot.")
        version, digest, payload = row
        if type(version) is not int or version != SCHEMA_VERSION:
            raise SnapshotError("Unsupported snapshot version.")
        if (not isinstance(digest, str) or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest)
                or not isinstance(payload, bytes)):
            raise SnapshotError("Invalid snapshot data.")
        if not hmac.compare_digest(digest, hashlib.sha256(payload).hexdigest()):
            raise SnapshotError("Snapshot integrity check failed.")
        return deserialize_snapshot(payload)
