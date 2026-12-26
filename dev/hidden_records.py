"""Local, per-application visibility metadata; never modifies source records."""

from dataclasses import asdict, dataclass, replace
from contextlib import nullcontext
from datetime import datetime
import json
import logging
from pathlib import Path

from PySide6.QtCore import QSettings

from file_security import local_path
from submission_model import DocumentNode, SectionNode, SubmissionModel, SubmissionNode
from user_review_data import ReviewDataBridge


SETTINGS_KEY = "hidden_records/items"
KINDS = frozenset({"file", "folder", "sequence", "section", "study", "unresolved", "embedded"})
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class HiddenRecord:
    application: str
    kind: str
    key: str
    name: str
    record_type: str
    location: str
    hidden_at: str

    @property
    def identity(self) -> tuple[str, str, str]:
        return (str(local_path(Path(self.application))).casefold(), self.kind, self.key)


class HiddenRecordStore:
    def __init__(self, settings: QSettings, review_data: ReviewDataBridge | None = None) -> None:
        self.settings = settings
        self.review_data = review_data
        self._invalid_stored = False
        self.records = self._read()

    def _read(self) -> list[HiddenRecord]:
        if self.review_data is not None:
            present, items = self.review_data.hidden_items()
            if present:
                try:
                    return self._parse(items)
                except (OSError, TypeError, ValueError):
                    self._invalid_stored = True
                    logger.warning("User hidden records have an invalid structure.",
                                   extra={"review_event": "authority_invalid"
                                          if self.review_data.is_authoritative("records") else "read_error"})
                    if self.review_data.is_authoritative("records"):
                        return []
        if not self.settings.contains(SETTINGS_KEY):
            return []
        try:
            data = json.loads(str(self.settings.value(SETTINGS_KEY)))
            records = self._parse(data)
            if self.review_data is not None and not self._invalid_stored:
                self.review_data.migrate_hidden([asdict(record) for record in records])
            return records
        except (OSError, TypeError, ValueError) as error:
            raise ValueError("Unable to read hidden record settings: {}".format(error)) from error

    @staticmethod
    def _parse(data) -> list[HiddenRecord]:
        try:
            if not isinstance(data, list):
                raise ValueError("Hidden records must be an array.")
            records = []
            seen = set()
            for entry in data:
                if not isinstance(entry, dict) or set(entry) != set(HiddenRecord.__dataclass_fields__):
                    raise ValueError("Invalid hidden record.")
                if any(not isinstance(value, str) for value in entry.values()):
                    raise ValueError("Invalid hidden record value.")
                record = HiddenRecord(**entry)
                if (record.kind not in KINDS or not record.key or not record.name
                        or not record.record_type or not Path(record.application).is_absolute()
                        or not Path(record.location).is_absolute()):
                    raise ValueError("Invalid hidden record identity.")
                datetime.fromisoformat(record.hidden_at)
                if record.identity in seen:
                    raise ValueError("Duplicate hidden record.")
                seen.add(record.identity)
                records.append(record)
            return records
        except (OSError, TypeError, ValueError) as error:
            raise ValueError("Unable to read hidden record settings: {}".format(error)) from error

    def _write(self, records: list[HiddenRecord]) -> None:
        existed = self.settings.contains(SETTINGS_KEY)
        previous = self.settings.value(SETTINGS_KEY)
        items = [asdict(record) for record in records]
        transaction = (self.review_data.write_hidden(items, [asdict(record) for record in self.records],
                                                     invalid_stored=self._invalid_stored)
                       if self.review_data is not None else nullcontext())
        with transaction:
            self.settings.setValue(SETTINGS_KEY, json.dumps(items))
            self.settings.sync()
            if self.settings.status() != QSettings.Status.NoError:
                if existed:
                    self.settings.setValue(SETTINGS_KEY, previous)
                else:
                    self.settings.remove(SETTINGS_KEY)
                self.settings.sync()
                raise OSError("Unable to save hidden record settings.")
        self.records = records

    def hide(self, record: HiddenRecord) -> None:
        if not any(item.identity == record.identity for item in self.records):
            self._write(self.records + [record])

    def unhide(self, identities: set[tuple[str, str, str]]) -> None:
        self._write([record for record in self.records if record.identity not in identities])

    def for_application(self, application: Path) -> list[HiddenRecord]:
        key = str(local_path(application)).casefold()
        return [record for record in self.records if record.identity[0] == key]


def new_hidden_record(
    application: Path, kind: str, key: str, name: str, record_type: str, location: Path,
) -> HiddenRecord:
    return HiddenRecord(str(local_path(application)), kind, key, name, record_type,
                        str(local_path(location)), datetime.now().astimezone().isoformat())


def section_key(sequence_number: str, context: list[tuple[str, dict[str, str]]]) -> str:
    return json.dumps([sequence_number, context], sort_keys=True, ensure_ascii=True)


def unresolved_key(sequence_number: str, context: list[tuple[str, dict[str, str]]],
                   node: DocumentNode) -> str:
    return json.dumps([sequence_number, context, node.title, node.metadata.attributes,
                       str(node.source_path or "")], sort_keys=True, ensure_ascii=True)


class HiddenVisibility:
    """Immutable visibility snapshot for a loaded application."""

    def __init__(self, application: SubmissionModel, records: list[HiddenRecord]) -> None:
        self.records = tuple(records)
        self.sequences = {record.key for record in records if record.kind == "sequence"}
        self.sections = {record.key for record in records if record.kind == "section"}
        self.unresolved = {record.key for record in records if record.kind == "unresolved"}
        self.studies = {record.key for record in records if record.kind == "study"}
        self.files = {record.key for record in records if record.kind == "file"}
        self.folders = tuple(local_path(Path(record.location)) for record in records
                             if record.kind in {"folder", "sequence"})
        self.section_paths: set[tuple[str, str]] = set()
        if self.sections:
            def visit(nodes: list[SubmissionNode], number: str, context: list, inherited: bool) -> None:
                for node in nodes:
                    if isinstance(node, SectionNode):
                        child_context = context + [(node.label, node.metadata.attributes)]
                        visit(node.children, number, child_context,
                              inherited or section_key(number, child_context) in self.sections)
                    elif inherited and node.document_path is not None and not node.path_error:
                        self.section_paths.add((number, str(local_path(node.document_path)).casefold()))
            for sequence in application.sequences:
                visit(sequence.nodes, sequence.number, [], False)

    def path_hidden(self, path: Path, sequence_number: str = "") -> bool:
        if not self.records:
            return False
        path = local_path(path)
        path_key = str(path).casefold()
        return (sequence_number in self.sequences or path_key in self.files
                or any(path.is_relative_to(folder) for folder in self.folders)
                or (sequence_number, path_key) in self.section_paths)

    def document_hidden(self, node: DocumentNode, number: str,
                        context: list[tuple[str, dict[str, str]]]) -> bool:
        if number in self.sequences:
            return True
        if any(section_key(number, context[:index]) in self.sections
               for index in range(1, len(context) + 1)):
            return True
        if node.document_path is not None and not node.path_error:
            return self.path_hidden(node.document_path, number)
        return unresolved_key(number, node.source_context or context, node) in self.unresolved

    def visible_nodes(self, nodes: list[SubmissionNode], number: str,
                      context: list[tuple[str, dict[str, str]]] | None = None) -> list[SubmissionNode]:
        context = context or []
        visible: list[SubmissionNode] = []
        for node in nodes:
            if isinstance(node, SectionNode):
                child_context = context + [(node.label, node.metadata.attributes)]
                if section_key(number, child_context) in self.sections:
                    continue
                children = self.visible_nodes(node.children, number, child_context)
                if children or not node.children:
                    visible.append(replace(node, children=children))
            elif not self.document_hidden(node, number, context):
                visible.append(node)
        return visible

    def visible_application(self, application: SubmissionModel) -> SubmissionModel:
        return replace(application, sequences=[
            replace(sequence, nodes=self.visible_nodes(sequence.nodes, sequence.number))
            for sequence in application.sequences if sequence.number not in self.sequences
        ])
