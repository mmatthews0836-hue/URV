"""Experimental, synchronous restoration of a compatible workspace snapshot."""

import hashlib
import json
from pathlib import Path
import sys

from PySide6.QtCore import QByteArray, QItemSelectionModel, QPoint, QSettings, QSignalBlocker, Qt
from PySide6.QtWidgets import QTreeWidgetItem

from desktop_app import (
    AUTO_SEARCH_COMMON_FOLDERS_SETTING, ApplicationLibraryPanel, LoadedApplicationState,
    UnavailableWorkspaceApplication, _REGIONAL_HIDDEN_ANCESTORS_ROLE,
)
from document_lifecycle import build_current_view
from feature_flags import read_boolean_setting
from file_security import atomic_export
from metadata_cache import _cache_path, _parser_version
from node_classification import NodeType
from node_icons import _icon_for_type
from non_ectd_folders import NonEctdFolders
from submission_model import SubmissionModel
from workspace_applications import WorkspaceApplications, read_session
from workspace_snapshot import SnapshotError, SnapshotStore, capture_workspace
from user_data_manager import UserDataManager


def _settings_fingerprint(settings: QSettings, user_data_manager: UserDataManager | None = None) -> str:
    def value(item):
        if item is None or isinstance(item, (str, bool, int, float)):
            return item
        if isinstance(item, (list, tuple)):
            return [value(element) for element in item]
        if isinstance(item, QByteArray):
            return {"bytes": bytes(item).hex()}
        if isinstance(item, QPoint):
            return {"point": [item.x(), item.y()]}
        raise SnapshotError("Unsupported snapshot settings value.")

    data = {
        key: value(settings.value(key))
        for key in settings.allKeys()
        if not key.startswith("window/") and key != "snapshot/startup_invalid"
    }
    if read_boolean_setting(settings, AUTO_SEARCH_COMMON_FOLDERS_SETTING, False):
        data["automatic_library_roots"] = [str(path) for path in ApplicationLibraryPanel._likely_scan_roots()]
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=True,
                                       separators=(",", ":"), allow_nan=False).encode("utf-8"))
    if user_data_manager is not None:
        for filename in ("notes.json", "records.json", "products.json", "applications.json", "restore_state.json"):
            path = user_data_manager.get_user_data_path() / filename
            try:
                digest.update(filename.encode("ascii"))
                digest.update(path.read_bytes())
            except OSError as error:
                raise SnapshotError("Unable to read user review data for snapshot validation.") from error
    digest.update(_parser_version().encode("ascii"))
    if not getattr(sys, "frozen", False):
        for name in ("desktop_app.py", "submission_model.py", "ectd_index.py", "ectd_v4.py",
                     "document_lifecycle.py", "hidden_records.py", "non_ectd_folders.py",
                     "workspace_applications.py", "node_classification.py", "node_icons.py",
                     "workspace_snapshot.py", "snapshot_startup.py"):
            digest.update((Path(__file__).parent / name).read_bytes())
    digest.update((Path(__file__).parent / "config" / "ectd_v4_contexts.json").read_bytes())
    return digest.hexdigest()


def _store(settings: QSettings, extra_roots: tuple[Path, ...] = ()) -> SnapshotStore:
    session = read_session(settings)
    roots = [Path(path) for path in session["paths"]] if session else []
    roots.extend(extra_roots)
    for model in WorkspaceApplications(settings).get():
        roots.append(model.folder_path)
        roots.extend(model.ectd_sources)
    from user_config import get_bridge
    bridge = get_bridge(settings)
    configured = (bridge.value("library/root_folders", []) if bridge is not None
                  else settings.value("library/root_folders", []))
    if isinstance(configured, str):
        configured = [configured]
    if not isinstance(configured, (list, tuple)) or any(not isinstance(path, str) for path in configured):
        raise SnapshotError("Invalid library root settings.")
    roots.extend(Path(path) for path in configured if path)
    if read_boolean_setting(settings, AUTO_SEARCH_COMMON_FOLDERS_SETTING, False):
        roots.extend(ApplicationLibraryPanel._likely_scan_roots())
    roots = list(NonEctdFolders(settings).export_roots(tuple(roots)))
    if not roots:
        raise SnapshotError("No protected workspace roots are available.")
    path = _cache_path(settings)
    return SnapshotStore(path.with_name("workspace-" + path.name), tuple(roots))


def load_startup_snapshot(settings: QSettings, extra_roots: tuple[Path, ...] = (),
                          user_data_manager: UserDataManager | None = None):
    snapshot = _store(settings, extra_roots).load()
    if snapshot is None:
        return None
    if not snapshot.startup_settings or snapshot.startup_settings != _settings_fingerprint(settings, user_data_manager):
        raise SnapshotError("Snapshot settings or application version changed.")
    from user_config import get_bridge
    bridge = get_bridge(settings)
    configured = (bridge.value("library/root_folders", []) if bridge is not None
                  else settings.value("library/root_folders", []))
    if isinstance(configured, str):
        configured = [configured]
    roots = {str(Path(path).expanduser().absolute()).casefold() for path in configured}
    roots.update(str(path.expanduser().absolute()).casefold() for path in extra_roots)
    if roots != {str(Path(path).expanduser().absolute()).casefold() for path in snapshot.library_roots}:
        raise SnapshotError("Snapshot library roots changed.")
    if snapshot.unrestored_paths or snapshot.unrestored_local_applications:
        raise SnapshotError("Snapshot contains unavailable workspace sources.")
    if any(state.content_scan_errors or state.unindexed_scan_errors for state in snapshot.applications.values()):
        raise SnapshotError("Snapshot contains incomplete source scans.")
    return snapshot


def save_startup_snapshot(window) -> None:
    if window._workspace_restore_error or window._unrestored_workspace_paths:
        raise SnapshotError("Workspace restoration was incomplete.")
    if not window.library_panel._scan_succeeded:
        raise SnapshotError("Application library scanning was incomplete.")
    if any(window._product_relevance_flags.values()):
        raise SnapshotError("Product relevance annotations cannot be captured.")
    snapshot = capture_workspace(window)
    if any(state.content_scan_errors or state.unindexed_scan_errors for state in snapshot.applications.values()):
        raise SnapshotError("Workspace scans were incomplete.")
    icon_names = {_icon_for_type(kind).cacheKey(): kind.name for kind in NodeType}

    def capture_icons(item, node):
        if node.container_marker == "zip-folder":
            raise SnapshotError("Expanded ZIP folders require a fresh index.")
        icon = item.icon(0)
        if not icon.isNull():
            name = icon_names.get(icon.cacheKey())
            if name is None:
                raise SnapshotError("Unsupported workspace icon.")
            snapshot.startup_icons[node.node_id] = name
        for index, child in enumerate(node.children):
            capture_icons(item.child(index), child)

    for index, node in enumerate(snapshot.roots):
        capture_icons(window.tree.topLevelItem(index), node)
    snapshot.startup_settings = _settings_fingerprint(window.settings, window.review_data.manager)
    store = _store(window.settings)
    store.path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_export(store.path, store.protected_roots) as temporary:
        SnapshotStore(temporary, store.protected_roots).save(snapshot)


def restore_startup_snapshot(window, snapshot) -> None:
    states = {
        key: LoadedApplicationState(
            model=state.model, last_sequence_number=state.last_sequence_number,
            content_scan_errors=list(state.content_scan_errors), study_catalog=state.study_catalog,
            study_error=state.study_error, unindexed_content=dict(state.unindexed_content),
            unindexed_scan_errors=list(state.unindexed_scan_errors), scan_ectd_physical=state.scan_ectd_physical,
            ectd_children=list(state.ectd_children), product_parent=state.product_parent,
            lifecycle_result=build_current_view(state.model) if snapshot.navigator_view == 1 else None,
        )
        for key, state in snapshot.applications.items()
    }
    items = {}
    pending = []
    current = None

    def add(parent, node, parent_key):
        nonlocal current
        item = QTreeWidgetItem(parent)
        item.setText(0, node.text)
        item.setToolTip(0, node.tooltip)
        item.setData(0, Qt.ItemDataRole.UserRole, node.payload)
        if node.container_marker is not None:
            item.setData(0, Qt.ItemDataRole.UserRole + 1, node.container_marker)
        elif node.pending_children:
            item.setData(0, Qt.ItemDataRole.UserRole + 1, list(node.pending_children))
        if node.regional_hidden_ancestors:
            item.setData(0, _REGIONAL_HIDDEN_ANCESTORS_ROLE, list(node.regional_hidden_ancestors))
        item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy(node.child_indicator))
        name = snapshot.startup_icons.get(node.node_id)
        if name is not None:
            try:
                item.setIcon(0, _icon_for_type(NodeType[name]))
            except KeyError as error:
                raise SnapshotError("Invalid snapshot icon.") from error
        payload = node.payload
        if isinstance(payload, UnavailableWorkspaceApplication):
            raise SnapshotError("Snapshot contains unavailable sources.")
        if isinstance(payload, SubmissionModel):
            key = window._application_key(payload)
            state = states.get(key)
            if state is None or state.model is not payload or state.tree_item is not None:
                raise SnapshotError("Invalid application tree identity.")
            if state.product_parent != parent_key:
                raise SnapshotError("Invalid application tree relationship.")
            state.tree_item = item
            parent_key = key
        items[node.node_id] = item
        pending.append((item, node))
        if node.current:
            current = item
        for child in node.children:
            add(item, child, parent_key)

    with QSignalBlocker(window.tree), QSignalBlocker(window.navigator_view_mode):
        window.navigator_view_mode.setCurrentIndex(snapshot.navigator_view)
        for node in snapshot.roots:
            add(window.tree, node, "")
        if any(state.tree_item is None for state in states.values()):
            raise SnapshotError("Snapshot application is missing from the source tree.")
        if not set(snapshot.startup_icons).issubset(items):
            raise SnapshotError("Snapshot contains an unknown icon identity.")
        window._loaded_applications = states
        window.application = states[snapshot.active_application].model if snapshot.active_application else None
        window._workspace_local_applications = set(snapshot.local_applications)
        window._unrestored_workspace_paths = list(snapshot.unrestored_paths)
        window._unrestored_local_applications = list(snapshot.unrestored_local_applications)
        for item, node in pending:
            item.setHidden(node.hidden)
            item.setExpanded(node.expanded)
            item.setSelected(node.selected)
        if current is not None:
            window.tree.setCurrentItem(current, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
    window.navigator_model.filters = snapshot.navigator_filters
    window.navigator_model.sort_column = snapshot.navigator_sort_column
    window.navigator_model.sort_order = Qt.SortOrder(snapshot.navigator_sort_order)
    with QSignalBlocker(window.navigator_tree.header()):
        window.navigator_tree.header().setSortIndicator(
            snapshot.navigator_sort_column, Qt.SortOrder(snapshot.navigator_sort_order)
        )
    window._navigator_refresh_timer.stop()
    window._refresh_navigator_projection()
    window._update_workspace_empty_state()
    window._update_lifecycle_warnings()
    window._update_refresh_action()
    window._update_history_notice()
    for state in states.values():
        window._register_tree_identities(state.model, state.tree_item)
    if current is not None:
        window._syncing_document_tree = True
        try:
            window._on_tree_current_item_changed(current, None)
        finally:
            window._syncing_document_tree = False
    elif window.application is not None:
        window.setWindowTitle("URV - {}".format(window._product_display_name(window.application)))
        window._update_status_bar()
