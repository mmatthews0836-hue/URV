"""Identifiers and content access for records contained in another record."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from content_sources import ContentSource


@dataclass(frozen=True)
class ContainedRecord:
    parent: Path | ContainedRecord | ContentSource
    key: str
    name: str
    limitation: str = ""
    source_stamp: tuple[int, int] | None = None

    @property
    def source_path(self) -> Path:
        if isinstance(self.parent, ContainedRecord):
            return self.parent.source_path
        if isinstance(self.parent, Path):
            return self.parent
        return self.parent.origin_path


def read_contained_record(record: ContainedRecord) -> bytes:
    """Resolve a contained record through its container, without writing its contents."""
    from email_records import read_email_attachment

    ancestor = record.parent
    depth = 1
    while isinstance(ancestor, ContainedRecord):
        depth += 1
        if depth > 16:
            raise ValueError("Contained record nesting exceeds the supported limit.")
        ancestor = ancestor.parent
    parent_name = record.parent.name
    if Path(parent_name).suffix.casefold() in {".eml", ".msg"}:
        return read_email_attachment(record)
    raise ValueError("This container type is not supported.")
