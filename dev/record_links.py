"""User relationships stored in a separate URV project, never in source files."""

from contextlib import closing
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
import hashlib
import json
import logging
import math
from pathlib import Path
import re
import sqlite3
from typing import Callable, Iterable, Literal
from uuid import UUID, uuid4

from correspondence import RegulatoryMetadataStore
from file_security import export_destination, local_path
from identity_registry import IdentityRegistry, IdentityRegistryError


RELATIONSHIP_TYPES = (
    "References", "Supports", "Responds To", "Supersedes", "Related To",
    "FDA Question", "Sponsor Response", "User Defined",
)
DATABASE_NAME = "urv-links.sqlite3"
APPLICATION_ID = 0x5552564C
SCHEMA_VERSION = 2
logger = logging.getLogger(__name__)
ENDPOINT_TABLE = "link_endpoint_identities"
ENDPOINT_SCHEMA = """
CREATE TABLE IF NOT EXISTS link_endpoint_identities (
    link_id TEXT PRIMARY KEY REFERENCES record_links(id) ON DELETE CASCADE,
    source_legacy_id TEXT NOT NULL,
    target_legacy_id TEXT NOT NULL,
    source_record_uuid TEXT,
    target_record_uuid TEXT
)
"""
_PATH_RECORD_ID = re.compile(r"^record:([0-9a-f]{64}):([0-9a-f]{64})$")
SCHEMA = """
CREATE TABLE relationship_types (name TEXT PRIMARY KEY);
CREATE TABLE record_links (
    id TEXT PRIMARY KEY,
    source_record_id TEXT NOT NULL,
    source_document_id TEXT,
    source_anchor TEXT NOT NULL,
    target_record_id TEXT NOT NULL,
    target_document_id TEXT,
    target_anchor TEXT NOT NULL,
    relationship TEXT NOT NULL REFERENCES relationship_types(name),
    label TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    modified_at TEXT NOT NULL,
    user_created INTEGER NOT NULL DEFAULT 1 CHECK(user_created = 1)
);
CREATE INDEX links_by_source ON record_links(source_record_id);
CREATE INDEX links_by_target ON record_links(target_record_id);
"""


def preview_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RecordReference:
    application_path: str
    record_id: str
    document_id: str | None
    document_path: str | None
    title: str

    def __post_init__(self) -> None:
        if not all(isinstance(value, str) and value for value in (
            self.application_path, self.record_id, self.title,
        )):
            raise ValueError("Invalid record reference.")
        if (self.document_id is None) != (self.document_path is None):
            raise ValueError("A document reference requires both identity and path.")
        if self.document_path is not None and (
            not isinstance(self.document_path, str) or not self.document_path
            or not isinstance(self.document_id, str) or not self.document_id
        ):
            raise ValueError("Invalid document reference.")

    @classmethod
    def for_path(cls, application: Path, path: Path, title: str) -> "RecordReference":
        application, path = local_path(application), local_path(path)
        identity = RegulatoryMetadataStore._identity(path)
        return cls(
            str(application),
            "record:" + RegulatoryMetadataStore._identity(application) + ":" + identity,
            "document:" + identity, str(path), title or path.name,
        )

    @classmethod
    def for_plan(cls, application: Path, identity: str, title: str) -> "RecordReference":
        return cls(str(local_path(application)), "planned:" + identity, None, None, title)

    @classmethod
    def for_metadata(cls, application: Path, backbone: Path, leaf_id: str, title: str) -> "RecordReference":
        return cls(
            str(local_path(application)),
            "metadata:" + RegulatoryMetadataStore._identity(application) + ":"
            + RegulatoryMetadataStore._identity(backbone) + ":" + leaf_id,
            None, None, title or leaf_id,
        )


@dataclass(frozen=True)
class RecordLocation:
    kind: Literal["record"] = field(default="record", init=False)


@dataclass(frozen=True)
class PdfRegion:
    page: int
    rectangles: tuple[tuple[float, float, float, float], ...]
    start: int | None = None
    length: int | None = None

    def __post_init__(self) -> None:
        if type(self.page) is not int or self.page < 0 or not self.rectangles:
            raise ValueError("Invalid PDF page anchor.")
        for rect in self.rectangles:
            if len(rect) != 4 or not all(
                type(value) in (int, float) and math.isfinite(value) for value in rect
            ) or rect[2] <= 0 or rect[3] <= 0 or rect[0] < 0 or rect[1] < 0:
                raise ValueError("Invalid PDF anchor coordinates.")
        if (self.start is None) != (self.length is None):
            raise ValueError("Incomplete PDF text anchor.")
        if self.start is not None and (
            type(self.start) is not int or type(self.length) is not int
            or self.start < 0 or self.length <= 0
        ):
            raise ValueError("Invalid PDF text range.")


@dataclass(frozen=True)
class PdfLocation:
    regions: tuple[PdfRegion, ...]
    kind: Literal["pdf"] = field(default="pdf", init=False)

    def __post_init__(self) -> None:
        if not self.regions or not all(isinstance(value, PdfRegion) for value in self.regions):
            raise ValueError("A PDF anchor requires at least one page region.")


TEXT_VIEWS = ("text", "icsr_source", "icsr_report", "stf_source", "stf_overview",
              "define_inventory", "define_dataset_text", "define_detail_documents",
              "spl_report", "spl_source")


@dataclass(frozen=True)
class TextLocation:
    view: str
    start: int
    end: int
    digest: str
    dataset: str | None = None
    study_key: str | None = None
    kind: Literal["text"] = field(default="text", init=False)

    def __post_init__(self) -> None:
        if self.view not in TEXT_VIEWS or type(self.start) is not int or type(self.end) is not int:
            raise ValueError("Invalid text anchor view or positions.")
        if self.start < 0 or self.end < self.start or not isinstance(self.digest, str) or len(self.digest) != 64:
            raise ValueError("Invalid text anchor range.")
        if self.dataset is not None and not isinstance(self.dataset, str):
            raise ValueError("Invalid dataset context.")
        if self.study_key is not None and (
            self.view != "stf_overview" or not isinstance(self.study_key, str)
        ):
            raise ValueError("Invalid study context.")


@dataclass(frozen=True)
class TableLocation:
    view: str
    row_values: tuple[str, ...]
    column: int
    dataset: str | None = None
    kind: Literal["table"] = field(default="table", init=False)

    def __post_init__(self) -> None:
        if self.view not in ("define_grid", "define_variable_table"):
            raise ValueError("Invalid table anchor view.")
        if (not self.row_values or not all(isinstance(value, str) for value in self.row_values)
                or type(self.column) is not int or not 0 <= self.column < len(self.row_values)):
            raise ValueError("Invalid table anchor cell.")
        if self.dataset is not None and not isinstance(self.dataset, str):
            raise ValueError("Invalid table dataset context.")


AnchorLocation = RecordLocation | PdfLocation | TextLocation | TableLocation


@dataclass(frozen=True)
class RecordAnchor:
    record: RecordReference
    location: AnchorLocation
    text: str = ""
    file_stamp: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.record, RecordReference) or not isinstance(
            self.location, (RecordLocation, PdfLocation, TextLocation, TableLocation)
        ) or not isinstance(self.text, str):
            raise ValueError("Invalid record anchor.")
        if self.file_stamp is not None and (
            len(self.file_stamp) != 2 or not all(type(value) is int and value >= 0 for value in self.file_stamp)
        ):
            raise ValueError("Invalid source version.")
        if not isinstance(self.location, RecordLocation) and (
            self.record.document_path is None or self.file_stamp is None
        ):
            raise ValueError("Exact anchors require a source document version.")

    def check_source(self) -> None:
        if isinstance(self.location, RecordLocation) and self.file_stamp is None:
            return
        if self.record.document_path is not None:
            path = local_path(Path(self.record.document_path))
            if not path.exists():
                raise ValueError("The linked source record is missing.")
            if self.file_stamp is not None:
                stat = path.stat()
                if self.file_stamp != (stat.st_size, stat.st_mtime_ns):
                    raise ValueError("The source document has changed. Re-anchor this link before navigating.")


def encode_anchor(anchor: RecordAnchor) -> str:
    return json.dumps(asdict(anchor), ensure_ascii=True, allow_nan=False)


def decode_anchor(raw: str) -> RecordAnchor:
    try:
        values = json.loads(raw)
        record = RecordReference(**values["record"])
        location = dict(values["location"])
        kind = location.pop("kind")
        if kind == "pdf":
            regions = tuple(
                PdfRegion(entry["page"], tuple(tuple(rect) for rect in entry["rectangles"]),
                          entry.get("start"), entry.get("length"))
                for entry in location["regions"]
            )
            result: AnchorLocation = PdfLocation(regions)
        elif kind == "text":
            result = TextLocation(**location)
        elif kind == "table":
            location["row_values"] = tuple(location["row_values"])
            result = TableLocation(**location)
        elif kind == "record" and not location:
            result = RecordLocation()
        else:
            raise ValueError("Unknown anchor location version.")
        stamp = values["file_stamp"]
        return RecordAnchor(record, result, values["text"], tuple(stamp) if stamp is not None else None)
    except (TypeError, KeyError, ValueError) as error:
        raise ValueError("Invalid saved link anchor; project data was not changed.") from error


@dataclass(frozen=True)
class RecordLink:
    id: str
    source: RecordAnchor
    target: RecordAnchor
    relationship: str
    label: str
    created_at: str
    modified_at: str
    user_created: bool = True
    source_record_uuid: str | None = None
    target_record_uuid: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or str(UUID(self.id)) != self.id:
            raise ValueError("Invalid link identity.")
        if not isinstance(self.source, RecordAnchor) or not isinstance(self.target, RecordAnchor):
            raise ValueError("Invalid link endpoints.")
        if not isinstance(self.relationship, str) or not self.relationship.strip() or not isinstance(self.label, str):
            raise ValueError("Invalid link relationship.")
        for value in (self.created_at, self.modified_at):
            if not isinstance(value, str) or datetime.fromisoformat(value).tzinfo is None:
                raise ValueError("Link timestamps require a timezone.")
        if self.user_created is not True:
            raise ValueError("User links must be created by a user.")
        for value in (self.source_record_uuid, self.target_record_uuid):
            if value is not None and (not isinstance(value, str) or str(UUID(value)) != value):
                raise ValueError("Invalid link endpoint identity.")

    @property
    def legacy_source_id(self) -> str:
        return self.source.record.record_id

    @property
    def legacy_target_id(self) -> str:
        return self.target.record.record_id


class LinkProjectUnavailable(ValueError):
    """A saved link project folder or database is missing."""


class LinkManager:
    """Transactional SQLite CRUD with no source-writing or annotation API."""

    def __init__(self, project_folder: Path, protected_roots: Callable[[], Iterable[Path]],
                 *, require_existing: bool = False, identity_registry: IdentityRegistry | None = None) -> None:
        self._protected_roots = protected_roots
        self.identity_registry = identity_registry
        self._source_roots: set[Path] = set()
        self.path = export_destination(project_folder / DATABASE_NAME, protected_roots())
        if not self.path.parent.is_dir():
            raise LinkProjectUnavailable("The URV link project folder is missing.")
        if require_existing:
            try:
                self.path.stat()
            except FileNotFoundError as error:
                raise LinkProjectUnavailable("The URV link project database is missing.") from error
        with closing(self._connect(create=not require_existing)) as connection, connection:
            application_id = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            if application_id == 0 and version == 0 and not tables and not require_existing:
                connection.execute("BEGIN IMMEDIATE")
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        connection.execute(statement)
                connection.executemany(
                    "INSERT INTO relationship_types(name) VALUES (?)",
                    ((name,) for name in RELATIONSHIP_TYPES),
                )
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            elif application_id != APPLICATION_ID or version not in (1, SCHEMA_VERSION):
                raise ValueError("This is not a supported URV link database; it was not changed.")
        for link in self.links():
            self._remember_sources(link.source, link.target)

    def _remember_sources(self, *anchors: RecordAnchor) -> None:
        roots = {Path(anchor.record.application_path) for anchor in anchors}
        roots.update(Path(anchor.record.document_path).parent for anchor in anchors
                     if anchor.record.document_path is not None)
        export_destination(self.path, (*self._protected_roots(), *self._source_roots, *roots))
        self._source_roots.update(roots)

    @property
    def source_roots(self) -> tuple[Path, ...]:
        return tuple(self._source_roots)

    def _connect(self, create: bool = False, read_only: bool = False) -> sqlite3.Connection:
        export_destination(self.path, (*self._protected_roots(), *self._source_roots))
        if self.path.exists() and self.path.stat().st_nlink != 1:
            raise ValueError("The URV link database must not be shared through filesystem hard links.")
        mode = "rwc" if create else "ro" if read_only else "rw"
        connection = sqlite3.connect(self.path.as_uri() + "?mode=" + mode, uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def relationships(self) -> tuple[str, ...]:
        with closing(self._connect(read_only=True)) as connection:
            return tuple(row[0] for row in connection.execute("SELECT name FROM relationship_types ORDER BY rowid"))

    def register_relationship(self, name: str) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("A relationship name is required.")
        with closing(self._connect()) as connection, connection:
            connection.execute("INSERT INTO relationship_types(name) VALUES (?)", (name.strip(),))

    @staticmethod
    def _read(row: sqlite3.Row, endpoint: sqlite3.Row | None = None) -> RecordLink:
        source, target = decode_anchor(row["source_anchor"]), decode_anchor(row["target_anchor"])
        if (source.record.record_id != row["source_record_id"]
                or target.record.record_id != row["target_record_id"]
                or source.record.document_id != row["source_document_id"]
                or target.record.document_id != row["target_document_id"]):
            raise ValueError("Inconsistent link identities in the project database.")
        return RecordLink(row["id"], source, target, row["relationship"], row["label"],
                          row["created_at"], row["modified_at"],
                          row["user_created"] == 1 if "user_created" in row.keys() else True,
                          endpoint["source_record_uuid"] if endpoint is not None
                          and endpoint["source_legacy_id"] == source.record.record_id else None,
                          endpoint["target_record_uuid"] if endpoint is not None
                          and endpoint["target_legacy_id"] == target.record.record_id else None)

    @staticmethod
    def _alias(record_id: str) -> str:
        return "link-record-sha256:" + hashlib.sha256(record_id.encode("utf-8")).hexdigest()

    @classmethod
    def _keys(cls, reference: RecordReference) -> tuple[str, ...]:
        alias = cls._alias(reference.record_id)
        match = _PATH_RECORD_ID.fullmatch(reference.record_id)
        if match and reference.document_path is not None:
            application_hash = RegulatoryMetadataStore._identity(Path(reference.application_path))
            document_hash = RegulatoryMetadataStore._identity(Path(reference.document_path))
            if (application_hash, document_hash) == match.groups():
                return ("record-path-sha256:{}:{}".format(application_hash, document_hash), alias)
        return (alias,)

    @staticmethod
    def _sequence_key(reference: RecordReference) -> str | None:
        match = _PATH_RECORD_ID.fullmatch(reference.record_id)
        if reference.document_path is None or match is None:
            return None
        application = Path(reference.application_path).resolve()
        path = Path(reference.document_path).resolve()
        application_hash = RegulatoryMetadataStore._identity(application)
        if match.groups() != (application_hash, RegulatoryMetadataStore._identity(path)):
            return None
        if path.parent != application or not path.name.isdecimal():
            return None
        if path.is_file():
            return None
        if path.exists() and not any((path / name).is_file() for name in ("index.xml", "submissionunit.xml")):
            return None
        return "sequence:{}:{}".format(application_hash, path.name)

    @classmethod
    def _query_keys(cls, record_id: str) -> tuple[str, ...]:
        match = _PATH_RECORD_ID.fullmatch(record_id)
        alias = cls._alias(record_id)
        if match:
            return ("record-path-sha256:{}:{}".format(*match.groups()), alias)
        return (alias,)

    def _identity_index(self) -> dict[str, str] | None:
        if self.identity_registry is None:
            return None
        try:
            return self.identity_registry.record_identity_index()
        except IdentityRegistryError:
            logger.warning("Link endpoint identities are unavailable; legacy identifiers remain in use.",
                           extra={"identity_event": "unavailable"})
            return None

    def _resolve_identity(self, reference: RecordReference, stored: str | None,
                          index: dict[str, str]) -> str | None:
        assert self.identity_registry is not None
        try:
            keys = self._keys(reference)
            sequence = self._sequence_key(reference)
        except (OSError, ValueError, RuntimeError, UnicodeError):
            logger.warning("Unable to inspect link endpoint identity; legacy identifier retained.",
                           extra={"identity_event": "unavailable"})
            return stored
        if sequence is not None:
            if sequence not in index:
                return stored
            keys = (sequence, *keys)
        owners = {index[key] for key in keys if key in index}
        if len(owners) > 1 or (stored is not None and owners and owners != {stored}):
            logger.warning("Conflicting link endpoint identities; legacy identifier retained.",
                           extra={"identity_event": "link_conflict"})
            return stored
        if stored is not None and stored not in index.values():
            logger.warning("Link endpoint UUID is not present in the identity registry.",
                           extra={"identity_event": "link_conflict"})
            return stored
        try:
            if stored is not None:
                identifier = stored
            elif owners:
                identifier = next(iter(owners))
            else:
                identifier = self.identity_registry.get_or_create_record_id(keys[0])
                index[keys[0]] = identifier
            for key in keys:
                if key not in index:
                    self.identity_registry.register_alias("records", identifier, key)
                    index[key] = identifier
            return identifier
        except (IdentityRegistryError, ValueError):
            logger.warning("Unable to persist link endpoint identity; legacy identifier retained.",
                           extra={"identity_event": "unavailable"})
            return stored

    def _load_links(self, record_id: str | None = None) -> list[RecordLink]:
        with closing(self._connect(read_only=True)) as connection:
            query = "SELECT * FROM record_links"
            parameters: tuple[str, ...] = ()
            if record_id is not None:
                query += " WHERE source_record_id=? OR target_record_id=?"
                parameters = (record_id, record_id)
            rows = connection.execute(query + " ORDER BY created_at, id", parameters).fetchall()
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (ENDPOINT_TABLE,)
            ).fetchone()
            endpoints = ({row["link_id"]: row for row in connection.execute(
                "SELECT * FROM link_endpoint_identities"
            )} if exists else {})
            return [self._read(row, endpoints.get(row["id"])) for row in rows]

    def _migrate_endpoints(self, links: list[RecordLink]) -> list[RecordLink]:
        index = self._identity_index()
        if index is None:
            return links
        updates = []
        result = []
        for link in links:
            source = self._resolve_identity(link.source.record, link.source_record_uuid, index)
            target = self._resolve_identity(link.target.record, link.target_record_uuid, index)
            updated = replace(link, source_record_uuid=source, target_record_uuid=target)
            result.append(updated)
            if source != link.source_record_uuid or target != link.target_record_uuid:
                updates.append(updated)
        if updates:
            originals = {link.id: link for link in links}
            try:
                with closing(self._connect()) as connection, connection:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(ENDPOINT_SCHEMA)
                    for link in updates:
                        row = connection.execute("SELECT * FROM record_links WHERE id=?", (link.id,)).fetchone()
                        if row is None or (row["source_record_id"], row["target_record_id"]) != (
                                link.legacy_source_id, link.legacy_target_id):
                            raise ValueError("A link changed during identity migration; reload the project.")
                        existing = connection.execute(
                            "SELECT * FROM link_endpoint_identities WHERE link_id=?", (link.id,)
                        ).fetchone()
                        original = originals[link.id]
                        if existing is not None:
                            previous = self._read(row, existing)
                            if (previous.source_record_uuid, previous.target_record_uuid) != (
                                    original.source_record_uuid, original.target_record_uuid):
                                raise ValueError("A link identity changed during migration; reload the project.")
                        connection.execute(
                            "INSERT INTO link_endpoint_identities VALUES (?,?,?,?,?) "
                            "ON CONFLICT(link_id) DO UPDATE SET source_legacy_id=excluded.source_legacy_id,"
                            "target_legacy_id=excluded.target_legacy_id,source_record_uuid=excluded.source_record_uuid,"
                            "target_record_uuid=excluded.target_record_uuid",
                            (link.id, link.legacy_source_id, link.legacy_target_id,
                             link.source_record_uuid, link.target_record_uuid),
                        )
            except sqlite3.Error:
                logger.warning("Unable to persist link endpoint identities; legacy identifiers retained.",
                               extra={"identity_event": "link_write_error"})
                return links
        return result

    def _query_uuid(self, record_id: str, index: dict[str, str] | None) -> str | None:
        try:
            if str(UUID(record_id)) == record_id:
                return record_id
        except ValueError:
            pass
        if index is None:
            return None
        try:
            owners = {index[key] for key in self._query_keys(record_id) if key in index}
        except UnicodeError:
            logger.warning("Unable to inspect link endpoint identity; legacy identifier retained.",
                           extra={"identity_event": "unavailable"})
            return None
        if len(owners) > 1:
            logger.warning("Conflicting link endpoint aliases; using legacy identifiers.",
                           extra={"identity_event": "link_conflict"})
            return None
        return next(iter(owners)) if owners else None

    @classmethod
    def _matches(cls, link: RecordLink, side: Literal["source", "target"], record_id: str,
                 query_uuid: str | None, index: dict[str, str] | None) -> bool:
        anchor = link.source if side == "source" else link.target
        identifier = link.source_record_uuid if side == "source" else link.target_record_uuid
        if anchor.record.record_id == record_id:
            return True
        if query_uuid is None or query_uuid != identifier:
            return False
        if record_id == identifier:
            return True
        return cls._usable_identity(anchor.record, identifier, index)

    @classmethod
    def _usable_identity(cls, reference: RecordReference, identifier: str | None,
                         index: dict[str, str] | None) -> bool:
        if identifier is None or index is None or identifier not in index.values():
            return False
        try:
            keys = (*cls._keys(reference), cls._sequence_key(reference))
            return all(index[key] == identifier for key in keys if key is not None and key in index)
        except (OSError, ValueError, RuntimeError, UnicodeError):
            logger.warning("Unable to inspect link endpoint identity; legacy identifier retained.",
                           extra={"identity_event": "unavailable"})
            return False

    def endpoint_matches(self, link: RecordLink, side: Literal["source", "target"], record_id: str) -> bool:
        anchor = link.source if side == "source" else link.target
        if anchor.record.record_id == record_id:
            return True
        index = self._identity_index()
        return self._matches(link, side, record_id, self._query_uuid(record_id, index), index)

    def links(self, record_id: str | None = None) -> list[RecordLink]:
        legacy_query = None
        if record_id is not None and self.identity_registry is None:
            try:
                UUID(record_id)
            except ValueError:
                legacy_query = record_id
        links = self._load_links(legacy_query)
        for link in links:
            self._remember_sources(link.source, link.target)
        links = self._migrate_endpoints(links)
        if record_id is None:
            return links
        index = self._identity_index()
        identifier = self._query_uuid(record_id, index)
        return [link for link in links if self._matches(link, "source", record_id, identifier, index)
                or self._matches(link, "target", record_id, identifier, index)]

    def diagnostics(self) -> dict[str, int]:
        links = self.links()
        index = self._identity_index()
        complete = sum(link.source_record_uuid is not None and link.target_record_uuid is not None
                       for link in links)
        fallback = 0
        unresolved = 0
        for link in links:
            endpoints = ((link.source, link.source_record_uuid), (link.target, link.target_record_uuid))
            uses_fallback = any(
                not self._usable_identity(anchor.record, identifier, index)
                for anchor, identifier in endpoints
            )
            fallback += uses_fallback
            try:
                unavailable = any(
                    not Path(anchor.record.document_path or anchor.record.application_path).exists()
                    for anchor, _ in endpoints
                )
            except (OSError, ValueError):
                logger.warning("Unable to inspect a link endpoint.",
                               extra={"identity_event": "unavailable"})
                unavailable = True
            unresolved += unavailable
        return {"total_links": len(links), "links_with_uuid_endpoints": complete,
                "links_using_fallback_identifiers": fallback, "unresolved_links": unresolved}

    def create(self, source: RecordAnchor, target: RecordAnchor,
               relationship: str = "User Defined", label: str = "") -> RecordLink:
        source.check_source()
        target.check_source()
        # Both endpoints are local; the database must also remain outside their applications.
        self._remember_sources(source, target)
        now = datetime.now(timezone.utc).isoformat()
        link = RecordLink(str(uuid4()), source, target, relationship, label, now, now)
        index = self._identity_index()
        if index is not None:
            link = replace(link, source_record_uuid=self._resolve_identity(source.record, None, index),
                           target_record_uuid=self._resolve_identity(target.record, None, index))
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("PRAGMA user_version").fetchone()[0] == 1:
                connection.execute(
                    "ALTER TABLE record_links ADD COLUMN user_created INTEGER NOT NULL DEFAULT 1 "
                    "CHECK(user_created = 1)"
                )
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            connection.execute(
                "INSERT INTO record_links VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (link.id, source.record.record_id, source.record.document_id, encode_anchor(source),
                 target.record.record_id, target.record.document_id, encode_anchor(target),
                 relationship, label, now, now, 1),
            )
            if link.source_record_uuid is not None or link.target_record_uuid is not None:
                connection.execute(ENDPOINT_SCHEMA)
                connection.execute("INSERT INTO link_endpoint_identities VALUES (?,?,?,?,?)",
                                   (link.id, link.legacy_source_id, link.legacy_target_id,
                                    link.source_record_uuid, link.target_record_uuid))
        return link

    def update(self, link: RecordLink) -> RecordLink:
        self._remember_sources(link.source, link.target)
        updated = replace(link, modified_at=datetime.now(timezone.utc).isoformat())
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM record_links WHERE id=?", (link.id,)).fetchone()
            if row is None:
                raise ValueError("This link no longer exists in the project.")
            has_endpoints = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (ENDPOINT_TABLE,)
            ).fetchone() is not None
            endpoint = connection.execute(
                "SELECT * FROM link_endpoint_identities WHERE link_id=?", (link.id,)
            ).fetchone() if has_endpoints else None
            original = self._read(row, endpoint)
            source_uuid = (original.source_record_uuid if original.legacy_source_id == updated.legacy_source_id
                           else None)
            target_uuid = (original.target_record_uuid if original.legacy_target_id == updated.legacy_target_id
                           else None)
            index = self._identity_index()
            if index is not None:
                source_uuid = self._resolve_identity(updated.source.record, source_uuid, index)
                target_uuid = self._resolve_identity(updated.target.record, target_uuid, index)
            updated = replace(updated, source_record_uuid=source_uuid, target_record_uuid=target_uuid)
            cursor = connection.execute(
                "UPDATE record_links SET source_record_id=?,source_document_id=?,source_anchor=?,"
                "target_record_id=?,target_document_id=?,target_anchor=?,relationship=?,label=?,modified_at=? WHERE id=?",
                (updated.source.record.record_id, updated.source.record.document_id, encode_anchor(updated.source),
                 updated.target.record.record_id, updated.target.record.document_id, encode_anchor(updated.target),
                 updated.relationship, updated.label, updated.modified_at, updated.id),
            )
            if cursor.rowcount != 1:
                raise ValueError("This link no longer exists in the project.")
            if has_endpoints or source_uuid is not None or target_uuid is not None:
                connection.execute(ENDPOINT_SCHEMA)
                connection.execute(
                    "INSERT INTO link_endpoint_identities VALUES (?,?,?,?,?) "
                    "ON CONFLICT(link_id) DO UPDATE SET source_legacy_id=excluded.source_legacy_id,"
                    "target_legacy_id=excluded.target_legacy_id,source_record_uuid=excluded.source_record_uuid,"
                    "target_record_uuid=excluded.target_record_uuid",
                    (updated.id, updated.legacy_source_id, updated.legacy_target_id, source_uuid, target_uuid),
                )
        return updated

    def delete(self, link_id: str) -> None:
        with closing(self._connect()) as connection, connection:
            if connection.execute("DELETE FROM record_links WHERE id=?", (link_id,)).rowcount != 1:
                raise ValueError("This link no longer exists in the project.")
