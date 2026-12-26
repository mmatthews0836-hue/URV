"""Vendor-independent, read-only DMS connector contract.

This module provides no network client, credential persistence, or document cache.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from ipaddress import ip_address
import math
from typing import BinaryIO, ContextManager, Mapping, final
from urllib.parse import urlsplit

from date_evidence import DateEvidence, DateStatus
from input_limits import MAX_FILE_BYTES


class ErrorCode(str, Enum):
    AUTHENTICATION = "authentication"
    SESSION_EXPIRED = "session_expired"
    PERMISSION_DENIED = "permission_denied"
    NOT_FOUND = "not_found"
    LOCKED = "locked"
    NETWORK = "network"
    TIMEOUT = "timeout"
    UNSUPPORTED = "unsupported"
    UNSUPPORTED_FORMAT = "unsupported_format"
    INVALID_RESPONSE = "invalid_response"
    LIMIT_EXCEEDED = "limit_exceeded"


_ERROR_MESSAGES = {
    ErrorCode.AUTHENTICATION: "Authentication failed.",
    ErrorCode.SESSION_EXPIRED: "The session has expired.",
    ErrorCode.PERMISSION_DENIED: "Access was denied.",
    ErrorCode.NOT_FOUND: "The requested document or version was not found.",
    ErrorCode.LOCKED: "The document is locked.",
    ErrorCode.NETWORK: "The connection failed.",
    ErrorCode.TIMEOUT: "The request timed out.",
    ErrorCode.UNSUPPORTED: "This operation is not supported.",
    ErrorCode.UNSUPPORTED_FORMAT: "The document format is not permitted by this DMS profile.",
    ErrorCode.INVALID_RESPONSE: "The source returned an invalid response.",
    ErrorCode.LIMIT_EXCEEDED: "The document exceeds the retrieval limit.",
}


class DmsError(Exception):
    """A safe, standardized error; never include vendor response text or secrets."""

    def __init__(self, code: ErrorCode, *, http_status: int | None = None) -> None:
        if not isinstance(code, ErrorCode):
            raise ValueError("Invalid DMS error code.")
        if http_status is not None and (type(http_status) is not int or not 100 <= http_status <= 599):
            raise ValueError("Invalid HTTP status.")
        self.code = code
        self.http_status = http_status
        super().__init__(_ERROR_MESSAGES[code])


def _required(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name + " must be a nonempty string.")


@dataclass(frozen=True)
class ConnectionConfig:
    profile_id: str
    source_system: str
    repository_id: str
    base_url: str = field(repr=False)
    connect_timeout: float = 10.0
    read_timeout: float = 30.0
    allow_mock_http: bool = False

    def __post_init__(self) -> None:
        for name in ("profile_id", "source_system", "repository_id"):
            _required(getattr(self, name), name)
        if not isinstance(self.base_url, str) or any(
            c.isspace() or ord(c) < 32 or c == "\\" for c in self.base_url
        ):
            raise ValueError("Invalid DMS base URL.")
        try:
            url = urlsplit(self.base_url)
            host = url.hostname
            port = url.port
        except ValueError:
            raise ValueError("Invalid DMS base URL.") from None
        if (url.scheme not in ("https", "http") or not host or url.username is not None
                or url.password is not None or url.query or url.fragment
                or (port is not None and port == 0)):
            raise ValueError("Invalid DMS base URL.")
        if type(self.allow_mock_http) is not bool:
            raise ValueError("allow_mock_http must be a boolean.")
        if url.scheme == "http":
            try:
                loopback = ip_address(host).is_loopback
            except ValueError:
                loopback = False
            if not self.allow_mock_http or not loopback:
                raise ValueError("HTTP is permitted only for explicitly configured loopback mocks.")
        for timeout in (self.connect_timeout, self.read_timeout):
            if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                    or not math.isfinite(timeout) or timeout <= 0):
                raise ValueError("Timeouts must be finite positive numbers.")


@dataclass(frozen=True)
class Credentials:
    """Ephemeral connector-specific authentication fields."""

    values: Mapping[str, str] = field(repr=False)


class SessionState(str, Enum):
    DISCONNECTED = "disconnected"
    AUTHENTICATED = "authenticated"
    EXPIRED = "expired"


@dataclass(frozen=True)
class DocumentIdentity:
    profile_id: str
    source_system: str
    repository_id: str
    document_id: str
    version_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("profile_id", "source_system", "repository_id", "document_id"):
            _required(getattr(self, name), name)
        if self.version_id is not None:
            _required(self.version_id, "version_id")


class ValueState(str, Enum):
    MISSING = "missing"
    SOURCE = "source"
    INFERRED = "inferred"
    CONFIRMED = "confirmed"


@dataclass(frozen=True)
class NormalizedValue:
    value: object = field(repr=False)
    state: ValueState
    source_field: str | None = None
    date_evidence: DateEvidence | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.state, ValueState):
            raise ValueError("Invalid normalized value state.")
        if (self.state is ValueState.MISSING) != (self.value is None):
            raise ValueError("Missing values must have no value; other values must be present.")
        if self.source_field is not None:
            _required(self.source_field, "source_field")
        if self.state is ValueState.SOURCE and self.source_field is None:
            raise ValueError("Source values must identify their source field.")
        if self.date_evidence is not None:
            if (not isinstance(self.date_evidence, DateEvidence)
                    or (self.value is not None and
                        (not isinstance(self.value, date) or isinstance(self.value, datetime)))
                    or self.date_evidence.date_value != self.value
                    or ((self.state is ValueState.CONFIRMED)
                        != (self.date_evidence.date_status is DateStatus.VERIFIED))):
                raise ValueError("Date evidence must match the value and verification state.")


@dataclass(frozen=True)
class DocumentMetadata:
    identity: DocumentIdentity
    normalized: Mapping[str, NormalizedValue] = field(repr=False)
    original: Mapping[str, object] = field(repr=False)


@dataclass(frozen=True)
class Capabilities:
    discovery: bool = False
    metadata_search: bool = False
    full_text_search: bool = False
    pagination: bool = False
    version_history: bool = False
    exact_version_retrieval: bool = False
    document_download: bool = False
    search_filters: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if any(type(getattr(self, name)) is not bool for name in (
            "discovery", "metadata_search", "full_text_search", "pagination",
            "version_history", "exact_version_retrieval", "document_download",
        )):
            raise ValueError("Capabilities must be boolean.")
        if self.exact_version_retrieval and not self.document_download:
            raise ValueError("Exact-version retrieval requires document download.")
        if not isinstance(self.search_filters, frozenset):
            raise ValueError("Search filters must be a frozenset.")
        for name in self.search_filters:
            _required(name, "search filter")


class SearchKind(str, Enum):
    METADATA = "metadata"
    FULL_TEXT = "full_text"


@dataclass(frozen=True)
class SearchQuery:
    kind: SearchKind = SearchKind.METADATA
    text: str = field(default="", repr=False)
    filters: Mapping[str, str] = field(default_factory=dict, repr=False)
    page_size: int | None = None
    cursor: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.kind, SearchKind) or not isinstance(self.text, str):
            raise ValueError("Invalid search query.")
        if not isinstance(self.filters, Mapping):
            raise ValueError("Search filters must be a mapping.")
        for key, value in self.filters.items():
            _required(key, "filter name")
            if not isinstance(value, str):
                raise ValueError("Filter values must be strings.")
        if self.page_size is not None and (type(self.page_size) is not int or self.page_size < 1):
            raise ValueError("Page size must be a positive integer.")
        if self.cursor is not None:
            _required(self.cursor, "cursor")


class Completeness(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class SearchPage:
    records: tuple[DocumentMetadata, ...] = field(repr=False)
    next_cursor: str | None = field(default=None, repr=False)
    total: int | None = None
    completeness: Completeness = Completeness.UNKNOWN


@dataclass(frozen=True)
class DownloadStream:
    identity: DocumentIdentity
    stream: BinaryIO = field(repr=False)
    version_verified: bool = False
    content_type: str | None = None


@dataclass(frozen=True)
class Download:
    identity: DocumentIdentity
    content: bytes = field(repr=False)
    version_verified: bool = False
    content_type: str | None = None


def _valid_metadata(metadata: object) -> bool:
    return (
        isinstance(metadata, DocumentMetadata)
        and isinstance(metadata.identity, DocumentIdentity)
        and isinstance(metadata.normalized, Mapping)
        and all(isinstance(key, str) and key.strip() and isinstance(value, NormalizedValue)
                for key, value in metadata.normalized.items())
        and isinstance(metadata.original, Mapping)
        and all(isinstance(key, str) for key in metadata.original)
    )


class DmsConnector(ABC):
    """Template for cooperative connectors; it is not a plugin sandbox."""

    def __init__(self, config: ConnectionConfig) -> None:
        self.config = config

    @property
    @abstractmethod
    def capabilities(self) -> Capabilities:
        """Report capabilities supported by this connection."""

    @property
    @abstractmethod
    def session_state(self) -> SessionState:
        """Report the current authentication state."""

    @abstractmethod
    def authenticate(self, credentials: Credentials) -> None:
        """Authenticate without persisting or logging credentials."""

    @abstractmethod
    def disconnect(self) -> None:
        """Discard the local session and its secrets."""

    def _check_identity(self, identity: DocumentIdentity) -> None:
        if not isinstance(identity, DocumentIdentity) or (
            identity.profile_id, identity.source_system, identity.repository_id
        ) != (
            self.config.profile_id, self.config.source_system, self.config.repository_id
        ):
            raise ValueError("Document identity belongs to a different connection.")

    @final
    def search(self, query: SearchQuery) -> SearchPage:
        capabilities = self.capabilities
        if query.kind is SearchKind.FULL_TEXT:
            supported = capabilities.full_text_search
        elif query.text or query.filters:
            supported = capabilities.metadata_search
        else:
            supported = capabilities.discovery
        if (not supported or not set(query.filters).issubset(capabilities.search_filters)
                or ((query.cursor is not None or query.page_size is not None)
                    and not capabilities.pagination)):
            raise DmsError(ErrorCode.UNSUPPORTED)
        page = self._search(query)
        if (not isinstance(page, SearchPage) or not isinstance(page.records, tuple)
                or not isinstance(page.completeness, Completeness)
                or (page.next_cursor is not None and (
                    not isinstance(page.next_cursor, str) or not page.next_cursor.strip()
                    or not capabilities.pagination))
                or (page.total is not None and (type(page.total) is not int or page.total < 0))):
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        for record in page.records:
            if not _valid_metadata(record):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            try:
                self._check_identity(record.identity)
            except (ValueError, AttributeError):
                raise DmsError(ErrorCode.INVALID_RESPONSE) from None
        return page

    @abstractmethod
    def _search(self, query: SearchQuery) -> SearchPage:
        pass

    @final
    def get_metadata(self, identity: DocumentIdentity) -> DocumentMetadata:
        self._check_identity(identity)
        metadata = self._get_metadata(identity)
        if not _valid_metadata(metadata) or metadata.identity != identity:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        return metadata

    @abstractmethod
    def _get_metadata(self, identity: DocumentIdentity) -> DocumentMetadata:
        pass

    @final
    def list_versions(self, identity: DocumentIdentity) -> tuple[DocumentIdentity, ...]:
        self._check_identity(identity)
        if identity.version_id is not None:
            raise ValueError("Version history requires a document identity.")
        if not self.capabilities.version_history:
            raise DmsError(ErrorCode.UNSUPPORTED)
        versions = self._list_versions(identity)
        if not isinstance(versions, tuple):
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        for version in versions:
            if (not isinstance(version, DocumentIdentity) or version.version_id is None
                    or (version.profile_id, version.source_system, version.repository_id, version.document_id)
                    != (identity.profile_id, identity.source_system, identity.repository_id, identity.document_id)):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
        return versions

    @abstractmethod
    def _list_versions(self, identity: DocumentIdentity) -> tuple[DocumentIdentity, ...]:
        pass

    @final
    def download(self, identity: DocumentIdentity, *, limit: int = MAX_FILE_BYTES) -> Download:
        self._check_identity(identity)
        if type(limit) is not int or not 0 < limit <= MAX_FILE_BYTES:
            raise ValueError("Invalid download limit.")
        if (not self.capabilities.document_download or
                (identity.version_id is not None and not self.capabilities.exact_version_retrieval)):
            raise DmsError(ErrorCode.UNSUPPORTED)
        try:
            with self._open_download(identity) as response:
                if not isinstance(response, DownloadStream):
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                actual = response.identity
                if (not isinstance(actual, DocumentIdentity)
                        or (actual.profile_id, actual.source_system, actual.repository_id, actual.document_id)
                        != (identity.profile_id, identity.source_system, identity.repository_id, identity.document_id)
                        or not callable(getattr(response.stream, "read", None))
                        or (response.content_type is not None and not isinstance(response.content_type, str))
                        or type(response.version_verified) is not bool
                        or (identity.version_id is not None and
                            (actual != identity or not response.version_verified))
                        or (actual.version_id is not None and not response.version_verified)
                        or (response.version_verified and actual.version_id is None)):
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                chunks = []
                total = 0
                while True:
                    chunk = response.stream.read(min(65536, limit + 1 - total))
                    if not isinstance(chunk, bytes):
                        raise DmsError(ErrorCode.INVALID_RESPONSE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > limit:
                        raise DmsError(ErrorCode.LIMIT_EXCEEDED)
                    chunks.append(chunk)
                return Download(actual, b"".join(chunks), response.version_verified, response.content_type)
        except TimeoutError:
            raise DmsError(ErrorCode.TIMEOUT) from None
        except OSError:
            raise DmsError(ErrorCode.NETWORK) from None

    @abstractmethod
    def _open_download(self, identity: DocumentIdentity) -> ContextManager[DownloadStream]:
        """Open a response stream; implementations must close it on exit."""
