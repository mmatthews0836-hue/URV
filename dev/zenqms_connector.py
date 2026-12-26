"""Read-only ZenQMS connector, validated against the local ZenQMS mock."""

from contextlib import contextmanager
from datetime import datetime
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
    exact_version_retrieval=True, document_download=True,
    search_filters=frozenset({"status", "category_id", "key_id", "document_id", "version_id"}),
)
_FILTERS = {
    "status": "status", "category_id": "category_id", "key_id": "key_id",
    "document_id": "document_id", "version_id": "id",
}
_DATE_FIELDS = ("created_at", "updated_at", "approved_at", "effective_at", "retired_at")
_MAX_JSON_BYTES = 2 * 1024 * 1024
_MAX_HISTORY = 10_000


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


def _identifier(value: object) -> str:
    if (not isinstance(value, str) or not value or value != value.strip()
            or value in (".", "..") or len(value) > 1024
            or any(ord(char) < 32 or ord(char) == 127 or char in '/\\"' for char in value)):
        raise _invalid()
    return value


def _query_value(value: str) -> str:
    if (not value or value != value.strip() or len(value) > 1024
            or any(ord(char) < 32 or ord(char) == 127 or char in '\\"' for char in value)):
        raise DmsError(ErrorCode.UNSUPPORTED)
    return '"' + value + '"'


def _date_value(field: str, value: object) -> NormalizedValue:
    if value is None:
        return NormalizedValue(None, ValueState.MISSING)
    if not isinstance(value, str):
        raise _invalid()
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        raise _invalid() from None
    if parsed.utcoffset() is None:
        raise _invalid()
    day = parsed.date()
    evidence = DateEvidence(
        day, DateConfidence.UNKNOWN, "ZenQMS", field,
        "Calendar date in the source timestamp's timezone; not a submission date.",
        DateStatus.UNKNOWN,
    )
    return NormalizedValue(day, ValueState.INFERRED, field, evidence)


def _validated_row(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise _invalid()
    for field in ("id", "document_id", "key_id"):
        _identifier(value.get(field))
    for field in ("name", "status"):
        if not isinstance(value.get(field), str) or not value[field].strip():
            raise _invalid()
    category = value.get("category")
    if not isinstance(category, dict):
        raise _invalid()
    _identifier(category.get("id"))
    for field in ("major", "minor"):
        if type(value.get(field)) is not int or value[field] < 0:
            raise _invalid()
    for field in ("description", "owner"):
        if value.get(field) is not None and not isinstance(value[field], str):
            raise _invalid()
    for field in _DATE_FIELDS:
        _date_value(field, value.get(field))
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


class ZenQMSConnector(DmsConnector):
    """ZenQMS version-search and mock-verified PDF retrieval."""

    def __init__(self, config: ConnectionConfig) -> None:
        super().__init__(config)
        if config.source_system.casefold() != "zenqms":
            raise ValueError("The connection is not a ZenQMS profile.")
        self._token: str | None = None
        self._state = SessionState.DISCONNECTED

    @property
    def capabilities(self) -> Capabilities:
        return _CAPABILITIES

    @property
    def session_state(self) -> SessionState:
        return self._state

    def authenticate(self, credentials: Credentials) -> None:
        self.disconnect()
        token = credentials.values.get("token")
        if (not isinstance(token, str) or not token or len(token) > 4096
                or any(ord(char) < 33 or ord(char) > 126 for char in token)):
            raise DmsError(ErrorCode.AUTHENTICATION)
        self._search_page("", 1, 1, token=token)
        self._token = token
        self._state = SessionState.AUTHENTICATED

    def disconnect(self) -> None:
        self._token = None
        self._state = SessionState.DISCONNECTED

    def _active_token(self) -> str:
        if self._token is None:
            code = ErrorCode.SESSION_EXPIRED if self._state is SessionState.EXPIRED else ErrorCode.AUTHENTICATION
            raise DmsError(code)
        return self._token

    @contextmanager
    def _response(
        self, method: str, path: str, *, body: bytes | None = None, token: str | None = None,
    ) -> Generator[http.client.HTTPResponse, None, None]:
        token = token if token is not None else self._active_token()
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
            headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            connection.request(method, url.path.rstrip("/") + path, body=body, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                self._raise_response_error(response)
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

    def _raise_response_error(self, response: http.client.HTTPResponse) -> None:
        status = response.status
        if status == 401:
            data = response.read(64 * 1024 + 1)
            error_code = None
            if len(data) <= 64 * 1024:
                try:
                    error_code = _json_object(data).get("errorCode")
                except DmsError:
                    pass
            self._token = None
            if error_code == "TOKEN_EXPIRED":
                self._state = SessionState.EXPIRED
                raise DmsError(ErrorCode.SESSION_EXPIRED, http_status=status)
            self._state = SessionState.DISCONNECTED
            raise DmsError(ErrorCode.AUTHENTICATION, http_status=status)
        code = {
            403: ErrorCode.PERMISSION_DENIED, 404: ErrorCode.NOT_FOUND,
            405: ErrorCode.UNSUPPORTED, 423: ErrorCode.LOCKED,
        }.get(status, ErrorCode.NETWORK if status >= 500 else ErrorCode.INVALID_RESPONSE)
        raise DmsError(code, http_status=status)

    def _json_request(
        self, method: str, path: str, payload: dict[str, object] | None = None,
        *, token: str | None = None,
    ) -> dict[str, object]:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8") if payload is not None else None
        with self._response(method, path, body=body, token=token) as response:
            if response.getheader("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise _invalid()
            data = response.read(_MAX_JSON_BYTES + 1)
            if len(data) > _MAX_JSON_BYTES:
                raise _invalid()
            length = response.getheader("Content-Length")
            if length is not None and (not length.isdecimal() or int(length) != len(data)):
                raise _invalid()
            return _json_object(data)

    def _search_page(
        self, expression: str, page: int, size: int, *, token: str | None = None,
    ) -> tuple[list[dict[str, object]], int]:
        payload: dict[str, object] = {
            "search": expression, "query": {"page_size": size, "current_page": page},
        }
        data = self._json_request("POST", "/v2/documents/versions/search", payload, token=token)
        paging, rows = data.get("pagination"), data.get("data")
        if not isinstance(paging, dict) or not isinstance(rows, list):
            raise _invalid()
        total = paging.get("total_records")
        if (type(paging.get("current_page")) is not int or paging["current_page"] != page
                or type(paging.get("page_size")) is not int or paging["page_size"] != size
                or type(total) is not int or total < 0
                or len(rows) != min(size, max(0, total - (page - 1) * size))):
            raise _invalid()
        return [_validated_row(row) for row in rows], total

    def _identity(self, document_id: str, version_id: str | None = None) -> DocumentIdentity:
        return DocumentIdentity(self.config.profile_id, self.config.source_system,
                                self.config.repository_id, document_id, version_id)

    def _metadata(self, row: dict[str, object]) -> DocumentMetadata:
        document_id, version_id = _identifier(row["document_id"]), _identifier(row["id"])
        category = row["category"]
        assert isinstance(category, dict)
        normalized: dict[str, NormalizedValue] = {}
        for field, source in (
            ("title", "name"), ("description", "description"), ("status", "status"),
            ("owner", "owner"), ("key_id", "key_id"), ("version_major", "major"),
            ("version_minor", "minor"),
        ):
            value = row.get(source)
            normalized[field] = (NormalizedValue(None, ValueState.MISSING) if value is None
                                 else NormalizedValue(value, ValueState.SOURCE, source))
        normalized["category_id"] = NormalizedValue(category["id"], ValueState.SOURCE, "category.id")
        for source in _DATE_FIELDS:
            raw = row.get(source)
            normalized[source] = (NormalizedValue(None, ValueState.MISSING) if raw is None
                                  else NormalizedValue(raw, ValueState.SOURCE, source))
            normalized[source + "_date"] = _date_value(source, raw)
        return DocumentMetadata(self._identity(document_id, version_id), normalized, row)

    def _search(self, query: SearchQuery) -> SearchPage:
        size = query.page_size or 10
        if size > 100:
            raise ValueError("ZenQMS page size must be between 1 and 100.")
        clauses = []
        if query.text:
            clauses.append("name:" + _query_value(query.text))
        for key in sorted(query.filters):
            clauses.append(_FILTERS[key] + ":" + _query_value(query.filters[key]))
        expression = " AND ".join(clauses)
        fingerprint = hashlib.sha256(json.dumps(
            [self.config.profile_id, self.config.source_system, self.config.repository_id,
             expression, size], ensure_ascii=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        page = 1
        if query.cursor is not None:
            match = re.fullmatch(r"([1-9][0-9]{0,8}):([0-9a-f]{64})", query.cursor)
            if match is None or match.group(2) != fingerprint:
                raise ValueError("Invalid or mismatched ZenQMS search cursor.")
            page = int(match.group(1))
        rows, total = self._search_page(expression, page, size)
        next_cursor = "{}:{}".format(page + 1, fingerprint) if page * size < total else None
        return SearchPage(tuple(self._metadata(row) for row in rows), next_cursor, total, Completeness.UNKNOWN)

    def resolve_key(self, key: str) -> DocumentIdentity:
        """Resolve a ZenQMS key ID, retaining the server's original document ID."""
        try:
            key = _identifier(key)
        except DmsError:
            raise ValueError("Invalid ZenQMS key.") from None
        data = self._json_request("GET", "/v1/documents/get-by-key/" + quote(key, safe=""))
        document_id = _identifier(data.get("document_id"))
        _identifier(data.get("document_category_id"))
        if not isinstance(data.get("document_versions"), list):
            raise _invalid()
        return self._identity(document_id)

    def _document_rows(self, identity: DocumentIdentity) -> list[dict[str, object]]:
        expression = "document_id:" + _query_value(identity.document_id)
        if identity.version_id is not None:
            expression += " AND id:" + _query_value(identity.version_id)
        result: list[dict[str, object]] = []
        page = 1
        expected_total = None
        while True:
            rows, total = self._search_page(expression, page, 100)
            if expected_total is not None and total != expected_total:
                raise _invalid()
            expected_total = total
            if total > _MAX_HISTORY:
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
            for row in rows:
                if (row["document_id"] != identity.document_id
                        or (identity.version_id is not None and row["id"] != identity.version_id)):
                    raise _invalid()
            result.extend(rows)
            if len(result) > total or (len(result) < total and not rows):
                raise _invalid()
            if len(result) == total:
                break
            page += 1
        if not result:
            raise DmsError(ErrorCode.NOT_FOUND)
        if len({row["id"] for row in result}) != len(result):
            raise _invalid()
        return result

    def _get_metadata(self, identity: DocumentIdentity) -> DocumentMetadata:
        rows = self._document_rows(identity)
        if identity.version_id is not None:
            if len(rows) != 1:
                raise _invalid()
            return self._metadata(rows[0])
        first = self._metadata(rows[0])
        fields = ("title", "description", "owner", "key_id", "category_id")
        if any(any(self._metadata(row).normalized[field] != first.normalized[field] for field in fields)
               for row in rows[1:]):
            raise _invalid()
        return DocumentMetadata(identity, {field: first.normalized[field] for field in fields},
                                {"versions": rows})

    def _list_versions(self, identity: DocumentIdentity) -> tuple[DocumentIdentity, ...]:
        return tuple(self._identity(identity.document_id, _identifier(row["id"]))
                     for row in self._document_rows(identity))

    @contextmanager
    def _open_download(self, identity: DocumentIdentity) -> Generator[DownloadStream, None, None]:
        rows = self._document_rows(identity)
        if identity.version_id is None:
            rows = [row for row in rows if row["status"].casefold() == "effective"]
            if not rows:
                raise DmsError(ErrorCode.NOT_FOUND)
            if len(rows) != 1:
                raise _invalid()
        if len(rows) != 1:
            raise _invalid()
        row = rows[0]
        category = row["category"]
        assert isinstance(category, dict)
        version_id = _identifier(row["id"])
        path = "/v1/documents/{}/document-version/{}/pdf".format(
            quote(_identifier(category["id"]), safe=""), quote(version_id, safe=""),
        )
        with self._response("GET", path) as response:
            if response.getheader("X-Mock-Server") != "zenqms":
                raise DmsError(ErrorCode.UNSUPPORTED)
            if (response.getheader("X-Mock-Document") != row["key_id"]
                    or response.getheader("X-Mock-Version") != "{}.{}".format(row["major"], row["minor"])
                    or response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
                    != "application/pdf"):
                raise _invalid()
            length = response.getheader("Content-Length")
            if length is None or not length.isdecimal():
                raise _invalid()
            yield DownloadStream(self._identity(identity.document_id, version_id),
                                 _DownloadReader(response, int(length)), True, "application/pdf")
