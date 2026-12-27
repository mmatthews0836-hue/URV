"""Persistent, content-validated cache of extracted chronology metadata."""

from dataclasses import asdict, fields
from datetime import date, datetime
from functools import lru_cache
import hashlib
import importlib
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys
import time

import defusedxml
import olefile
from PySide6.QtCore import QSettings, QStandardPaths

from application_identifiers import ApplicationIdCandidate, ApplicationIdConfidence, ApplicationIdEvidence
from container_records import ContainedRecord
from estar import EStarAttachment, EStarInfo
from file_security import local_path
from input_limits import MAX_FILE_BYTES, MAX_TEXT_BYTES, checked_file
from privacy_logging import profile_step


logger = logging.getLogger(__name__)
_MAX_ENTRY_BYTES = 256 * 1024
_MAX_CACHE_BYTES = 32 * 1024 * 1024
_MAX_ENTRIES = 10_000
_MODULES = (
    "metadata_cache", "correspondence", "non_ectd_content", "application_identifiers",
    "container_records", "content_sources", "email_records", "estar", "icsr_reader",
    "spl_reader", "input_limits", "file_security",
)


def _update_file_hash(digest, path: Path) -> None:
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)


@lru_cache(maxsize=1)
def _parser_version() -> str:
    digest = hashlib.sha256()
    if getattr(sys, "frozen", False):
        _update_file_hash(digest, Path(sys.executable))
    else:
        for name in _MODULES:
            module = importlib.import_module(name)
            path = Path(module.__file__)
            digest.update(name.encode("utf-8"))
            _update_file_hash(digest, path)
    digest.update(repr((sys.version, olefile.__version__,
                        defusedxml.__version__, time.tzname, time.timezone,
                        time.altzone, time.daylight)).encode("utf-8"))
    return digest.hexdigest()


def _fingerprint(path: Path) -> tuple[str, int, int]:
    limit = MAX_FILE_BYTES if path.suffix.casefold() in {".pdf", ".xlsx", ".xlsm"} else MAX_TEXT_BYTES
    target = checked_file(path, limit)
    with target.open("rb") as source:
        before = os.fstat(source.fileno())
        digest = hashlib.sha256()
        total = 0
        while True:
            size = min(1024 * 1024, limit + 1 - total)
            if total <= before.st_size:
                size = min(size, before.st_size - total + 1)
            chunk = source.read(size)
            total += len(chunk)
            if total > limit:
                raise ValueError("Source exceeds the safe processing size limit.")
            digest.update(chunk)
            if len(chunk) < size:
                break
        after = os.fstat(source.fileno())
    current = target.stat()
    def identity(stat):
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
    if (identity(before) != identity(after) or before.st_ctime_ns != after.st_ctime_ns
            or identity(after) != identity(current)):
        raise ValueError("Source changed during metadata cache validation.")
    return digest.hexdigest(), after.st_size, after.st_mtime_ns


def _encode_event(event) -> str:
    if any(not isinstance(child.parent, Path) or child.parent != event.source_document
           for child in event.children):
        raise ValueError("Unsupported contained-record parent in metadata cache.")
    data = asdict(event)
    data.pop("source_document")
    data.pop("user_override_values")
    data.pop("record_identity")
    if event.event_date is not None:
        data["event_date"] = event.event_date.isoformat()
    for child in data["children"]:
        child.pop("parent")
    return json.dumps(data, ensure_ascii=True, separators=(",", ":"))


def _decode_event(payload: str, path: Path):
    from correspondence import LifecycleEvent

    data = json.loads(payload)
    expected = {field.name for field in fields(LifecycleEvent)} - {
        "source_document", "user_override_values", "record_identity",
    }
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError("Invalid cached event fields.")
    for name in ("event_type", "event_title", "source_type", "date_source",
                 "extraction_error", "date_location", "date_context"):
        if not isinstance(data[name], str):
            raise ValueError("Invalid cached event value.")
    for name in ("associated_sequence", "user_notes", "author", "description", "format_override"):
        if data[name] is not None and not isinstance(data[name], str):
            raise ValueError("Invalid cached optional event value.")
    if type(data["is_folder"]) is not bool or data["is_folder"] or data["extraction_error"]:
        raise ValueError("Invalid cached event state.")
    page_count = data["pdf_page_count"]
    if page_count is not None and (type(page_count) is not int or page_count < 0):
        raise ValueError("Invalid cached PDF page count.")
    original = data["original_extracted_values"]
    if (not isinstance(original, dict) or
            any(not isinstance(k, str) or (v is not None and not isinstance(v, str))
                for k, v in original.items())):
        raise ValueError("Invalid cached extracted values.")
    if data["event_date"] is not None:
        if not isinstance(data["event_date"], str):
            raise ValueError("Invalid cached event date.")
        data["event_date"] = date.fromisoformat(data["event_date"])
    evidence = data["application_id_evidence"]
    if (not isinstance(evidence, dict) or set(evidence) != {"candidates", "complete", "allow_multiple"}
            or type(evidence["complete"]) is not bool or type(evidence["allow_multiple"]) is not bool
            or not isinstance(evidence["candidates"], list)):
        raise ValueError("Invalid cached application evidence.")
    candidates = []
    for candidate in evidence["candidates"]:
        if (not isinstance(candidate, dict) or set(candidate) != {"identifier", "confidence", "sources"}
                or not isinstance(candidate["identifier"], str) or not isinstance(candidate["confidence"], str)
                or not isinstance(candidate["sources"], list)
                or any(not isinstance(value, str) for value in candidate["sources"])):
            raise ValueError("Invalid cached application candidate.")
        candidates.append(ApplicationIdCandidate(
            candidate["identifier"], ApplicationIdConfidence(candidate["confidence"]), tuple(candidate["sources"])))
    data["application_id_evidence"] = ApplicationIdEvidence(
        tuple(candidates), evidence["complete"], evidence["allow_multiple"])
    estar = data["estar"]
    if estar is not None:
        if (not isinstance(estar, dict)
                or set(estar) != {"version", "template", "completion", "title", "attachments", "application_id_texts"}
                or any(not isinstance(estar[name], str) for name in ("version", "template", "completion", "title"))
                or not isinstance(estar["attachments"], list)
                or not isinstance(estar["application_id_texts"], list)
                or any(not isinstance(value, str) for value in estar["application_id_texts"])):
            raise ValueError("Invalid cached eSTAR metadata.")
        attachments = []
        for attachment in estar["attachments"]:
            if (not isinstance(attachment, dict) or set(attachment) != {"key", "name", "description", "size"}
                    or any(not isinstance(attachment[name], str) for name in ("key", "name", "description"))
                    or (attachment["size"] is not None
                        and (type(attachment["size"]) is not int or attachment["size"] < 0))):
                raise ValueError("Invalid cached eSTAR attachment.")
            attachments.append(EStarAttachment(**attachment))
        data["estar"] = EStarInfo(
            estar["version"], estar["template"], estar["completion"], estar["title"],
            tuple(attachments), tuple(estar["application_id_texts"]))
    children = data["children"]
    if not isinstance(children, list):
        raise ValueError("Invalid cached contained records.")
    decoded_children = []
    for child in children:
        if (not isinstance(child, dict) or set(child) != {"key", "name", "limitation", "source_stamp"}
                or any(not isinstance(child[name], str) for name in ("key", "name", "limitation"))):
            raise ValueError("Invalid cached contained record.")
        stamp = child["source_stamp"]
        if stamp is not None and (not isinstance(stamp, list) or len(stamp) != 2
                                  or any(type(value) is not int for value in stamp)):
            raise ValueError("Invalid cached contained-record stamp.")
        decoded_children.append(ContainedRecord(path, child["key"], child["name"], child["limitation"],
                                                tuple(stamp) if stamp is not None else None))
    data["children"] = tuple(decoded_children)
    return LifecycleEvent(source_document=path, **data)


def _cache_path(settings: QSettings) -> Path:
    if settings.format() == QSettings.Format.IniFormat:
        root = Path(settings.fileName()).absolute().parent / ".urv-cache"
    else:
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericCacheLocation)
        if not base:
            raise OSError("The user cache location is unavailable.")
        root = Path(base) / "URV"
    identity = hashlib.sha256(settings.fileName().encode("utf-8")).hexdigest()
    return root / ("chronology-" + identity + ".sqlite3")


class MetadataCache:
    def __init__(self, settings: QSettings, source_roots: tuple[Path, ...]) -> None:
        self.path = _cache_path(settings)
        self.source_roots = tuple(local_path(root) for root in source_roots)
        self.connection: sqlite3.Connection | None = None
        self.version = ""
        self.changed = False

    def __enter__(self):
        try:
            parent = local_path(self.path.parent)
            target = local_path(self.path)
            if any(target.is_relative_to(root) for root in self.source_roots):
                logger.warning("Chronology cache disabled because it overlaps source content.")
                return self
            if not target.is_relative_to(parent):
                raise ValueError("Chronology cache path escapes its directory.")
            self.version = _parser_version()
            parent.mkdir(parents=True, exist_ok=True)
            self.connection = sqlite3.connect(str(target), timeout=1)
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS events "
                "(key TEXT PRIMARY KEY, version TEXT NOT NULL, digest TEXT NOT NULL, "
                "size INTEGER NOT NULL, mtime INTEGER NOT NULL, payload TEXT NOT NULL, accessed INTEGER NOT NULL)"
            )
        except (OSError, sqlite3.Error, ValueError) as error:
            logger.warning("Chronology cache unavailable; source metadata will be re-extracted: %s", type(error).__name__)
            if self.connection is not None:
                self.connection.close()
                self.connection = None
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if self.connection is None:
            return
        try:
            if self.changed:
                self.connection.execute("DELETE FROM events WHERE version != ?", (self.version,))
                while True:
                    count, size = self.connection.execute(
                        "SELECT COUNT(*), COALESCE(SUM(length(payload)), 0) FROM events").fetchone()
                    if count <= _MAX_ENTRIES and size <= _MAX_CACHE_BYTES:
                        break
                    self.connection.execute(
                        "DELETE FROM events WHERE key IN "
                        "(SELECT key FROM events ORDER BY accessed LIMIT 100)")
                self.connection.commit()
        except sqlite3.Error as error:
            logger.warning("Chronology cache could not be saved: %s", type(error).__name__)
        finally:
            self.connection.close()

    def read(self, path: Path, metadata_only: bool, extract):
        if self.connection is None:
            return extract()
        key = hashlib.sha256((str(path.absolute()) + ("\0metadata" if metadata_only else "\0full")).encode("utf-8")).hexdigest()
        try:
            with profile_step("scan cache reads"):
                stamp = _fingerprint(path)
                row = self.connection.execute(
                    "SELECT CASE WHEN length(payload) <= ? THEN payload ELSE NULL END "
                    "FROM events WHERE key=? AND version=? AND digest=? AND size=? AND mtime=?",
                    (_MAX_ENTRY_BYTES, key, self.version, *stamp),
                ).fetchone()
                if row is not None:
                    try:
                        event = _decode_event(row[0], path.absolute())
                        if (event.date_source == "file_modified"
                                and event.event_date != datetime.fromtimestamp(path.stat().st_mtime).date()):
                            raise ValueError("Cached modification date no longer matches the source.")
                    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
                        logger.warning("Invalid chronology cache entry; source metadata will be re-extracted: %s",
                                       type(error).__name__)
                    else:
                        self.connection.execute("UPDATE events SET accessed=? WHERE key=?", (time.time_ns(), key))
                        self.changed = True
                        return event
        except (OSError, ValueError, sqlite3.Error) as error:
            logger.warning("Chronology cache validation failed; source metadata will be re-extracted: %s",
                           type(error).__name__)
            return extract()
        event = extract()
        if event.extraction_error:
            return event
        try:
            with profile_step("scan cache writes"):
                payload = _encode_event(event)
                if len(payload.encode("utf-8")) > _MAX_ENTRY_BYTES:
                    logger.warning("Chronology metadata exceeds the cache entry limit.")
                    return event
                if _fingerprint(path) != stamp:
                    logger.warning("Source changed during metadata extraction; its result was not cached.")
                    return event
                self.connection.execute(
                    "INSERT OR REPLACE INTO events VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (key, self.version, *stamp, payload, time.time_ns()),
                )
                self.changed = True
        except (OSError, ValueError, TypeError, sqlite3.Error) as error:
            logger.warning("Chronology metadata could not be cached: %s", type(error).__name__)
        return event
