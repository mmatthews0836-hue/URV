"""Schema-driven, read-only DMS connector.

Profiles are declarative inputs only. Network access is separately gated by an
administrator-supplied SecurityPolicy and credentials by a CredentialProvider.
"""

from __future__ import annotations

import base64
from contextlib import ExitStack, contextmanager
import contextvars
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import http.client
import ipaddress
import json
import math
from pathlib import Path
import re
import socket
import ssl
import time
from typing import ContextManager, Generator, Iterator, Mapping
from urllib.parse import quote, urlencode, urlsplit

from date_evidence import DateConfidence, DateEvidence, DateStatus
from dms_connector import (
    Capabilities, Completeness, ConnectionConfig, Credentials, DmsConnector, DmsError,
    DocumentIdentity, DocumentMetadata, DownloadStream, ErrorCode, NormalizedValue,
    SearchPage, SearchQuery, SessionState, ValueState,
)
from input_limits import MAX_FILE_BYTES


_PROFILE_SCHEMA = Path(__file__).resolve().parent / "docs" / "DMS_PROFILE_SCHEMA_1.0.json"
_MAX_PROFILE_BYTES = 1024 * 1024
_MAX_ERROR_BYTES = 64 * 1024
_MAX_CURSOR_BYTES = 8192
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_SECRET_LIKE = re.compile(
    r"(?i)(?:bearer\s+[A-Za-z0-9._~+/-]{8,}|(?:api[_-]?key|password|client[_-]?secret)\s*[:=]\s*\S+)"
)
class ProfileError(ValueError):
    """A safe error indicating a profile failed structural or semantic validation."""


class CredentialProviderError(Exception):
    """A credential provider failed without exposing its underlying value."""


def _reject_json_constant(_value: str) -> None:
    raise ValueError("Non-finite JSON numbers are not permitted.")


def _unique_json_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member.")
        result[key] = value
    return result


def _parse_json(data: bytes) -> object:
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_unique_json_pairs,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
        raise DmsError(ErrorCode.INVALID_RESPONSE) from None


def _canonical_json(value: object) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, allow_nan=False, sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        raise ProfileError("The DMS profile is not valid JSON data.") from None


def profile_digest(profile: Mapping[str, object]) -> str:
    """Return a stable digest used by the independent endpoint approval."""
    return hashlib.sha256(_canonical_json(profile)).hexdigest()


def _resolve_schema_ref(root: Mapping[str, object], reference: str) -> object:
    if not reference.startswith("#/"):
        raise ProfileError("The DMS schema contains an unsupported reference.")
    value: object = root
    for token in reference[2:].split("/"):
        key = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(value, Mapping) or key not in value:
            raise ProfileError("The DMS schema contains an unresolved reference.")
        value = value[key]
    return value


def _schema_type_matches(value: object, expected: object) -> bool:
    types = expected if isinstance(expected, list) else [expected]
    checks = {
        "object": lambda item: isinstance(item, dict),
        "array": lambda item: isinstance(item, list),
        "string": lambda item: isinstance(item, str),
        "boolean": lambda item: isinstance(item, bool),
        "null": lambda item: item is None,
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
    }
    return any(checks.get(kind, lambda _item: False)(value) for kind in types)


def _schema_errors(
    value: object,
    schema: Mapping[str, object],
    root: Mapping[str, object],
    location: str = "$",
    depth: int = 0,
) -> list[str]:
    if depth > 80:
        return [location + ": schema nesting exceeds the limit"]
    errors: list[str] = []
    reference = schema.get("$ref")
    if isinstance(reference, str):
        target = _resolve_schema_ref(root, reference)
        if not isinstance(target, Mapping):
            return [location + ": invalid schema reference"]
        errors.extend(_schema_errors(value, target, root, location, depth + 1))
        siblings = {key: item for key, item in schema.items() if key != "$ref"}
        if not siblings:
            return errors
        schema = siblings

    expected_type = schema.get("type")
    if expected_type is not None and not _schema_type_matches(value, expected_type):
        return [location + ": value has the wrong type"]

    if "const" in schema and value != schema["const"]:
        errors.append(location + ": constant constraint failed")
    allowed = schema.get("enum")
    if isinstance(allowed, list) and value not in allowed:
        errors.append(location + ": allowed-value constraint failed")

    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(location + ": string is shorter than permitted")
        if len(value) > schema.get("maxLength", math.inf):
            errors.append(location + ": string is longer than permitted")
        pattern = schema.get("pattern")
        if isinstance(pattern, str):
            try:
                if re.search(pattern, value) is None:
                    errors.append(location + ": string pattern did not match")
            except re.error:
                errors.append(location + ": schema pattern is invalid")
        if schema.get("format") == "uri":
            parsed = urlsplit(value)
            if not parsed.scheme or not parsed.netloc:
                errors.append(location + ": URI format is invalid")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < schema.get("minimum", -math.inf):
            errors.append(location + ": number is below the permitted minimum")
        if value > schema.get("maximum", math.inf):
            errors.append(location + ": number is above the permitted maximum")
        if value <= schema.get("exclusiveMinimum", -math.inf):
            errors.append(location + ": number is below the exclusive minimum")
        if value >= schema.get("exclusiveMaximum", math.inf):
            errors.append(location + ": number is above the exclusive maximum")

    if isinstance(value, dict):
        if len(value) < schema.get("minProperties", 0):
            errors.append(location + ": too few object members")
        if len(value) > schema.get("maxProperties", math.inf):
            errors.append(location + ": too many object members")
        required = schema.get("required", [])
        if isinstance(required, list):
            for name in required:
                if name not in value:
                    errors.append(location + ": a required member is missing")
        properties = schema.get("properties", {})
        if not isinstance(properties, Mapping):
            properties = {}
        additional = schema.get("additionalProperties", None)
        property_names = schema.get("propertyNames")
        for name, child in value.items():
            child_path = location + "." + name
            if isinstance(property_names, Mapping):
                errors.extend(_schema_errors(name, property_names, root, location + ".<key>", depth + 1))
            if name in properties and isinstance(properties[name], Mapping):
                errors.extend(_schema_errors(child, properties[name], root, child_path, depth + 1))
            elif additional is False:
                errors.append(location + ": an undeclared member is present")
            elif isinstance(additional, Mapping):
                errors.extend(_schema_errors(child, additional, root, child_path, depth + 1))

    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(location + ": too few array items")
        if len(value) > schema.get("maxItems", math.inf):
            errors.append(location + ": too many array items")
        if schema.get("uniqueItems") is True:
            encoded = [_canonical_json(item) for item in value]
            if len(set(encoded)) != len(encoded):
                errors.append(location + ": array items must be unique")
        items_schema = schema.get("items")
        if isinstance(items_schema, Mapping):
            for index, child in enumerate(value):
                errors.extend(_schema_errors(child, items_schema, root, f"{location}[{index}]", depth + 1))

    for keyword in ("allOf", "anyOf", "oneOf"):
        branches = schema.get(keyword)
        if not isinstance(branches, list):
            continue
        branch_errors = [
            _schema_errors(value, branch, root, location, depth + 1)
            for branch in branches if isinstance(branch, Mapping)
        ]
        matched = sum(not branch for branch in branch_errors)
        if keyword == "allOf":
            for branch in branch_errors:
                errors.extend(branch)
        elif keyword == "anyOf" and not matched:
            errors.append(location + ": no permitted schema alternative matched")
        elif keyword == "oneOf" and matched != 1:
            errors.append(location + ": schema alternative is ambiguous or invalid")

    forbidden = schema.get("not")
    if isinstance(forbidden, Mapping) and not _schema_errors(value, forbidden, root, location, depth + 1):
        errors.append(location + ": a forbidden schema alternative matched")
    condition = schema.get("if")
    if isinstance(condition, Mapping):
        branch = "then" if not _schema_errors(value, condition, root, location, depth + 1) else "else"
        selected = schema.get(branch)
        if isinstance(selected, Mapping):
            errors.extend(_schema_errors(value, selected, root, location, depth + 1))
    return errors[:40]


def _load_profile_schema(path: Path | None = None) -> dict[str, object]:
    schema_path = path or _PROFILE_SCHEMA
    try:
        raw = schema_path.read_bytes()
    except OSError:
        raise ProfileError("The DMS profile schema is unavailable.") from None
    if len(raw) > _MAX_PROFILE_BYTES:
        raise ProfileError("The DMS profile schema exceeds its size limit.")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
        raise ProfileError("The DMS profile schema is invalid.") from None
    if not isinstance(value, dict) or value.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        raise ProfileError("The DMS profile schema version is unsupported.")
    return value


def _all_requests(profile: Mapping[str, object]) -> list[dict[str, object]]:
    result: list[dict[str, object]] = []

    def add(value: object) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "request" and isinstance(child, dict):
                    result.append(child)
                elif isinstance(child, dict):
                    add(child)
                elif isinstance(child, list):
                    for item in child:
                        add(item)

    authentication = profile.get("authentication", {})
    if isinstance(authentication, dict) and isinstance(authentication.get("login"), dict):
        result.append(authentication["login"])
    add(profile.get("operations", {}))
    add(profile.get("operations", {}).get("download", {}) if isinstance(profile.get("operations"), dict) else {})
    return result


def _walk_values(value: object) -> Iterator[object]:
    yield value
    if isinstance(value, Mapping):
        for child in value.values():
            yield from _walk_values(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            yield from _walk_values(child)


def _typed_refs(value: object) -> Iterator[str]:
    if isinstance(value, Mapping):
        reference = value.get("$ref")
        if isinstance(reference, str):
            yield reference
        for child in value.values():
            yield from _typed_refs(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            yield from _typed_refs(child)


def _validate_profile_semantics(profile: dict[str, object]) -> None:
    connection = profile["connection"]
    authentication = profile["authentication"]
    capabilities = profile["capabilities"]
    operations = profile["operations"]
    if not all(isinstance(item, dict) for item in (connection, authentication, capabilities, operations)):
        raise ProfileError("The DMS profile contains an invalid section.")
    base = urlsplit(connection["base_url"])
    if (base.username is not None or base.password is not None or base.query or base.fragment
            or not base.hostname or not base.path.startswith("/") and base.path):
        raise ProfileError("The DMS base URL contains an unsupported component.")

    role_by_operation = {
        "validate": "validate", "search": "search", "metadata": "metadata", "history": "history",
    }
    for name, role in role_by_operation.items():
        operation = operations.get(name)
        if isinstance(operation, dict):
            for request in _all_requests({"operations": {name: operation}}):
                if request.get("role") != role:
                    raise ProfileError("An operation request has an inconsistent role.")
    for target in operations["download"].values():
        if isinstance(target, dict) and target.get("supported") is True:
            request = target.get("request")
            if not isinstance(request, dict) or request.get("role") != "download":
                raise ProfileError("A download request has an inconsistent role.")
    if authentication["mode"] == "username_password_session":
        login = authentication["login"]
        if login.get("role") != "login" or login.get("method") != "POST":
            raise ProfileError("Session authentication must use a read-only login operation.")

    for request in _all_requests(profile):
        path = request.get("path")
        params = request.get("path_parameters", {})
        if not isinstance(path, str) or not isinstance(params, dict):
            raise ProfileError("A request path or path binding is invalid.")
        placeholders = set(re.findall(r"\{([^{}]+)\}", path))
        if placeholders != set(params):
            raise ProfileError("Request path placeholders and typed bindings do not match.")
        if "//" in path or "?" in path or "#" in path:
            raise ProfileError("A request path is not a relative endpoint template.")
        for reference in _typed_refs(params):
            if reference.startswith(("credential.", "session.")):
                raise ProfileError("Secrets cannot be inserted into request paths.")
        role = request.get("role")
        method = request.get("method")
        if method not in ("GET", "POST") or role not in (
            "validate", "login", "search", "metadata", "history", "download",
        ):
            raise ProfileError("A request uses an unsupported method or operation role.")
        if method == "POST" and role not in ("login", "search", "validate"):
            raise ProfileError("POST is not allowed for this read-only operation role.")
        if request.get("body") is not None and role != "login":
            for reference in _typed_refs(request.get("body")):
                if reference.startswith(("credential.", "session.")):
                    raise ProfileError("Credentials may only appear in authentication.")
        for template in (request.get("query"), request.get("headers")):
            for reference in _typed_refs(template):
                if reference.startswith(("credential.", "session.")):
                    raise ProfileError("Credentials may not appear in URLs or ordinary headers.")

    if authentication["mode"] == "username_password_session":
        aliases = authentication["credentials"]
        refs = list(_typed_refs(authentication["login"].get("body", {})))
        expected = {"credential." + alias for alias in aliases}
        if set(refs) != expected or len(refs) != len(expected):
            raise ProfileError("Every login credential must be referenced exactly once.")
        if any(not isinstance(value, Mapping) or set(value) != {"$ref"}
               for value in _walk_values(authentication["login"].get("body", {}))
               if isinstance(value, Mapping) and "$ref" in value):
            raise ProfileError("Login credentials must use typed credential references.")

    query_builder = operations["search"]["query_builder"]
    fields = query_builder["fields"]
    filter_fields = set(query_builder.get("filter_fields", []))
    if any(name not in fields and name not in filter_fields for name in capabilities["filters"]):
        raise ProfileError("A declared search filter has no configured field mapping.")
    for source in operations["metadata"].values():
        if isinstance(source, dict) and source.get("kind") == "search_lookup":
            if source["operation"] != "operations.search":
                raise ProfileError("A metadata lookup references an unsupported operation.")
            for alias in source["lookup_filters"]:
                if alias not in fields or (alias not in filter_fields and fields[alias] not in filter_fields):
                    raise ProfileError("A metadata lookup filter is not allowlisted for search.")
            aggregate = source.get("aggregate_fields", [])
            if not set(aggregate).issubset(set(profile["metadata"]["fields"])):
                raise ProfileError("A document aggregation names an unmapped field.")
        elif isinstance(source, dict) and source.get("kind") == "history_lookup":
            if source["operation"] != "operations.history":
                raise ProfileError("A version lookup references an unsupported operation.")
    history = operations["history"]
    if isinstance(history, dict) and history.get("kind") == "search_lookup":
        for alias in history["lookup_filters"]:
            if alias not in fields or (alias not in filter_fields and fields[alias] not in filter_fields):
                raise ProfileError("A history lookup filter is not allowlisted for search.")

    pagination = operations["search"]["pagination"]
    if pagination.get("supported", True) is not False:
        if pagination["page_size_default"] > pagination["page_size_max"]:
            raise ProfileError("The default page size exceeds its configured maximum.")

    for value in _walk_values(profile):
        if isinstance(value, str) and _SECRET_LIKE.search(value):
            raise ProfileError("A profile contains a value that resembles a secret.")


def validate_profile(
    profile: Mapping[str, object] | str | Path,
    *,
    schema_path: Path | None = None,
) -> dict[str, object]:
    """Load and validate a JSON profile, including schema-1.0 cross-field rules."""
    if isinstance(profile, (str, Path)):
        try:
            raw = Path(profile).read_bytes()
        except OSError:
            raise ProfileError("The DMS profile cannot be read.") from None
        if len(raw) > _MAX_PROFILE_BYTES:
            raise ProfileError("The DMS profile exceeds its size limit.")
        try:
            value = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_unique_json_pairs,
                parse_constant=_reject_json_constant,
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
            raise ProfileError("The DMS profile is not valid JSON.") from None
    else:
        value = profile
    if not isinstance(value, Mapping):
        raise ProfileError("The DMS profile root must be an object.")
    try:
        snapshot = json.loads(_canonical_json(value).decode("utf-8"), object_pairs_hook=_unique_json_pairs)
    except (json.JSONDecodeError, ValueError):
        raise ProfileError("The DMS profile is not valid JSON data.") from None
    if not isinstance(snapshot, dict):
        raise ProfileError("The DMS profile root must be an object.")
    schema = _load_profile_schema(schema_path)
    errors = _schema_errors(snapshot, schema, schema)
    if errors:
        raise ProfileError("The DMS profile does not match schema 1.0.")
    _validate_profile_semantics(snapshot)
    return snapshot


@dataclass(frozen=True)
class SecurityLimits:
    connect_seconds: float = 30.0
    read_seconds: float = 60.0
    total_seconds: float = 180.0
    response_bytes: int = 2 * 1024 * 1024
    download_bytes: int = MAX_FILE_BYTES
    pages: int = 1000
    records: int = 100_000
    workflow_requests: int = 100


@dataclass(frozen=True)
class ApprovedOperation:
    role: str
    method: str
    path_template: str


@dataclass(frozen=True)
class EndpointApproval:
    """Independent administrator approval for one immutable profile digest."""

    profile_id: str
    origin: str
    profile_sha256: str
    operations: frozenset[ApprovedOperation]
    allow_mock_http: bool = False
    allowed_networks: tuple[str, ...] = ()
    allowed_headers: frozenset[str] = frozenset({"Accept", "Content-Type", "User-Agent"})
    allow_credentials: bool = False

    def __post_init__(self) -> None:
        if not self.profile_id or not re.fullmatch(r"[a-f0-9]{64}", self.profile_sha256):
            raise ValueError("Invalid endpoint approval.")
        parsed = urlsplit(self.origin)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment
                or parsed.username is not None or parsed.password is not None):
            raise ValueError("Invalid approved origin.")
        if type(self.allow_mock_http) is not bool or type(self.allow_credentials) is not bool:
            raise ValueError("Invalid endpoint approval flags.")
        if any(not isinstance(item, ApprovedOperation) for item in self.operations):
            raise ValueError("Invalid approved operation list.")
        for network in self.allowed_networks:
            ipaddress.ip_network(network, strict=False)
        normalized = frozenset(name.casefold() for name in self.allowed_headers)
        if any(not re.fullmatch(r"[a-z0-9-]+", name) for name in normalized):
            raise ValueError("Invalid approved header name.")
        object.__setattr__(self, "origin", _origin(parsed))
        object.__setattr__(self, "allowed_headers", normalized)


def _origin(parsed: object) -> str:
    scheme = parsed.scheme.lower()
    host = parsed.hostname.lower() if parsed.hostname else ""
    port = parsed.port
    if ":" in host and not host.startswith("["):
        host = "[" + host + "]"
    default_port = 443 if scheme == "https" else 80
    suffix = "" if port is None or port == default_port else ":" + str(port)
    return scheme + "://" + host + suffix


def _request_path_template(base_url: str, request: Mapping[str, object]) -> str:
    base_path = urlsplit(base_url).path.rstrip("/")
    return base_path + str(request["path"])


def _profile_route_set(profile: Mapping[str, object]) -> frozenset[ApprovedOperation]:
    routes = set()
    for request in _all_requests(profile):
        routes.add(ApprovedOperation(
            str(request["role"]), str(request["method"]),
            _request_path_template(profile["connection"]["base_url"], request),
        ))
    return frozenset(routes)


class SecurityPolicy:
    """Fail-closed origin, DNS, route, header, and request-limit gate."""

    def __init__(
        self,
        approvals: tuple[EndpointApproval, ...] | list[EndpointApproval],
        *,
        limits: SecurityLimits | None = None,
    ) -> None:
        entries = {}
        for approval in approvals:
            if not isinstance(approval, EndpointApproval) or approval.profile_id in entries:
                raise ValueError("Endpoint approvals must have unique profile identities.")
            entries[approval.profile_id] = approval
        if not entries:
            raise ValueError("At least one explicit endpoint approval is required.")
        self._approvals = entries
        self.limits = limits or SecurityLimits()

    def authorize_profile(self, profile: Mapping[str, object]) -> EndpointApproval:
        profile_id = profile["profile_id"]
        approval = self._approvals.get(profile_id)
        if approval is None:
            raise ProfileError("No independent endpoint approval exists for this profile.")
        base = urlsplit(profile["connection"]["base_url"])
        if approval.origin != _origin(base) or approval.profile_sha256 != profile_digest(profile):
            raise ProfileError("The profile origin or contents do not match administrator approval.")
        expected = _profile_route_set(profile)
        if expected != approval.operations:
            raise ProfileError("The profile requests an endpoint or operation not approved by policy.")
        if profile["authentication"]["mode"] and not approval.allow_credentials:
            raise ProfileError("Policy does not approve sending credentials to this origin.")
        if base.scheme == "http":
            try:
                literal_ip = ipaddress.ip_address(base.hostname)
            except ValueError:
                literal_ip = None
            if (not approval.allow_mock_http or literal_ip is None or not literal_ip.is_loopback):
                raise ProfileError("HTTP is approved only for an explicitly allowed literal loopback mock.")
        configured_headers = set(profile["connection"].get("request_headers", {}))
        for request in _all_requests(profile):
            configured_headers.update(request.get("headers", {}))
            if request.get("encoding"):
                configured_headers.add("Content-Type")
        auth_header = profile["authentication"].get("send_as")
        if isinstance(auth_header, Mapping):
            configured_headers.add(auth_header["name"])
        if not {header.casefold() for header in configured_headers}.issubset(approval.allowed_headers):
            raise ProfileError("The profile requests a header not approved by policy.")
        return approval

    def resolve_address(self, profile: Mapping[str, object], approval: EndpointApproval) -> str:
        parsed = urlsplit(profile["connection"]["base_url"])
        host = parsed.hostname
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if host is None:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        try:
            records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except (OSError, socket.gaierror):
            raise DmsError(ErrorCode.NETWORK) from None
        addresses = []
        for record in records:
            address = record[4][0].split("%", 1)[0]
            if address not in addresses:
                addresses.append(address)
        if not addresses:
            raise DmsError(ErrorCode.NETWORK)
        approved_networks = tuple(ipaddress.ip_network(item, strict=False)
                                  for item in approval.allowed_networks)
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if parsed.scheme == "http":
                if not approval.allow_mock_http or not ip.is_loopback or len(addresses) != 1:
                    raise DmsError(ErrorCode.PERMISSION_DENIED)
            elif not ip.is_global and not any(ip in network for network in approved_networks):
                raise DmsError(ErrorCode.PERMISSION_DENIED)
        return addresses[0]


class SecretLease:
    """Short-lived in-memory secret handle; never prints its value."""

    __slots__ = ("_value", "_closed")

    def __init__(self, value: str) -> None:
        if not isinstance(value, str) or not value:
            raise CredentialProviderError()
        self._value = value
        self._closed = False

    def __repr__(self) -> str:
        return "SecretLease(<redacted>)"

    def reveal_for_request(self) -> str:
        if self._closed:
            raise CredentialProviderError()
        return self._value

    def close(self) -> None:
        self._value = ""
        self._closed = True

    def __enter__(self) -> SecretLease:
        if self._closed:
            raise CredentialProviderError()
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


class CredentialProvider:
    """Interface implemented by in-memory or future operating-system vaults."""

    def resolve(self, profile_id: str, credential_slot: str) -> SecretLease:
        raise NotImplementedError


class MemoryCredentialProvider(CredentialProvider):
    """In-memory provider for tests and explicitly transient development use."""

    def __init__(self, credentials: Mapping[str, str]) -> None:
        self._credentials = dict(credentials)

    def __repr__(self) -> str:
        return "MemoryCredentialProvider(<redacted>)"

    def resolve(self, profile_id: str, credential_slot: str) -> SecretLease:
        del profile_id
        value = self._credentials.get(credential_slot)
        if not isinstance(value, str) or not value:
            raise CredentialProviderError()
        return SecretLease(value)

    def close(self) -> None:
        self._credentials.clear()


@dataclass
class _Workflow:
    deadline: float
    requests: int = 0
    pages: int = 0
    records: int = 0
    depth: int = 1


@dataclass(frozen=True)
class _Cursor:
    fingerprint: str
    mode: str
    next_value: object
    size: int
    count: int
    total: int | None
    seen_tokens: tuple[str, ...] = ()


class _Missing:
    pass


_MISSING = _Missing()


class _ResponseStream:
    def __init__(
        self,
        response: http.client.HTTPResponse,
        sock: socket.socket,
        deadline: float,
        read_timeout: float,
        length: int,
        maximum: int,
        pdf: bool,
    ) -> None:
        if length < 1 or length > maximum:
            raise DmsError(ErrorCode.LIMIT_EXCEEDED)
        self._response = response
        self._sock = sock
        self._deadline = deadline
        self._read_timeout = read_timeout
        self._remaining = length
        self._prefix = b""
        self._pdf = pdf

    def read(self, size: int = -1) -> bytes:
        if self._remaining == 0:
            return b""
        amount = self._remaining if size is None or size < 0 else min(size, self._remaining)
        try:
            remaining_time = self._deadline - time.monotonic()
            if remaining_time <= 0:
                raise DmsError(ErrorCode.TIMEOUT)
            self._sock.settimeout(min(self._read_timeout, remaining_time))
            data = self._response.read(amount)
        except DmsError:
            raise
        except (TimeoutError, socket.timeout):
            raise DmsError(ErrorCode.TIMEOUT) from None
        except (OSError, http.client.HTTPException):
            raise DmsError(ErrorCode.NETWORK) from None
        if not data or len(data) > amount:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        self._remaining -= len(data)
        if self._pdf and len(self._prefix) < 5:
            self._prefix += data[:5 - len(self._prefix)]
            if not b"%PDF-".startswith(self._prefix):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
        return data


class UniversalDmsConnector(DmsConnector):
    """One read-only implementation driven exclusively by schema-1.0 profiles."""

    def __init__(
        self,
        profile: Mapping[str, object] | str | Path,
        *,
        security_policy: SecurityPolicy,
        credential_provider: CredentialProvider,
        schema_path: Path | None = None,
    ) -> None:
        self._profile = validate_profile(profile, schema_path=schema_path)
        if not isinstance(security_policy, SecurityPolicy):
            raise ValueError("An independent security policy is required.")
        if not isinstance(credential_provider, CredentialProvider):
            raise ValueError("A credential provider is required.")
        self._approval = security_policy.authorize_profile(self._profile)
        self._policy = security_policy
        self._credential_provider = credential_provider
        connection = self._profile["connection"]
        timeouts = connection["timeouts"]
        self._profile_limits = connection["limits"]
        self._total_timeout = min(timeouts["total_seconds"], security_policy.limits.total_seconds)
        self._connect_timeout = min(timeouts["connect_seconds"], security_policy.limits.connect_seconds)
        self._read_timeout = min(timeouts["read_seconds"], security_policy.limits.read_seconds)
        self._response_limit = min(
            self._profile_limits["response_bytes"], security_policy.limits.response_bytes,
        )
        self._download_limit = min(
            self._profile_limits["download_bytes"], security_policy.limits.download_bytes, MAX_FILE_BYTES,
        )
        base_url = connection["base_url"]
        super().__init__(ConnectionConfig(
            self._profile["profile_id"], self._profile["source_system"],
            self._profile["repository_id"], base_url,
            connect_timeout=self._connect_timeout, read_timeout=self._read_timeout,
            allow_mock_http=self._approval.allow_mock_http,
        ))
        self._state = SessionState.DISCONNECTED
        self._session_token: str | None = None
        self._inline_credentials: dict[str, str] = {}
        self._workflow_var: contextvars.ContextVar[_Workflow | None] = contextvars.ContextVar(
            "dms_workflow_" + self._profile["profile_id"] + "_" + str(id(self)), default=None,
        )

    def __repr__(self) -> str:
        return "UniversalDmsConnector(profile_id={!r}, source_system={!r})".format(
            self._profile["profile_id"], self._profile["source_system"],
        )

    @property
    def profile(self) -> dict[str, object]:
        return json.loads(_canonical_json(self._profile).decode("utf-8"))

    @property
    def capabilities(self) -> Capabilities:
        declared = self._profile["capabilities"]
        return Capabilities(
            discovery=declared["discovery"],
            metadata_search=declared["metadata_search"],
            full_text_search=declared["full_text_search"],
            pagination=declared["pagination"],
            version_history=declared["version_history"],
            exact_version_retrieval=declared["exact_version_retrieval"],
            document_download=declared["document_download"],
            search_filters=frozenset(declared["filters"]),
        )

    @property
    def session_state(self) -> SessionState:
        return self._state

    def connect(self) -> None:
        """Authenticate through the configured provider, without profile secrets."""
        self.authenticate(Credentials({}))

    def authenticate(self, credentials: Credentials) -> None:
        if not isinstance(credentials, Credentials):
            raise ValueError("Credentials must use the common DMS contract type.")
        self.disconnect()
        if credentials.values:
            if any(not isinstance(key, str) or not isinstance(value, str) or not value
                   for key, value in credentials.values.items()):
                raise DmsError(ErrorCode.AUTHENTICATION)
            auth = self._profile["authentication"]
            declared = {}
            if auth["mode"] == "username_password_session":
                declared.update(auth["credentials"])
            else:
                slot = auth["credential_slot"]
                declared[slot.rsplit(".", 1)[-1]] = slot
            for key, value in credentials.values.items():
                slot = key if key in declared.values() else declared.get(key)
                if slot is None:
                    raise DmsError(ErrorCode.AUTHENTICATION)
                self._inline_credentials[slot] = value
        try:
            with self._workflow_scope():
                if self._profile["authentication"]["mode"] == "username_password_session":
                    self._login(self._workflow())
                else:
                    validate_with = self._profile["authentication"].get("validate_with")
                    if validate_with is not None:
                        operation = self._profile["operations"]["validate"]
                        data, _headers = self._json_operation(
                            operation["request"], {}, self._workflow(), role="validate",
                            use_auth=True, success=operation["success"],
                        )
                        del data
            self._state = SessionState.AUTHENTICATED
        except DmsError:
            self.disconnect()
            raise

    def disconnect(self) -> None:
        self._session_token = None
        self._inline_credentials.clear()
        self._state = SessionState.DISCONNECTED

    @contextmanager
    def _workflow_scope(self) -> Generator[_Workflow, None, None]:
        existing = self._workflow_var.get()
        if existing is not None:
            existing.depth += 1
            try:
                self._check_deadline(existing)
                yield existing
            finally:
                existing.depth -= 1
            return
        context = _Workflow(time.monotonic() + self._total_timeout)
        token = self._workflow_var.set(context)
        try:
            yield context
        finally:
            self._workflow_var.reset(token)

    def _workflow(self) -> _Workflow:
        workflow = self._workflow_var.get()
        if workflow is None:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        self._check_deadline(workflow)
        return workflow

    def _check_deadline(self, workflow: _Workflow) -> None:
        if time.monotonic() >= workflow.deadline:
            raise DmsError(ErrorCode.TIMEOUT)

    def _limits(self, name: str) -> int:
        return min(self._profile_limits[name],
                   getattr(self._policy.limits, name))

    @contextmanager
    def _secret(self, slot: str) -> Generator[str, None, None]:
        inline = self._inline_credentials.get(slot)
        if inline is not None:
            lease = SecretLease(inline)
        else:
            try:
                lease = self._credential_provider.resolve(self.config.profile_id, slot)
            except Exception:
                raise DmsError(ErrorCode.AUTHENTICATION) from None
        if not isinstance(lease, SecretLease):
            raise DmsError(ErrorCode.AUTHENTICATION)
        try:
            value = lease.reveal_for_request()
            if not isinstance(value, str) or not value or _CONTROL_CHARS.search(value):
                raise DmsError(ErrorCode.AUTHENTICATION)
            yield value
        except DmsError:
            raise
        except Exception:
            raise DmsError(ErrorCode.AUTHENTICATION) from None
        finally:
            try:
                lease.close()
            except Exception:
                raise DmsError(ErrorCode.AUTHENTICATION) from None

    def _login(self, workflow: _Workflow) -> None:
        authentication = self._profile["authentication"]
        request = authentication["login"]
        try:
            data, _headers = self._json_operation(
                request, {}, workflow, role="login", use_auth=False,
                success=authentication["success"], allow_credential_refs=True,
            )
            token = _pointer(data, authentication["token_pointer"])
        except DmsError:
            self._session_token = None
            self._state = SessionState.DISCONNECTED
            raise
        if (not isinstance(token, str) or not token or len(token) > 8192
                or _CONTROL_CHARS.search(token)):
            self._session_token = None
            self._state = SessionState.DISCONNECTED
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        self._session_token = token
        self._state = SessionState.AUTHENTICATED

    def _session_expired(self, status: int, data: object, *, role: str) -> bool:
        authentication = self._profile["authentication"]
        if (
            role == "login"
            or authentication["mode"] != "username_password_session"
        ):
            return False
        expiration = authentication["expiration"]
        if status in expiration["on_http_status"]:
            return True
        for mapping in self._profile["errors"]["mappings"]:
            if (mapping["http_status"] == status
                    and mapping.get("to") == "session_expired"
                    and "body_code" in mapping):
                try:
                    value = _pointer(data, mapping["body_code_pointer"])
                except DmsError:
                    value = None
                if value in expiration["on_error_code"]:
                    return True
        return False

    def _error_body(self, response: http.client.HTTPResponse) -> object:
        try:
            raw = response.read(_MAX_ERROR_BYTES + 1)
        except (OSError, http.client.HTTPException, TimeoutError, socket.timeout):
            return None
        if len(raw) > _MAX_ERROR_BYTES:
            return None
        content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            return None
        try:
            return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_pairs)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
            return None

    def _classify_error(self, status: int, body: object) -> DmsError:
        mappings = self._profile["errors"]["mappings"]
        for entry in mappings:
            if entry["http_status"] != status:
                continue
            if "body_code" in entry:
                try:
                    actual = _pointer(body, entry["body_code_pointer"])
                except DmsError:
                    continue
                if actual != entry["body_code"]:
                    continue
            try:
                code = ErrorCode(entry["to"])
            except ValueError:
                code = ErrorCode.INVALID_RESPONSE
            return DmsError(code, http_status=status)
        fallback = self._profile["errors"]["fallback"]
        try:
            code = ErrorCode(fallback)
        except ValueError:
            code = ErrorCode.INVALID_RESPONSE
        return DmsError(code, http_status=status)

    @contextmanager
    def _open_response(
        self,
        request_spec: Mapping[str, object],
        context: Mapping[str, object],
        workflow: _Workflow,
        *,
        role: str,
        use_auth: bool,
        allow_credential_refs: bool = False,
    ) -> Generator[tuple[http.client.HTTPResponse, Mapping[str, object], socket.socket], None, None]:
        for attempt in range(2):
            self._check_deadline(workflow)
            with ExitStack() as auth_context:
                request = self._render_request(
                    request_spec, context, workflow, auth_context,
                    allow_credential_refs=allow_credential_refs,
                )
                route = ApprovedOperation(
                    role, request_spec["method"],
                    _request_path_template(self._profile["connection"]["base_url"], request_spec),
                )
                if route not in self._approval.operations:
                    raise DmsError(ErrorCode.PERMISSION_DENIED)
                workflow.requests += 1
                if workflow.requests > self._limits("workflow_requests"):
                    raise DmsError(ErrorCode.LIMIT_EXCEEDED)
                address = self._policy.resolve_address(self._profile, self._approval)
                self._check_deadline(workflow)
                url = urlsplit(self.config.base_url)
                host = url.hostname
                if host is None:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                port = url.port or (443 if url.scheme == "https" else 80)
                headers = dict(self._profile["connection"].get("request_headers", {}))
                headers.update(request["headers"])
                body = request["body"]
                if request.get("encoding") == "json":
                    body = _canonical_json(body)
                    headers.setdefault("Content-Type", "application/json")
                elif request.get("encoding") == "form":
                    if not isinstance(body, dict):
                        raise DmsError(ErrorCode.INVALID_RESPONSE)
                    body = _encode_parameters(body).encode("ascii")
                    headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
                elif body is not None:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                if use_auth:
                    self._add_auth_header(headers, auth_context)
                if not {name.casefold() for name in headers}.issubset(self._approval.allowed_headers):
                    raise DmsError(ErrorCode.PERMISSION_DENIED)
                connection_class = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
                connection = connection_class(host, port, timeout=self._connect_timeout)
                response = None
                try:
                    sock = socket.create_connection((address, port), timeout=self._connect_timeout)
                    if url.scheme == "https":
                        try:
                            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
                        except ssl.SSLError:
                            sock.close()
                            raise DmsError(ErrorCode.NETWORK) from None
                    remaining = max(0.001, workflow.deadline - time.monotonic())
                    sock.settimeout(min(self._read_timeout, remaining))
                    connection.sock = sock
                    path = url.path.rstrip("/") + request["path"]
                    if request["query"]:
                        path += "?" + _encode_parameters(request["query"])
                    connection.request(request["method"], path, body=body, headers=headers)
                    response = connection.getresponse()
                    status = response.status
                    if status < 200 or status >= 300 or (role == "download" and status != 200):
                        error_body = self._error_body(response)
                        if self._session_expired(status, error_body, role=role):
                            self._session_token = None
                            self._state = SessionState.EXPIRED
                            renewal = self._profile["authentication"].get("renewal")
                            if attempt == 0 and renewal == "reauthenticate_once_on_expiration" and role != "login":
                                self._login(workflow)
                                continue
                            raise DmsError(ErrorCode.SESSION_EXPIRED, http_status=status)
                        raise self._classify_error(status, error_body)
                    self._check_deadline(workflow)
                    yield response, request, sock
                    return
                except DmsError:
                    raise
                except (TimeoutError, socket.timeout):
                    raise DmsError(ErrorCode.TIMEOUT) from None
                except ssl.SSLError:
                    raise DmsError(ErrorCode.NETWORK) from None
                except http.client.HTTPException:
                    raise DmsError(ErrorCode.INVALID_RESPONSE) from None
                except OSError:
                    raise DmsError(ErrorCode.NETWORK) from None
                finally:
                    if response is not None:
                        response.close()
                    connection.close()
        raise DmsError(ErrorCode.SESSION_EXPIRED)

    def _add_auth_header(self, headers: dict[str, str], stack: ExitStack) -> None:
        authentication = self._profile["authentication"]
        definition = authentication["send_as"]
        if authentication["mode"] == "username_password_session":
            token = self._session_token
            if not token:
                raise DmsError(ErrorCode.AUTHENTICATION)
            value = token
        else:
            lease = stack.enter_context(self._secret(authentication["credential_slot"]))
            value = definition["prefix"] + lease
        if _CONTROL_CHARS.search(value):
            raise DmsError(ErrorCode.AUTHENTICATION)
        headers[definition["name"]] = value

    def _render_request(
        self,
        request: Mapping[str, object],
        context: Mapping[str, object],
        workflow: _Workflow,
        stack: ExitStack,
        *,
        allow_credential_refs: bool,
    ) -> dict[str, object]:
        path_template = request["path"]
        params = request.get("path_parameters", {})
        path = path_template
        for name, binding in params.items():
            value = self._resolve_template(binding, context, workflow, stack, allow_credential_refs)
            if not isinstance(value, (str, int)) or isinstance(value, bool):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            segment = str(value)
            if (not segment or segment in (".", "..") or len(segment) > 1024
                    or any(char in segment for char in ("/", "\\", "%", "?", "#"))
                    or _CONTROL_CHARS.search(segment)):
                raise DmsError(ErrorCode.UNSUPPORTED)
            path = path.replace("{" + name + "}", quote(segment, safe=""))
        query = self._render_template(request.get("query", {}), context, workflow,
                                      stack, allow_credential_refs)
        headers = self._render_template(request.get("headers", {}), context, workflow,
                                        stack, allow_credential_refs)
        body = self._render_template(request.get("body"), context, workflow,
                                     stack, allow_credential_refs)
        if not isinstance(query, dict) or not isinstance(headers, dict):
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        query = {key: value for key, value in query.items() if value is not _MISSING}
        headers = {key: _header_value(value) for key, value in headers.items() if value is not _MISSING}
        if body is _MISSING:
            body = None
        if body is not None and not isinstance(body, dict):
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        pagination = self._profile["operations"]["search"]["pagination"]
        if request is self._profile["operations"]["search"]["request"] and pagination.get("mode") == "continuation":
            ctx_page = context.get("page", {})
            continuation = ctx_page.get("continuation") if isinstance(ctx_page, Mapping) else None
            if continuation is not None:
                target = pagination["continuation_input"]
                location = target["location"]
                container = {"query": query, "body": body, "header": headers}[location]
                if container is None:
                    container = {}
                    if location == "body":
                        body = container
                name = target["name"]
                if name in container and container[name] != continuation:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                container[name] = continuation
        return {
            "method": request["method"], "path": path, "query": query,
            "headers": headers, "body": body, "encoding": request.get("encoding"),
        }

    def _resolve_template(
        self,
        value: object,
        context: Mapping[str, object],
        workflow: _Workflow,
        stack: ExitStack,
        allow_credential_refs: bool,
    ) -> object:
        if isinstance(value, dict):
            if set(value) == {"$ref"}:
                reference = value["$ref"]
                if not isinstance(reference, str):
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                parts = reference.split(".")
                if parts[0] == "credential":
                    if not allow_credential_refs or len(parts) != 2:
                        raise DmsError(ErrorCode.PERMISSION_DENIED)
                    authentication = self._profile["authentication"]
                    slot = authentication["credentials"].get(parts[1])
                    if not isinstance(slot, str):
                        raise DmsError(ErrorCode.AUTHENTICATION)
                    lease = stack.enter_context(self._secret(slot))
                    return lease
                current: object = context
                for part in parts:
                    if not isinstance(current, Mapping) or part not in current:
                        return _MISSING
                    current = current[part]
                return current
            if set(value) == {"$operation"} or set(value) == {"$operation", "arguments"}:
                operation = value["$operation"]
                if not isinstance(operation, str):
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                query = context.get("query", {})
                filters = query.get("filters", {}) if isinstance(query, Mapping) else {}
                text = query.get("text", "") if isinstance(query, Mapping) else ""
                if not isinstance(filters, Mapping) or not isinstance(text, str):
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                if operation == "search_expression":
                    return self._build_field_expression(text, filters)
                if operation in ("select_where", "vql_select_where"):
                    return self._build_select_where(text, filters, context.get("page", {}))
                raise DmsError(ErrorCode.UNSUPPORTED)
            rendered = {}
            for key, child in value.items():
                result = self._resolve_template(child, context, workflow, stack, allow_credential_refs)
                if result is not _MISSING:
                    rendered[key] = result
            return rendered
        if isinstance(value, list):
            result = []
            for child in value:
                rendered = self._resolve_template(child, context, workflow, stack, allow_credential_refs)
                if rendered is _MISSING:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                result.append(rendered)
            return result
        return value

    def _render_template(
        self,
        value: object,
        context: Mapping[str, object],
        workflow: _Workflow,
        stack: ExitStack,
        allow_credential_refs: bool,
    ) -> object:
        if value is None:
            return _MISSING
        return self._resolve_template(value, context, workflow, stack, allow_credential_refs)

    def _build_field_expression(self, text: str, filters: Mapping[str, object]) -> str:
        builder = self._profile["operations"]["search"]["query_builder"]
        fields = builder["fields"]
        filter_fields = set(builder.get("filter_fields", []))
        parts = []
        if text:
            for field_name in builder.get("text_fields", []):
                parts.append(_field_clause(field_name, text, builder.get("text_operator", "contains")))
        for name, value in sorted(filters.items()):
            field_name = fields.get(name, name)
            if name not in filter_fields and field_name not in filter_fields:
                raise DmsError(ErrorCode.UNSUPPORTED)
            if not isinstance(value, str) or not value:
                raise ValueError("Search filter values must be nonempty strings.")
            if len(value) > 4096:
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
            parts.append(_field_clause(field_name, value, "equals"))
        join = builder.get("join", "AND")
        return (" " + join + " ").join(parts)

    def _build_select_where(
        self,
        text: str,
        filters: Mapping[str, object],
        page: object,
    ) -> str:
        builder = self._profile["operations"]["search"]["query_builder"]
        fields = builder["fields"]
        allowed = set(builder.get("filter_fields", []))
        clauses = []
        text_operator = builder.get("text_operator", "like")
        for field_name in builder.get("text_fields", []):
            if field_name not in allowed and field_name not in builder.get("select_fields", []):
                raise DmsError(ErrorCode.UNSUPPORTED)
            if text:
                clauses.append(_select_where_clause(field_name, text, text_operator))
        for name, value in sorted(filters.items()):
            field_name = fields.get(name, name)
            if name not in allowed and field_name not in allowed:
                raise DmsError(ErrorCode.UNSUPPORTED)
            if not isinstance(value, str) or not value:
                raise ValueError("Search filter values must be nonempty strings.")
            if len(value) > 4096:
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
            clauses.append(_select_where_clause(field_name, value, "equals"))
        query = "SELECT " + ", ".join(builder["select_fields"]) + " FROM " + builder["target"]
        if clauses:
            query += " WHERE " + (" " + builder.get("join", "AND") + " ").join(clauses)
        if not isinstance(page, Mapping):
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        size = page.get("size", self._profile["operations"]["search"]["pagination"]["page_size_default"])
        offset = page.get("offset", 0)
        if type(size) is not int or type(offset) is not int or size < 1 or offset < 0:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        return query + " LIMIT {} OFFSET {}".format(size, offset)

    def _json_operation(
        self,
        request: Mapping[str, object],
        context: Mapping[str, object],
        workflow: _Workflow,
        *,
        role: str,
        use_auth: bool,
        success: Mapping[str, object] | None = None,
        allow_credential_refs: bool = False,
    ) -> tuple[dict[str, object], Mapping[str, object]]:
        with self._open_response(
            request, context, workflow, role=role, use_auth=use_auth,
            allow_credential_refs=allow_credential_refs,
        ) as (response, _rendered, _sock):
            content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            length = response.getheader("Content-Length")
            if length is not None and (not length.isdecimal() or int(length) > self._response_limit):
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
            data = response.read(self._response_limit + 1)
            if len(data) > self._response_limit:
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
            if length is not None and int(length) != len(data):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            parsed = _parse_json(data)
            if not isinstance(parsed, dict):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            if success is not None and not _condition_matches(parsed, success):
                raise self._classify_error(response.status, parsed)
            return parsed, dict(response.getheaders())

    def _base_context(
        self,
        *,
        query: Mapping[str, object] | None = None,
        page: Mapping[str, object] | None = None,
        identity: DocumentIdentity | None = None,
        record: Mapping[str, object] | None = None,
    ) -> dict[str, object]:
        result: dict[str, object] = {
            "query": dict(query or {}),
            "page": dict(page or {}),
            "record": dict(record or {}),
            "identity": {},
        }
        if identity is not None:
            result["identity"] = {
                "document_id": identity.document_id,
                "version_id": identity.version_id,
            }
        return result

    def _search_page(
        self,
        query_text: str,
        filters: Mapping[str, str],
        size: int,
        state: _Cursor | None,
        workflow: _Workflow,
    ) -> tuple[list[dict[str, object]], int | None, object, int]:
        operation = self._profile["operations"]["search"]
        pagination = operation["pagination"]
        if pagination.get("supported") is False:
            page_context: dict[str, object] = {"size": size}
        else:
            mode = pagination["mode"]
            if state is not None:
                next_value = state.next_value
            elif mode == "continuation":
                next_value = None
            else:
                next_value = pagination["start"]
            if mode == "page":
                page_context = {"index": next_value, "size": size}
            elif mode == "offset":
                page_context = {"offset": next_value, "limit": size, "size": size}
            else:
                page_context = {"size": size, "continuation": next_value}
        ctx = self._base_context(
            query={"text": query_text, "filters": dict(filters)}, page=page_context,
        )
        workflow.pages += 1
        if workflow.pages > self._limits("pages"):
            raise DmsError(ErrorCode.LIMIT_EXCEEDED)
        data, _headers = self._json_operation(
            operation["request"], ctx, workflow, role="search", use_auth=True,
            success=operation["response"].get("success"),
        )
        rows = _pointer(data, operation["response"]["items_pointer"])
        if not isinstance(rows, list) or len(rows) > size:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        workflow.records += len(rows)
        if workflow.records > self._limits("records"):
            raise DmsError(ErrorCode.LIMIT_EXCEEDED)
        total_pointer = operation["response"].get("total_pointer")
        total = None if total_pointer is None else _pointer(data, total_pointer)
        if total is not None and (type(total) is not int or total < 0):
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        next_token = None
        if pagination.get("mode") == "continuation":
            pointer = pagination["continuation_pointer"]
            next_token = _pointer(data, pointer)
            if next_token is not None and (
                not isinstance(next_token, str) or not next_token or len(next_token) > _MAX_CURSOR_BYTES
                or _CONTROL_CHARS.search(next_token)
            ):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
        return rows, total, next_token, len(rows)

    def _search(self, query: SearchQuery) -> SearchPage:
        with self._workflow_scope() as workflow:
            pagination = self._profile["operations"]["search"]["pagination"]
            supported = pagination.get("supported") is not False
            size = query.page_size or pagination.get("page_size_default", 1)
            if not supported:
                size = max(1, min(size, self._limits("records")))
            if type(size) is not int or size < 1:
                raise ValueError("Page size must be a positive integer.")
            if supported and size > min(pagination["page_size_max"], self._limits("records")):
                raise ValueError("Page size exceeds the configured profile limit.")
            fingerprint = _query_fingerprint(self._profile, query, size)
            state = _decode_cursor(query.cursor, fingerprint, pagination["mode"] if supported else "none")
            rows, total, next_token, count = self._search_page(query.text, query.filters, size, state, workflow)
            if len({_hash_identity_row(row) for row in rows}) != len(rows):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            identities = []
            records = []
            for row in rows:
                record, identity = self._metadata_from_row(row)
                if identity in identities:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                identities.append(identity)
                records.append(record)
            cursor = self._next_cursor(
                pagination, state, fingerprint, size, count, total, next_token,
            )
            return SearchPage(tuple(records), cursor, total, Completeness.UNKNOWN)

    def _next_cursor(
        self,
        pagination: Mapping[str, object],
        state: _Cursor | None,
        fingerprint: str,
        size: int,
        count: int,
        total: int | None,
        next_token: object,
    ) -> str | None:
        if pagination.get("supported") is False:
            return None
        mode = pagination["mode"]
        previous_count = state.count if state is not None else 0
        count_total = previous_count + count
        expected_total = state.total if state is not None and state.total is not None else total
        if state is not None and state.total is not None and total is not None and state.total != total:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        if expected_total is not None and count_total > expected_total:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        end = pagination["end_condition"]
        if end == "total_reached":
            if expected_total is None:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            if count_total >= expected_total:
                return None
        elif end == "empty_page" and count == 0:
            return None
        elif end == "continuation_missing" and (mode != "continuation" or next_token is None):
            return None
        seen = state.seen_tokens if state is not None else ()
        if mode == "continuation":
            if next_token is None:
                return None
            token_hash = hashlib.sha256(str(next_token).encode("utf-8")).hexdigest()
            if token_hash in seen or len(seen) >= self._limits("pages"):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            next_value = next_token
            seen = seen + (token_hash,)
        elif mode == "page":
            current = state.next_value if state is not None else pagination["start"]
            next_value = current + 1
        else:
            current = state.next_value if state is not None else pagination["start"]
            next_value = current + count
            if count == 0:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
        return _encode_cursor(_Cursor(
            fingerprint, mode, next_value, size, count_total, expected_total, seen,
        ))

    def _metadata_from_row(
        self, row: Mapping[str, object], *, full_metadata: Mapping[str, object] | None = None,
        result_kind: str | None = None, identity_override: DocumentIdentity | None = None,
    ) -> tuple[DocumentMetadata, DocumentIdentity]:
        metadata_config = self._profile["metadata"]
        document_id_raw = _source_value(metadata_config["document_id"]["from"], row, row, None)
        document_id = _identity_text(document_id_raw)
        version_mapping = metadata_config["version_id"]
        version_raw = None if version_mapping is None else _source_value(
            version_mapping["from"], row, row, None,
        )
        version_id = None if version_raw is None else _identity_text(version_raw)
        kind = result_kind or self._profile["capabilities"]["result_kind"]
        if identity_override is not None:
            if (identity_override.profile_id != self.config.profile_id
                    or identity_override.source_system != self.config.source_system
                    or identity_override.repository_id != self.config.repository_id
                    or identity_override.version_id is None
                    or version_id != identity_override.version_id):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            identity = identity_override
        elif kind == "document":
            identity = self._identity(document_id)
        else:
            if version_id is None:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            identity = self._identity(document_id, version_id)
        normalized = self._normalize_fields(row, row, identity)
        if identity_override is None:
            normalized["document_id"] = self._normalized_identity(
                document_id_raw, metadata_config["document_id"],
            )
        else:
            normalized["document_id"] = NormalizedValue(
                identity.document_id, ValueState.INFERRED, "request_identity.document_id",
            )
        if version_mapping is None or version_raw is None:
            normalized["version_id"] = NormalizedValue(None, ValueState.MISSING, "version_id")
        else:
            normalized["version_id"] = self._normalized_identity(version_raw, version_mapping)
        original = dict(full_metadata if full_metadata is not None else row)
        return DocumentMetadata(identity, normalized, original), identity

    def _normalized_identity(self, raw: object, mapping: Mapping[str, object]) -> NormalizedValue:
        if raw is None:
            return NormalizedValue(None, ValueState.MISSING)
        value = _identity_text(raw)
        state = ValueState(mapping["state"])
        source = _source_label(mapping["from"])
        if not isinstance(raw, str):
            state = ValueState.INFERRED
        return NormalizedValue(value, state, source)

    def _identity(self, document_id: str, version_id: str | None = None) -> DocumentIdentity:
        return DocumentIdentity(
            self.config.profile_id, self.config.source_system, self.config.repository_id,
            document_id, version_id,
        )

    def _normalize_fields(
        self,
        row: Mapping[str, object],
        response: Mapping[str, object],
        identity: DocumentIdentity,
    ) -> dict[str, NormalizedValue]:
        normalized: dict[str, NormalizedValue] = {}
        for name, mapping in self._profile["metadata"]["fields"].items():
            try:
                raw = _source_value(mapping["from"], row, response, identity)
            except DmsError as error:
                if error.code is not ErrorCode.INVALID_RESPONSE:
                    raise
                raw = None
            normalized[name] = _normalize_value(
                raw, mapping, self.config.source_system, _source_label(mapping["from"]),
            )
        return normalized

    def _get_metadata(self, identity: DocumentIdentity) -> DocumentMetadata:
        with self._workflow_scope() as workflow:
            source_kind = "version" if identity.version_id is not None else "document"
            source = self._profile["operations"]["metadata"][source_kind]
            if source["kind"] == "unsupported":
                raise DmsError(ErrorCode.UNSUPPORTED)
            if source["kind"] == "request":
                context = self._base_context(identity=identity)
                data, _headers = self._json_operation(
                    source["request"], context, workflow, role="metadata", use_auth=True,
                )
                root = _pointer(data, source["root_pointer"])
                if not isinstance(root, dict):
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                record, actual = self._metadata_from_row(root, full_metadata=data, result_kind=source_kind)
                if actual != identity:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                return record
            if source["kind"] == "search_lookup":
                rows = self._lookup_search(source, identity, workflow)
                if not rows:
                    raise DmsError(ErrorCode.NOT_FOUND)
                if source["require_single"] and len(rows) != 1:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                if source["aggregation"] == "preserve_matching_rows":
                    if len(rows) != 1:
                        raise DmsError(ErrorCode.INVALID_RESPONSE)
                    record, actual = self._metadata_from_row(rows[0], result_kind="version")
                    if actual != identity:
                        raise DmsError(ErrorCode.INVALID_RESPONSE)
                    return record
                normalized = {}
                for field_name in source["aggregate_fields"]:
                    values = [self._normalize_fields(row, row, identity)[field_name] for row in rows]
                    if any(value != values[0] for value in values[1:]):
                        raise DmsError(ErrorCode.INVALID_RESPONSE)
                    normalized[field_name] = values[0]
                normalized["document_id"] = NormalizedValue(
                    identity.document_id, ValueState.INFERRED, "request_identity.document_id",
                )
                normalized["version_id"] = NormalizedValue(None, ValueState.MISSING, "version_id")
                return DocumentMetadata(identity, normalized, {"rows": rows})
            if source["kind"] == "history_lookup":
                rows = self._history_rows(identity, workflow)
                matches = []
                history = self._profile["operations"]["history"]
                for row in rows:
                    doc_id = _identity_text(_source_value(history["document_id_source"], row, row, identity))
                    version_id = _identity_text(_source_value(history["version_id_source"], row, row, identity))
                    if doc_id == identity.document_id and version_id == identity.version_id:
                        matches.append(row)
                if not matches:
                    raise DmsError(ErrorCode.NOT_FOUND)
                if source["require_single"] and len(matches) != 1:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                record, actual = self._metadata_from_row(
                    matches[0], result_kind="version", identity_override=identity,
                )
                if actual != identity:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                return record
            raise DmsError(ErrorCode.UNSUPPORTED)

    def _lookup_search(
        self,
        source: Mapping[str, object],
        identity: DocumentIdentity,
        workflow: _Workflow,
    ) -> list[dict[str, object]]:
        filters = {
            alias: _identity_lookup(identity, reference)
            for alias, reference in source["lookup_filters"].items()
        }
        rows = self._fetch_search_rows(filters, workflow, require_all=not source["require_single"])
        query_fields = self._profile["operations"]["search"]["query_builder"]["fields"]
        for row in rows:
            for alias, expected in filters.items():
                raw_name = query_fields[alias]
                actual = _field_value(row, raw_name)
                if actual is _MISSING or _identity_text(actual) != expected:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
        return rows

    def _history_rows(
        self,
        identity: DocumentIdentity,
        workflow: _Workflow,
    ) -> list[dict[str, object]]:
        history = self._profile["operations"]["history"]
        if history["kind"] == "unsupported":
            raise DmsError(ErrorCode.UNSUPPORTED)
        if history["kind"] == "request":
            response_data, _headers = self._json_operation(
                history["request"], self._base_context(identity=identity), workflow,
                role="history", use_auth=True,
            )
            rows = _pointer(response_data, history["items_pointer"])
            if not isinstance(rows, list):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
        else:
            response_data = {}
            filters = {
                alias: _identity_lookup(identity, reference)
                for alias, reference in history["lookup_filters"].items()
            }
            rows = self._fetch_search_rows(filters, workflow, require_all=True)
        if history["kind"] == "request":
            workflow.records += len(rows)
            if workflow.records > self._limits("records"):
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
        ids = set()
        for row in rows:
            if not isinstance(row, dict):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            doc_id = _identity_text(_source_value(
                history["document_id_source"], row, response_data, identity,
            ))
            version_id = _identity_text(_source_value(history["version_id_source"], row, row, identity))
            if doc_id != identity.document_id or not version_id:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            if version_id in ids:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            ids.add(version_id)
        if not rows:
            raise DmsError(ErrorCode.NOT_FOUND)
        return rows

    def _fetch_search_rows(
        self,
        filters: Mapping[str, str],
        workflow: _Workflow,
        *,
        require_all: bool,
    ) -> list[dict[str, object]]:
        pagination = self._profile["operations"]["search"]["pagination"]
        if pagination.get("supported") is False:
            rows, total, _continuation, count = self._search_page(
                "", filters, 1, None, workflow,
            )
            if total not in (None, count) or count > 1:
                raise DmsError(ErrorCode.UNSUPPORTED)
            return rows
        size = min(pagination["page_size_max"], pagination["page_size_default"],
                   self._limits("records"))
        mode = pagination["mode"]
        value: object = None if pagination["mode"] == "continuation" else pagination["start"]
        total_expected = None
        count = 0
        rows_result: list[dict[str, object]] = []
        tokens: set[str] = set()
        for _ in range(self._limits("pages")):
            state = _Cursor("lookup", mode, value, size, count, total_expected,
                            tuple(tokens))
            rows, total, next_token, page_count = self._search_page("", filters, size, state, workflow)
            if total_expected is not None and total is not None and total != total_expected:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            if total_expected is None:
                total_expected = total
            if not rows:
                if pagination["end_condition"] == "empty_page":
                    break
                if total_expected is not None and count < total_expected:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                break
            rows_result.extend(rows)
            count += page_count
            if count > self._limits("records"):
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
            end = pagination["end_condition"]
            if end == "total_reached":
                if total_expected is None:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                if count >= total_expected:
                    break
            elif end == "continuation_missing":
                if next_token is None:
                    break
            if mode == "page":
                value += 1
            elif mode == "offset":
                value += page_count
            else:
                if next_token is None:
                    break
                token_hash = hashlib.sha256(next_token.encode("utf-8")).hexdigest()
                if token_hash in tokens:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                tokens.add(token_hash)
                value = next_token
        else:
            raise DmsError(ErrorCode.LIMIT_EXCEEDED)
        if require_all and total_expected is not None and count != total_expected:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        return rows_result

    def _list_versions(self, identity: DocumentIdentity) -> tuple[DocumentIdentity, ...]:
        with self._workflow_scope() as workflow:
            rows = self._history_rows(identity, workflow)
            history = self._profile["operations"]["history"]
            versions = []
            for row in rows:
                version_id = _identity_text(_source_value(history["version_id_source"], row, row, identity))
                versions.append(self._identity(identity.document_id, version_id))
            return tuple(versions)

    def _open_download(self, identity: DocumentIdentity) -> ContextManager[DownloadStream]:
        return self._download_context(identity)

    @contextmanager
    def _download_context(self, identity: DocumentIdentity) -> Generator[DownloadStream, None, None]:
        with self._workflow_scope() as workflow:
            target_name = "version" if identity.version_id is not None else "document"
            target = self._profile["operations"]["download"][target_name]
            if target.get("supported") is not True:
                raise DmsError(ErrorCode.UNSUPPORTED)
            prepared: object
            if target.get("prepare") == "metadata.document":
                prepared = self.get_metadata(self._identity(identity.document_id))
            elif target.get("prepare") == "metadata.version":
                if identity.version_id is None:
                    raise DmsError(ErrorCode.UNSUPPORTED)
                prepared = self.get_metadata(identity)
            elif target.get("prepare") == "operations.history":
                prepared = self._history_rows(self._identity(identity.document_id), workflow)
            else:
                prepared = None
            record: Mapping[str, object] = {}
            actual_identity = identity
            if target.get("select_version") is not None:
                if not isinstance(prepared, list):
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                record = self._select_version(prepared, target["select_version"])
                history = self._profile["operations"]["history"]
                actual_doc = _identity_text(_source_value(
                    history["document_id_source"], record, record, identity,
                ))
                actual_version = _identity_text(_source_value(
                    history["version_id_source"], record, record, identity,
                ))
                if actual_doc != identity.document_id:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                actual_identity = self._identity(actual_doc, actual_version)
            elif isinstance(prepared, DocumentMetadata):
                record = dict(prepared.original)
                for name, value in prepared.normalized.items():
                    if value.value is not None:
                        record.setdefault(name, value.value)
            elif isinstance(prepared, list) and len(prepared) == 1:
                record = prepared[0]
            elif prepared is not None:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            context = self._base_context(identity=actual_identity, record=record)
            request = target["request"]
            with self._open_response(
                request, context, workflow, role="download", use_auth=True,
            ) as (response, _rendered, sock):
                content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type not in self._profile["operations"]["download"]["content_type"]:
                    raise DmsError(ErrorCode.UNSUPPORTED_FORMAT)
                length_text = response.getheader("Content-Length")
                if length_text is None or not length_text.isdecimal():
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                length = int(length_text)
                maximum = min(
                    target.get("maximum_bytes", self._download_limit),
                    self._profile["operations"]["download"]["maximum_bytes"],
                    self._download_limit,
                )
                if length > maximum:
                    raise DmsError(ErrorCode.LIMIT_EXCEEDED)
                for identity_check in target["identity_checks"]:
                    source = identity_check["source"]
                    if isinstance(source, dict):
                        actual = response.getheader(source["header"])
                    else:
                        actual = _pointer(record, source)
                    expected = identity_check["equals"]
                    if isinstance(expected, str):
                        expected_value = expected
                    elif "pointer" in expected:
                        expected_value = _pointer(record, expected["pointer"])
                    else:
                        major = _pointer(record, expected["major_pointer"])
                        minor = _pointer(record, expected["minor_pointer"])
                        expected_value = "{}.{}".format(major, minor)
                    if actual is None or str(actual) != str(expected_value):
                        raise DmsError(ErrorCode.INVALID_RESPONSE)
                verified = target["version_verified"]
                if verified and actual_identity.version_id is None:
                    raise DmsError(ErrorCode.INVALID_RESPONSE)
                stream = _ResponseStream(
                    response, sock, workflow.deadline, self._read_timeout,
                    length, maximum, content_type == "application/pdf",
                )
                yield DownloadStream(
                    actual_identity, stream, verified, content_type,
                )

    def _select_version(
        self,
        rows: list[dict[str, object]],
        selection: Mapping[str, object],
    ) -> Mapping[str, object]:
        matches = [row for row in rows
                   if str(_field_value(row, selection["field"])).casefold()
                   == selection["equals"].casefold()]
        if not matches:
            raise DmsError(ErrorCode.NOT_FOUND)
        for ordering in reversed(selection["order_by"]):
            field_name = ordering["field"]
            kind = ordering["type"]
            reverse = ordering["direction"] == "descending"
            try:
                matches.sort(key=lambda row: _sort_value(_field_value(row, field_name), kind),
                             reverse=reverse)
            except (TypeError, ValueError):
                raise DmsError(ErrorCode.INVALID_RESPONSE) from None
        best = matches[0]
        if selection["require_unique"] and len(matches) > 1:
            if all(_sort_tuple(row, selection["order_by"]) == _sort_tuple(best, selection["order_by"])
                   for row in matches[1:]):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
        return best


def _encode_parameters(parameters: Mapping[str, object]) -> str:
    if not isinstance(parameters, Mapping):
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    pairs = []
    for name, value in parameters.items():
        if not isinstance(name, str) or not name or _CONTROL_CHARS.search(name):
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        if value is None:
            continue
        values = value if isinstance(value, (list, tuple)) else (value,)
        if len(values) > 1000:
            raise DmsError(ErrorCode.LIMIT_EXCEEDED)
        for item in values:
            if isinstance(item, bool):
                text = "true" if item else "false"
            elif isinstance(item, int):
                text = str(item)
            elif isinstance(item, float) and math.isfinite(item):
                text = str(item)
            elif isinstance(item, str):
                text = item
            else:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            if len(text) > 8192:
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
            if _CONTROL_CHARS.search(text):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            pairs.append((name, text))
            if len(pairs) > 1000:
                raise DmsError(ErrorCode.LIMIT_EXCEEDED)
    try:
        return urlencode(pairs)
    except (UnicodeEncodeError, ValueError, TypeError):
        raise DmsError(ErrorCode.INVALID_RESPONSE) from None


def _header_value(value: object) -> str:
    if isinstance(value, bool):
        result = "true" if value else "false"
    elif isinstance(value, float) and not math.isfinite(value):
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
        result = str(value)
    else:
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    if _CONTROL_CHARS.search(result):
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    return result


def _pointer(value: object, pointer: str) -> object:
    if not isinstance(pointer, str):
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    if pointer == "":
        return value
    if not pointer.startswith("/"):
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    current = value
    for segment in pointer[1:].split("/"):
        segment = segment.replace("~1", "/").replace("~0", "~")
        if isinstance(current, Mapping):
            if segment not in current:
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            current = current[segment]
        elif isinstance(current, list):
            if not segment.isdecimal() or (len(segment) > 1 and segment.startswith("0")):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            index = int(segment)
            if index >= len(current):
                raise DmsError(ErrorCode.INVALID_RESPONSE)
            current = current[index]
        else:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
    return current


def _source_value(
    source: object,
    item: Mapping[str, object],
    response: Mapping[str, object],
    identity: DocumentIdentity | None,
) -> object:
    if isinstance(source, str):
        return _pointer(item, source)
    if not isinstance(source, Mapping):
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    if "response_pointer" in source:
        return _pointer(response, source["response_pointer"])
    if "item_pointer" in source:
        return _pointer(item, source["item_pointer"])
    if "request_identity" in source:
        if identity is None:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        value = getattr(identity, source["request_identity"], None)
        if value is None:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        return value
    if "concat" in source:
        parts = []
        for part in source["concat"]:
            if "literal" in part:
                parts.append(part["literal"])
            elif "item_pointer" in part:
                parts.append(str(_pointer(item, part["item_pointer"])))
            else:
                parts.append(str(_pointer(response, part["pointer"])))
        return "".join(parts)
    raise DmsError(ErrorCode.INVALID_RESPONSE)


def _source_label(source: object) -> str:
    if isinstance(source, str):
        return source or "/"
    if not isinstance(source, Mapping):
        return "configured transformation"
    for key in ("response_pointer", "item_pointer", "request_identity", "pointer"):
        if key in source:
            return str(source[key])
    if "concat" in source:
        return "concatenated source fields"
    return "configured source"


def _identity_text(value: object) -> str:
    if isinstance(value, bool) or value is None:
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    if isinstance(value, (str, int, float)):
        text = str(value)
        if (not text or text != text.strip() or len(text) > 1024
                or _CONTROL_CHARS.search(text) or "/" in text or "\\" in text):
            raise DmsError(ErrorCode.INVALID_RESPONSE)
        return text
    raise DmsError(ErrorCode.INVALID_RESPONSE)


def _identity_lookup(identity: DocumentIdentity, reference: str) -> str:
    parts = reference.split(".")
    if len(parts) < 2 or parts[0] != "identity":
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    current: object = {
        "document_id": identity.document_id,
        "version_id": identity.version_id,
    }
    for part in parts[1:]:
        if isinstance(current, Mapping) and part in current:
            current = current[part]
        else:
            raise DmsError(ErrorCode.INVALID_RESPONSE)
    if current is None:
        raise DmsError(ErrorCode.INVALID_RESPONSE)
    return _identity_text(current)


def _field_value(row: Mapping[str, object], field_name: str) -> object:
    if not isinstance(field_name, str) or not field_name:
        return _MISSING
    if field_name in row:
        return row[field_name]
    current: object = row
    for segment in field_name.split("."):
        if not isinstance(current, Mapping) or segment not in current:
            return _MISSING
        current = current[segment]
    return current


def _normalize_value(
    raw: object,
    mapping: Mapping[str, object],
    source_system: str,
    source_field: str,
) -> NormalizedValue:
    if raw is None:
        return NormalizedValue(None, ValueState.MISSING, source_field)
    mapping_type = mapping["type"]
    state = ValueState(mapping["state"])
    inferred = False
    try:
        if mapping_type == "string":
            if isinstance(raw, str):
                value = raw
            elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
                value = str(raw)
                inferred = True
            else:
                raise ValueError
        elif mapping_type == "integer":
            if isinstance(raw, bool):
                raise ValueError
            if isinstance(raw, int):
                value = raw
            elif isinstance(raw, str) and re.fullmatch(r"-?(0|[1-9][0-9]*)", raw):
                value = int(raw)
                inferred = True
            else:
                raise ValueError
        elif mapping_type == "number":
            if isinstance(raw, bool):
                raise ValueError
            if isinstance(raw, (int, float)):
                value = raw
            elif isinstance(raw, str):
                value = float(raw)
                inferred = True
            else:
                raise ValueError
            if not math.isfinite(value):
                raise ValueError
        elif mapping_type == "boolean":
            if isinstance(raw, bool):
                value = raw
            elif isinstance(raw, str) and raw.casefold() in ("true", "false"):
                value = raw.casefold() == "true"
                inferred = True
            else:
                raise ValueError
        elif mapping_type == "date":
            if not isinstance(raw, str):
                raise ValueError
            value = date.fromisoformat(raw)
            if value.isoformat() != raw:
                raise ValueError
            confidence = DateConfidence[mapping["date_confidence"].upper()]
            status = {
                DateConfidence.UNKNOWN: DateStatus.UNKNOWN,
                DateConfidence.LOW: DateStatus.NEEDS_VERIFICATION,
                DateConfidence.MEDIUM: DateStatus.UNKNOWN,
                DateConfidence.HIGH: DateStatus.HIGH_CONFIDENCE,
            }[confidence]
            evidence = DateEvidence(
                value, confidence, source_system, source_field,
                "date_role={}; {}".format(mapping.get("date_role", "unspecified"),
                                          mapping["date_context"]),
                status,
            )
            return NormalizedValue(value, state, source_field, evidence)
        elif mapping_type == "date_time":
            if not isinstance(raw, str):
                raise ValueError
            candidate = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
            value = datetime.fromisoformat(candidate)
            if value.utcoffset() is None:
                raise ValueError
        elif mapping_type == "json":
            value = raw
        else:
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        raise DmsError(ErrorCode.INVALID_RESPONSE) from None
    if inferred and state is ValueState.SOURCE:
        state = ValueState.INFERRED
    return NormalizedValue(value, state, source_field)


def _condition_matches(data: Mapping[str, object], condition: Mapping[str, object]) -> bool:
    try:
        actual = _pointer(data, condition["pointer"])
    except DmsError:
        return False
    return actual == condition["equals"]


def _field_clause(field_name: str, value: str, operator: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", field_name):
        raise DmsError(ErrorCode.UNSUPPORTED)
    if operator not in ("contains", "equals"):
        raise DmsError(ErrorCode.UNSUPPORTED)
    if not value or len(value) > 4096 or _CONTROL_CHARS.search(value) or '"' in value or "\\" in value:
        raise DmsError(ErrorCode.UNSUPPORTED)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise DmsError(ErrorCode.UNSUPPORTED) from None
    return field_name + ':"' + value + '"'


def _select_where_clause(field_name: str, value: str, operator: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", field_name):
        raise DmsError(ErrorCode.UNSUPPORTED)
    if not value or len(value) > 4096 or _CONTROL_CHARS.search(value) or "'" in value:
        raise DmsError(ErrorCode.UNSUPPORTED)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise DmsError(ErrorCode.UNSUPPORTED) from None
    op = operator.casefold()
    if op in ("contains", "like"):
        if "%" in value or "_" in value:
            raise DmsError(ErrorCode.UNSUPPORTED)
        return field_name + " LIKE '%" + value + "%'"
    if op == "equals":
        return field_name + " = '" + value + "'"
    raise DmsError(ErrorCode.UNSUPPORTED)


def _sort_value(value: object, kind: str) -> object:
    if value is _MISSING or value is None or isinstance(value, bool):
        raise ValueError
    if kind == "integer":
        if type(value) is int:
            return value
        if isinstance(value, str) and re.fullmatch(r"-?(0|[1-9][0-9]*)", value):
            return int(value)
        raise ValueError
    if kind == "decimal":
        result = float(value)
        if not math.isfinite(result):
            raise ValueError
        return result
    if kind == "string" and isinstance(value, str):
        return value.casefold()
    raise ValueError


def _sort_tuple(row: Mapping[str, object], order_by: list[Mapping[str, object]]) -> tuple[object, ...]:
    return tuple(_sort_value(_field_value(row, spec["field"]), spec["type"]) for spec in order_by)


def _query_fingerprint(profile: Mapping[str, object], query: SearchQuery, size: int) -> str:
    payload = {
        "profile": profile_digest(profile),
        "kind": query.kind.value,
        "text": query.text,
        "filters": sorted(query.filters.items()),
        "size": size,
    }
    return hashlib.sha256(_canonical_json(payload)).hexdigest()


def _encode_cursor(cursor: _Cursor) -> str:
    data = {
        "fingerprint": cursor.fingerprint, "mode": cursor.mode,
        "next": cursor.next_value, "size": cursor.size, "count": cursor.count,
        "total": cursor.total, "seen": list(cursor.seen_tokens),
    }
    encoded = base64.urlsafe_b64encode(_canonical_json(data)).decode("ascii").rstrip("=")
    if len(encoded) > _MAX_CURSOR_BYTES:
        raise DmsError(ErrorCode.LIMIT_EXCEEDED)
    return encoded


def _decode_cursor(value: str | None, fingerprint: str, mode: str) -> _Cursor | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value or len(value) > _MAX_CURSOR_BYTES:
        raise ValueError("Invalid search cursor.")
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_pairs)
        if not isinstance(data, dict):
            raise ValueError
        cursor = _Cursor(
            data["fingerprint"], data["mode"], data["next"], data["size"],
            data["count"], data["total"], tuple(data["seen"]),
        )
    except (ValueError, KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Invalid search cursor.") from None
    if (cursor.fingerprint != fingerprint or cursor.mode != mode
            or type(cursor.size) is not int or cursor.size < 1
            or type(cursor.count) is not int or cursor.count < 0
            or (cursor.total is not None and (type(cursor.total) is not int or cursor.total < 0))
            or not isinstance(cursor.seen_tokens, tuple)
            or any(not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{64}", token)
                   for token in cursor.seen_tokens)):
        raise ValueError("Invalid or mismatched search cursor.")
    if mode in ("page", "offset") and (type(cursor.next_value) is not int or cursor.next_value < 0):
        raise ValueError("Invalid search cursor.")
    if mode == "continuation" and (
        not isinstance(cursor.next_value, str) or not cursor.next_value
        or _CONTROL_CHARS.search(cursor.next_value)
    ):
        raise ValueError("Invalid search cursor.")
    return cursor


def _hash_identity_row(row: Mapping[str, object]) -> str:
    return hashlib.sha256(_canonical_json(row)).hexdigest()
