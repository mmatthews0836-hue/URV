"""Read-only study metadata, backbone links and lifecycle projections."""

from dataclasses import dataclass, replace
from datetime import date
import io
import logging
from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET

from document_lifecycle import LifecycleRecord, build_current_view, leaf_reference_key
from file_security import local_path
from input_limits import MAX_TEXT_BYTES, checked_file, iterparse_xml, parse_xml
from reports import Report, ReportRow
from submission_model import SubmissionModel

logger = logging.getLogger(__name__)
STUDY_ROOT = "{http://www.ich.org/ectd}study"
XLINK = "{http://www.w3.org/1999/xlink}"
STUDY_NOTICE = (
    "Study metadata and document associations come from STFs and the eCTD backbone. "
    "Lifecycle status describes document operations, not study completion or regulatory validation."
)


@dataclass(frozen=True)
class StudyTag:
    name: str
    info_type: str = ""
    value: str = ""

    @property
    def display(self) -> str:
        return self.name + (": " + self.value if self.value else "") + (
            " [" + self.info_type + "]" if self.info_type else ""
        )


@dataclass(frozen=True)
class StfReference:
    href: str
    title: str = ""
    tags: tuple[StudyTag, ...] = ()
    properties: tuple[StudyTag, ...] = ()


@dataclass(frozen=True)
class StudyMetadata:
    study_id: str
    title: str
    categories: tuple[StudyTag, ...]
    references: tuple[StfReference, ...]
    version: str = ""
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class StudyDocument:
    reference: StfReference
    record: Optional[LifecycleRecord]
    findings: tuple[str, ...] = ()

    @property
    def title(self) -> str:
        return (self.record.document.title if self.record is not None else "") or (
            self.reference.title or self.reference.href or "Unspecified document"
        )

    @property
    def path(self) -> Optional[Path]:
        return self.record.document.document_path if self.record is not None else None

    @property
    def search_text(self) -> str:
        return "\n".join((self.title, *(tag.display for tag in self.reference.tags),
                          *(tag.display for tag in self.reference.properties)))


@dataclass(frozen=True)
class StudyRevision:
    metadata: StudyMetadata
    record: LifecycleRecord
    documents: tuple[StudyDocument, ...]


@dataclass(frozen=True)
class Study:
    key: str
    study_id: str
    title: str
    categories: tuple[StudyTag, ...]
    revisions: tuple[StudyRevision, ...]
    documents: tuple[StudyDocument, ...]
    current_documents: tuple[StudyDocument, ...]
    findings: tuple[str, ...] = ()
    lifecycle_events: tuple[LifecycleRecord, ...] = ()

    @property
    def search_text(self) -> str:
        return "\n".join((self.study_id, self.title,
                          *(tag.display for tag in self.categories)))


@dataclass(frozen=True)
class StudyCatalog:
    application_path: Path
    studies: tuple[Study, ...]
    warnings: tuple[str, ...]

    def revision_for_path(self, path: Path) -> Optional[StudyRevision]:
        target = local_path(path)
        return next((revision for study in self.studies for revision in study.revisions
                     if revision.record.document.document_path == target), None)

    def document_metadata(self) -> dict[tuple[str, Path], str]:
        result: dict[tuple[str, Path], str] = {}
        for study in self.studies:
            for revision in study.revisions:
                path = revision.record.document.document_path
                if path is not None:
                    key = (revision.record.sequence.number, path)
                    result[key] = result.get(key, "") + "\n" + study.search_text
            for document in study.documents:
                if document.record is not None and document.path is not None:
                    key = (document.record.sequence.number, document.path)
                    result[key] = result.get(key, "") + "\n" + study.search_text + "\n" + document.search_text
        return result


def is_stf(path: Path | bytes) -> bool:
    with (io.BytesIO(path) if isinstance(path, bytes) else checked_file(path, MAX_TEXT_BYTES).open("rb")) as source:
        try:
            _, root = next(iterparse_xml(source, events=("start",)))
        except (ET.ParseError, StopIteration):
            return False
    return root.tag == STUDY_ROOT


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element
            if child.tag in (name, "{http://www.ich.org/ectd}" + name)]


def _text(element: ET.Element, name: str) -> str:
    children = _children(element, name)
    return "".join(children[0].itertext()).strip() if children else ""


def _tag(element: ET.Element) -> StudyTag:
    return StudyTag(element.get("name", "").strip(), element.get("info-type", "").strip(),
                    element.get("value", "").strip() or "".join(element.itertext()).strip())


def read_stf(path: Path | bytes) -> StudyMetadata:
    root = parse_xml(io.BytesIO(path) if isinstance(path, bytes) else path).getroot()
    if root.tag != STUDY_ROOT:
        raise ValueError("The document is not an ICH Study Tagging File.")
    identifiers = _children(root, "study-identifier")
    if len(identifiers) != 1:
        raise ValueError("An STF must contain one study identifier.")
    identifier = identifiers[0]
    study_id = _text(identifier, "study-id")
    if not study_id:
        raise ValueError("The STF has no study ID; its study cannot be identified.")
    title = _text(identifier, "title")
    warnings = [] if title else ["Study title is not provided."]
    references = []
    for container in _children(root, "study-document"):
        for content in _children(container, "doc-content"):
            href = content.get(XLINK + "href", "").strip()
            tags = tuple(_tag(tag) for tag in _children(content, "file-tag"))
            if not href:
                warnings.append("A study document has no backbone reference.")
            if not tags:
                warnings.append("A study document has no file tags.")
            elif any(not tag.name for tag in tags):
                warnings.append("A study document has an unnamed file tag.")
            references.append(StfReference(
                href, _text(content, "title"), tags,
                tuple(_tag(prop) for prop in _children(content, "property")),
            ))
    return StudyMetadata(
        study_id, title, tuple(_tag(tag) for tag in _children(identifier, "category")),
        tuple(references), root.get("dtd-version", ""), tuple(dict.fromkeys(warnings)),
    )


def build_study_catalog(
    application: SubmissionModel, *, as_of_sequence: Optional[str] = None,
) -> StudyCatalog:
    if as_of_sequence is not None:
        if as_of_sequence not in {sequence.number for sequence in application.sequences}:
            raise ValueError("The selected study-history sequence is not loaded.")
        application = replace(application, sequences=[
            sequence for sequence in application.sequences if int(sequence.number) <= int(as_of_sequence)
        ])
    lifecycle = build_current_view(application)
    warnings = list(lifecycle.warnings)
    by_key: dict[tuple[Path, str], list[LifecycleRecord]] = {}
    for record in lifecycle.records:
        by_key.setdefault((record.source_path, record.leaf_id), []).append(record)
    groups: dict[str, list[StudyRevision]] = {}
    group_for_record: dict[int, str] = {}
    deleted_groups: set[str] = set()
    for record in lifecycle.records:
        path = record.document.document_path
        target_group = group_for_record.get(id(record.target))
        if record.operation == "delete" and target_group is not None:
            group_for_record[id(record)] = target_group
            deleted_groups.add(target_group)
            continue
        if path is None or path.suffix.casefold() != ".xml" or record.document.path_error:
            continue
        named_stf = path.name.casefold().startswith("stf-") or path.name.casefold().endswith("-stf.xml")
        recognized = named_stf
        try:
            recognized = named_stf or is_stf(path)
            if not recognized:
                continue
            metadata = read_stf(path)
        except (OSError, ValueError, ET.ParseError) as error:
            if recognized or target_group is not None:
                warnings.append("Sequence {} STF {}: {}".format(record.sequence.number, path.name, error))
                logger.warning("Unable to read Study Tagging File")
            else:
                logger.warning("Unable to inspect XML for Study Tagging File metadata")
            continue
        documents = []
        for reference in metadata.references:
            findings = []
            match = None
            try:
                # Some mock/legacy STFs omit the XML path. Scope those IDs to
                # their containing backbone, never to another application.
                key = leaf_reference_key(reference.href, path, application.folder_path, record.source_path)
                matches = by_key.get(key, [])
                if len(matches) != 1:
                    raise ValueError("Backbone leaf is missing or ambiguous.")
                match = matches[0]
                if int(match.sequence.number) > int(record.sequence.number):
                    raise ValueError("Reference points to a future sequence.")
                if match.document.path_error:
                    raise ValueError(match.document.path_error)
                if reference.href.startswith("#"):
                    findings.append("Fragment-only reference interpreted against the containing backbone.")
                if match.operation == "delete" or match.document.document_path is None:
                    raise ValueError("Reference does not identify a document attachment.")
                if match.document.document_path == path:
                    raise ValueError("An STF cannot reference itself as a study document.")
                if any(event.target is match and event.operation in {"replace", "delete"}
                       and int(event.sequence.number) <= int(record.sequence.number)
                       for event in lifecycle.records):
                    findings.append("Reference points to a document superseded or deleted by this sequence.")
                if not local_path(match.document.document_path).is_file():
                    findings.append("Referenced document is missing.")
            except (OSError, ValueError) as error:
                findings.append(str(error))
                match = None
            documents.append(StudyDocument(reference, match, tuple(findings)))
        key = target_group
        if key is not None and groups[key][-1].metadata.study_id != metadata.study_id:
            warnings.append("Sequence {}: linked STF changed study ID; branches are shown separately.".format(record.sequence.number))
            key = None
        if key is None:
            key = str(record.source_path) + "#" + (record.leaf_id or str(path))
            if key in groups:
                key += ":" + str(len(groups))
            groups[key] = []
        groups[key].append(StudyRevision(metadata, record, tuple(documents)))
        group_for_record[id(record)] = key

    studies = []
    for key, revisions in groups.items():
        known: dict[int, StudyDocument] = {}
        unresolved: list[StudyDocument] = []
        members: set[int] = set()
        for revision in revisions:
            if revision.record.operation == "replace" and revision.record.target is not None:
                members.clear()
            valid = revision.record.status != "unresolved"
            for document in revision.documents:
                if document.record is None:
                    unresolved.append(document)
                    continue
                identity = id(document.record)
                previous = known.get(identity)
                if previous is not None:
                    document = StudyDocument(
                        StfReference(
                            document.reference.href, document.reference.title,
                            tuple(dict.fromkeys(previous.reference.tags + document.reference.tags)),
                            tuple(dict.fromkeys(previous.reference.properties + document.reference.properties)),
                        ), document.record,
                        tuple(dict.fromkeys(previous.findings + document.findings)),
                    )
                known[identity] = document
                if valid:
                    members.add(identity)
        # Derive document history from resolved backbone operations, including
        # replacements/deletions that do not repeat their predecessor's STF tags.
        for record in lifecycle.records:
            parent = known.get(id(record.target))
            if parent is None:
                continue
            if id(record) not in known:
                findings = []
                if record.operation != "delete":
                    try:
                        if record.document.path_error:
                            raise ValueError(record.document.path_error)
                        if record.document.document_path is None:
                            raise ValueError("Document has no resolved file reference.")
                        if not local_path(record.document.document_path).is_file():
                            findings.append("Referenced document is missing.")
                    except (OSError, ValueError) as error:
                        findings.append(str(error))
                known[id(record)] = StudyDocument(
                    StfReference("", tags=parent.reference.tags, properties=parent.reference.properties),
                    record, tuple(findings),
                )
            if id(record.target) in members:
                if record.operation in {"replace", "delete"}:
                    members.discard(id(record.target))
                if record.operation != "delete":
                    members.add(id(record))
        if key in deleted_groups:
            members.clear()
        ordered = sorted(known.values(), key=lambda doc: (
            int(doc.record.sequence.number) if doc.record is not None else -1, doc.title,
        ))
        findings = tuple(dict.fromkeys(
            [warning for revision in revisions for warning in revision.metadata.warnings]
            + [warning for doc in (*ordered, *unresolved) for warning in doc.findings]
        ))
        current = tuple(doc for doc in ordered if doc.record is not None
                        and id(doc.record) in members and doc.record.status == "active")
        last = revisions[-1].metadata
        events = tuple(record for record in lifecycle.records if group_for_record.get(id(record)) == key)
        studies.append(Study(key, last.study_id, last.title, last.categories, tuple(revisions),
                             tuple(ordered + unresolved), current, findings, events))
        warnings.extend("{}: {}".format(last.study_id, finding) for finding in findings)
    identifiers = [study.study_id for study in studies]
    if len(set(identifiers)) != len(identifiers):
        warnings.append("Study IDs occur in independent STF branches; those branches are shown separately.")
    return StudyCatalog(application.folder_path, tuple(sorted(studies, key=lambda study: (study.study_id, study.key))),
                        tuple(dict.fromkeys(warnings)))


def build_study_inventory_report(
    applications: tuple[tuple[str, StudyCatalog], ...], generated_date: date,
) -> Report:
    rows = []
    warnings = []
    for name, catalog in applications:
        warnings.extend(name + ": " + warning for warning in catalog.warnings)
        for study in catalog.studies:
            for document in study.documents or (None,):
                record = document.record if document is not None else None
                rows.append(ReportRow(name, (
                    study.study_id, study.title,
                    "; ".join(tag.display for tag in study.categories),
                    ", ".join(dict.fromkeys(event.sequence.number for event in study.lifecycle_events)),
                    record.sequence.number if record is not None else "",
                    document.title if document is not None else "",
                    "; ".join(tag.display for tag in document.reference.tags) if document is not None else "",
                    record.operation or "new" if record is not None else "",
                    record.status if record is not None else "",
                    str(document.path) if document is not None and document.path is not None else (
                        document.reference.href if document is not None else ""),
                    "; ".join(document.findings) if document is not None else "; ".join(study.findings),
                    "\n".join(str(revision.record.document.document_path) for revision in study.revisions
                              if revision.record.document.document_path is not None),
                )))
    return Report(
        "Study Inventory Report", tuple(name for name, _ in applications), generated_date,
        ("Study ID", "Study Title", "Categories", "STF Sequences", "Document Sequence",
         "Document", "File Tags", "Operation", "Lifecycle Status", "Reference", "Findings", "STF References"),
        tuple(rows), tuple(dict.fromkeys(warnings)), notice=STUDY_NOTICE, has_record_dates=False,
    )
