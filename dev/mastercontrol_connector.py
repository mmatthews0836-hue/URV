"""Read-only MasterControl connector, validated against the local mock."""

from contextlib import contextmanager
from datetime import date
import hashlib
import http.client
import io
import json
import re
import socket
from typing import Generator
from urllib.parse import quote, urlsplit

from date_evidence import DateConfidence, DateEvidence, DateStatus
from dms_connector import (
    Capabilities, Completeness, ConnectionConfig, Credentials, DmsConnector, DmsError,
    DocumentIdentity, DocumentMetadata, DownloadStream, ErrorCode, NormalizedValue,
    SearchPage, SearchQuery, SessionState, ValueState,
)


_CAPABILITIES = Capabilities(
    discovery=True, metadata_search=True, pagination=True, version_history=True,
    exact_version_retrieval=False, document_download=True,
    search_filters=frozenset({"status", "type", "department"}),
)
_DATE_FIELDS = ("effectiveDate", "versionDate", "uploadDate", "expiryDate")
_RESERVED_REVISIONS = frozenset({
    "released", "released-revision", "current", "latest", "revisions",
    "mainfile", "main-file-as-pdf", "checkout", "checkin",
})
_MAX_JSON_BYTES = 2 * 1024 * 1024


def _invalid() -> DmsError:
    return DmsError(ErrorCode.INVALID_RESPONSE)


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def _json_object(data: bytes) -> dict[str, object]:
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise _invalid() from None
    if not isinstance(value, dict):
        raise _invalid()
    return value


def _length(value: str | None) -> int:
    if value is None or len(value) > 18 or not value.isascii() or not value.isdecimal():
        raise _invalid()
    return int(value)


def _infocard_id(value: object) -> str:
    if type(value) is not int or value <= 0:
        raise _invalid()
    return str(value)


def _revision(value: object) -> str:
    if (not isinstance(value, str) or not value or value != value.strip()
            or value in (".", "..") or len(value) > 1024
            or any(ord(char) < 32 or ord(char) == 127 or char in '/\\%\"' for char in value)):
        raise _invalid()
    return value


def _date_value(field: str, value: object) -> NormalizedValue:
    if value is None:
        return NormalizedValue(None, ValueState.MISSING)
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise _invalid()
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise _invalid() from None
    evidence = DateEvidence(parsed, DateConfidence.UNKNOWN, "MasterControl", field,
                            "Source lifecycle date; not a submission date.", DateStatus.UNKNOWN)
    return NormalizedValue(parsed, ValueState.SOURCE, field, evidence)


def _validate_revisions(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise _invalid()
    result = []
    seen = set()
    for row in value:
        if not isinstance(row, dict):
            raise _invalid()
        revision = _revision(row.get("revision"))
        if revision.casefold() in seen:
            raise _invalid()
        seen.add(revision.casefold())
        if not isinstance(row.get("status"), str) or not row["status"].strip():
            raise _invalid()
        _date_value("date", row.get("date"))
        result.append(row)
    return result


def _validate_card(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise _invalid()
    _infocard_id(value.get("infocardId"))
    _revision(value.get("revision"))
    for field in ("documentNumber", "title", "type", "department", "owner", "status"):
        if not isinstance(value.get(field), str) or not value[field].strip():
            raise _invalid()
    for field in _DATE_FIELDS:
        _date_value(field, value.get(field))
    _validate_revisions(value.get("revisions"))
    return value


class _DownloadReader(io.BufferedIOBase):
    def __init__(self, response: http.client.HTTPResponse, length: int) -> None:
        if length < 5:
            raise _invalid()
        self.response = response
        self.remaining = length
        self.prefix = b""

    def read(self, size: int = -1) -> bytes:
        try:
            data = self.response.read(size)
        except http.client.HTTPException:
            raise _invalid() from None
        if not data and self.remaining:
            raise _invalid()
        self.remaining -= len(data)
        if self.remaining < 0:
            raise _invalid()
        if len(self.prefix) < 5:
            self.prefix += data[:5 - len(self.prefix)]
            if not b"%PDF-".startswith(self.prefix):
                raise _invalid()
        return data


class MasterControlConnector(DmsConnector):
    """InfoCard discovery and current-file retrieval against the MasterControl mock."""

    def __init__(self, config: ConnectionConfig) -> None:
        super().__init__(config)
        if config.source_system.casefold() != "mastercontrol":
            raise ValueError("The connection is not a MasterControl profile.")
        self._api_key: str | None = None
        self._state = SessionState.DISCONNECTED

    @property
    def capabilities(self) -> Capabilities:
        return _CAPABILITIES

    @property
    def session_state(self) -> SessionState:
        return self._state

    def authenticate(self, credentials: Credentials) -> None:
        self.disconnect()
        key = credentials.values.get("api_key")
        if (not isinstance(key, str) or not key or len(key) > 4096
                or any(ord(char) < 33 or ord(char) > 126 for char in key)):
            raise DmsError(ErrorCode.AUTHENTICATION)
        info = self._json_request("/info", key=key)
        account = info.get("account")
        if (not isinstance(info.get("tenant"), str) or not info["tenant"].strip()
                or not isinstance(account, dict)
                or not isinstance(account.get("permissions"), list)
                or not all(isinstance(item, str) for item in account["permissions"])):
            raise _invalid()
        self._api_key = key
        self._state = SessionState.AUTHENTICATED

    def disconnect(self) -> None:
        self._api_key = None
        self._state = SessionState.DISCONNECTED

    def _active_key(self) -> str:
        if self._api_key is None:
            raise DmsError(ErrorCode.AUTHENTICATION)
        return self._api_key

    @contextmanager
    def _response(
        self, path: str, *, key: str | None = None, body: bytes | None = None,
    ) -> Generator[http.client.HTTPResponse, None, None]:
        key = key if key is not None else self._active_key()
        url = urlsplit(self.config.base_url)
        host = url.hostname
        assert host is not None
        connection_type = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        connection = connection_type(host, url.port, timeout=self.config.connect_timeout)
        response: http.client.HTTPResponse | None = None
        try:
            connection.connect()
            if connection.sock is None:
                raise OSError("Connection unavailable.")
            connection.sock.settimeout(self.config.read_timeout)
            headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            connection.request("POST" if body is not None else "GET",
                               url.path.rstrip("/") + path, body=body, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                status = response.status
                if status == 401:
                    self.disconnect()
                if status == 409:
                    data = response.read(64 * 1024 + 1)
                    if len(data) > 64 * 1024 or _json_object(data).get("errorCode") != "DOCUMENT_CHECKED_OUT":
                        raise DmsError(ErrorCode.INVALID_RESPONSE, http_status=status)
                    raise DmsError(ErrorCode.LOCKED, http_status=status)
                code = {
                    401: ErrorCode.AUTHENTICATION, 403: ErrorCode.PERMISSION_DENIED,
                    404: ErrorCode.NOT_FOUND, 405: ErrorCode.UNSUPPORTED,
                }.get(status, ErrorCode.NETWORK if status >= 500 else ErrorCode.INVALID_RESPONSE)
                raise DmsError(code, http_status=status)
            yield response
        except DmsError:
            raise
        except (TimeoutError, socket.timeout):
            raise DmsError(ErrorCode.TIMEOUT) from None
        except http.client.HTTPException:
            raise _invalid() from None
        except OSError:
            raise DmsError(ErrorCode.NETWORK) from None
        finally:
            if response is not None:
                response.close()
            connection.close()

    def _json_request(
        self, path: str, *, key: str | None = None, payload: dict[str, object] | None = None,
    ) -> dict[str, object]:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8") if payload is not None else None
        with self._response(path, key=key, body=body) as response:
            if response.getheader("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise _invalid()
            data = response.read(_MAX_JSON_BYTES + 1)
            length = response.getheader("Content-Length")
            if (len(data) > _MAX_JSON_BYTES or
                    (length is not None and _length(length) != len(data))):
                raise _invalid()
        return _json_object(data)

    def _identity(self, document_id: str, revision: str | None = None) -> DocumentIdentity:
        return DocumentIdentity(self.config.profile_id, self.config.source_system,
                                self.config.repository_id, document_id, revision)

    def _document_path(self, identity: DocumentIdentity) -> str:
        if not re.fullmatch(r"[1-9][0-9]*", identity.document_id):
            raise ValueError("MasterControl document identity must be an InfoCard ID.")
        return "/document/" + identity.document_id

    def _metadata(self, card: dict[str, object], versioned: bool = False) -> DocumentMetadata:
        document_id = _infocard_id(card["infocardId"])
        revision = _revision(card["revision"])
        normalized: dict[str, NormalizedValue] = {}
        for field, source in (
            ("title", "title"), ("document_number", "documentNumber"), ("type", "type"),
            ("department", "department"), ("owner", "owner"), ("status", "status"),
            ("revision", "revision"),
        ):
            normalized[field] = NormalizedValue(card[source], ValueState.SOURCE, source)
        for field in _DATE_FIELDS:
            normalized[field] = _date_value(field, card.get(field))
        return DocumentMetadata(self._identity(document_id, revision if versioned else None), normalized, card)

    def _search(self, query: SearchQuery) -> SearchPage:
        size = query.page_size or 25
        if size > 200:
            raise ValueError("MasterControl page size must be between 1 and 200.")
        if any(not value.strip() for value in query.filters.values()):
            raise ValueError("MasterControl search filters must not be empty.")
        criteria = {"text": query.text, **query.filters}
        fingerprint = hashlib.sha256(json.dumps(
            [self.config.profile_id, self.config.source_system, self.config.repository_id, criteria, size],
            sort_keys=True, ensure_ascii=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        page = 0
        if query.cursor is not None:
            match = re.fullmatch(r"(0|[1-9][0-9]{0,8}):([0-9a-f]{64})", query.cursor)
            if match is None or match.group(2) != fingerprint:
                raise ValueError("Invalid or mismatched MasterControl search cursor.")
            page = int(match.group(1))
        payload: dict[str, object] = {**criteria, "page": page, "size": size}
        data = self._json_request("/document/search", payload=payload)
        total, rows = data.get("total"), data.get("items")
        if (type(total) is not int or total < 0 or type(data.get("page")) is not int
                or data["page"] != page or type(data.get("size")) is not int or data["size"] != size
                or not isinstance(rows, list) or len(rows) != min(size, max(0, total - page * size))):
            raise _invalid()
        records = tuple(self._metadata(_validate_card(row)) for row in rows)
        if len({record.identity for record in records}) != len(records):
            raise _invalid()
        cursor = "{}:{}".format(page + 1, fingerprint) if (page + 1) * size < total else None
        return SearchPage(records, cursor, total, Completeness.UNKNOWN)

    def _get_metadata(self, identity: DocumentIdentity) -> DocumentMetadata:
        path = self._document_path(identity)
        if identity.version_id is not None:
            try:
                revision = _revision(identity.version_id)
            except DmsError:
                raise ValueError("Invalid MasterControl revision identifier.") from None
            if revision.casefold() in _RESERVED_REVISIONS:
                raise DmsError(ErrorCode.UNSUPPORTED)
            path += "/" + quote(revision, safe="")
        card = _validate_card(self._json_request(path))
        if (_infocard_id(card["infocardId"]) != identity.document_id
                or (identity.version_id is not None and card["revision"] != identity.version_id)):
            raise _invalid()
        return self._metadata(card, versioned=identity.version_id is not None)

    def _list_versions(self, identity: DocumentIdentity) -> tuple[DocumentIdentity, ...]:
        result = self._json_request(self._document_path(identity) + "/revisions")
        if _infocard_id(result.get("infocardId")) != identity.document_id:
            raise _invalid()
        if not isinstance(result.get("documentNumber"), str) or not result["documentNumber"].strip():
            raise _invalid()
        current = _revision(result.get("current"))
        revisions = _validate_revisions(result.get("revisions"))
        ids = tuple(_revision(row["revision"]) for row in revisions)
        if current not in ids:
            raise _invalid()
        return tuple(self._identity(identity.document_id, version) for version in ids)

    @contextmanager
    def _open_download(self, identity: DocumentIdentity) -> Generator[DownloadStream, None, None]:
        card = self._get_metadata(identity)
        with self._response(self._document_path(identity) + "/mainFile") as response:
            if response.getheader("X-Mock-Server") != "mastercontrol":
                raise DmsError(ErrorCode.UNSUPPORTED)
            if (response.getheader("X-Mock-Document") != card.original["documentNumber"]
                    or response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
                    != "application/pdf"):
                raise _invalid()
            length = response.getheader("Content-Length")
            yield DownloadStream(identity, _DownloadReader(response, _length(length)), False, "application/pdf")
