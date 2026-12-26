"""Streaming export of already available record metadata."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
from pathlib import Path
from typing import Callable, Iterable, Optional, TextIO

from file_security import atomic_export


@dataclass(frozen=True)
class ExportRecord:
    title: Optional[str] = None
    file_format: Optional[str] = None
    status: Optional[str] = None
    record_date: Optional[date] = None
    author: Optional[str] = None
    description: Optional[str] = None
    file_path: Optional[str] = None
    user_notes: Optional[str] = None
    parsed_text: Optional[list[str]] = None


@dataclass(frozen=True)
class MetadataField:
    internal_name: str
    display_name: str
    value_provider: Callable[[ExportRecord], Optional[str]]


def _text(value: Optional[str]) -> Optional[str]:
    return value if value else None


FIELDS = (
    MetadataField("title", "Title", lambda record: _text(record.title)),
    MetadataField("file_format", "File Format", lambda record: _text(record.file_format)),
    MetadataField("status", "Status", lambda record: _text(record.status)),
    MetadataField("record_date", "Record Date", lambda record: record.record_date.isoformat() if record.record_date else None),
    MetadataField("author", "Author", lambda record: _text(record.author)),
    MetadataField("description", "Description", lambda record: _text(record.description)),
    MetadataField("file_path", "File Path", lambda record: _text(record.file_path)),
    MetadataField("user_notes", "User Notes", lambda record: _text(record.user_notes)),
    MetadataField("parsed_text", "Parsed Text",
                  lambda record: "\n".join(record.parsed_text) if record.parsed_text is not None else None),
)


def write_metadata(
    output: TextIO, records: Iterable[ExportRecord], record_count: int,
    selected_fields: Iterable[str], progress: Optional[Callable[[int], None]] = None,
) -> None:
    names = tuple(selected_fields)
    registry = {field.internal_name: field for field in FIELDS}
    if len(set(names)) != len(names) or any(name not in registry for name in names):
        raise ValueError("Invalid metadata field selection.")
    if record_count < 0:
        raise ValueError("Invalid record count.")
    fields = tuple(registry[name] for name in names)
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    output.write('{"export_date":')
    json.dump(timestamp, output)
    output.write(',"record_count":')
    json.dump(record_count, output)
    output.write(',"selected_fields":')
    json.dump(names, output, ensure_ascii=False)
    output.write(',"records":[')
    count = 0
    for record in records:
        if count:
            output.write(",")
        json.dump({field.internal_name: field.value_provider(record) for field in fields},
                  output, ensure_ascii=False, allow_nan=False)
        count += 1
        if progress is not None:
            progress(count)
    if count != record_count:
        raise ValueError("The record selection changed during export.")
    output.write("]}")


def export_metadata(
    path: Path, records: Iterable[ExportRecord], record_count: int,
    selected_fields: Iterable[str], protected_roots: Iterable[Path] = (),
    progress: Optional[Callable[[int], None]] = None,
) -> None:
    with atomic_export(path, protected_roots) as temporary:
        with temporary.open("w", encoding="utf-8", newline="\n") as output:
            write_metadata(output, records, record_count, selected_fields, progress)
