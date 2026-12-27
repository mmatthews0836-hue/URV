"""Construct a current eCTD view without changing historical submission data."""

from dataclasses import dataclass, field
import logging
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote, urlsplit

from file_security import local_path, relative_reference
from submission_model import DocumentNode, SectionNode, SubmissionModel, SubmissionNode, SubmissionSequence

logger = logging.getLogger(__name__)


@dataclass
class LifecycleRecord:
    document: DocumentNode
    sequence: SubmissionSequence
    sections: Tuple[SectionNode, ...]
    source_path: Path
    leaf_id: str
    operation: str
    target: Optional["LifecycleRecord"] = None
    status: str = "unresolved"


@dataclass
class CurrentSection:
    section: SectionNode
    sequence: SubmissionSequence
    children: List["CurrentNode"] = field(default_factory=list)


CurrentNode = CurrentSection | LifecycleRecord


@dataclass
class LifecycleResult:
    records: List[LifecycleRecord]
    nodes: List[CurrentNode]
    warnings: List[str]


def _section_key(section: SectionNode) -> tuple:
    attributes = tuple(sorted(
        (key, value) for key, value in section.metadata.attributes.items()
        if key.casefold() not in {"id", "lang"}
    ))
    return section.label, section.xml_title, attributes


def leaf_reference_key(
    reference: str, source: Path, application_root: Path,
    fragment_source: Optional[Path] = None,
) -> Tuple[Path, str]:
    parsed = urlsplit(reference.replace("\\", "/"))
    if parsed.scheme or parsed.netloc or parsed.query or not parsed.fragment:
        raise ValueError("expected a relative XML path and leaf ID fragment")
    target = (
        local_path(fragment_source) if not parsed.path and fragment_source is not None
        else relative_reference(source.parent, parsed.path, application_root)
    )
    if not target.is_relative_to(local_path(application_root)):
        raise ValueError("Backbone reference resolves outside the application folder.")
    return target, unquote(parsed.fragment)


def build_current_view(application: SubmissionModel) -> LifecycleResult:
    if any(sequence.format_version == "4.0" for sequence in application.sequences):
        return LifecycleResult([], [], [
            "Current View and Study View are unavailable for applications containing eCTD 4.0 sequences; "
            "v4 context-of-use lifecycle is not implemented. Use Chronology View."
        ])
    records: List[LifecycleRecord] = []
    warnings: List[str] = []
    root = local_path(application.folder_path)

    def collect(nodes: List[SubmissionNode], sequence: SubmissionSequence,
                sections: Tuple[SectionNode, ...]) -> None:
        for node in nodes:
            if isinstance(node, SectionNode):
                collect(node.children, sequence, sections + (node,))
            else:
                records.append(LifecycleRecord(
                    document=node,
                    sequence=sequence,
                    sections=sections,
                    source_path=local_path(node.source_path or sequence.folder_path / "index.xml"),
                    leaf_id=node.metadata.attributes.get("ID", "").strip(),
                    operation=(node.metadata.operation or "").strip().casefold(),
                ))

    for sequence in sorted(application.sequences, key=lambda item: int(item.number)):
        collect(sequence.nodes, sequence, ())

    by_key: Dict[Tuple[Path, str], List[LifecycleRecord]] = {}
    for record in records:
        if record.leaf_id:
            by_key.setdefault((record.source_path, record.leaf_id), []).append(record)

    def warn(record: LifecycleRecord, message: str) -> None:
        text = "Sequence {} leaf {}: {}".format(
            record.sequence.number, record.leaf_id or "(missing ID)", message
        )
        warnings.append(text)
        logger.warning("Current view for %s: %s", application.folder_path, text)

    processed: set[int] = set()
    for record in records:
        if not record.leaf_id:
            warn(record, "missing leaf ID; lifecycle references to it cannot be resolved")
        elif len(by_key[(record.source_path, record.leaf_id)]) > 1:
            warn(record, "duplicate leaf ID within the same XML; references are ambiguous")
        operation = record.operation
        if operation in {"new", ""}:
            if not operation:
                warn(record, "missing operation; treated as new")
            record.status = "active"
        elif operation in {"replace", "delete", "append"}:
            reference = record.document.metadata.attributes.get("modified-file", "").strip()
            try:
                target_key = leaf_reference_key(reference, record.source_path, root)
                matches = by_key.get(target_key, [])
                if len(matches) != 1:
                    raise ValueError("target leaf not found or ambiguous")
                target = matches[0]
                if id(target) not in processed or target.status != "active":
                    raise ValueError("target is not a previously active leaf")
            except ValueError as error:
                warn(record, "{} reference {!r}: {}".format(operation, reference, error))
            else:
                record.target = target
                if operation == "replace":
                    target.status = "replaced"
                    record.status = "active"
                elif operation == "delete":
                    target.status = "deleted"
                    record.status = "delete"
                else:
                    record.status = "active"
        else:
            warn(record, "unsupported operation {!r}; leaf omitted".format(operation))
        processed.add(id(record))

    nodes: List[CurrentNode] = []
    for record in records:
        if record.status != "active":
            continue
        if record.document.path_error:
            warn(record, "document path is invalid: {}".format(record.document.path_error))
        elif record.document.document_path is None:
            warn(record, "active leaf has no document reference")
        elif not record.document.document_path.is_file():
            warn(record, "referenced document is missing: {}".format(record.document.document_path))
        children = nodes
        for section in record.sections:
            key = _section_key(section)
            current = next(
                (child for child in children if isinstance(child, CurrentSection)
                 and _section_key(child.section) == key),
                None,
            )
            if current is None:
                current = CurrentSection(section, record.sequence)
                children.append(current)
            children = current.children
        children.append(record)
    return LifecycleResult(records, nodes, warnings)


_CMC_BACKBONE_NAMES = frozenset({
    "index.xml", "submissionunit.xml", "backbone.xml", "regional.xml",
    "index-md5.txt", "index-metadata.json",
})


def _section_identifier(section: SectionNode) -> Optional[str]:
    """Return the structured section identifier (for example 2.3 or 3.2) from a label."""
    match = re.match(
        r"^m?(\d+)(?:[-._](\d+))?", (section.label or "").strip(), re.IGNORECASE
    )
    if match is None:
        return None
    module, subsection = match.group(1), match.group(2)
    return "{}.{}".format(module, subsection) if subsection is not None else module


def is_cmc_section(section: SectionNode) -> bool:
    """Return True for Module 3 and Module 2.3 sections using parsed tags only."""
    identifier = _section_identifier(section)
    if identifier is None:
        return False
    return (
        identifier == "3" or identifier.startswith("3.")
        or identifier == "2.3" or identifier.startswith("2.3.")
    )


def _is_backbone_document(record: LifecycleRecord, application: SubmissionModel) -> bool:
    path = record.document.document_path
    if path is None:
        return False
    name = path.name.casefold()
    if name in _CMC_BACKBONE_NAMES or name.endswith(("-regional.xml", "-backbone.xml")):
        return True
    try:
        resolved = local_path(path)
        backbones = {local_path(sequence.backbone_path) for sequence in application.sequences}
    except (OSError, ValueError):
        return False
    return resolved in backbones


def _flatten_current_records(nodes: List[CurrentNode]) -> List[LifecycleRecord]:
    records: List[LifecycleRecord] = []
    for node in nodes:
        if isinstance(node, LifecycleRecord):
            records.append(node)
        else:
            records.extend(_flatten_current_records(node.children))
    return records


def current_cmc_records(
    application: SubmissionModel, result: LifecycleResult,
) -> List[LifecycleRecord]:
    """Select lifecycle-current Module 2.3 and Module 3 documents in Current View order."""
    records: List[LifecycleRecord] = []
    seen: set[str] = set()
    for record in _flatten_current_records(result.nodes):
        if record.status != "active" or not record.sections:
            continue
        if not any(is_cmc_section(section) for section in record.sections):
            continue
        if _is_backbone_document(record, application):
            continue
        path = record.document.document_path
        key = ""
        if path is not None and not record.document.path_error:
            try:
                key = str(local_path(path)).casefold()
            except (OSError, ValueError):
                key = ""
        if key:
            if key in seen:
                continue
            seen.add(key)
        records.append(record)
    return records