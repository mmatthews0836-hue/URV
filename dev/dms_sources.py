"""Product-scoped DMS references; document bytes and authentication stay in memory."""

from dataclasses import dataclass, field
from datetime import date, datetime
import json
from pathlib import Path
import re
from typing import Mapping

from PySide6.QtCore import QSettings

from correspondence import RegulatoryMetadataStore
from dms_connector import DocumentIdentity, DocumentMetadata
from user_config import get_bridge
from workspace_applications import _save_settings


_SENSITIVE = re.compile(r"password|credential|secret|token|api.?key|authorization|cookie", re.I)
_CONTENT = re.compile(r"^(?:content|file_?content|document_?content|body|file_?bytes|binary|payload|data)$", re.I)
_DATE_FIELD = re.compile(
    r"(?:^|[_-])(?:date|datetime|timestamp)(?:$|[_-])"
    r"|(?:date|datetime|timestamp)$|(?:^|[_-])(?:created|updated|modified|issued|effective|expires?)_at$"
    r"|(?:created|updated|modified|issued|effective|expires?)At$",
    re.I,
)


@dataclass(frozen=True)
class SourceDate:
    value: str
    field: str
    role: str
    confidence: str
    provenance: str
    original: str

    @property
    def day(self) -> date:
        return date.fromisoformat(self.value)


@dataclass(frozen=True)
class DmsReference:
    identity: DocumentIdentity
    title: str
    metadata: dict[str, object] = field(default_factory=dict)
    dates: tuple[SourceDate, ...] = ()

    @property
    def earliest_date(self) -> SourceDate | None:
        return min(self.dates, key=lambda item: item.day, default=None)


@dataclass(frozen=True)
class DmsSource:
    profile_id: str
    source_system: str
    repository_id: str
    name: str
    references: tuple[DmsReference, ...] = ()
    auto_cache: bool = True


def reference_from_metadata(metadata: DocumentMetadata, profile: Mapping[str, object]) -> DmsReference:
    """Keep scalar profile-mapped metadata and all mapped source dates."""
    fields = profile["metadata"]["fields"]
    values: dict[str, object] = {}
    dates = []
    for name, value in metadata.normalized.items():
        mapping = fields.get(name)
        if (not isinstance(mapping, dict) or _SENSITIVE.search(name)
                or _SENSITIVE.search(value.source_field or "") or _CONTENT.fullmatch(name)
                or _CONTENT.fullmatch((value.source_field or "").rsplit("/", 1)[-1])):
            continue
        raw = value.value
        if raw is None:
            continue
        if isinstance(raw, (date, datetime)):
            text = raw.isoformat()
            values[name] = text
            day = raw.date() if isinstance(raw, datetime) else raw
            evidence = value.date_evidence
            original: object = metadata.original
            pointer = value.source_field or ""
            if pointer.startswith("/"):
                for part in pointer[1:].split("/"):
                    part = part.replace("~1", "/").replace("~0", "~")
                    if not isinstance(original, Mapping) or part not in original:
                        original = None
                        break
                    original = original[part]
            else:
                original = None
            dates.append(SourceDate(
                day.isoformat(), value.source_field or str(mapping["from"]),
                mapping.get("date_role", "unspecified"),
                evidence.date_confidence.value if evidence else mapping.get("date_confidence", "unknown").upper(),
                evidence.date_context if evidence else mapping.get("date_context", ""),
                original if isinstance(original, str) else text,
            ))
        elif isinstance(raw, (str, int, float, bool)):
            if isinstance(raw, str) and len(raw) > 4096:
                raise ValueError("A DMS metadata value exceeds the permitted length.")
            values[name] = raw
    known_fields = {item.field for item in dates}

    def original_dates(value: object, path: str = "") -> None:
        if isinstance(value, Mapping):
            for key, child in value.items():
                if not isinstance(key, str) or _SENSITIVE.search(key):
                    continue
                pointer = path + "/" + key.replace("~", "~0").replace("/", "~1")
                if isinstance(child, str) and _DATE_FIELD.search(key) and pointer not in known_fields:
                    try:
                        parsed = date.fromisoformat(child)
                    except ValueError:
                        try:
                            parsed = datetime.fromisoformat(
                                child[:-1] + "+00:00" if child.endswith("Z") else child
                            ).date()
                        except ValueError:
                            continue
                    dates.append(SourceDate(parsed.isoformat(), pointer, "unspecified", "UNKNOWN",
                                            "Source metadata; date role is not specified.", child))
                    known_fields.add(pointer)
                elif isinstance(child, (Mapping, list)):
                    original_dates(child, pointer)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                original_dates(child, path + "/" + str(index))

    original_dates(metadata.original)
    title = values.get("title", metadata.identity.document_id)
    return DmsReference(metadata.identity, str(title), values, tuple(dates))


def _encode(source: DmsSource) -> dict:
    return {
        "profile_id": source.profile_id, "source_system": source.source_system,
        "repository_id": source.repository_id, "name": source.name,
        "auto_cache": source.auto_cache,
        "references": [
            {"document_id": ref.identity.document_id, "version_id": ref.identity.version_id,
             "title": ref.title, "metadata": ref.metadata,
             "dates": [vars(item) for item in ref.dates]}
            for ref in source.references
        ],
    }


def _decode(raw: object) -> DmsSource:
    if not isinstance(raw, dict):
        raise ValueError("Invalid DMS source.")
    profile_id, source_system, repository_id, name = (
        raw.get(key) for key in ("profile_id", "source_system", "repository_id", "name")
    )
    if any(not isinstance(value, str) or not value.strip()
           for value in (profile_id, source_system, repository_id, name)):
        raise ValueError("Invalid DMS source identity.")
    auto_cache = raw.get("auto_cache", True)
    if not isinstance(auto_cache, bool):
        raise ValueError("Invalid DMS source browsing mode.")
    entries = raw.get("references")
    if not isinstance(entries, list):
        raise ValueError("Invalid DMS references.")
    references = []
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("title"), str):
            raise ValueError("Invalid DMS reference.")
        identity = DocumentIdentity(profile_id, source_system, repository_id,
                                    entry.get("document_id"), entry.get("version_id"))
        if identity in seen:
            raise ValueError("Duplicate DMS reference.")
        seen.add(identity)
        metadata = entry.get("metadata")
        raw_dates = entry.get("dates")
        if (not isinstance(metadata, dict) or any(
                not isinstance(key, str) or _SENSITIVE.search(key)
                or not isinstance(value, (str, int, float, bool))
                for key, value in metadata.items()) or not isinstance(raw_dates, list)):
            raise ValueError("Invalid DMS reference metadata.")
        dates = []
        for value in raw_dates:
            if not isinstance(value, dict) or set(value) != {
                "value", "field", "role", "confidence", "provenance", "original"
            } or any(not isinstance(v, str) for v in value.values()):
                raise ValueError("Invalid DMS date evidence.")
            item = SourceDate(**value)
            item.day
            dates.append(item)
        references.append(DmsReference(identity, entry["title"], metadata, tuple(dates)))
    return DmsSource(profile_id, source_system, repository_id, name, tuple(references), auto_cache)


class DmsSourceStore:
    def __init__(self, settings: QSettings) -> None:
        self.settings = settings

    def _key(self, product: Path) -> str:
        return "dms_sources/" + RegulatoryMetadataStore._identity(product) + "/sources"

    def get(self, product: Path) -> list[DmsSource]:
        key = self._key(product)
        bridge = get_bridge(self.settings)
        if bridge is not None:
            if not bridge.contains(key):
                return []
            stored = bridge.value(key)
        else:
            if not self.settings.contains(key):
                return []
            stored = self.settings.value(key)
        try:
            raw = json.loads(str(stored))
            if not isinstance(raw, list):
                raise ValueError("Invalid DMS source list.")
            sources = [_decode(item) for item in raw]
            if len({source.profile_id for source in sources}) != len(sources):
                raise ValueError("Duplicate DMS source.")
            return sources
        except (TypeError, ValueError, KeyError) as error:
            raise ValueError("Invalid saved DMS source configuration.") from error

    @staticmethod
    def validate(sources: list[DmsSource], *, secrets: tuple[str, ...]) -> str:
        for source in sources:
            if any((ref.identity.profile_id, ref.identity.source_system, ref.identity.repository_id)
                   != (source.profile_id, source.source_system, source.repository_id)
                   for ref in source.references):
                raise ValueError("A DMS reference does not belong to its source.")
        encoded = [_encode(source) for source in sources]
        for entry in encoded:
            _decode(entry)
        if len({source.profile_id for source in sources}) != len(sources):
            raise ValueError("The DMS source is already associated with this product.")
        payload = json.dumps(encoded, ensure_ascii=True, allow_nan=False)
        if any(secret and (secret in json.dumps(encoded, ensure_ascii=False)
                           or json.dumps(secret, ensure_ascii=True)[1:-1] in payload)
               for secret in secrets):
            raise ValueError("DMS metadata contains sensitive session information and was not saved.")
        return payload

    def save(self, product: Path, sources: list[DmsSource], *, secrets: tuple[str, ...]) -> None:
        payload = self.validate(sources, secrets=secrets)
        _save_settings(self.settings, {self._key(product): payload})
