"""Profile-driven DMS connection and document browsing UI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import json
import logging
from pathlib import Path
import sys
from typing import Callable, Mapping
from urllib.parse import urlsplit

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QObject, QRunnable, QSettings, QSignalBlocker, Qt, QThreadPool, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from content_sources import ContentSource
from dms_connector import (
    ConnectionConfig,
    DmsError,
    DocumentIdentity,
    DocumentMetadata,
    Download,
    ErrorCode,
    SearchPage,
    SearchQuery,
    ValueState,
)
from dms_sessions import DmsSessions
from dms_connection_management import DmsConnectionManager, DmsConnectionStore
from input_limits import MAX_FILE_BYTES, InputLimitError
from universal_dms_connector import (
    EndpointApproval,
    MemoryCredentialProvider,
    ProfileError,
    SecurityLimits,
    SecurityPolicy,
    UniversalDmsConnector,
    _origin,
    _profile_route_set,
    profile_digest,
    validate_profile,
)

logger = logging.getLogger(__name__)

_PROFILE_FILES = (
    "DMS_PROFILE_MASTERCONTROL_MOCK.json",
    "DMS_PROFILE_VAULT_MOCK.json",
    "DMS_PROFILE_ZENQMS_MOCK.json",
)
_APPROVED_PROFILE_DIGESTS = {
    "mastercontrol-local-mock": "3820054dcc27403e7f6954642da5c3ea0cdf190b8c8f2c8e21bd33287f4836a2",
    "veeva-vault-local-mock": "b91033ab6bf86aec5dcf3a746c6ccf9bc61a63053a8505a1b27dfcbd3db89855",
    "zenqms-local-mock": "4f63c1c991f543cf3e5c546e1fddd0b8751f2b9e5be575e969c2f0a0217ea8f2",
}
_PROFILE_LABELS = {
    "mastercontrol": "MasterControl",
    "veeva-vault": "Veeva Vault",
    "zenqms": "ZenQMS",
}
_APPROVED_ORIGINS = {
    "mastercontrol-local-mock": "http://127.0.0.1:8094",
    "veeva-vault-local-mock": "http://127.0.0.1:8093",
    "zenqms-local-mock": "http://127.0.0.1:8096",
}
_ALLOWED_HEADERS = frozenset({
    "accept", "content-type", "authorization", "x-api-key",
})
_CONTENT_SUFFIXES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "image/png": ".png",
    "image/jpeg": ".jpg",
}


@dataclass(frozen=True)
class DmsRetrievedDocument:
    """Downloaded bytes plus source identity and original metadata, held in memory."""

    profile_id: str
    name: str
    metadata: DocumentMetadata
    download: Download

    @property
    def identity(self) -> DocumentIdentity:
        return self.download.identity


class DmsMemoryContentSource(ContentSource):
    """Viewer adapter for a remote document that has no local origin path."""

    def __init__(self, document: DmsRetrievedDocument) -> None:
        self.document = document

    @property
    def name(self) -> str:
        return self.document.name

    @property
    def identity(self) -> tuple:
        identity = self.document.identity
        return (
            "dms", identity.profile_id, identity.source_system,
            identity.repository_id, identity.document_id, identity.version_id,
        )

    @property
    def origin_path(self) -> Path:
        raise ValueError("A remote DMS record does not have a local origin path.")

    def read(self, limit: int = MAX_FILE_BYTES) -> bytes:
        content = self.document.download.content
        if len(content) > limit:
            raise InputLimitError("The DMS document exceeds the supported viewing size limit.")
        return content


def format_dms_metadata(
    metadata: DocumentMetadata,
    *,
    version_verified: bool | None = None,
) -> str:
    """Format source metadata without replacing source values with normalized ones."""
    identity = metadata.identity
    lines = [
        "Source system: " + identity.source_system,
        "Profile: " + identity.profile_id,
        "Repository: " + identity.repository_id,
        "Document ID: " + identity.document_id,
        "Version ID: " + (identity.version_id or "Not supplied"),
    ]
    if version_verified is not None:
        lines.append(
            "Retrieved version: " + ("verified" if version_verified else "not verified")
        )
    lines.append("")
    lines.append("Normalized metadata and provenance:")
    for name, value in sorted(metadata.normalized.items()):
        lines.append(
            "{}: {} [{}]{}".format(
                name,
                _display_value(value.value),
                value.state.value,
                " from " + value.source_field if value.source_field else "",
            )
        )
        evidence = value.date_evidence
        if evidence is not None:
            lines.append(
                "  Date evidence: {}; confidence {}; source {}; location {}; context {}".format(
                    evidence.date_status.value,
                    evidence.date_confidence.value,
                    evidence.date_source or "not supplied",
                    evidence.date_location or "not supplied",
                    evidence.date_context or "not supplied",
                )
            )
    lines.extend(("", "Original source metadata:"))
    lines.append(json.dumps(metadata.original, ensure_ascii=False, indent=2, default=str))
    return "\n".join(lines)


def load_approved_profiles() -> dict[str, dict[str, object]]:
    """Load only the three immutable, endpoint-approved local mock profiles."""
    bundled_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    profile_root = bundled_root / "docs"
    profiles = {}
    for filename in _PROFILE_FILES:
        profile = validate_profile(profile_root / filename)
        profile_id = profile["profile_id"]
        if profile_id not in _APPROVED_PROFILE_DIGESTS:
            raise ProfileError("The DMS profile is not approved for this development build.")
        if profile_digest(profile) != _APPROVED_PROFILE_DIGESTS[profile_id]:
            raise ProfileError("The DMS profile does not match the approved local mock.")
        profiles[profile_id] = profile
    if set(profiles) != set(_APPROVED_PROFILE_DIGESTS):
        raise ProfileError("The approved DMS mock profile set is incomplete.")
    return profiles


def _approved_connector(
    profile: Mapping[str, object],
    credentials: Mapping[str, str],
) -> tuple[UniversalDmsConnector, MemoryCredentialProvider]:
    validated = validate_profile(profile)
    profile_id = validated["profile_id"]
    expected_digest = _APPROVED_PROFILE_DIGESTS.get(profile_id)
    expected_origin = _APPROVED_ORIGINS.get(profile_id)
    if (
        expected_digest is None
        or expected_origin is None
        or profile_digest(validated) != expected_digest
    ):
        raise ProfileError("The DMS profile does not match independent endpoint approval.")
    approval = EndpointApproval(
        profile_id=profile_id,
        origin=expected_origin,
        profile_sha256=expected_digest,
        operations=_profile_route_set(validated),
        allow_mock_http=True,
        allowed_headers=_ALLOWED_HEADERS,
        allow_credentials=True,
    )
    provider = MemoryCredentialProvider(credentials)
    try:
        connector = UniversalDmsConnector(
            validated,
            security_policy=SecurityPolicy(
                [approval],
                limits=SecurityLimits(
                    connect_seconds=10,
                    read_seconds=30,
                    total_seconds=60,
                    response_bytes=2 * 1024 * 1024,
                    download_bytes=MAX_FILE_BYTES,
                    pages=100,
                    records=10_000,
                    workflow_requests=40,
                ),
            ),
            credential_provider=provider,
        )
    except Exception:
        provider.close()
        raise
    return connector, provider


def _bounded_policy_limits(policy: SecurityPolicy) -> SecurityLimits:
    limits = policy.limits
    return SecurityLimits(
        connect_seconds=min(limits.connect_seconds, 10), read_seconds=min(limits.read_seconds, 30),
        total_seconds=min(limits.total_seconds, 60), response_bytes=min(limits.response_bytes, 2 * 1024 * 1024),
        download_bytes=min(limits.download_bytes, MAX_FILE_BYTES), pages=min(limits.pages, 100),
        records=min(limits.records, 10_000), workflow_requests=min(limits.workflow_requests, 40),
    )


def _connector_with_policy(
    profile: Mapping[str, object], credentials: Mapping[str, str], policy: SecurityPolicy,
) -> tuple[UniversalDmsConnector, MemoryCredentialProvider]:
    validated = validate_profile(profile)
    approval = policy.authorize_profile(validated)
    provider = MemoryCredentialProvider(credentials)
    try:
        connector = UniversalDmsConnector(validated, security_policy=SecurityPolicy([approval], limits=_bounded_policy_limits(policy)),
                                          credential_provider=provider)
    except Exception:
        provider.close()
        raise
    return connector, provider


def _independently_approved_connector(
    profile: Mapping[str, object], credentials: Mapping[str, str], policy: SecurityPolicy,
) -> tuple[UniversalDmsConnector, MemoryCredentialProvider]:
    return _connector_with_policy(profile, credentials, policy)


def _user_managed_policy(profile: Mapping[str, object]) -> SecurityPolicy:
    validated = validate_profile(profile)
    base_url = str(validated["connection"]["base_url"])
    parsed = urlsplit(base_url)
    if parsed.scheme != "https":
        raise ProfileError("User-managed connections require HTTPS.")
    if parsed.hostname == "example.invalid":
        raise ProfileError("Not configured: enter the DMS API base URL.")
    ConnectionConfig(
        str(validated["profile_id"]), str(validated["source_system"]),
        str(validated["repository_id"]), base_url,
    )
    approval = EndpointApproval(
        profile_id=str(validated["profile_id"]), origin=_origin(parsed),
        profile_sha256=profile_digest(validated), operations=_profile_route_set(validated),
        allowed_headers=_ALLOWED_HEADERS, allow_credentials=True,
    )
    policy = SecurityPolicy([approval])
    policy.authorize_profile(validated)
    return policy


def _display_value(value: object) -> str:
    if value is None:
        return "Not supplied"
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _profile_label(profile: Mapping[str, object]) -> str:
    source_system = str(profile["source_system"])
    label = _PROFILE_LABELS.get(source_system)
    if label is None:
        words = source_system.replace("_", "-").split("-")
        label = " ".join(word.capitalize() for word in words)
    return label + " (local mock)"


def _credential_fields(profile: Mapping[str, object]) -> tuple[tuple[str, str, bool], ...]:
    authentication = profile["authentication"]
    if authentication["mode"] == "username_password_session":
        credentials = authentication["credentials"]
        return tuple(
            (
                "Username" if name == "username" else "Password" if name == "password"
                else name.replace("_", " ").title(),
                slot,
                name != "username",
            )
            for name, slot in credentials.items()
        )
    slot = authentication["credential_slot"]
    label = {
        "api_key": "API key",
        "access_token": "Bearer token",
    }.get(slot.rsplit(".", 1)[-1], "Credential")
    return ((label, slot, True),)


class _DmsOperationSignals(QObject):
    completed = Signal(object, str, object, str)


class _DmsOperationTask(QRunnable):
    def __init__(self, operation: str, callback: Callable[[], object]) -> None:
        super().__init__()
        self.operation = operation
        self.callback = callback
        self.signals = _DmsOperationSignals()

    def run(self) -> None:
        result = None
        error = ""
        try:
            result = self.callback()
        except DmsError as exception:
            error = str(exception)
            if self.operation == "download":
                if exception.code == ErrorCode.UNSUPPORTED_FORMAT:
                    error += " Check the document format and approved profile."
                else:
                    error = "Document retrieval failed: " + error + " Check the document and your access, then try again."
            elif self.operation in {"connect", "test_connection"}:
                error = "Connection failed: " + error + " Check the endpoint and credentials, then try again."
        except ProfileError as exception:
            error = str(exception)
            if self.operation in {"connect", "test_connection"}:
                error = "Connection failed: " + error + " Check the approved DMS profile."
        except (ValueError, TypeError, InputLimitError):
            error = "The DMS operation could not be completed with the supplied data."
        except Exception as exception:
            logger.warning(
                "Unexpected DMS operation failure (%s).",
                type(exception).__name__,
            )
            error = "The DMS operation failed unexpectedly."
        self.signals.completed.emit(self, self.operation, result, error)


class DmsBrowserDialog(QDialog):
    """Generic profile-driven DMS browser."""

    open_document_requested = Signal(object)
    search_page_loaded = Signal(str, object)
    session_changed = Signal(str)
    add_to_product_requested = Signal(str, object)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        profiles: Mapping[str, Mapping[str, object]] | None = None,
        connector_factory: Callable[
            [Mapping[str, object], Mapping[str, str]],
            tuple[UniversalDmsConnector, MemoryCredentialProvider],
        ] = _approved_connector,
        page_size: int = 25,
        sessions: DmsSessions | None = None,
        settings: QSettings | None = None,
        custom_security_policy: SecurityPolicy | None = None,
    ) -> None:
        super().__init__(parent)
        if type(page_size) is not int or page_size < 1:
            raise ValueError("The DMS page size must be a positive integer.")
        self.setWindowTitle("Connect to DMS")
        self.resize(1000, 720)
        loaded_profiles = load_approved_profiles() if profiles is None else profiles
        self._builtin_profiles = {
            profile_id: validate_profile(profile)
            for profile_id, profile in loaded_profiles.items()
        }
        self.profiles = dict(self._builtin_profiles)
        self._profile_names = {key: _profile_label(profile) for key, profile in self._builtin_profiles.items()}
        self._connection_store = DmsConnectionStore(settings, set(self._builtin_profiles)) if settings else None
        self._custom_security_policy = custom_security_policy
        self._custom_approved: set[str] = set()
        self._custom_errors: dict[str, str] = {}
        self._user_confirmations: dict[str, str] = {}
        self.sessions = sessions if sessions is not None else DmsSessions()
        self._profile_load_error = ""
        if self._connection_store is not None:
            try:
                self._load_saved_connections()
            except ValueError as error:
                self._profile_load_error = str(error)
                for identifier in self.sessions.profile_ids():
                    if identifier not in self._builtin_profiles:
                        self.sessions.disconnect(identifier)
        self.connector_factory = connector_factory
        self.page_size = page_size
        self._active_task: _DmsOperationTask | None = None
        self._pending_handler: Callable[[object, str], None] | None = None
        self._opening_document = False
        self._records: list[DocumentMetadata] = []
        self._selected_records: dict[DocumentIdentity, DocumentMetadata] = {}
        self._next_cursor: str | None = None
        self._selected_record: DocumentMetadata | None = None
        self._adding_to_products = False

        layout = QVBoxLayout(self)
        self.development_notice = QLabel(
            "Built-in profiles are local development mocks. Custom connections are user-managed "
            "unless an enterprise policy is supplied. URV cannot verify remote endpoint behavior; "
            "use read-only credentials. Credentials and session tokens are not saved."
        )
        self.development_notice.setWordWrap(True)
        layout.addWidget(self.development_notice)

        profile_group = QGroupBox("Connection")
        profile_layout = QVBoxLayout(profile_group)
        profile_form = QFormLayout()
        self.profile_combo = QComboBox()
        self.profile_combo.setObjectName("dmsProfile")
        for profile_id, profile in self.profiles.items():
            self.profile_combo.addItem(self._profile_names[profile_id], profile_id)
        profile_form.addRow("DMS profile", self.profile_combo)
        self.manage_connections_button = QPushButton("Manage DMS Connections")
        self.manage_connections_button.setObjectName("dmsManageConnections")
        self.manage_connections_button.clicked.connect(self._manage_connections)
        profile_form.addRow(self.manage_connections_button)
        profile_layout.addLayout(profile_form)
        self.credential_form = QFormLayout()
        profile_layout.addLayout(self.credential_form)
        layout.addWidget(profile_group)

        connection_buttons = QHBoxLayout()
        self.test_connection_button = QPushButton("Test Connection")
        self.test_connection_button.setObjectName("dmsTestConnection")
        self.test_connection_button.clicked.connect(self._test_connection)
        self.connect_button = QPushButton("Connect")
        self.connect_button.setObjectName("dmsConnect")
        self.connect_button.clicked.connect(self._connect)
        self.disconnect_button = QPushButton("Disconnect")
        self.disconnect_button.setObjectName("dmsDisconnect")
        self.disconnect_button.clicked.connect(self._disconnect)
        connection_buttons.addWidget(self.test_connection_button)
        connection_buttons.addWidget(self.connect_button)
        connection_buttons.addWidget(self.disconnect_button)
        connection_buttons.addStretch(1)
        layout.addLayout(connection_buttons)

        self.status_label = QLabel("Disconnected.")
        self.status_label.setObjectName("dmsConnectionStatus")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.capabilities_label = QLabel()
        self.capabilities_label.setWordWrap(True)
        layout.addWidget(self.capabilities_label)

        browser_group = QGroupBox("Documents")
        browser_layout = QVBoxLayout(browser_group)
        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setObjectName("dmsSearch")
        self.search_input.setPlaceholderText("Search document metadata (or leave blank to browse)")
        self.search_input.textChanged.connect(self._query_changed)
        self.search_button = QPushButton("Browse / Search")
        self.search_button.setObjectName("dmsSearchButton")
        self.search_button.clicked.connect(self._search)
        self.search_input.returnPressed.connect(self._search)
        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.search_button)
        browser_layout.addLayout(search_row)

        self.results_table = QTableWidget(0, 6)
        self.results_table.setObjectName("dmsResults")
        self.results_table.setHorizontalHeaderLabels(
            ["Title", "Document number", "Type", "Status", "Version", "Source date"]
        )
        self.results_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.results_table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.results_table.setSortingEnabled(False)
        self.results_table.currentCellChanged.connect(self._selection_changed)
        self.results_table.selectionModel().selectionChanged.connect(self._document_selection_changed)
        browser_layout.addWidget(self.results_table, 2)
        selection_actions = QHBoxLayout()
        self.select_displayed_button = QPushButton("Select All Displayed")
        self.select_displayed_button.setToolTip("Select all loaded rows, not all documents in the DMS.")
        self.select_displayed_button.clicked.connect(self.results_table.selectAll)
        self.clear_selection_button = QPushButton("Clear Selection")
        self.clear_selection_button.clicked.connect(self._clear_document_selection)
        self.selection_count_label = QLabel()
        self.selection_count_label.setObjectName("dmsSelectionCount")
        selection_actions.addWidget(self.select_displayed_button)
        selection_actions.addWidget(self.clear_selection_button)
        selection_actions.addWidget(self.selection_count_label, 1)
        browser_layout.addLayout(selection_actions)

        document_actions = QHBoxLayout()
        self.refresh_metadata_button = QPushButton("Refresh Metadata")
        self.refresh_metadata_button.clicked.connect(self._refresh_metadata)
        self.load_versions_button = QPushButton("Load Version History")
        self.load_versions_button.clicked.connect(self._load_versions)
        self.version_combo = QComboBox()
        self.version_combo.setObjectName("dmsVersionSelection")
        self.version_combo.currentIndexChanged.connect(self._version_changed)
        self.retrieve_button = QPushButton("Retrieve & Open")
        self.retrieve_button.setObjectName("dmsRetrieve")
        self.retrieve_button.clicked.connect(self._retrieve_selected)
        self.add_to_product_button = QPushButton("Add to Product")
        self.add_to_product_button.setObjectName("dmsAddToProduct")
        self.add_to_product_button.setToolTip(
            "Add selected search-result rows. Version-history choices apply to Retrieve & Open."
        )
        self.add_to_product_button.clicked.connect(self._add_selected_to_product)
        self.load_more_button = QPushButton("Load More")
        self.load_more_button.clicked.connect(self._load_more)
        document_actions.addWidget(self.refresh_metadata_button)
        document_actions.addWidget(self.load_versions_button)
        document_actions.addWidget(self.version_combo, 1)
        document_actions.addWidget(self.retrieve_button)
        document_actions.addWidget(self.add_to_product_button)
        document_actions.addWidget(self.load_more_button)
        browser_layout.addLayout(document_actions)

        self.metadata_view = QPlainTextEdit()
        self.metadata_view.setObjectName("dmsMetadataProvenance")
        self.metadata_view.setReadOnly(True)
        self.metadata_view.setPlaceholderText(
            "Select a document to inspect normalized metadata, field provenance, and original values."
        )
        browser_layout.addWidget(self.metadata_view, 1)
        layout.addWidget(browser_group, 1)

        self.dialog_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.dialog_buttons.rejected.connect(self.reject)
        self.close_button = self.dialog_buttons.button(QDialogButtonBox.StandardButton.Close)
        if self.close_button is None:
            raise RuntimeError("The DMS dialog close button was not created.")
        layout.addWidget(self.dialog_buttons)

        self._credential_inputs: dict[str, QLineEdit] = {}
        self.profile_combo.currentIndexChanged.connect(self._profile_changed)
        if self.profiles:
            self._profile_changed()
        else:
            self.status_label.setText("No approved DMS profiles are available.")
        self._update_controls()
        if self._profile_load_error:
            self.status_label.setText(self._profile_load_error)

    def _load_saved_connections(self) -> None:
        if self._connection_store is None:
            return
        profiles = dict(self._builtin_profiles)
        names = {key: _profile_label(value) for key, value in self._builtin_profiles.items()}
        approved = set()
        errors = {}
        for connection in self._connection_store.get():
            identifier = str(connection.profile["profile_id"])
            profiles[identifier] = connection.profile
            names[identifier] = connection.name
            error = self._custom_profile_error(connection.profile)
            if error:
                errors[identifier] = error
            else:
                approved.add(identifier)
        self.profiles, self._profile_names, self._custom_approved = profiles, names, approved
        self._custom_errors = errors
        for identifier in self.sessions.profile_ids():
            if identifier in self._builtin_profiles:
                continue
            session = self.sessions.get(identifier)
            profile = profiles.get(identifier)
            if session is None:
                continue
            if (profile is None or identifier not in approved
                    or self.sessions.policy_context(identifier) is not self._custom_security_policy):
                self.sessions.disconnect(identifier)
                self.session_changed.emit(identifier)
                continue
            policy = self._custom_security_policy or _user_managed_policy(profile)
            if (session[0]._approval != policy.authorize_profile(profile)
                    or session[0]._policy.limits != _bounded_policy_limits(policy)):
                self.sessions.disconnect(identifier)
                self.session_changed.emit(identifier)

    def _custom_profile_error(self, profile: Mapping[str, object]) -> str:
        try:
            if self._custom_security_policy is not None:
                self._custom_security_policy.authorize_profile(profile)
            else:
                _user_managed_policy(profile)
        except (ProfileError, ValueError) as error:
            return str(error)
        return ""

    def _manage_connections(self) -> None:
        if self._connection_store is None or self._active_task is not None or self._adding_to_products:
            return
        secrets = self.sessions.sensitive_values() + tuple(
            editor.text() for editor in self._credential_inputs.values() if editor.text()
        )
        try:
            manager = DmsConnectionManager(
                self, self._connection_store, self._builtin_profiles, self._profile_names,
                self.sessions, secrets, self._custom_approved,
                enterprise_managed=self._custom_security_policy is not None,
                profile_error=self._custom_profile_error,
            )
            manager.exec()
            changed = manager.changed
            manager.deleteLater()
            if not changed:
                return
            current = self.profile_combo.currentData()
            previous = self.profiles.get(current)
            previous_profiles = self.profiles
            self._load_saved_connections()
            for identifier in tuple(self._user_confirmations):
                if previous_profiles.get(identifier) != self.profiles.get(identifier):
                    self._user_confirmations.pop(identifier, None)
            with QSignalBlocker(self.profile_combo):
                self.profile_combo.clear()
                for identifier in self.profiles:
                    self.profile_combo.addItem(self._profile_names[identifier], identifier)
                index = self.profile_combo.findData(current)
                self.profile_combo.setCurrentIndex(index if index >= 0 else 0)
            if index >= 0 and previous == self.profiles.get(current):
                self._update_controls()
            else:
                self._profile_changed()
        except (OSError, ValueError, TypeError, KeyError) as error:
            QMessageBox.warning(self, "DMS Connections Unavailable", str(error))

    def _create_connector(
        self, profile: Mapping[str, object], credentials: Mapping[str, str],
    ) -> tuple[UniversalDmsConnector, MemoryCredentialProvider]:
        identifier = str(profile["profile_id"])
        if identifier in self._builtin_profiles:
            return self.connector_factory(profile, credentials)
        if self._custom_security_policy is not None:
            return _independently_approved_connector(profile, credentials, self._custom_security_policy)
        policy = _user_managed_policy(profile)
        if self._user_confirmations.get(identifier) != profile_digest(profile):
            raise ProfileError("Confirm this user-managed connection before connecting.")
        return _connector_with_policy(profile, credentials, policy)

    def _confirm_user_managed(self, profile: Mapping[str, object]) -> bool:
        identifier = str(profile["profile_id"])
        if identifier in self._builtin_profiles or self._custom_security_policy is not None:
            return True
        try:
            _user_managed_policy(profile)
            digest = profile_digest(profile)
        except (ProfileError, ValueError) as error:
            self.status_label.setText("Configuration invalid: " + str(error))
            return False
        if self._user_confirmations.get(identifier) == digest:
            return True
        authentication = str(profile["authentication"]["mode"]).replace("_", " ")
        answer = QMessageBox.question(
            self, "Confirm User-Managed Connection",
            "Destination: {}\nAuthentication: {}\n\n"
            "URV cannot verify the behavior of remote endpoints. Use read-only or least-privilege "
            "credentials and verify the destination before continuing.".format(
                profile["connection"]["base_url"], authentication),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.status_label.setText("Connection not confirmed.")
            return False
        self._user_confirmations[identifier] = digest
        return True

    @staticmethod
    def _verify_custom_connection(connector: UniversalDmsConnector, profile: Mapping[str, object]) -> None:
        auth = profile["authentication"]
        if auth["mode"] != "username_password_session" and not auth.get("validate_with"):
            if not connector.capabilities.discovery or not connector.capabilities.pagination:
                raise ProfileError("This profile needs a credential validation operation or paginated discovery.")
            connector.search(SearchQuery(page_size=1))

    def _search_page_size(self) -> int | None:
        profile = self._selected_profile()
        if profile is None or not profile["capabilities"]["pagination"]:
            return None
        pagination = profile["operations"]["search"]["pagination"]
        return min(self.page_size, int(pagination["page_size_max"]))

    def _selected_profile(self) -> dict[str, object] | None:
        profile_id = self.profile_combo.currentData()
        return self.profiles.get(profile_id) if isinstance(profile_id, str) else None

    @property
    def connector(self) -> UniversalDmsConnector | None:
        session = self.sessions.get(str(self.profile_combo.currentData()))
        return session[0] if session else None

    @property
    def credential_provider(self) -> MemoryCredentialProvider | None:
        session = self.sessions.get(str(self.profile_combo.currentData()))
        return session[1] if session else None

    def _profile_changed(self, *_args: object) -> None:
        for editor in self._credential_inputs.values():
            editor.clear()
        while self.credential_form.rowCount():
            self.credential_form.removeRow(0)
        self._credential_inputs.clear()
        profile = self._selected_profile()
        if profile is not None:
            for label, slot, secret in _credential_fields(profile):
                editor = QLineEdit()
                editor.setObjectName("dmsCredential_" + slot.replace(".", "_"))
                if secret:
                    editor.setEchoMode(QLineEdit.EchoMode.Password)
                self.credential_form.addRow(label, editor)
                self._credential_inputs[slot] = editor
            if self.connector is None:
                identifier = str(profile["profile_id"])
                if identifier not in self._builtin_profiles and identifier not in self._custom_approved:
                    if self._custom_security_policy is not None:
                        self.status_label.setText("This connection requires independent administrator endpoint approval.")
                    else:
                        error = self._custom_errors.get(identifier, "Unknown error.")
                        self.status_label.setText(error if error.startswith("Not configured:") else
                                                  "Configuration invalid: " + error)
                elif identifier not in self._builtin_profiles and self._custom_security_policy is None:
                    self.status_label.setText("User-managed: Ready to test. Credentials are required.")
                else:
                    self.status_label.setText(
                        "Selected " + self._profile_names[identifier] + ". Credentials are required to connect."
                    )
            else:
                mode = "User-managed: Active. " if (
                    str(profile["profile_id"]) not in self._builtin_profiles
                    and self._custom_security_policy is None
                ) else ""
                self.status_label.setText(mode + "Connected to " + self._profile_names[str(profile["profile_id"])] + ".")
        self._show_capabilities()
        self._clear_results(clear_selection=True)
        self._update_controls()

    def _credentials(self) -> dict[str, str]:
        values = {slot: editor.text() for slot, editor in self._credential_inputs.items()}
        if not values or any(not value for value in values.values()):
            raise ValueError("Enter all required credentials.")
        return values

    def _start_operation(
        self,
        operation: str,
        callback: Callable[[], object],
        handler: Callable[[object, str], None],
        status: str,
    ) -> None:
        if self._active_task is not None:
            return
        task = _DmsOperationTask(operation, callback)
        self._active_task = task
        self._pending_handler = handler
        task.signals.completed.connect(self._operation_completed)
        self.status_label.setText(status)
        self._update_controls()
        QThreadPool.globalInstance().start(task)

    def _operation_completed(
        self,
        task: _DmsOperationTask,
        _operation: str,
        result: object,
        error: str,
    ) -> None:
        if task is not self._active_task:
            return
        handler = self._pending_handler
        self._active_task = None
        self._pending_handler = None
        if handler is not None:
            handler(result, error)
        self._update_controls()

    def _test_connection(self) -> None:
        profile = self._selected_profile()
        if profile is None:
            self.status_label.setText("Select a DMS profile.")
            return
        try:
            credentials = self._credentials()
        except ValueError as error:
            self.status_label.setText(str(error))
            return
        if not self._confirm_user_managed(profile):
            return

        def verify() -> bool:
            connector, provider = self._create_connector(profile, credentials)
            try:
                connector.connect()
                if str(profile["profile_id"]) not in self._builtin_profiles:
                    self._verify_custom_connection(connector, profile)
                return True
            finally:
                connector.disconnect()
                provider.close()

        self._start_operation(
            "test_connection",
            verify,
            lambda result, error: self.status_label.setText(
                ("Connection test failed: " + error) if error else (
                    "Connection test succeeded. Ready to activate: click Connect."
                    if result else "Connection test failed."
                )
            ),
            "Testing the DMS connection...",
        )

    def _connect(self) -> None:
        profile = self._selected_profile()
        if profile is None:
            self.status_label.setText("Select a DMS profile.")
            return
        try:
            credentials = self._credentials()
        except ValueError as error:
            self.status_label.setText(str(error))
            return
        if not self._confirm_user_managed(profile):
            return

        def connect() -> tuple[UniversalDmsConnector, MemoryCredentialProvider]:
            connector, provider = self._create_connector(profile, credentials)
            try:
                connector.connect()
                if str(profile["profile_id"]) not in self._builtin_profiles:
                    self._verify_custom_connection(connector, profile)
            except Exception:
                connector.disconnect()
                provider.close()
                raise
            return connector, provider

        def completed(result: object, error: str) -> None:
            if error:
                self.status_label.setText(error)
                return
            if (
                not isinstance(result, tuple)
                or len(result) != 2
                or not isinstance(result[0], UniversalDmsConnector)
                or not isinstance(result[1], MemoryCredentialProvider)
            ):
                self.status_label.setText("The DMS connector returned an invalid connection.")
                return
            try:
                self.sessions.add(
                    str(profile["profile_id"]), result[0], result[1],
                    policy_context=self._custom_security_policy if str(profile["profile_id"])
                    not in self._builtin_profiles else None,
                )
            except ValueError as exception:
                result[0].disconnect()
                result[1].close()
                self.status_label.setText(str(exception))
                return
            for editor in self._credential_inputs.values():
                editor.clear()
            self._show_capabilities()
            profile_name = self._profile_names[str(profile["profile_id"])]
            mode = "User-managed: Active. " if (
                str(profile["profile_id"]) not in self._builtin_profiles
                and self._custom_security_policy is None
            ) else ""
            self.status_label.setText(mode + "Connected to " + profile_name + ".")
            self._clear_results(clear_selection=True)
            self.search_input.setFocus()
            self.session_changed.emit(str(profile["profile_id"]))

        self._start_operation(
            "connect", connect, completed, "Connecting to the DMS..."
        )

    def _disconnect(self) -> None:
        if self._active_task is not None or self._opening_document:
            return
        profile_id = str(self.profile_combo.currentData())
        self.sessions.disconnect(profile_id)
        self.capabilities_label.clear()
        self._clear_results(clear_selection=True)
        self.status_label.setText("Disconnected. Credentials and session tokens were cleared.")
        self._update_controls()
        self.session_changed.emit(profile_id)

    def _search(self) -> None:
        connector = self.connector
        if connector is None:
            self.status_label.setText("Connect to a DMS before browsing documents.")
            return
        text = self.search_input.text().strip()
        page_size = self._search_page_size()
        self._clear_results()

        def search() -> SearchPage:
            return connector.search(
                SearchQuery(text=text, page_size=page_size)
            )

        self._start_operation(
            "search",
            search,
            lambda result, error: self._show_search_page(result, error, append=False),
            "Searching the DMS...",
        )

    def _query_changed(self, _text: str) -> None:
        if self._records or self._next_cursor is not None:
            self._clear_results()
            if self.connector is not None:
                self.status_label.setText(
                    "Search changed. Run Browse / Search to load matching records."
                )
            self._update_controls()

    def _load_more(self) -> None:
        connector = self.connector
        cursor = self._next_cursor
        if connector is None or cursor is None:
            return
        query_text = self.search_input.text().strip()
        page_size = self._search_page_size()

        def search() -> SearchPage:
            return connector.search(
                SearchQuery(text=query_text, page_size=page_size, cursor=cursor)
            )

        self._start_operation(
            "next_page",
            search,
            lambda result, error: self._show_search_page(result, error, append=True),
            "Loading the next DMS page...",
        )

    def _show_search_page(
        self,
        result: object,
        error: str,
        *,
        append: bool,
    ) -> None:
        if error:
            self.status_label.setText(error)
            return
        if not isinstance(result, SearchPage):
            self.status_label.setText("The DMS returned an invalid search response.")
            return
        self._next_cursor = result.next_cursor
        known_identities = {existing.identity for existing in self._records}
        for record in result.records:
            if record.identity in known_identities:
                self.status_label.setText("The DMS returned a duplicate document identity.")
                return
            known_identities.add(record.identity)
            self._records.append(record)
            row = self.results_table.rowCount()
            self.results_table.insertRow(row)
            values = (
                _normalized_text(record, "title", record.identity.document_id),
                _normalized_text(record, "document_number"),
                _normalized_text(record, "document_type"),
                _normalized_text(record, "status"),
                record.identity.version_id or "Not supplied",
                _date_text(record),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, record)
                self.results_table.setItem(row, column, item)
            if record.identity in self._selected_records:
                self._selected_records[record.identity] = record
                self.results_table.selectionModel().select(
                    self.results_table.model().index(row, 0),
                    QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
                )
        if not append and self.results_table.rowCount():
            flags = (QItemSelectionModel.SelectionFlag.NoUpdate if self._selected_records
                     else QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)
            self.results_table.setCurrentCell(0, 0, flags)
        if result.total is None:
            count_text = str(len(self._records)) + " documents loaded"
        else:
            count_text = "{} of {} documents loaded".format(
                len(self._records), result.total
            )
        self.status_label.setText(
            count_text + ("." if self._next_cursor is None else "; more results are available.")
        )
        self.search_page_loaded.emit(str(self.profile_combo.currentData()), result.records)
        self._update_controls()

    def _selection_changed(self, row: int, *_args: object) -> None:
        if not 0 <= row < len(self._records):
            self._selected_record = None
            self.metadata_view.clear()
            self._reset_versions()
            self._update_controls()
            return
        record = self._records[row]
        self._selected_record = record
        self.metadata_view.setPlainText(format_dms_metadata(record))
        self._reset_versions()
        self.version_combo.addItem(
            "Selected document" if record.identity.version_id is None
            else "Selected version " + record.identity.version_id,
            record.identity,
        )
        self._update_controls()

    def _document_selection_changed(self, selected: QItemSelection, deselected: QItemSelection) -> None:
        for selection, add in ((deselected, False), (selected, True)):
            for row in {index.row() for index in selection.indexes()}:
                if 0 <= row < len(self._records):
                    record = self._records[row]
                    if add:
                        self._selected_records[record.identity] = record
                    else:
                        self._selected_records.pop(record.identity, None)
        self._update_controls()

    def _clear_document_selection(self) -> None:
        self.results_table.clearSelection()
        self._selected_records.clear()
        self._update_controls()

    def _refresh_metadata(self) -> None:
        connector = self.connector
        identity = self._selected_identity()
        row = self.results_table.currentRow()
        if connector is None or identity is None or row < 0:
            return

        def refresh() -> DocumentMetadata:
            return connector.get_metadata(identity)

        def completed(result: object, error: str) -> None:
            if error:
                self.status_label.setText(error)
                return
            if not isinstance(result, DocumentMetadata):
                self.status_label.setText("The DMS returned invalid document metadata.")
                return
            self._records[row] = result
            if result.identity in self._selected_records:
                self._selected_records[result.identity] = result
            title_item = self.results_table.item(row, 0)
            if title_item is not None:
                title_item.setData(Qt.ItemDataRole.UserRole, result)
            self._selected_record = result
            self.metadata_view.setPlainText(format_dms_metadata(result))
            self.status_label.setText("Metadata refreshed from the source system.")

        self._start_operation(
            "metadata", refresh, completed, "Retrieving source metadata..."
        )

    def _load_versions(self) -> None:
        connector = self.connector
        record = self._selected_record
        if connector is None or record is None:
            return
        if not connector.capabilities.version_history:
            self.status_label.setText("Version history is not supported by this DMS profile.")
            return
        identity = record.identity
        base_identity = DocumentIdentity(
            profile_id=identity.profile_id,
            source_system=identity.source_system,
            repository_id=identity.repository_id,
            document_id=identity.document_id,
        )

        def history() -> tuple[DocumentIdentity, ...]:
            return connector.list_versions(base_identity)

        def completed(result: object, error: str) -> None:
            if error:
                self.status_label.setText(error)
                return
            if not isinstance(result, tuple) or not all(
                isinstance(item, DocumentIdentity) for item in result
            ):
                self.status_label.setText("The DMS returned invalid version history.")
                return
            current_identity = self._selected_record.identity if self._selected_record else None
            self.version_combo.blockSignals(True)
            self.version_combo.clear()
            if current_identity is not None and current_identity.version_id is None:
                self.version_combo.addItem("Current document", current_identity)
            for version in result:
                self.version_combo.addItem("Version " + str(version.version_id), version)
            if current_identity is not None and current_identity.version_id is not None:
                index = next(
                    (
                        position for position in range(self.version_combo.count())
                        if self.version_combo.itemData(position) == current_identity
                    ),
                    -1,
                )
                if index >= 0:
                    self.version_combo.setCurrentIndex(index)
            self.version_combo.blockSignals(False)
            self.status_label.setText(
                "{} version record(s) loaded.".format(len(result))
            )
            self._update_controls()

        self._start_operation(
            "history", history, completed, "Retrieving version history..."
        )

    def _retrieve_selected(self) -> None:
        identity = self._selected_identity()
        if identity is not None:
            self.retrieve_identity(identity)

    def _add_selected_to_product(self) -> None:
        if not self._selected_records:
            self.status_label.setText("Select valid document rows before adding them to a product.")
            return
        self.add_to_product_requested.emit(str(self.profile_combo.currentData()), tuple(self._selected_records.values()))

    def retrieve_identity(self, identity: DocumentIdentity) -> None:
        connector = self.connector
        if connector is None or self._active_task is not None or self._opening_document:
            return
        if not connector.capabilities.document_download:
            self.status_label.setText("Document retrieval is not supported by this DMS profile.")
            return
        if identity.version_id is not None and not connector.capabilities.exact_version_retrieval:
            self.status_label.setText(
                "Historical version retrieval is unavailable; the source cannot verify that version."
            )
            return

        def retrieve() -> DmsRetrievedDocument:
            metadata = connector.get_metadata(identity)
            download = connector.download(identity, limit=MAX_FILE_BYTES)
            title = _normalized_text(metadata, "title", identity.document_id)
            name = _document_name(title, download.content_type)
            return DmsRetrievedDocument(
                profile_id=identity.profile_id,
                name=name,
                metadata=metadata,
                download=download,
            )

        def completed(result: object, error: str) -> None:
            if error:
                self.status_label.setText(error)
                return
            if not isinstance(result, DmsRetrievedDocument):
                self.status_label.setText("Document retrieval failed: the DMS returned an invalid document.")
                return
            self._opening_document = True
            self.status_label.setText("Document retrieved. Opening it in the viewer...")
            self.open_document_requested.emit(result)

        self._start_operation(
            "download", retrieve, completed, "Retrieving the selected document..."
        )

    def _selected_identity(self) -> DocumentIdentity | None:
        identity = self.version_combo.currentData()
        if isinstance(identity, DocumentIdentity):
            return identity
        return self._selected_record.identity if self._selected_record else None

    def _version_changed(self, *_args: object) -> None:
        identity = self._selected_identity()
        connector = self.connector
        if (
            identity is not None
            and identity.version_id is not None
            and connector is not None
            and not connector.capabilities.exact_version_retrieval
        ):
            self.status_label.setText(
                "This source exposes version history but cannot retrieve an exact historical version."
            )
        self._update_controls()

    def _show_capabilities(self) -> None:
        if self.connector is None:
            self.capabilities_label.clear()
            return
        capabilities = self.connector.capabilities
        supported = [
            label for enabled, label in (
                (capabilities.discovery, "document discovery"),
                (capabilities.metadata_search, "metadata search"),
                (capabilities.full_text_search, "full-text search"),
                (capabilities.pagination, "pagination"),
                (capabilities.version_history, "version history"),
                (capabilities.exact_version_retrieval, "exact-version retrieval"),
                (capabilities.document_download, "document download"),
            )
            if enabled
        ]
        unavailable = [
            label for enabled, label in (
                (capabilities.full_text_search, "full-text search"),
                (capabilities.version_history, "version history"),
                (capabilities.exact_version_retrieval, "exact-version retrieval"),
                (capabilities.document_download, "document download"),
            )
            if not enabled
        ]
        self.capabilities_label.setText(
            "Supported: " + (", ".join(supported) or "none")
            + ". Not supported: " + (", ".join(unavailable) or "none") + "."
        )

    def _reset_versions(self) -> None:
        self.version_combo.blockSignals(True)
        self.version_combo.clear()
        self.version_combo.blockSignals(False)

    def _clear_results(self, *, clear_selection: bool = False) -> None:
        with QSignalBlocker(self.results_table.selectionModel()):
            self.results_table.setRowCount(0)
        self._records.clear()
        self._next_cursor = None
        self._selected_record = None
        if clear_selection:
            self._selected_records.clear()
        self.metadata_view.clear()
        self._reset_versions()

    def _update_controls(self) -> None:
        busy = self._active_task is not None or self._opening_document or self._adding_to_products
        connected = self.connector is not None
        profile = self._selected_profile()
        identifier = str(self.profile_combo.currentData())
        approved = identifier in self._builtin_profiles or identifier in self._custom_approved
        self.profile_combo.setEnabled(not busy)
        self.manage_connections_button.setEnabled(not busy and self._connection_store is not None)
        for editor in self._credential_inputs.values():
            editor.setEnabled(not busy and not connected)
        self.test_connection_button.setEnabled(not busy and not connected and profile is not None and approved)
        self.connect_button.setEnabled(not busy and not connected and profile is not None and approved)
        self.disconnect_button.setEnabled(not busy and connected)
        self.search_input.setEnabled(not busy and connected)
        self.search_button.setEnabled(not busy and connected)
        self.load_more_button.setEnabled(not busy and connected and self._next_cursor is not None)
        selected = self._selected_record is not None
        selected_count = len(self._selected_records)
        displayed_count = len(self.results_table.selectionModel().selectedRows())
        self.selection_count_label.setText(
            "{} selected ({} displayed); Select All applies only to loaded documents.".format(
                selected_count, displayed_count)
        )
        self.select_displayed_button.setEnabled(not busy and bool(self._records))
        self.clear_selection_button.setEnabled(not busy and bool(selected_count))
        self.results_table.setEnabled(not busy and connected)
        self.add_to_product_button.setEnabled(not busy and connected and bool(selected_count))
        self.refresh_metadata_button.setEnabled(not busy and connected and selected)
        self.load_versions_button.setEnabled(
            not busy and connected and selected
            and bool(self.connector and self.connector.capabilities.version_history)
        )
        identity = self._selected_identity()
        can_retrieve = bool(
            connected
            and selected
            and self.connector
            and self.connector.capabilities.document_download
            and (
                identity is None
                or identity.version_id is None
                or self.connector.capabilities.exact_version_retrieval
            )
        )
        self.retrieve_button.setEnabled(not busy and can_retrieve)
        self.version_combo.setEnabled(not busy and connected and selected)
        self.close_button.setEnabled(not busy)

    def document_open_finished(self, error: str = "", *, version_verified: bool = False) -> None:
        self._opening_document = False
        if error:
            self.status_label.setText(error)
            self._update_controls()
            return
        self.status_label.setText(
            "Document opened in the viewer. "
            + ("Version identity verified." if version_verified
               else "Warning: the source did not verify the retrieved version.")
        )
        self._update_controls()
        self.accept()

    def shutdown(self) -> bool:
        if self._active_task is not None or self._opening_document or self._adding_to_products:
            self.status_label.setText("Wait for the current DMS operation to finish.")
            return False
        self.sessions.shutdown()
        return True

    def reject(self) -> None:
        if self._active_task is not None or self._opening_document or self._adding_to_products:
            self.status_label.setText(
                "Wait for the current DMS operation to finish."
            )
            return
        for editor in self._credential_inputs.values():
            editor.clear()
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._active_task is not None or self._opening_document or self._adding_to_products:
            self.status_label.setText(
                "Wait for the current DMS operation to finish."
            )
            event.ignore()
            return
        for editor in self._credential_inputs.values():
            editor.clear()
        event.accept()


def _normalized_text(
    metadata: DocumentMetadata,
    field: str,
    fallback: str = "Not supplied",
) -> str:
    value = metadata.normalized.get(field)
    if value is None or value.state is ValueState.MISSING:
        return fallback
    return _display_value(value.value)


def _date_text(metadata: DocumentMetadata) -> str:
    for field in ("document_date", "effective_date", "version_date", "created_date", "created_at"):
        value = metadata.normalized.get(field)
        if value is not None and value.value is not None:
            return _display_value(value.value)
    return "Not supplied"


def _document_name(title: str, content_type: str | None) -> str:
    name = str(title).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(character for character in name if character.isprintable()).strip()
    name = name[:240] or "DMS document"
    if Path(name).suffix.casefold() not in _CONTENT_SUFFIXES.values():
        suffix = _CONTENT_SUFFIXES.get((content_type or "").casefold())
        if suffix:
            name += suffix
    return name
