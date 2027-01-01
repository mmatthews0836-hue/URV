"""Editable, non-secret DMS connection profiles."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Callable, Mapping
from uuid import uuid4

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTabWidget,
    QVBoxLayout, QWidget,
)

from dms_sessions import DmsSessions
from dms_connector import ConnectionConfig
from universal_dms_connector import _reject_json_constant, _unique_json_pairs, validate_profile
from user_config import get_bridge
from workspace_applications import _save_settings


_KEY = "dms_connections/profiles"


def _validate_connection_profile(profile: Mapping[str, object]) -> dict[str, object]:
    if not isinstance(profile, dict):
        raise ValueError("A saved connection profile must be an object.")
    validated = validate_profile(profile)
    ConnectionConfig(
        validated["profile_id"], validated["source_system"], validated["repository_id"],
        validated["connection"]["base_url"], allow_mock_http=True,
    )
    return validated


@dataclass(frozen=True)
class SavedDmsConnection:
    name: str
    profile: dict[str, object]


def new_dms_profile() -> dict[str, object]:
    """A bounded generic REST example, not an endpoint approval."""
    identifier = "user-" + uuid4().hex
    return {
        "schema_version": "1.0", "profile_id": identifier, "source_system": "generic",
        "repository_id": "repository",
        "connection": {
            "base_url": "https://example.invalid", "timeouts": {
                "connect_seconds": 5, "read_seconds": 20, "total_seconds": 60,
            },
            "limits": {
                "response_bytes": 1048576, "download_bytes": 536870912,
                "pages": 100, "records": 10000, "workflow_requests": 30,
            },
            "request_headers": {"Accept": "application/json"},
        },
        "authentication": {
            "mode": "api_key", "credential_slot": "dms.api_key",
            "send_as": {"name": "X-API-Key", "prefix": ""},
        },
        "capabilities": {
            "discovery": True, "metadata_search": True, "full_text_search": False,
            "result_kind": "document", "pagination": True, "version_history": False,
            "document_download": True, "exact_version_retrieval": False, "filters": [],
        },
        "operations": {
            "search": {
                "request": {
                    "role": "search", "method": "GET", "path": "/documents",
                    "query": {"q": {"$ref": "query.text"}, "page": {"$ref": "page.index"},
                              "size": {"$ref": "page.size"}},
                },
                "query_builder": {"kind": "field_parameters", "fields": {"title": "title"}},
                "response": {"items_pointer": "/items", "total_pointer": "/total"},
                "pagination": {
                    "mode": "page", "start": 0, "page_size_default": 25, "page_size_max": 200,
                    "page_parameter": "page", "page_size_parameter": "size", "end_condition": "total_reached",
                },
            },
            "metadata": {
                "document": {
                    "kind": "request", "request": {
                        "role": "metadata", "method": "GET", "path": "/documents/{document_id}",
                        "path_parameters": {"document_id": {"$ref": "identity.document_id"}},
                    }, "root_pointer": "",
                },
                "version": {"kind": "unsupported", "reason": "Not configured."},
            },
            "history": {"kind": "unsupported", "reason": "Not configured."},
            "download": {
                "document": {
                    "supported": True, "prepare": "metadata.document",
                    "request": {
                        "role": "download", "method": "GET", "path": "/documents/{document_id}/content",
                        "path_parameters": {"document_id": {"$ref": "identity.document_id"}},
                    },
                    "identity_checks": [{"source": {"header": "X-Document-Id"}, "equals": {"pointer": "/id"}}],
                    "version_verified": False, "version_evidence": [],
                },
                "version": {"supported": False, "reason": "Not configured."},
                "content_type": ["application/pdf"], "maximum_bytes": 536870912,
            },
        },
        "metadata": {
            "preserve_original": True,
            "document_id": {"from": "/id", "type": "string", "state": "source"},
            "version_id": None,
            "fields": {"title": {"from": "/title", "type": "string", "state": "source"}},
        },
        "errors": {"mappings": [
            {"http_status": 401, "to": "authentication"},
            {"http_status": 403, "to": "permission_denied"},
            {"http_status": 404, "to": "not_found"},
        ], "fallback": "invalid_response"},
    }


class DmsConnectionStore:
    def __init__(self, settings: QSettings, builtin_ids: set[str]) -> None:
        self.settings = settings
        self.builtin_ids = builtin_ids

    def get(self) -> list[SavedDmsConnection]:
        bridge = get_bridge(self.settings)
        if bridge is not None:
            if not bridge.contains(_KEY):
                return []
            stored = bridge.value(_KEY)
        else:
            if not self.settings.contains(_KEY):
                return []
            stored = self.settings.value(_KEY)
        try:
            encoded = str(stored)
            if len(encoded.encode("utf-8")) > 4 * 1024 * 1024:
                raise ValueError("Connection configuration exceeds the size limit.")
            raw = json.loads(encoded, object_pairs_hook=_unique_json_pairs, parse_constant=_reject_json_constant)
            if not isinstance(raw, list) or len(raw) > 100:
                raise ValueError("Invalid connection list.")
            connections = []
            seen = set(self.builtin_ids)
            for item in raw:
                if not isinstance(item, dict) or set(item) != {"name", "profile"}:
                    raise ValueError("Invalid connection entry.")
                name = item["name"]
                if not isinstance(name, str) or not name.strip() or len(name) > 128:
                    raise ValueError("Invalid connection name.")
                profile = _validate_connection_profile(item["profile"])
                identifier = profile["profile_id"]
                if identifier in seen or not str(identifier).startswith("user-"):
                    raise ValueError("Duplicate or reserved connection identifier.")
                seen.add(identifier)
                connections.append(SavedDmsConnection(name, profile))
            return connections
        except (ValueError, TypeError, KeyError, RecursionError) as error:
            raise ValueError("Invalid saved DMS connection configuration.") from error

    def save(self, connections: list[SavedDmsConnection], *, secrets: tuple[str, ...]) -> None:
        if len(connections) > 100:
            raise ValueError("At most 100 DMS connections can be saved.")
        values = []
        seen = set(self.builtin_ids)
        for connection in connections:
            if not connection.name.strip() or len(connection.name) > 128:
                raise ValueError("Enter a connection name of at most 128 characters.")
            profile = _validate_connection_profile(connection.profile)
            identifier = profile["profile_id"]
            if identifier in seen or not str(identifier).startswith("user-"):
                raise ValueError("The connection identifier is reserved or already in use.")
            seen.add(identifier)
            values.append({"name": connection.name.strip(), "profile": profile})
        payload = json.dumps(values, ensure_ascii=True, allow_nan=False)
        if len(payload) > 4 * 1024 * 1024:
            raise ValueError("DMS connection configuration exceeds the size limit.")
        if any(secret and (secret in json.dumps(values, ensure_ascii=False)
                           or json.dumps(secret, ensure_ascii=True)[1:-1] in payload) for secret in secrets):
            raise ValueError("Connection settings contain transient credentials and were not saved.")
        _save_settings(self.settings, {_KEY: payload})

    def referenced(self, profile_id: str) -> bool:
        bridge = get_bridge(self.settings)
        values = (bridge.items("dms_sources/") if bridge is not None else {
            key: self.settings.value(key) for key in self.settings.allKeys()
        })
        for key, stored in values.items():
            if not key.startswith("dms_sources/") or not key.endswith("/sources"):
                continue
            try:
                sources = json.loads(str(stored))
                if not isinstance(sources, list) or any(not isinstance(item, dict) for item in sources):
                    raise ValueError("Invalid source list.")
            except (TypeError, ValueError) as error:
                raise ValueError("Cannot check product references because saved DMS sources are invalid.") from error
            if any(item.get("profile_id") == profile_id for item in sources):
                return True
        return False


def _request_path(operation: object) -> str:
    if isinstance(operation, dict):
        request = operation.get("request")
        if isinstance(request, dict) and isinstance(request.get("path"), str):
            return request["path"]
    return ""


class DmsConnectionEditor(QDialog):
    def __init__(self, connection: SavedDmsConnection, parent: QWidget, *, referenced: bool = False) -> None:
        super().__init__(parent)
        self.connection = connection
        self.setWindowTitle("DMS Connection Settings")
        self.resize(650, 650)
        layout = QVBoxLayout(self)
        notice = QLabel(
            "Do not enter passwords, API keys, or tokens in these settings. "
            "Credentials are entered separately when connecting. User-managed connections require confirmation."
        )
        notice.setWordWrap(True)
        layout.addWidget(notice)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        profile = connection.profile
        config = profile["connection"]
        operations = profile["operations"]
        metadata = profile["metadata"]
        authentication = profile["authentication"]

        def form(title: str) -> QFormLayout:
            widget = QWidget()
            result = QFormLayout(widget)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(widget)
            tabs.addTab(scroll, title)
            return result

        def text(box: QFormLayout, label: str, value: str) -> QLineEdit:
            result = QLineEdit(value)
            box.addRow(label, result)
            return result

        general = form("Connection")
        self.name = text(general, "Connection name", connection.name)
        self.source = text(general, "Source identifier", str(profile["source_system"]))
        self.repository = text(general, "Repository / tenant", str(profile["repository_id"]))
        self.url = text(general, "API base URL", str(config["base_url"]))
        self.source.setEnabled(not referenced)
        self.repository.setEnabled(not referenced)
        if referenced:
            general.addRow(QLabel("Source and repository identifiers are locked while products reference this connection."))
        self.auth = QComboBox()
        for label, value in (("API key", "api_key"), ("Bearer token", "bearer_token"),
                             ("Username / password session", "username_password_session")):
            self.auth.addItem(label, value)
        self.auth.setCurrentIndex(self.auth.findData(authentication["mode"]))
        general.addRow("Authentication", self.auth)
        login = authentication.get("login", {})
        self.login_path = text(general, "Session login path", str(login.get("path", "/auth")))
        self.token_pointer = text(general, "Session token JSON pointer", str(authentication.get("token_pointer", "/token")))
        success = authentication.get("success", {})
        self.success_pointer = text(general, "Session success JSON pointer", str(success.get("pointer", "/status")))
        self.success_value = text(general, "Session success value", str(success.get("equals", "success")))

        api = form("Read-only API")
        search = operations["search"]
        self.search_path = text(api, "Search endpoint", _request_path(search))
        self.items_pointer = text(api, "Search items JSON pointer", str(search["response"]["items_pointer"]))
        self.total_pointer = text(api, "Total JSON pointer", str(search["response"].get("total_pointer", "")))
        document = operations["metadata"]["document"]
        self.metadata_path = text(api, "Document metadata endpoint", _request_path(document))
        self.metadata_path.setEnabled(bool(_request_path(document)))
        download = operations["download"]["document"]
        self.download_path = text(api, "Document download endpoint", _request_path(download))
        self.download_path.setEnabled(bool(_request_path(download)))
        history = operations["history"]
        self.history_path = text(api, "Version history endpoint", _request_path(history))
        self.history_enabled = QCheckBox("Enable standard GET version history")
        self.history_enabled.setChecked(history.get("kind") == "request")
        self.history_enabled.setEnabled(history.get("kind") in ("request", "unsupported"))
        api.addRow(self.history_enabled)
        if not self.history_path.text():
            self.history_path.setText("/documents/{document_id}/versions")
        self.history_path.setEnabled(self.history_enabled.isEnabled())
        self.history_items = text(api, "History items JSON pointer", str(history.get("items_pointer", "/versions")))
        version_source = history.get("version_id_source", {})
        self.history_version = text(api, "History version ID JSON pointer",
                                    str(version_source.get("item_pointer", "/id")))
        editable_history = self.history_enabled.isEnabled() and (
            history.get("kind") == "unsupported" or "item_pointer" in version_source)
        self.history_items.setEnabled(editable_history)
        self.history_version.setEnabled(editable_history)
        self.types = text(api, "Download MIME types (comma-separated)", ", ".join(operations["download"]["content_type"]))
        self.identity_check_index = next((
            index for index, check in enumerate(download.get("identity_checks", []))
            if isinstance(check.get("source"), dict) and "header" in check["source"]
            and isinstance(check.get("equals"), dict) and "pointer" in check["equals"]
        ), None)
        check = download["identity_checks"][self.identity_check_index] if self.identity_check_index is not None else {}
        self.identity_header = text(api, "Download identity response header", str(check.get("source", {}).get("header", "")))
        self.identity_pointer = text(api, "Expected document ID JSON pointer",
                                     str(check.get("equals", {}).get("pointer", "")))
        self.identity_header.setEnabled(self.identity_check_index is not None)
        self.identity_pointer.setEnabled(self.identity_check_index is not None)
        pagination = search["pagination"]
        query = search["request"].get("query", {})
        bindings = {value["$ref"]: key for key, value in query.items()
                    if isinstance(value, dict) and set(value) == {"$ref"}}
        editable_pagination = (search["request"]["method"] == "GET" and isinstance(query, dict)
                               and len(query) == 3 and set(bindings) in (
                                   {"query.text", "page.index", "page.size"},
                                   {"query.text", "page.offset", "page.limit"}))
        mode = pagination.get("mode", "")
        self.page_mode = QComboBox()
        self.page_mode.addItem("Page", "page")
        self.page_mode.addItem("Offset", "offset")
        self.page_mode.setCurrentIndex(max(0, self.page_mode.findData(mode)))
        self.page_mode.setEnabled(editable_pagination)
        api.addRow("Pagination mode", self.page_mode)
        self.text_parameter = text(api, "Search text parameter", bindings.get("query.text", "q"))
        self.page_parameter = text(api, "Page / offset parameter",
                                   bindings.get("page.index", bindings.get("page.offset", "page")))
        self.size_parameter = text(api, "Size / limit parameter",
                                   bindings.get("page.size", bindings.get("page.limit", "size")))
        for field in (self.text_parameter, self.page_parameter, self.size_parameter):
            field.setEnabled(editable_pagination)
        self.page_start = QSpinBox()
        self.page_start.setRange(0, 1)
        self.page_start.setValue(int(pagination.get("start", 0)))
        self.page_start.setEnabled(editable_pagination)
        api.addRow("Starting page / offset", self.page_start)
        self.page_size = QSpinBox()
        self.page_size.setRange(1, int(pagination.get("page_size_max", 1000)))
        self.page_size.setValue(int(pagination.get("page_size_default", 25)))
        self.page_size.setEnabled(pagination.get("supported") is not False)
        api.addRow("Default page size", self.page_size)
        api.addRow(QLabel("Complex template operations remain unchanged when their controls are unavailable."))

        mapping = form("Metadata mappings")
        self.mappings: dict[str, QLineEdit] = {}
        self.original_mappings: dict[str, object] = {}
        for key, label in (
            ("document_id", "Document ID"), ("version_id", "Version ID"),
            ("title", "Title"), ("file_format", "File format"), ("status", "Status"),
            ("author", "Author"), ("repository", "Repository"), ("folder", "Folder"),
            ("created_at", "Created date"), ("updated_at", "Modified date"),
        ):
            entry = metadata[key] if key in ("document_id", "version_id") else metadata["fields"].get(key)
            source = entry.get("from") if isinstance(entry, dict) else None
            editor = text(mapping, label + " JSON pointer", source if isinstance(source, str) else "")
            if source is not None and not isinstance(source, str):
                editor.setEnabled(False)
                editor.setPlaceholderText("Complex template mapping retained")
            self.mappings[key] = editor
            self.original_mappings[key] = source

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.result_connection: SavedDmsConnection | None = None

    def _validate_and_accept(self) -> None:
        try:
            profile = json.loads(json.dumps(self.connection.profile))
            profile["source_system"] = self.source.text().strip()
            profile["repository_id"] = self.repository.text().strip()
            profile["connection"]["base_url"] = self.url.text().strip()
            old_auth = profile["authentication"]
            mode = self.auth.currentData()
            if mode != old_auth["mode"]:
                if mode == "username_password_session":
                    profile["authentication"] = {
                        "mode": mode, "login": {
                            "role": "login", "method": "POST", "path": "/auth", "encoding": "json",
                            "body": {"username": {"$ref": "credential.username"},
                                     "password": {"$ref": "credential.password"}},
                        }, "credentials": {"username": "dms.username", "password": "dms.password"},
                        "success": {"pointer": "/status", "equals": "success"}, "token_pointer": "/token",
                        "send_as": {"name": "Authorization", "prefix": "Bearer "},
                        "expiration": {"on_http_status": [401], "on_error_code": []},
                        "renewal": "reauthenticate_once_on_expiration",
                    }
                else:
                    profile["authentication"] = {
                        "mode": mode, "credential_slot": "dms.api_key" if mode == "api_key" else "dms.access_token",
                        "send_as": {"name": "X-API-Key" if mode == "api_key" else "Authorization",
                                    "prefix": "" if mode == "api_key" else "Bearer "},
                    }
            auth = profile["authentication"]
            if mode == "username_password_session":
                auth["login"]["path"] = self.login_path.text().strip()
                auth["token_pointer"] = self.token_pointer.text().strip()
                success = auth["success"]
                value = self.success_value.text().strip()
                auth["success"] = {
                    "pointer": self.success_pointer.text().strip(),
                    "equals": success["equals"] if value == str(success["equals"]) else value,
                }
            operations = profile["operations"]
            search = operations["search"]
            search["request"]["path"] = self.search_path.text().strip()
            search["response"]["items_pointer"] = self.items_pointer.text().strip()
            total = self.total_pointer.text().strip()
            if total:
                search["response"]["total_pointer"] = total
            else:
                search["response"].pop("total_pointer", None)
            if self.metadata_path.isEnabled():
                operations["metadata"]["document"]["request"]["path"] = self.metadata_path.text().strip()
            if self.download_path.isEnabled():
                operations["download"]["document"]["request"]["path"] = self.download_path.text().strip()
            history = operations["history"]
            if self.history_enabled.isEnabled():
                if self.history_enabled.isChecked():
                    if history.get("kind") == "unsupported":
                        history = {
                            "kind": "request", "request": {
                                "role": "history", "method": "GET",
                                "path": self.history_path.text().strip(),
                                "path_parameters": {"document_id": {"$ref": "identity.document_id"}},
                            },
                            "items_pointer": self.history_items.text().strip(),
                            "document_id_source": {"request_identity": "document_id"},
                            "version_id_source": {"item_pointer": self.history_version.text().strip()},
                        }
                        operations["history"] = history
                    else:
                        history["request"]["path"] = self.history_path.text().strip()
                        if self.history_items.isEnabled():
                            history["items_pointer"] = self.history_items.text().strip()
                            history["version_id_source"]["item_pointer"] = self.history_version.text().strip()
                    profile["capabilities"]["version_history"] = True
                else:
                    if (operations["metadata"]["version"].get("kind") == "history_lookup"
                            or any(target.get("prepare") == "operations.history"
                                   for target in (operations["download"]["document"],
                                                  operations["download"]["version"]))):
                        raise ValueError("Version history is required by another configured operation.")
                    operations["history"] = {"kind": "unsupported", "reason": "Not configured."}
                    profile["capabilities"]["version_history"] = False
            operations["download"]["content_type"] = [part.strip().lower() for part in self.types.text().split(",")]
            if self.identity_check_index is not None:
                check = operations["download"]["document"]["identity_checks"][self.identity_check_index]
                check["source"]["header"] = self.identity_header.text().strip()
                check["equals"]["pointer"] = self.identity_pointer.text().strip()
            if self.page_size.isEnabled():
                search["pagination"]["page_size_default"] = self.page_size.value()
            if self.page_mode.isEnabled():
                text_param, page_param, size_param = (self.text_parameter.text().strip(),
                                                      self.page_parameter.text().strip(),
                                                      self.size_parameter.text().strip())
                if len({text_param, page_param, size_param}) != 3:
                    raise ValueError("Search and pagination parameter names must be distinct.")
                mode = self.page_mode.currentData()
                search["request"]["query"] = {
                    text_param: {"$ref": "query.text"},
                    page_param: {"$ref": "page.index" if mode == "page" else "page.offset"},
                    size_param: {"$ref": "page.size" if mode == "page" else "page.limit"},
                }
                page = search["pagination"]
                for key in ("page_parameter", "page_size_parameter", "offset_parameter", "limit_parameter"):
                    page.pop(key, None)
                page["mode"] = mode
                page["start"] = self.page_start.value()
                page["page_parameter" if mode == "page" else "offset_parameter"] = page_param
                page["page_size_parameter" if mode == "page" else "limit_parameter"] = size_param
            metadata = profile["metadata"]
            for key, editor in self.mappings.items():
                if not editor.isEnabled():
                    continue
                pointer = editor.text().strip()
                if pointer == self.original_mappings[key] or (not pointer and self.original_mappings[key] is None):
                    continue
                target = metadata if key in ("document_id", "version_id") else metadata["fields"]
                if not pointer:
                    if key == "document_id":
                        raise ValueError("Document ID mapping is required.")
                    if key == "version_id":
                        target[key] = None
                    else:
                        target.pop(key, None)
                else:
                    existing = target.get(key)
                    entry = dict(existing) if isinstance(existing, dict) else {"type": "string", "state": "source"}
                    entry["from"] = pointer
                    if key in ("created_at", "updated_at") and not isinstance(existing, dict):
                        entry.update(type="date_time", date_role="creation_date" if key == "created_at"
                                     else "modification_date", date_confidence="unknown",
                                     date_context="Source metadata; not a regulatory submission date.")
                    target[key] = entry
            name = self.name.text().strip()
            if not name or len(name) > 128:
                raise ValueError("Enter a connection name of at most 128 characters.")
            self.result_connection = SavedDmsConnection(name, _validate_connection_profile(profile))
        except (ValueError, TypeError, KeyError) as error:
            QMessageBox.warning(self, "Invalid DMS Connection", str(error))
            return
        self.accept()


class DmsConnectionManager(QDialog):
    def __init__(self, parent: QWidget, store: DmsConnectionStore, builtins: Mapping[str, Mapping[str, object]],
                 labels: Mapping[str, str], sessions: DmsSessions, secrets: tuple[str, ...],
                 approved: set[str], *, enterprise_managed: bool = False,
                 profile_error: Callable[[Mapping[str, object]], str] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Manage DMS Connections")
        self.resize(700, 400)
        self.store, self.builtins, self.labels, self.sessions, self.secrets = store, builtins, labels, sessions, secrets
        self.approved = set(approved)
        self.enterprise_managed = enterprise_managed
        self.profile_error = profile_error
        self.connections = store.get()
        self.changed = False
        layout = QVBoxLayout(self)
        info = QLabel(
            "Enterprise-managed connections require independent endpoint approval."
            if enterprise_managed else
            "User-managed connections require HTTPS and confirmation. Use read-only credentials; "
            "URV cannot verify the behavior of remote endpoints."
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        self.list = QListWidget()
        layout.addWidget(self.list)
        actions = QHBoxLayout()
        for label, callback in (("New", self._new), ("Edit", self._edit),
                                ("Duplicate", self._duplicate), ("Delete", self._delete)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)
        self._refresh()

    def _refresh(self) -> None:
        self.list.clear()
        for identifier in self.builtins:
            self.list.addItem(self.labels[identifier] + " (built-in)")
            self.list.item(self.list.count() - 1).setData(Qt.ItemDataRole.UserRole, identifier)
        for connection in self.connections:
            identifier = connection.profile["profile_id"]
            unconfigured = (not self.enterprise_managed and self.profile_error is not None
                            and self.profile_error(connection.profile).startswith("Not configured:"))
            status = ("Active" if self.sessions.get(identifier) else
                      "Ready to test" if identifier in self.approved else
                      "Needs approval" if self.enterprise_managed else
                      "Not configured" if unconfigured else "Configuration invalid")
            mode = "Enterprise-managed" if self.enterprise_managed else "User-managed"
            self.list.addItem("{} ({}: {})".format(connection.name, mode, status))
            self.list.item(self.list.count() - 1).setData(Qt.ItemDataRole.UserRole, identifier)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _selected(self) -> tuple[str | None, SavedDmsConnection | None]:
        item = self.list.currentItem()
        identifier = item.data(Qt.ItemDataRole.UserRole) if item else None
        return identifier, next((c for c in self.connections if c.profile["profile_id"] == identifier), None)

    def _save_edit(self, original: SavedDmsConnection | None, draft: SavedDmsConnection) -> None:
        try:
            if original is not None and self.sessions.get(original.profile["profile_id"]):
                raise ValueError("Disconnect this connection before editing it.")
            referenced = original is not None and self.store.referenced(original.profile["profile_id"])
            editor = DmsConnectionEditor(draft, self, referenced=referenced)
            if editor.exec() != QDialog.DialogCode.Accepted or editor.result_connection is None:
                return
            result = editor.result_connection
            updated = [item for item in self.connections if item is not original] + [result]
            self.store.save(updated, secrets=self.secrets)
            self.connections = updated
            if self.profile_error is not None:
                identifier = str(result.profile["profile_id"])
                if self.profile_error(result.profile):
                    self.approved.discard(identifier)
                else:
                    self.approved.add(identifier)
            self.changed = True
            self._refresh()
        except (OSError, ValueError, TypeError, KeyError) as error:
            QMessageBox.warning(self, "Unable to Save Connection", str(error))

    def _new(self) -> None:
        self._save_edit(None, SavedDmsConnection("New DMS connection", new_dms_profile()))

    def _edit(self) -> None:
        identifier, connection = self._selected()
        if identifier in self.builtins:
            QMessageBox.information(self, "Built-in Connection", "Built-in profiles cannot be edited. Duplicate one instead.")
        elif connection is not None:
            self._save_edit(connection, connection)

    def _duplicate(self) -> None:
        identifier, connection = self._selected()
        profile = self.builtins.get(identifier) if identifier in self.builtins else (
            connection.profile if connection is not None else None)
        if profile is not None:
            copy = json.loads(json.dumps(profile))
            copy["profile_id"] = "user-" + uuid4().hex
            name = self.labels[identifier] if identifier in self.builtins else connection.name
            self._save_edit(None, SavedDmsConnection(name + " copy", copy))

    def _delete(self) -> None:
        identifier, connection = self._selected()
        if identifier in self.builtins:
            QMessageBox.information(self, "Built-in Connection", "Built-in profiles cannot be deleted.")
            return
        if connection is None:
            return
        try:
            if self.sessions.get(identifier):
                raise ValueError("Disconnect this connection before deleting it.")
            referenced = self.store.referenced(identifier)
            warning = (" Products reference this connection; their saved references will remain but cannot be opened "
                       "until this connection is restored." if referenced else "")
            if QMessageBox.question(self, "Delete DMS Connection", "Delete {}?{}".format(connection.name, warning),
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            updated = [item for item in self.connections if item is not connection]
            self.store.save(updated, secrets=self.secrets)
            self.connections = updated
            self.changed = True
            self._refresh()
        except (OSError, ValueError, TypeError, KeyError) as error:
            QMessageBox.warning(self, "Unable to Delete Connection", str(error))
