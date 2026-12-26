"""Parser-independent submission data used by the viewer UI."""

from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Dict, List, Optional, Tuple, Union
from urllib.parse import unquote, urlsplit
from application_identifiers import normalize_application_type
from file_security import local_path, relative_reference

from ectd_index import (
    Application,
    FdaRegionalMetadata,
    IndexNode,
    Leaf,
    Section,
    Sequence,
    load_application,
)


@dataclass
class SubmissionContact:
    name: Optional[str] = None
    telephone_numbers: List[str] = field(default_factory=list)
    email_addresses: List[str] = field(default_factory=list)


@dataclass
class SubmissionApplicationMetadata:
    application_number: Optional[str] = None
    submission_id: Optional[str] = None
    sequence_number: Optional[str] = None
    submission_date: Optional[str] = None
    application_type: Optional[str] = None
    submission_type: Optional[str] = None
    date_location: str = ""
    date_context: str = ""
    date_source: str = ""

    @property
    def application_type_display(self) -> str:
        return normalize_application_type(self.application_type or "", xml_type=True)


@dataclass
class SubmissionMetadata:
    sponsor: Optional[str] = None
    applicant_id: Optional[str] = None
    submission_description: Optional[str] = None
    contacts: List[SubmissionContact] = field(default_factory=list)
    applications: List[SubmissionApplicationMetadata] = field(default_factory=list)
    raw_attributes: Dict[str, str] = field(default_factory=dict)


@dataclass
class NodeMetadata:
    attributes: Dict[str, str] = field(default_factory=dict)
    operation: Optional[str] = None


@dataclass
class SectionNode:
    label: str
    metadata: NodeMetadata
    children: List["SubmissionNode"] = field(default_factory=list)
    xml_title: Optional[str] = None


@dataclass
class DocumentNode:
    title: str
    document_path: Optional[Path]
    has_reference: bool
    path_error: Optional[str]
    metadata: NodeMetadata
    source_context: Optional[List[Tuple[str, Dict[str, str]]]] = None
    source_path: Optional[Path] = None


SubmissionNode = Union[SectionNode, DocumentNode]


@dataclass
class SubmissionNodeSelection:
    node: SubmissionNode
    sequence_number: str
    section_context: List[Tuple[str, Dict[str, str]]]
    metadata: Optional[SubmissionMetadata]


@dataclass
class SubmissionSequence:
    number: str
    folder_path: Path
    nodes: List[SubmissionNode]
    metadata: Optional[SubmissionMetadata] = None
    format_version: str = "3.2.2"

    @property
    def backbone_path(self) -> Path:
        return self.folder_path / ("submissionunit.xml" if self.format_version == "4.0" else "index.xml")

    @property
    def document_count(self) -> int:
        def count(nodes: List[SubmissionNode]) -> int:
            return sum(
                int(self.format_version != "4.0" or node.has_reference)
                if isinstance(node, DocumentNode)
                else count(node.children)
                for node in nodes
            )

        return count(self.nodes)


@dataclass
class SubmissionModel:
    folder_path: Path
    display_name: str
    identifier: str
    sequences: List[SubmissionSequence]
    metadata: Optional[SubmissionMetadata] = None
    records_loaded: bool = True
    workspace_description: str = ""
    product_id: str = ""
    product_identity_error: str = ""
    product_identity_pending: bool = False
    workspace_product: bool = False
    product_name: str = ""
    product_type: str = ""
    ectd_sources: Tuple[Path, ...] = ()


def _convert_metadata(
    metadata: Optional[FdaRegionalMetadata],
) -> Optional[SubmissionMetadata]:
    if metadata is None:
        return None

    applicant = metadata.applicant_information
    applications = []
    for record in metadata.applications:
        application = record.application_information
        submission = record.submission_information
        applications.append(
            SubmissionApplicationMetadata(
                application_number=(
                    application.application_number if application else None
                ),
                submission_id=submission.submission_id if submission else None,
                sequence_number=(
                    submission.sequence_number if submission else None
                ),
                submission_date=submission.submission_date if submission else None,
                application_type=application.application_type if application else None,
                submission_type=submission.submission_type if submission else None,
                date_location=submission.date_location if submission else "",
                date_context=submission.date_context if submission else "",
                date_source=submission.date_source if submission else "",
            )
        )

    return SubmissionMetadata(
        sponsor=applicant.company_name if applicant else None,
        applicant_id=applicant.applicant_id if applicant else None,
        submission_description=(
            applicant.submission_description if applicant else None
        ),
        contacts=[
            SubmissionContact(
                name=contact.name,
                telephone_numbers=list(contact.telephone_numbers),
                email_addresses=list(contact.email_addresses),
            )
            for contact in applicant.contacts
        ]
        if applicant
        else [],
        applications=applications,
        raw_attributes=dict(metadata.fda_attributes),
    )


def _resolve_document_path(sequence: Sequence, leaf: Leaf) -> Path:
    href = (leaf.href or "").strip()
    if not href:
        raise ValueError("The selected document has no href metadata.")

    base_path = leaf.source_path.parent if leaf.source_path else sequence.path
    return relative_reference(base_path, href, sequence.path.parent)


def _convert_nodes(
    nodes: List[IndexNode],
    sequence: Sequence,
    section_context: Optional[List[Tuple[str, Dict[str, str]]]] = None,
) -> List[SubmissionNode]:
    section_context = section_context or []
    converted: List[SubmissionNode] = []
    for node in nodes:
        if isinstance(node, Section):
            current_context = section_context + [
                (node.name, dict(node.attributes))
            ]
            converted.append(
                SectionNode(
                    label=node.name,
                    metadata=NodeMetadata(attributes=dict(node.attributes)),
                    children=_convert_nodes(
                        node.children, sequence, current_context
                    ),
                    xml_title=node.title,
                )
            )
            continue

        document_path: Optional[Path] = None
        path_error: Optional[str] = None
        if node.href:
            try:
                document_path = _resolve_document_path(sequence, node)
            except ValueError as error:
                path_error = str(error)
        converted.append(
            DocumentNode(
                title=node.title,
                document_path=document_path,
                has_reference=bool(node.href),
                path_error=path_error,
                metadata=NodeMetadata(
                    attributes=dict(node.attributes),
                    operation=node.operation,
                ),
                source_context=list(section_context),
                source_path=node.source_path,
            )
        )
    return converted


def _find_section(
    nodes: List[SubmissionNode], label: str
) -> Optional[SectionNode]:
    for node in nodes:
        if isinstance(node, SectionNode):
            if node.label.casefold() == label:
                return node
            found = _find_section(node.children, label)
            if found is not None:
                return found
    return None


def _is_submission_form(document: DocumentNode) -> bool:
    if document.source_context is None:
        return False
    context_names = {name.casefold() for name, _ in document.source_context}
    return "submission-information" in context_names and "form" in context_names


def _extract_submission_forms(
    nodes: List[SubmissionNode],
) -> List[DocumentNode]:
    moved: List[DocumentNode] = []
    retained: List[SubmissionNode] = []
    for node in nodes:
        if isinstance(node, DocumentNode) and _is_submission_form(node):
            moved.append(node)
        else:
            if isinstance(node, SectionNode):
                moved.extend(_extract_submission_forms(node.children))
            retained.append(node)
    nodes[:] = retained
    return moved


def _is_primary_submission_form(document: SubmissionNode) -> bool:
    if not isinstance(document, DocumentNode):
        return False
    title = document.title.casefold()
    return "form fda 1571" in title or "form fda 356h" in title


def _remove_empty_submission_form_sections(
    nodes: List[SubmissionNode], in_submission_information: bool = False
) -> None:
    retained: List[SubmissionNode] = []
    for node in nodes:
        if not isinstance(node, SectionNode):
            retained.append(node)
            continue
        is_submission_information = (
            in_submission_information
            or node.label.casefold() == "submission-information"
        )
        if (
            is_submission_information
            and node.label.casefold() == "form"
        ):
            continue
        _remove_empty_submission_form_sections(
            node.children, is_submission_information
        )
        retained.append(node)
    nodes[:] = retained


def _place_submission_forms_in_m1_1(
    nodes: List[SubmissionNode],
) -> None:
    target = _find_section(nodes, "m1-1-forms")
    regional = None
    if target is None:
        regional = _find_section(nodes, "m1-regional")
        if regional is None:
            regional = _find_section(
                nodes, "m1-administrative-information-and-prescribing-information"
            )
        if regional is None:
            return

    forms = _extract_submission_forms(nodes)
    _remove_empty_submission_form_sections(nodes)
    if not forms:
        return

    if target is None:
        target = SectionNode(
            label="m1-1-forms",
            metadata=NodeMetadata(),
        )
        regional.children.append(target)
    target.children.extend(forms)
    target.children.sort(key=lambda node: not _is_primary_submission_form(node))


def _module_sort_key(node: SubmissionNode) -> Tuple[int, int]:
    if isinstance(node, SectionNode):
        module, _, _ = node.label.partition("-")
        if module.startswith("m") and module[1:].isdigit():
            return 0, int(module[1:])
    return 1, 0


def _convert_sequence(sequence: Sequence) -> SubmissionSequence:
    nodes = _convert_nodes(sequence.sections, sequence)
    _place_submission_forms_in_m1_1(nodes)
    nodes.sort(key=_module_sort_key)
    return SubmissionSequence(
        number=sequence.sequence_number,
        folder_path=sequence.path,
        nodes=nodes,
        metadata=_convert_metadata(sequence.fda_metadata),
    )


def _application_identifier(metadata: Optional[SubmissionMetadata]) -> str:
    if metadata is not None:
        for application in metadata.applications:
            if application.application_number:
                return application.application_number
            if application.submission_id:
                return application.submission_id
    return "Not provided"


def from_ectd_application(application: Application) -> SubmissionModel:
    """Adapt the current parser result into the UI-facing submission model."""
    sequences = [_convert_sequence(sequence) for sequence in application.sequences]
    metadata = _convert_metadata(application.fda_metadata)
    return SubmissionModel(
        folder_path=application.root,
        display_name=application.root.name,
        identifier=_application_identifier(metadata),
        sequences=sequences,
        metadata=metadata,
    )


def is_ectd_folder(path: Union[str, Path]) -> bool:
    root = local_path(Path(path))
    if not root.is_dir():
        raise ValueError("Application root is not a directory: {}".format(root))
    for child in root.iterdir():
        if not child.name.isdecimal():
            continue
        directory = local_path(child)
        if not directory.is_relative_to(root):
            raise ValueError("Sequence folder resolves outside the application folder.")
        if directory.is_dir() and any(
            relative_reference(directory, name, root).is_file()
            for name in ("index.xml", "submissionunit.xml")
        ):
            return True
    return False


def load_submission(path: Union[str, Path], *, include_records: bool = True) -> SubmissionModel:
    """Load an eCTD application and return parser-independent UI data."""
    if not include_records:
        folder = local_path(Path(path))
        if not folder.is_dir():
            raise ValueError("Application folder does not exist: {}".format(folder))
        return SubmissionModel(folder, folder.name, "Not provided", [], records_loaded=False)
    root = local_path(Path(path))
    if not root.is_dir():
        raise ValueError("Application root is not a directory: {}".format(root))
    v4_directories = []
    for child in root.iterdir():
        if not child.name.isdecimal():
            continue
        directory = local_path(child)
        if not directory.is_relative_to(root):
            raise ValueError("Sequence folder resolves outside the application folder.")
        if directory.is_dir() and relative_reference(directory, "submissionunit.xml", root).is_file():
            v4_directories.append(directory)
    if not v4_directories:
        return from_ectd_application(load_application(root))

    from ectd_v4 import load_v4_sequences

    has_v3 = any(
        child.is_dir() and child.name.isdecimal()
        and relative_reference(child, "index.xml", root).is_file()
        for child in root.iterdir()
    )
    if has_v3:
        application = from_ectd_application(load_application(root))
    else:
        application = SubmissionModel(root, root.name, "Not provided", [])
    directories = {int(sequence.number) for sequence in application.sequences}
    for directory in v4_directories:
        number = int(directory.name)
        if number in directories:
            raise ValueError("Ambiguous eCTD sequence number: {}".format(directory.name))
        directories.add(number)
    application.sequences.extend(load_v4_sequences(root, v4_directories, application.sequences))
    application.sequences.sort(key=lambda sequence: int(sequence.number))
    v4_metadata = next(
        (sequence.metadata for sequence in application.sequences
         if sequence.format_version == "4.0" and sequence.metadata),
        None,
    )
    if application.metadata is None:
        application.metadata = v4_metadata
    elif v4_metadata is not None:
        application.metadata = replace(
            application.metadata,
            sponsor=application.metadata.sponsor or v4_metadata.sponsor,
            contacts=application.metadata.contacts or v4_metadata.contacts,
            applications=application.metadata.applications or v4_metadata.applications,
        )
    application.identifier = _application_identifier(application.metadata)
    return application


def refresh_submission(application: SubmissionModel) -> SubmissionModel:
    """Reload indexed sequences, preserving the application's local identity."""
    if application.workspace_product:
        return replace(application, records_loaded=True)
    root = local_path(application.folder_path)
    if not root.is_dir():
        raise ValueError("Application folder does not exist: {}".format(root))
    for child in root.iterdir():
        if not child.name.isdecimal():
            continue
        directory = local_path(child)
        if not directory.is_relative_to(root):
            raise ValueError("Sequence folder resolves outside the application folder.")
        if directory.is_dir() and any(
            relative_reference(directory, name, root).is_file()
            for name in ("index.xml", "submissionunit.xml")
        ):
            loaded = load_submission(root)
            return replace(loaded, display_name=application.display_name,
                           workspace_description=application.workspace_description,
                           product_id=application.product_id,
                           product_identity_pending=application.product_identity_pending)
    return replace(application, sequences=[], metadata=None,
                   identifier="Not provided", records_loaded=True)
