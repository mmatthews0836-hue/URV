"""Parse the section and leaf hierarchy in an ICH eCTD index.xml file."""

from dataclasses import dataclass, field
from datetime import date
import logging
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
from typing import Dict, List, Optional, Set, Tuple, Union
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
from date_evidence import ECTD_FORM_TITLE_LOCATION
from file_security import local_path, relative_reference
from fda_form_data import fda_1571_submission_date_fields
from input_limits import parse_xml

logger = logging.getLogger(__name__)


@dataclass
class Leaf:
    """A document reference in an eCTD index."""

    title: str
    href: Optional[str]
    operation: Optional[str]
    attributes: Dict[str, str] = field(default_factory=dict)
    source_path: Optional[Path] = None


@dataclass
class Section:
    """A section in the eCTD hierarchy, containing sections and/or leaves."""

    name: str
    attributes: Dict[str, str] = field(default_factory=dict)
    children: List[Union["Section", Leaf]] = field(default_factory=list)
    source_path: Optional[Path] = None
    title: Optional[str] = None


IndexNode = Union[Section, Leaf]


@dataclass
class FdaApplicantContact:
    name: Optional[str] = None
    contact_type: Optional[str] = None
    telephone_numbers: List[str] = field(default_factory=list)
    email_addresses: List[str] = field(default_factory=list)
    fda_attributes: Dict[str, str] = field(default_factory=dict)


@dataclass
class FdaApplicantInformation:
    applicant_id: Optional[str] = None
    company_name: Optional[str] = None
    submission_description: Optional[str] = None
    contacts: List[FdaApplicantContact] = field(default_factory=list)
    fda_attributes: Dict[str, str] = field(default_factory=dict)


@dataclass
class FdaApplicationInformation:
    application_number: Optional[str] = None
    application_type: Optional[str] = None
    fda_attributes: Dict[str, str] = field(default_factory=dict)


@dataclass
class FdaSubmissionInformation:
    submission_id: Optional[str] = None
    submission_type: Optional[str] = None
    sequence_number: Optional[str] = None
    sequence_sub_type: Optional[str] = None
    submission_date: Optional[str] = None
    fda_attributes: Dict[str, str] = field(default_factory=dict)
    date_location: str = ""
    date_context: str = ""
    date_source: str = ""


@dataclass
class FdaApplicationRecord:
    application_information: Optional[FdaApplicationInformation] = None
    submission_information: Optional[FdaSubmissionInformation] = None
    fda_attributes: Dict[str, str] = field(default_factory=dict)


@dataclass
class FdaRegionalMetadata:
    applicant_information: Optional[FdaApplicantInformation] = None
    applications: List[FdaApplicationRecord] = field(default_factory=list)
    fda_attributes: Dict[str, str] = field(default_factory=dict)


@dataclass
class Sequence:
    """A parsed eCTD sequence folder."""

    sequence_number: str
    path: Path
    sections: List[IndexNode]
    fda_metadata: Optional[FdaRegionalMetadata] = None

    @property
    def document_count(self) -> int:
        return count_documents(self.sections)


@dataclass
class Application:
    """An eCTD application containing its sequences in numeric order."""

    root: Path
    sequences: List[Sequence] = field(default_factory=list)
    fda_metadata: Optional[FdaRegionalMetadata] = None


def _local_name(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def _normalized_text(element: Optional[ET.Element]) -> str:
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def _attributes(element: ET.Element) -> Dict[str, str]:
    return {_local_name(name): value for name, value in element.attrib.items()}


def _find_first(element: ET.Element, name: str) -> Optional[ET.Element]:
    return next(
        (child for child in element.iter() if _local_name(child.tag) == name),
        None,
    )


def _collect_fda_attributes(element: ET.Element) -> Dict[str, str]:
    collected: Dict[str, str] = {}

    def visit(current: ET.Element, path: str) -> None:
        for attribute, value in current.attrib.items():
            collected["{}/@{}".format(path, _local_name(attribute))] = value

        child_counts: Dict[str, int] = {}
        for child in current:
            name = _local_name(child.tag)
            child_counts[name] = child_counts.get(name, 0) + 1
            indexed_name = (
                "{}[{}]".format(name, child_counts[name])
                if child_counts[name] > 1
                else name
            )
            visit(child, "{}/{}".format(path, indexed_name))

    visit(element, _local_name(element.tag))
    return collected


_MONTHS = {}
for _number, _name in enumerate(
    ("january", "february", "march", "april", "may", "june",
     "july", "august", "september", "october", "november", "december"), 1
):
    _MONTHS[_name] = _MONTHS[_name[:3]] = _number
_MONTHS["sept"] = 9
_MONTH_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_TITLE_DATE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|" + _MONTH_PATTERN + r"\s+\d{1,2},?\s+\d{4}|"
    r"\d{1,2}\s+" + _MONTH_PATTERN + r"\s+\d{4})\b", re.IGNORECASE,
)


def _fda_date(value: str) -> Optional[str]:
    value = value.strip()
    parts = None
    if re.fullmatch(r"\d{8}", value):
        parts = (int(value[:4]), int(value[4:6]), int(value[6:]))
    elif re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", value):
        parts = tuple(int(part) for part in value.split("-"))
    elif match := re.fullmatch(r"(\d{1,2})([/-])(\d{1,2})\2(\d{4})", value):
        parts = (int(match.group(4)), int(match.group(1)), int(match.group(3)))
    else:
        match = re.fullmatch(r"([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})", value)
        if match:
            month_name, day, year = match.groups()
        else:
            match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})", value)
            if not match:
                return None
            day, month_name, year = match.groups()
        month = _MONTHS.get(month_name.casefold())
        if month is not None:
            parts = (int(year), month, int(day))
    if parts is not None:
        try:
            return date(*parts).isoformat()
        except ValueError:
            return None
    return None


def _submission_date(
    submission_element: ET.Element, legacy_date: str, regional_path: Path, submission_root: Path,
) -> Tuple[Optional[str], str, str, str]:
    structured = next((child for child in submission_element
                       if _local_name(child.tag) in {"submission-date", "date-of-submission"}), None)
    for raw, location in (
        (_normalized_text(structured), "FDA regional XML: submission-information/{}".format(
            _local_name(structured.tag) if structured is not None else "submission-date")),
        (legacy_date, "FDA regional XML: applicant-info/date-of-submission/date"),
    ):
        if not raw:
            continue
        parsed = _fda_date(raw)
        if parsed:
            return parsed, "ectd_metadata", location, raw
        logger.warning("Invalid regional submission date %r in %s", raw, regional_path)
    forms = [element for element in submission_element.iter() if _local_name(element.tag) == "form"]
    if not forms:
        return None, "", "", ""
    form_dates: Dict[str, str] = {}
    for form_element in forms:
        title = _normalized_text(_find_first(form_element, "title"))
        leaf = _find_first(form_element, "leaf")
        href = _attributes(leaf).get("href", "") if leaf is not None else ""
        if not href or "1571" not in (title + " " + href).casefold():
            continue
        try:
            path = relative_reference(regional_path.parent, href, submission_root)
            raw_fields = fda_1571_submission_date_fields(path)
            for value in raw_fields:
                parsed = _fda_date(value)
                if parsed:
                    form_dates[parsed] = value
                else:
                    logger.warning("Invalid FDA 1571 submission date in %s", path)
        except (OSError, ValueError, RuntimeError, ET.ParseError) as error:
            logger.warning("Could not read FDA 1571 submission date from %s: %s", href, error)
    if len(form_dates) == 1:
        value, raw = next(iter(form_dates.items()))
        return value, "fda_form_field", "FDA Form 1571: db_sbmsn_date", raw
    if len(form_dates) > 1:
        logger.warning("Conflicting FDA 1571 submission dates in %s", regional_path)
    titles = [_normalized_text(_find_first(form_element, "title")) for form_element in forms]
    matches = [(title, match, _fda_date(match.group()))
               for title in titles for match in _TITLE_DATE.finditer(title)]
    if any(value is None for _, _, value in matches):
        logger.warning("Invalid date in FDA form title in %s", regional_path)
    dates = {value for _, _, value in matches if value}
    if len(dates) == 1:
        value = dates.pop()
        title, match = next((title, match) for title, match, parsed in matches if parsed == value)
        return value, "ectd_metadata", ECTD_FORM_TITLE_LOCATION, title[max(0, match.start() - 80):match.end() + 80]
    if len(dates) > 1:
        logger.warning("Ambiguous submission dates in FDA form title in %s", regional_path)
    return None, "", "", ""


def _parse_fda_metadata(root: ET.Element, regional_path: Path, submission_root: Path) -> FdaRegionalMetadata:
    admin = _find_first(root, "admin")
    applicant_information = None
    records: List[FdaApplicationRecord] = []

    if admin is not None:
        applicant_element = _find_first(admin, "applicant-info")
        if applicant_element is not None:
            contacts_element = _find_first(applicant_element, "applicant-contacts")
            contacts = []
            if contacts_element is not None:
                for contact_element in contacts_element.iter():
                    if _local_name(contact_element.tag) != "applicant-contact":
                        continue
                    name_element = _find_first(contact_element, "applicant-contact-name")
                    name_attributes = (
                        _attributes(name_element) if name_element is not None else {}
                    )
                    contacts.append(
                        FdaApplicantContact(
                            name=_normalized_text(name_element) or None,
                            contact_type=name_attributes.get("applicant-contact-type"),
                            telephone_numbers=[
                                _normalized_text(element)
                                for element in contact_element.iter()
                                if _local_name(element.tag) == "telephone"
                                and _normalized_text(element)
                            ],
                            email_addresses=[
                                _normalized_text(element)
                                for element in contact_element.iter()
                                if _local_name(element.tag) == "email"
                                and _normalized_text(element)
                            ],
                            fda_attributes=_collect_fda_attributes(contact_element),
                        )
                    )

            applicant_id_element = _find_first(applicant_element, "id")
            company_element = _find_first(applicant_element, "company-name")
            description_element = _find_first(applicant_element, "submission-description")
            applicant_information = FdaApplicantInformation(
                applicant_id=_normalized_text(applicant_id_element) or None,
                company_name=_normalized_text(company_element) or None,
                submission_description=_normalized_text(description_element) or None,
                contacts=contacts,
                fda_attributes=_collect_fda_attributes(applicant_element),
            )

        legacy_element = _find_first(applicant_element, "date-of-submission") if applicant_element is not None else None
        legacy_date = _normalized_text(legacy_element)
        application_set = _find_first(admin, "application-set")
        if application_set is not None:
            for application_element in application_set.iter():
                if _local_name(application_element.tag) != "application":
                    continue
                application_info_element = _find_first(
                    application_element, "application-information"
                )
                submission_info_element = _find_first(
                    application_element, "submission-information"
                )
                application_number_element = (
                    _find_first(application_info_element, "application-number")
                    if application_info_element is not None
                    else None
                )
                submission_id_element = (
                    _find_first(submission_info_element, "submission-id")
                    if submission_info_element is not None
                    else None
                )
                sequence_element = (
                    _find_first(submission_info_element, "sequence-number")
                    if submission_info_element is not None
                    else None
                )
                application_attributes = (
                    _attributes(application_number_element)
                    if application_number_element is not None
                    else {}
                )
                submission_id_attributes = (
                    _attributes(submission_id_element)
                    if submission_id_element is not None
                    else {}
                )
                sequence_attributes = (
                    _attributes(sequence_element) if sequence_element is not None else {}
                )
                submission_date, date_source, date_location, date_context = (
                    _submission_date(submission_info_element, legacy_date, regional_path, submission_root)
                    if submission_info_element is not None else (None, "", "", "")
                )
                records.append(
                    FdaApplicationRecord(
                        application_information=(
                            FdaApplicationInformation(
                                application_number=(
                                    _normalized_text(application_number_element) or None
                                ),
                                application_type=application_attributes.get(
                                    "application-type"
                                ),
                                fda_attributes=_collect_fda_attributes(
                                    application_info_element
                                ),
                            )
                            if application_info_element is not None
                            else None
                        ),
                        submission_information=(
                            FdaSubmissionInformation(
                                submission_id=(
                                    _normalized_text(submission_id_element) or None
                                ),
                                submission_type=submission_id_attributes.get(
                                    "submission-type"
                                ),
                                sequence_number=(
                                    _normalized_text(sequence_element) or None
                                ),
                                sequence_sub_type=sequence_attributes.get(
                                    "submission-sub-type"
                                ),
                                submission_date=submission_date,
                                fda_attributes=_collect_fda_attributes(
                                    submission_info_element
                                ),
                                date_source=date_source,
                                date_location=date_location,
                                date_context=date_context,
                            )
                            if submission_info_element is not None
                            else None
                        ),
                        fda_attributes=_collect_fda_attributes(application_element),
                    )
                )

        if not records and legacy_date:
            legacy_application = _find_first(admin, "application-information")
            legacy_submission = _find_first(legacy_application, "submission") if legacy_application is not None else None
            sequence_element = _find_first(legacy_submission, "sequence-number") if legacy_submission is not None else None
            if legacy_submission is not None and sequence_element is not None:
                submission_date, date_source, date_location, date_context = _submission_date(
                    legacy_submission, legacy_date, regional_path, submission_root
                )
                records.append(FdaApplicationRecord(submission_information=FdaSubmissionInformation(
                    sequence_number=_normalized_text(sequence_element) or None,
                    submission_date=submission_date, date_source=date_source,
                    date_location=date_location, date_context=date_context,
                )))

    return FdaRegionalMetadata(
        applicant_information=applicant_information,
        applications=records,
        fda_attributes=_collect_fda_attributes(root),
    )


def _parse_element(
    element: ET.Element, prune_empty_sections: bool = False
) -> Optional[IndexNode]:
    name = _local_name(element.tag)
    attributes = _attributes(element)

    if name == "leaf":
        title_element = next(
            (child for child in element if _local_name(child.tag) == "title"),
            None,
        )
        return Leaf(
            title=_normalized_text(title_element),
            href=attributes.get("href"),
            operation=attributes.get("operation"),
            attributes=attributes,
        )

    title_element = next(
        (child for child in element if _local_name(child.tag) == "title"),
        None,
    )
    title = _normalized_text(title_element) or attributes.get("title")
    children = []
    for child in element:
        if _local_name(child.tag) == "title":
            continue
        parsed_child = _parse_element(child, prune_empty_sections)
        if parsed_child is not None:
            children.append(parsed_child)

    if prune_empty_sections and not children:
        return None
    return Section(
        name=name,
        attributes=attributes,
        children=children,
        title=title,
    )


def _is_us_regional_leaf(leaf: Leaf) -> bool:
    if leaf.href is None:
        return False
    href_path = urlsplit(leaf.href.replace("\\", "/")).path
    return PurePosixPath(href_path).name.casefold() == "us-regional.xml"


def _expand_linked_regional(
    node: IndexNode,
    source_path: Path,
    submission_root: Path,
    active_paths: Set[Path],
    regional_metadata: List[FdaRegionalMetadata],
) -> List[IndexNode]:
    if isinstance(node, Leaf) and _is_us_regional_leaf(node):
        href = node.href
        parsed_href = urlsplit(href.replace("\\", "/"))
        if parsed_href.scheme or parsed_href.netloc or parsed_href.query or parsed_href.fragment:
            raise ValueError("us-regional.xml must be referenced by a relative file path")

        href_path = PurePosixPath(unquote(parsed_href.path))
        if href_path.is_absolute() or PureWindowsPath(href).is_absolute():
            raise ValueError("us-regional.xml must be referenced by a relative file path")

        regional_path = relative_reference(source_path.parent, href, submission_root)
        try:
            regional_path.relative_to(submission_root)
        except ValueError as error:
            raise ValueError(
                "us-regional.xml reference resolves outside the submission"
            ) from error

        if regional_path in active_paths:
            raise ValueError("Circular us-regional.xml reference: {}".format(regional_path))

        try:
            regional_root = parse_xml(regional_path).getroot()
        except (OSError, ET.ParseError) as error:
            raise ValueError(
                "Could not load us-regional.xml at {}: {}".format(regional_path, error)
            ) from error

        if not regional_metadata:
            regional_metadata.append(_parse_fda_metadata(regional_root, regional_path, submission_root))
        regional_section = _parse_element(regional_root, prune_empty_sections=True)
        if regional_section is None:
            raise ValueError("us-regional.xml contains no sections or leaves")
        active_paths.add(regional_path)
        try:
            return _expand_linked_regional(
                regional_section,
                regional_path,
                submission_root,
                active_paths,
                regional_metadata,
            )
        finally:
            active_paths.remove(regional_path)

    if isinstance(node, Section):
        node.source_path = source_path
        expanded_children: List[IndexNode] = []
        for child in node.children:
            expanded_children.extend(
                _expand_linked_regional(
                    child,
                    source_path,
                    submission_root,
                    active_paths,
                    regional_metadata,
                )
            )
        node.children = expanded_children
        return [node]

    if isinstance(node, Leaf):
        node.source_path = source_path

    return [node]


def parse_index_tree(root: ET.Element, source_path: Path) -> List[IndexNode]:
    """Build the existing hierarchy from an already parsed XML root."""
    nodes = []
    for child in root:
        node = _parse_element(child)
        if node is not None:
            nodes.append(node)
    pending = list(nodes)
    while pending:
        node = pending.pop()
        node.source_path = source_path
        if isinstance(node, Section):
            pending.extend(node.children)
    return nodes


def _parse_index_with_metadata(
    path: Union[str, Path],
) -> Tuple[List[IndexNode], Optional[FdaRegionalMetadata]]:
    index_path = local_path(Path(path))
    root = parse_xml(index_path).getroot()
    if _local_name(root.tag) != "ectd":
        raise ValueError("The XML root element must be ectd")

    submission_root = index_path.parent.resolve()
    nodes: List[IndexNode] = []
    regional_metadata: List[FdaRegionalMetadata] = []
    for parsed_child in parse_index_tree(root, index_path):
        nodes.extend(
            _expand_linked_regional(
                parsed_child,
                index_path,
                submission_root,
                set(),
                regional_metadata,
            )
        )
    return nodes, regional_metadata[0] if regional_metadata else None


def parse_index(path: Union[str, Path]) -> List[IndexNode]:
    """Parse an eCTD index, expanding the linked US regional index in place."""
    nodes, _ = _parse_index_with_metadata(path)
    return nodes


def count_documents(nodes: List[IndexNode]) -> int:
    """Count all leaves in a parsed hierarchy."""
    return sum(
        1 if isinstance(node, Leaf) else count_documents(node.children)
        for node in nodes
    )


def load_application(path: Union[str, Path]) -> Application:
    """Load every numeric child directory containing an index.xml file."""
    application_root = local_path(Path(path))
    if not application_root.is_dir():
        raise ValueError("Application root is not a directory: {}".format(application_root))

    sequence_directories = []
    for child in application_root.iterdir():
        if not child.name.isdecimal():
            continue
        directory = local_path(child)
        if not directory.is_relative_to(application_root):
            raise ValueError("Sequence folder resolves outside the application folder.")
        index_path = relative_reference(directory, "index.xml", application_root)
        if directory.is_dir() and index_path.is_file():
            sequence_directories.append(directory)
    sequence_directories.sort(key=lambda directory: int(directory.name))

    if not sequence_directories:
        raise ValueError(
            "No numeric sequence folders containing index.xml found in {}".format(
                application_root
            )
        )

    sequences = []
    for directory in sequence_directories:
        sections, fda_metadata = _parse_index_with_metadata(directory / "index.xml")
        sequences.append(
            Sequence(
                sequence_number=directory.name,
                path=directory,
                sections=sections,
                fda_metadata=fda_metadata,
            )
        )
    application_metadata = next(
        (sequence.fda_metadata for sequence in sequences if sequence.fda_metadata),
        None,
    )
    return Application(
        root=application_root,
        sequences=sequences,
        fda_metadata=application_metadata,
    )


def format_hierarchy(nodes: List[IndexNode]) -> str:
    """Format parsed sections and leaves as an indented console hierarchy."""
    lines: List[str] = []

    def append_node(node: IndexNode, depth: int) -> None:
        indent = "  " * depth
        if isinstance(node, Section):
            details = ""
            if node.attributes:
                details = " " + " ".join(
                    "{}={!r}".format(key, value)
                    for key, value in sorted(node.attributes.items())
                )
            lines.append("{}[{}]{}".format(indent, node.name, details))
            for child in node.children:
                append_node(child, depth + 1)
            return

        title = node.title or "(untitled)"
        href = node.href if node.href is not None else "(none)"
        operation = node.operation if node.operation is not None else "(none)"
        lines.append(
            "{}- {} | href: {} | operation: {}".format(
                indent, title, href, operation
            )
        )

    for node in nodes:
        append_node(node, 0)
    return "\n".join(lines)
