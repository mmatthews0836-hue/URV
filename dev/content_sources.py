"""Read-only, bounded access to disk and contained record content."""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass
import io
from pathlib import Path
import posixpath
from typing import Iterator
from urllib.parse import unquote, urlsplit
import zipfile

from container_records import ContainedRecord, read_contained_record
from estar import EStarAttachment
from file_security import local_path
from input_limits import MAX_FILE_BYTES, InputLimitError, checked_file, read_bytes


def _relative_name(href: str) -> str:
    parsed = urlsplit(unquote(href.strip()).replace("\\", "/"))
    if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment
            or not parsed.path or parsed.path.startswith("/")):
        raise ValueError("Only relative container references are permitted.")
    return parsed.path


class ContentSource(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """The record's display name, independent of its storage location."""

    @property
    @abstractmethod
    def identity(self) -> tuple:
        """A stable, hashable identity including the container chain."""

    @property
    @abstractmethod
    def origin_path(self) -> Path:
        """The disk record containing this source."""

    @abstractmethod
    def read(self, limit: int = MAX_FILE_BYTES) -> bytes:
        """Read the content without modifying the source."""

    def read_relative(self, href: str, limit: int = MAX_FILE_BYTES) -> bytes:
        raise ValueError("Relative references are not supported by this content source.")


@dataclass(frozen=True)
class DiskFileSource(ContentSource):
    path: Path

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def identity(self) -> tuple:
        return ("disk", str(self.path.resolve()).casefold())

    @property
    def origin_path(self) -> Path:
        return self.path

    def read(self, limit: int = MAX_FILE_BYTES) -> bytes:
        path = checked_file(self.path, limit)
        before = path.stat()
        data = read_bytes(path, limit)
        after = path.stat()
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
            raise ValueError("The source file changed while it was being read.")
        return data


@dataclass(frozen=True)
class EStarAttachmentSource(ContentSource):
    path: Path
    attachment: EStarAttachment

    @property
    def name(self) -> str:
        return self.attachment.name

    @property
    def identity(self) -> tuple:
        return ("estar", str(self.path.resolve()).casefold(), self.attachment.key, self.attachment.name)

    @property
    def origin_path(self) -> Path:
        return self.path

    def read(self, limit: int = MAX_FILE_BYTES) -> bytes:
        from estar import read_estar_attachment_pdf

        before = self.path.stat()
        data = read_estar_attachment_pdf(self.path, self.attachment)
        after = self.path.stat()
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
            raise ValueError("The source file changed while it was being read.")
        if len(data) > limit:
            raise InputLimitError("The attachment exceeds the supported viewing size limit.")
        return data


@dataclass(frozen=True)
class EmailAttachmentSource(ContentSource):
    record: ContainedRecord

    @property
    def name(self) -> str:
        return self.record.name

    @property
    def identity(self) -> tuple:
        chain = []
        record = self.record
        while isinstance(record, ContainedRecord):
            chain.append((record.key, record.name, record.source_stamp))
            record = record.parent
        parent_identity = (record.identity if isinstance(record, ContentSource)
                           else DiskFileSource(record).identity)
        return ("email", parent_identity, tuple(reversed(chain)))

    @property
    def origin_path(self) -> Path:
        return self.record.source_path

    def read(self, limit: int = MAX_FILE_BYTES) -> bytes:
        content = read_contained_record(self.record)
        if len(content) > limit:
            raise InputLimitError("File exceeds the safe processing size limit.")
        return content

    def read_relative(self, href: str, limit: int = MAX_FILE_BYTES) -> bytes:
        from email_records import read_email

        name = _relative_name(href)
        if "/" in name or name in {".", ".."}:
            raise ValueError("Email attachment references must name a sibling attachment.")
        matches = [record for record in read_email(self.record.parent).children if record.name == name]
        if len(matches) != 1:
            raise ValueError("The referenced email attachment is missing or ambiguous.")
        return EmailAttachmentSource(matches[0]).read(limit)


@dataclass(frozen=True)
class ZipEntrySource(ContentSource):
    parent: ContentSource
    index: int
    entry_name: str
    crc: int
    size: int
    modified: tuple[int, int, int, int, int, int] | None = None

    @property
    def name(self) -> str:
        return self.entry_name.replace("\\", "/").rsplit("/", 1)[-1]

    @property
    def identity(self) -> tuple:
        return ("zip", self.parent.identity, self.index, self.entry_name, self.crc, self.size)

    @property
    def origin_path(self) -> Path:
        return self.parent.origin_path

    def read(self, limit: int = MAX_FILE_BYTES) -> bytes:
        if self.size > limit:
            raise InputLimitError("ZIP entry exceeds the safe processing size limit.")
        with open_zip(self.parent) as archive:
            entries = archive.infolist()
            if not 0 <= self.index < len(entries):
                raise ValueError("The ZIP entry is no longer present.")
            entry = entries[self.index]
            if (entry.filename, entry.CRC, entry.file_size) != (self.entry_name, self.crc, self.size):
                raise ValueError("The ZIP entry changed. Refresh the application.")
            if entry.is_dir():
                raise ValueError("ZIP directories cannot be opened as files.")
            with archive.open(entry) as stream:
                content = stream.read(limit + 1)
            if len(content) > limit:
                raise InputLimitError("ZIP entry exceeds the safe processing size limit.")
            return content

    def read_relative(self, href: str, limit: int = MAX_FILE_BYTES) -> bytes:
        base = self.entry_name.replace("\\", "/")
        if base.startswith("/") or posixpath.normpath(base).startswith("../"):
            raise ValueError("The ZIP entry has an unsafe path.")
        target = posixpath.normpath(posixpath.join(posixpath.dirname(base), _relative_name(href)))
        if target == ".." or target.startswith("../"):
            raise ValueError("The reference escapes the ZIP archive.")
        matches = [entry for entry in zip_entries(self.parent)
                   if entry.entry_name.replace("\\", "/") == target]
        if len(matches) != 1:
            raise ValueError("The referenced ZIP entry is missing or ambiguous.")
        return matches[0].read(limit)


@dataclass(frozen=True)
class ZipFolderSource(ContentSource):
    parent: ContentSource
    entry_path: str

    @property
    def name(self) -> str:
        return self.entry_path.rsplit("/", 1)[-1]

    @property
    def identity(self) -> tuple:
        return ("zip-folder", self.parent.identity, self.entry_path)

    @property
    def origin_path(self) -> Path:
        return self.parent.origin_path

    def read(self, limit: int = MAX_FILE_BYTES) -> bytes:
        raise ValueError("A ZIP folder has no file content.")


@dataclass(frozen=True)
class ZipIndex:
    children: dict[str, tuple[ContentSource, ...]]
    file_count: int
    folder_count: int
    archive_size: int


@contextmanager
def open_zip(source: ContentSource) -> Iterator[zipfile.ZipFile]:
    """Open disk ZIPs directly; nested containers remain bounded in memory."""
    origin = local_path(source.origin_path)
    before = origin.stat()
    if isinstance(source, DiskFileSource):
        target: Path | io.BytesIO = origin
    else:
        target = io.BytesIO(source.read())
    with zipfile.ZipFile(target) as archive:
        yield archive
    after = origin.stat()
    if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
        raise ValueError("The source archive changed while it was being read.")


def _zip_name(name: str) -> str:
    name = name.replace("\\", "/")
    parts = name.rstrip("/").split("/")
    if (not name or name.startswith("/") or not parts or
            any(part in {"", ".", ".."} for part in parts) or
            ":" in parts[0] or "\x00" in name or len(parts) > 128):
        raise ValueError("The ZIP archive contains an unsafe entry path.")
    return "/".join(parts)


def zip_index(parent: ContentSource) -> ZipIndex:
    """Index the central directory without reading entry payloads."""
    source_chain(parent)
    children: dict[str, list[ContentSource]] = {"": []}
    files = 0
    with open_zip(parent) as archive:
        if archive.fp is None:
            raise ValueError("The ZIP archive is not open.")
        archive_size = archive.fp.seek(0, io.SEEK_END)
        entries = archive.infolist()
        if len(entries) > 100_000:
            raise InputLimitError("ZIP archive exceeds the supported entry limit.")
        for index, info in enumerate(entries):
            name = _zip_name(info.filename)
            parts = name.split("/")
            is_folder = info.is_dir() or info.filename.endswith("\\")
            for depth in range(1, len(parts) + (1 if is_folder else 0)):
                folder = "/".join(parts[:depth])
                if folder not in children:
                    if len(children) > 100_000:
                        raise InputLimitError("ZIP archive exceeds the supported folder limit.")
                    parent_folder = "/".join(parts[:depth - 1])
                    children[folder] = []
                    children[parent_folder].append(ZipFolderSource(parent, folder))
            if not is_folder:
                folder = "/".join(parts[:-1])
                children[folder].append(ZipEntrySource(parent, index, info.filename, info.CRC, info.file_size,
                                                       info.date_time))
                files += 1
    return ZipIndex({folder: tuple(entries) for folder, entries in children.items()},
                    files, len(children) - 1, archive_size)


def zip_entries(parent: ContentSource) -> tuple[ZipEntrySource, ...]:
    """Describe ZIP files without extracting them or reading their payloads."""
    index = zip_index(parent)
    return tuple(sorted((entry for children in index.children.values() for entry in children
                         if isinstance(entry, ZipEntrySource)), key=lambda entry: entry.index))


def content_source(record: Path | ContainedRecord) -> ContentSource:
    return EmailAttachmentSource(record) if isinstance(record, ContainedRecord) else DiskFileSource(record)


def source_chain(source: ContentSource) -> tuple[ContentSource, ...]:
    """Return a record's container and folder ancestors, starting at disk."""
    def build(current: ContentSource, depth: int) -> list[ContentSource]:
        if depth > 16:
            raise ValueError("Contained record nesting exceeds the supported limit.")
        if isinstance(current, DiskFileSource):
            return [current]
        if isinstance(current, EStarAttachmentSource):
            return [DiskFileSource(current.path), current]
        if isinstance(current, EmailAttachmentSource):
            parent = current.record.parent
            parent_source = parent if isinstance(parent, ContentSource) else content_source(parent)
            return build(parent_source, depth + 1) + [current]
        if isinstance(current, (ZipEntrySource, ZipFolderSource)):
            path = current.entry_name.replace("\\", "/") if isinstance(current, ZipEntrySource) else current.entry_path
            parts = _zip_name(path).split("/")
            count = len(parts) - 1
            folders = [ZipFolderSource(current.parent, "/".join(parts[:index]))
                       for index in range(1, count + 1)]
            return build(current.parent, depth + 1) + folders + [current]
        raise ValueError("This content source does not expose a navigable parent.")

    return tuple(build(source, 0))


def source_to_data(source: ContentSource) -> dict:
    if isinstance(source, DiskFileSource):
        return {"kind": "disk", "path": str(source.path)}
    if isinstance(source, EmailAttachmentSource):
        record = source.record
        parent = record.parent if isinstance(record.parent, ContentSource) else content_source(record.parent)
        return {"kind": "email", "parent": source_to_data(parent), "key": record.key,
                "name": record.name, "limitation": record.limitation, "stamp": record.source_stamp}
    if isinstance(source, ZipEntrySource):
        return {"kind": "zip-entry", "parent": source_to_data(source.parent), "index": source.index,
                "name": source.entry_name, "crc": source.crc, "size": source.size, "modified": source.modified}
    if isinstance(source, ZipFolderSource):
        return {"kind": "zip-folder", "parent": source_to_data(source.parent), "path": source.entry_path}
    raise ValueError("This content source cannot be serialized.")


def source_from_data(data: dict, depth: int = 0) -> ContentSource:
    if depth > 16 or not isinstance(data, dict):
        raise ValueError("Invalid contained-record source.")
    kind = data["kind"]
    if kind == "disk":
        return DiskFileSource(Path(data["path"]))
    parent = source_from_data(data["parent"], depth + 1)
    if kind == "email":
        stamp = data["stamp"]
        return EmailAttachmentSource(ContainedRecord(
            parent, data["key"], data["name"], data["limitation"],
            tuple(stamp) if stamp is not None else None,
        ))
    if kind == "zip-entry":
        modified = data.get("modified")
        return ZipEntrySource(parent, data["index"], data["name"], data["crc"], data["size"],
                              tuple(modified) if modified is not None else None)
    if kind == "zip-folder":
        return ZipFolderSource(parent, data["path"])
    raise ValueError("Unsupported contained-record source.")
