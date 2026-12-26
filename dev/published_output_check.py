"""Read-only, single-sequence published-output review; not technical validation."""

from dataclasses import asdict, dataclass, field
import json
import logging
from pathlib import Path
import re
import sys
from threading import Event
from typing import Callable
import xml.etree.ElementTree as ET


from application_identifiers import normalize_application_type
from ectd_index import Leaf, Section, _fda_date, _local_name, parse_index_tree
from file_security import local_path, relative_reference
from form_extractors.xfa_extractor import _packet_xml, is_xfa
from input_limits import InputLimitError, MAX_TEXT_BYTES, fromstring_xml, parse_xml


logger = logging.getLogger(__name__)
TITLE = "eCTD Published Output Check"
SECTIONS = (
    "A. Submission Overview", "B. Extracted Application Metadata",
    "C. Metadata Consistency Checks", "D. Cover Letter Check",
    "E. FDA Submission Form Check", "F. Signature Assessment",
    "G. Warnings and Items Requiring Review",
)
DISCLAIMER = (
    "Read-only pre-submission review aid for one US FDA eCTD 3.2.2-compatible sequence. "
    "Not formal eCTD technical validation or a regulatory compliance determination. "
    "Verify administrative document identity, applicability, and signatures manually."
)
_FORM = re.compile(
    r"(?<![a-z0-9])(?:FDA[\s_-]*(?:Form[\s_-]*)?|Form[\s_-]+)(1571|356h|3938)(?![a-z0-9])", re.I)
_COVER = re.compile(r"(?<![a-z0-9])cover[\s_-]*letters?(?![a-z0-9])", re.I)
_TYPED_SIGNATURE = re.compile(
    r"(?im)(?:^|\n)\s*(?:/s/\s*|electronically signed by\s*:?\s*)([^\r\n]{2,160})"
)
_FORM_BY_TYPE = {"IND": "1571", "NDA": "356h", "ANDA": "356h", "BLA": "356h", "DMF": "3938"}
_METADATA_FIELDS = (
    "Application type", "Application number", "Sequence number", "Submission type",
    "Submission subtype", "Submission description", "Submission date", "Applicant / sponsor",
    "Applicant identifier", "Contact name", "Contact telephone", "Contact email", "eCTD version",
)
_TEXT_FIELDS = {
    "application-number": "Application number", "application-type": "Application type",
    "sequence-number": "Sequence number", "submission-type": "Submission type",
    "submission-sub-type": "Submission subtype", "sequence-sub-type": "Submission subtype",
    "submission-description": "Submission description", "submission-date": "Submission date",
    "date-of-submission": "Submission date", "company-name": "Applicant / sponsor",
    "applicant-id": "Applicant identifier", "applicant-contact-name": "Contact name",
    "telephone": "Contact telephone", "email": "Contact email",
}


class CheckCancelled(RuntimeError):
    pass


@dataclass(frozen=True)
class MetadataValue:
    name: str
    value: str
    source: str = ""
    location: str = ""


@dataclass(frozen=True)
class Finding:
    section: str
    title: str
    result: str
    explanation: str
    source: str = ""
    location: str = ""


@dataclass(frozen=True)
class SignatureEvidence:
    status: str
    explanation: str
    evidence: tuple[str, ...] = ()


@dataclass
class DocumentCheck:
    title: str
    source: str
    xml_source: str
    hierarchy: str
    cover_evidence: list[str] = field(default_factory=list)
    forms: list[str] = field(default_factory=list)
    form_evidence: list[str] = field(default_factory=list)
    available: bool = False
    signature: SignatureEvidence = field(default_factory=lambda: SignatureEvidence(
        "Unable to Determine", "Signature inspection is supported only for readable PDFs."))


@dataclass
class CheckReport:
    folder: str
    metadata: list[MetadataValue] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    documents: list[DocumentCheck] = field(default_factory=list)
    complete: bool = True


def report_from_dict(value: dict) -> CheckReport:
    return CheckReport(
        folder=value["folder"], complete=value["complete"],
        metadata=[MetadataValue(**row) for row in value["metadata"]],
        findings=[Finding(**row) for row in value["findings"]],
        documents=[DocumentCheck(**{
            **row, "signature": SignatureEvidence(**{
                **row["signature"], "evidence": tuple(row["signature"]["evidence"]),
            }),
        }) for row in value["documents"]],
    )


def _cancelled(cancel: Event) -> None:
    if cancel.is_set():
        raise CheckCancelled("Published output check cancelled; no source files were changed.")


def _signature_representation(value: str) -> bool:
    text = " ".join(value.split()).casefold()
    return any(character.isalpha() for character in text) and text not in {
        "unsigned", "not signed", "false", "off", "no", "none", "null", "n/a",
        "signature", "sign here", "click to sign",
    }




def _extract_metadata(root: ET.Element, source: Path) -> list[MetadataValue]:
    values = []

    def visit(element: ET.Element, location: str, in_admin: bool) -> None:
        name = _local_name(element.tag)
        in_admin = in_admin or name == "admin"
        text = "".join(element.itertext()).strip()
        if in_admin:
            field_name = _TEXT_FIELDS.get(name)
            if name == "id" and re.search(r"/applicant-info\[\d+\]/id\[\d+\]$", location):
                field_name = "Applicant identifier"
            if field_name and text:
                values.append(MetadataValue(field_name, text, str(source), location))
            for key, value in element.attrib.items():
                attribute = _local_name(key)
                field_name = {
                    "application-type": "Application type", "submission-type": "Submission type",
                    "submission-sub-type": "Submission subtype", "sequence-sub-type": "Submission subtype",
                }.get(attribute)
                if field_name and value:
                    values.append(MetadataValue(field_name, value, str(source), location + "/@" + attribute))
        counts: dict[str, int] = {}
        for child in element:
            tag = _local_name(child.tag)
            counts[tag] = counts.get(tag, 0) + 1
            visit(child, f"{location}/{tag}[{counts[tag]}]", in_admin)

    visit(root, "/" + _local_name(root.tag), False)
    return values


def check_sequence(
    folder: Path, cancel: Event | None = None,
    progress: Callable[[str, int, int], None] | None = None,
) -> CheckReport:
    cancel = cancel if cancel is not None else Event()
    _cancelled(cancel)
    folder = local_path(folder)
    if not folder.is_dir() or not re.fullmatch(r"[0-9]{4}", folder.name):
        raise ValueError("Select one published sequence folder with a four-digit name, such as 0000 or 0012.")
    index = relative_reference(folder, "index.xml", folder)
    if not index.is_file():
        raise ValueError("Selected sequence is missing index.xml. eCTD 4.0 and application-root folders are unsupported.")
    try:
        root = parse_xml(index).getroot()
    except (OSError, ValueError, ET.ParseError) as error:
        raise ValueError(f"Unable to parse expected index.xml: {error}") from error
    version = root.get("dtd-version", "")
    if _local_name(root.tag) != "ectd" or version not in {"3.2", "3.2.2"}:
        raise ValueError("Unsupported index.xml: an ICH eCTD backbone with dtd-version 3.2 or 3.2.2 is required.")
    report = CheckReport(str(folder), [MetadataValue("eCTD version", version, str(index), "/ectd/@dtd-version")])

    def finding(section: int, title: str, result: str, explanation: str,
                source: str = "", location: str = "") -> None:
        report.findings.append(Finding(SECTIONS[section], title, result, explanation, source, location))

    nodes = parse_index_tree(root, index)
    pending = [(node, ()) for node in reversed(nodes)]
    attempted = {index}
    documents: dict[str, DocumentCheck] = {}
    regional_count = 0
    regional_links = 0
    foreign_region = False

    def regional(path: Path, context: tuple[str, ...]) -> None:
        nonlocal regional_count
        if path in attempted:
            report.complete = False
            finding(2, "Repeated/circular regional reference", "Review Required",
                    "The same XML was referenced again; it was not reparsed.", str(path))
            return
        attempted.add(path)
        try:
            regional_root = parse_xml(path).getroot()
            if (regional_root.tag != "{http://www.ich.org/fda}fda-regional"
                    or regional_root.get("dtd-version") in {"4", "4.0"}):
                raise ValueError("The linked XML is not a recognizable US FDA regional backbone.")
            regional_count += 1
            report.metadata.extend(_extract_metadata(regional_root, path))
            pending.extend((node, context) for node in reversed(parse_index_tree(regional_root, path)))
            finding(2, "US regional XML", "Pass", "US regional XML parsed; no DTD/schema validation was performed.", str(path))
        except (OSError, ValueError, ET.ParseError) as error:
            report.complete = False
            logger.warning("Published output regional XML could not be evaluated: %s", error)
            finding(2, "Missing/unreadable US regional XML", "Unable to Determine",
                    f"Expected US regional metadata could not be evaluated: {error}", str(path))

    while pending:
        _cancelled(cancel)
        node, context = pending.pop()
        if isinstance(node, Section):
            pending.extend((child, context + (node.name, node.title or ""))
                           for child in reversed(node.children))
            continue
        assert isinstance(node, Leaf)
        href = node.href or ""
        if href.replace("\\", "/").split("/")[-1].casefold() == "us-regional.xml":
            regional_links += 1
            try:
                regional(relative_reference(node.source_path.parent, href, folder), context)
            except ValueError as error:
                report.complete = False
                finding(2, "Unsafe regional reference", "Warning", str(error), str(node.source_path), href)
            continue
        foreign_region = foreign_region or bool(re.search(r"(?:eu|jp|ca)-regional\.xml$", href, re.I))
        if node.operation and node.operation.casefold() == "delete":
            continue
        hierarchy = " / ".join(value for value in context if value)
        document = DocumentCheck(node.title or "(untitled)", "", str(node.source_path), hierarchy)
        if _COVER.search(node.title):
            document.cover_evidence.append("XML document title")
        if re.search(r"m1-2-cover-letters", hierarchy, re.I):
            document.cover_evidence.append("US regional cover-letter section")
        document.forms = sorted({match.group(1).lower() for match in _FORM.finditer(node.title + " " + hierarchy)})
        if document.forms:
            document.form_evidence.append("XML title / hierarchy metadata")
        if not document.forms and re.search(r"m1-1-forms|\bforms\b", hierarchy, re.I):
            document.forms = sorted({value.lower() for value in re.findall(
                r"\b(?:1571|356h|3938)\b", node.title, re.I)})
            if document.forms:
                document.form_evidence.append("Form identifier in the forms section (heuristic)")
        try:
            path = relative_reference(node.source_path.parent, href, folder)
            document.source = str(path)
            key = str(path).casefold()
            document.available = path.is_file()
            if _COVER.search(path.stem):
                document.cover_evidence.append("Filename only (heuristic)" if not document.cover_evidence else "Filename")
            filename_forms = {match.group(1).lower() for match in _FORM.finditer(path.stem)}
            if filename_forms:
                document.forms = sorted(set(document.forms) | filename_forms)
                document.form_evidence.append("Filename identifier (heuristic)")
            existing = documents.get(key)
            if existing is not None:
                if document.title not in existing.title.split(" | "):
                    existing.title += " | " + document.title
                if document.hierarchy and document.hierarchy not in existing.hierarchy.split(" | "):
                    existing.hierarchy += " | " + document.hierarchy
                existing.cover_evidence = sorted(set(existing.cover_evidence + document.cover_evidence))
                existing.forms = sorted(set(existing.forms + document.forms))
                existing.form_evidence = sorted(set(existing.form_evidence + document.form_evidence))
                continue
            if not document.available:
                report.complete = False
                finding(6, document.title, "Warning", "Referenced published document is missing.", document.xml_source, href)
        except ValueError as error:
            key = document.xml_source + "|" + href
            report.complete = False
            document.signature = SignatureEvidence("Unable to Determine", f"Reference was not read: {error}")
            finding(6, document.title, "Review Required",
                    f"Reference outside this sequence or unsafe; no other sequence was read: {error}",
                    document.xml_source, href)
        documents[key] = document
    if not regional_links:
        if foreign_region:
            raise ValueError("Non-US regional submission detected. Only US FDA eCTD 3.2.2-compatible sequences are supported.")
        report.complete = False
        finding(2, "US regional link missing", "Review Required",
                "No us-regional.xml link was identified in index.xml; US scope cannot be established from the index.",
                str(index))
        expected = relative_reference(folder, "m1/us/us-regional.xml", folder)
        regional(expected, ())
        # An unlinked regional backbone is metadata evidence, not published inventory.
    report.documents = list(documents.values())
    for i, document in enumerate(report.documents, 1):
        _cancelled(cancel)
        if progress is not None:
            progress(f"Inspecting {document.title}", i, len(report.documents))
        if document.available and Path(document.source).suffix.casefold() == ".pdf":
            try:
                document.signature, pdf_forms = inspect_signature_and_forms(Path(document.source), cancel)
                document.forms = sorted(set(document.forms) | pdf_forms)
                if pdf_forms:
                    document.form_evidence.append("Recognizable form identifier in PDF title/page text or stored XFA data")
            except CheckCancelled:
                raise
            except (OSError, ValueError, RuntimeError) as error:
                logger.warning("Published output PDF inspection failed: %s", error)
                document.signature = SignatureEvidence("Unable to Determine", f"PDF could not be inspected: {error}")
                finding(6, document.title, "Unable to Determine", str(error), document.source)
    for name in _METADATA_FIELDS:
        if not any(value.name == name for value in report.metadata):
            report.metadata.append(MetadataValue(name, ""))
    for name in ("Sequence number", "Application number", "Submission date"):
        values = [value for value in report.metadata if value.name == name and value.value]
        if not values:
            finding(2, name, "Unable to Determine",
                    "Missing information; no comparison is possible. This is not a finding that the field is required.")
            continue
        if name == "Sequence number":
            for value in values:
                mismatch = value.value != folder.name
                finding(2, name, "Warning" if mismatch else "Pass",
                        f"{'Confirmed inconsistency' if mismatch else 'Matches selected folder'}: "
                        f"regional value {value.value!r}, selected folder {folder.name!r}.", value.source, value.location)
        else:
            compared = {_fda_date(value.value) if name == "Submission date" else value.value for value in values}
            if None in compared:
                finding(2, name, "Review Required", "A date value could not be interpreted; original values are preserved.")
                compared.discard(None)
            if len(compared) > 1:
                explanation = ("Conflicting submission dates are recorded; verify the intended submission date."
                               if name == "Submission date" else
                               "Different application numbers are recorded; they may intentionally refer to multiple "
                               "applications. Review possible conflicts rather than assuming noncompliance.")
                finding(2, name, "Review Required", explanation, values[0].source, values[0].location)
            elif compared:
                finding(2, name, "Pass", "No conflicting comparable XML values were identified.")
    types = {normalize_application_type(value.value, xml_type=True) for value in report.metadata
             if value.name == "Application type" and value.value}
    applicable = _FORM_BY_TYPE.get(next(iter(types))) if len(types) == 1 and regional_count else None
    finding(4, "Potentially applicable FDA form", "Review Required" if applicable is None else "Pass",
            "Applicability cannot be established from the available application type; no form is assumed required."
            if applicable is None else
            f"Application type {next(iter(types))} suggests FDA Form {applicable}. Other listed forms are not "
            "required by this check. Verify applicability for this particular submission.")
    covers = [document for document in report.documents if document.cover_evidence]
    expected_forms = [document for document in report.documents if
                      applicable in document.forms] if applicable else [
                          document for document in report.documents if document.forms]
    for section, title, candidates in ((3, "Cover letter", covers), (4, "FDA submission form", expected_forms)):
        found = bool(candidates) and all(document.available for document in candidates)
        review = not report.complete or len(candidates) > 1 or any(
            evidence.endswith("(heuristic)") for document in candidates
            for evidence in (document.cover_evidence if section == 3 else document.form_evidence))
        finding(section, title, "Review Required" if review or (section == 4 and not applicable) else
                "Pass" if found else "Warning",
                ("Found" if found else "Review required" if candidates or not report.complete else "Not found")
                + f": {len(candidates)} candidate(s). Detection uses titles, hierarchy, document metadata and "
                "available PDF/filename identifiers; it is not a confirmed regulatory determination.")
        for document in candidates:
            evidence = document.cover_evidence if section == 3 else document.form_evidence
            finding(section, document.title, "Review Required" if not document.available else "Pass",
                    "; ".join(evidence) + "; verify document identity manually.",
                    document.source if document.available else document.xml_source, document.hierarchy)
    for document in report.documents:
        if document in covers or document in expected_forms:
            finding(5, document.title, document.signature.status,
                    document.signature.explanation + " " + " ".join(document.signature.evidence),
                    document.source if document.available else document.xml_source)
    finding(0, "Selected sequence", "Pass", f"One sequence only: {folder.name}. No application-wide analysis.", str(index))
    finding(0, "Supported scope", "Pass" if regional_count else "Unable to Determine",
            f"Backbone dtd-version {version}; US regional XML {'identified' if regional_count else 'not verified'}. "
            "The 3.2 backbone is compatible with 3.2.2; the patch release is not independently encoded/verified.")
    finding(2, "index.xml", "Pass", "XML parsed with URV's bounded parser; no schema/DTD validation.", str(index))
    finding(6, "Manual verification", "Review Required", DISCLAIMER)
    _cancelled(cancel)
    return report


def published_output_worker() -> int:
    def emit(value: dict) -> None:
        print(json.dumps(value, ensure_ascii=True), flush=True)
    try:
        request = json.loads(sys.stdin.buffer.read(16 * 1024 + 1))
        report = check_sequence(Path(request["folder"]), progress=lambda text, done, total: emit({
            "type": "progress", "text": text, "done": done, "total": total,
        }))
        emit({"type": "report", "report": asdict(report)})
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, ET.ParseError) as error:
        logger.exception("Published output check failed")
        emit({"type": "error", "error": str(error)})
        return 1
