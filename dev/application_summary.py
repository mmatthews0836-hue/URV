"""Conservative, source-based suggestions for application-level information."""

from datetime import date
from pathlib import Path
import re
from typing import Callable, Optional
import xml.etree.ElementTree as ET

from pdf_form_fields import read_widget_values
from pdf_processing import PdfDocument
from pdf_search import inspect_pdf_structure
from form_extractors import is_xfa

from correspondence import CorrespondenceService
from non_ectd_content import EXTRACTABLE_SUFFIXES, extract_non_pdf_text, walk_content
from submission_model import DocumentNode, SectionNode, SubmissionModel
from application_identifiers import structured_application_ids
from product_identity import application_display_id


FIELD_GROUPS = (
    ("Application Information", (
        ("application_id", "Application ID"),
        ("sponsor", "Sponsor/Applicant"),
        ("indication", "Indication"),
        ("country", "Country"),
        ("current_status", "Current Status"),
    )),
)
FIELDS = tuple(key for _, fields in FIELD_GROUPS for key, _ in fields) + (
    "product_name", "next_dsur_due_date",
)


def build_request(application: SubmissionModel, correspondence_folder: Optional[Path]) -> dict:
    sequences = []
    for sequence in sorted(application.sequences, key=lambda seq: int(seq.number), reverse=True):
        documents = []
        def visit(nodes):
            for node in nodes:
                if isinstance(node, SectionNode):
                    visit(node.children)
                elif isinstance(node, DocumentNode) and node.has_reference and node.document_path:
                    documents.append({"title": node.title, "path": str(node.document_path)})
        visit(sequence.nodes)
        metadata = sequence.metadata
        sequences.append({
            "number": sequence.number,
            "folder": str(sequence.folder_path),
            "sponsor": metadata.sponsor if metadata else None,
            "application_numbers": [
                candidate.identifier for candidate in structured_application_ids(
                    (item.application_type or "", item.application_number or "")
                    for item in (metadata.applications if metadata else [])
                ).candidates
            ],
            "documents": documents,
        })
    return {
        "application_id": application_display_id(application),
        "folder": str(application.folder_path), "sequences": sequences,
        "correspondence": str(correspondence_folder) if correspondence_folder else "",
    }


def _pdf_content(path: Path) -> tuple[str, dict[str, str]]:
    with PdfDocument(path) as document:
        content = "\n".join(document.page_text(index) for index in range(document.page_count))
    metadata = inspect_pdf_structure(path).metadata
    return content, {
        "creationDate": metadata.creation_date or "",
        "modDate": metadata.modification_date or "",
    }


def extract_suggestions(request: dict, xfa_extractor: Callable) -> dict:
    values = {key: "" for key in FIELDS}
    sources = {key: "" for key in FIELDS}
    errors = []

    def set_value(key: str, value: str, source: str) -> None:
        if value and not values[key]:
            values[key] = value.strip()
            sources[key] = source

    set_value("application_id", request["application_id"], "Loaded application")
    forms: list[str] = []
    for sequence_index, seq in enumerate(request["sequences"]):
        origin = "Sequence {}".format(seq["number"])
        for value in seq["application_numbers"]:
            set_value("application_id", value, origin)
        if sequence_index == 0:
            set_value("sponsor", seq["sponsor"] or "", origin)
        sequence_forms = []
        for doc in seq["documents"]:
            if any(Path(doc["path"]).resolve().is_relative_to(Path(root).resolve())
                   for root in request.get("excluded_document_roots", [])):
                continue
            text = (doc["title"] + " " + Path(doc["path"]).name).casefold().replace("_", " ")
            if re.search(r"\b(?:1571|356\s*h)\b", text) and Path(doc["path"]).suffix.casefold() == ".pdf":
                sequence_forms.append(doc["path"])
        if not forms and sequence_forms:
            forms = list(dict.fromkeys(sequence_forms))
    if len(forms) > 1:
        errors.append("Multiple FDA forms were found in the latest sequence containing a form; "
                      "product and indication suggestions were not selected.")
    if len(forms) == 1:
        form = Path(forms[0])
        try:
            names = {"db_prdct_name", "db_trade_name", "db_established_name",
                     "db_drug_names", "db_indication"}
            fields = {}
            widget_error = ""
            if not is_xfa(form):
                try:
                    fields = dict(read_widget_values(form, names.__contains__))
                except (OSError, RuntimeError, ValueError) as error:
                    widget_error = str(error)
            xfa = xfa_extractor(form)
            if xfa:
                fields.update(xfa)
            elif widget_error:
                raise ValueError(widget_error)
            origin = "FDA form: " + str(form)
            for key, names in (
                ("product_name", ("db_prdct_name", "db_trade_name", "db_established_name", "db_drug_names")),
                ("indication", ("db_indication",)),
            ):
                for name in names:
                    set_value(key, fields.get(name, ""), origin)
        except (OSError, RuntimeError, ValueError, ET.ParseError) as error:
            errors.append("Unable to read FDA form {}: {}".format(form, error))

    letters = []
    roots = request.get("content_folders")
    if roots is None:
        roots = [request["correspondence"]] if request["correspondence"] else []
    paths = {Path(path) for path in request.get("content_files", [])}
    excluded_files = {Path(path).resolve() for path in request.get("content_excluded_files", [])}
    for folder in roots:
        root = Path(folder)
        if not root.is_dir():
            errors.append("Correspondence folder not found: {}".format(root))
        else:
            def onerror(error: OSError) -> None:
                errors.append("Unable to scan correspondence: {}".format(error))
            for directory, _, filenames in walk_content(
                root, onerror=onerror,
                excluded_roots=tuple(Path(path) for path in request.get("content_exclusions", {}).get(folder, [])),
            ):
                paths.update(Path(directory) / filename for filename in filenames)
    for path in sorted(paths, key=lambda item: str(item).casefold()):
        if path.resolve() in excluded_files:
            continue
        if not path.is_file():
            errors.append("Linked file not found: {}".format(path))
            continue
        if path.suffix.casefold() not in EXTRACTABLE_SUFFIXES:
            continue
        try:
            if path.suffix.casefold() == ".pdf":
                content, metadata = _pdf_content(path)
            else:
                content = extract_non_pdf_text(path)
                metadata = {}
            if CorrespondenceService._correspondence_origin(path.name, content) != "FDA Correspondence":
                continue
            day, _ = CorrespondenceService._extract_date(content, metadata, path.name)
            letters.append((day, path, content))
        except (OSError, RuntimeError, ValueError) as error:
            errors.append("Unable to read correspondence {}: {}".format(path, error))
    letters.sort(key=lambda item: (item[0] or date.min, str(item[1]).casefold()), reverse=True)
    for day, path, text in letters:
        origin = "FDA correspondence: " + str(path)
        if day:
            lower = text.casefold()
            status = ""
            if re.search(r"\b(?:approves? the application|application (?:is|has been) approved)\b", lower):
                status = "Approved"
            elif re.search(r"\b(?:clinical hold (?:is|has been) imposed|placed on clinical hold)\b", lower):
                status = "Clinical hold"
            elif re.search(r"\b(?:clinical hold (?:has been|is) lifted|release of clinical hold)\b", lower):
                status = "Clinical hold released"
            elif re.search(r"\b(?:safe to proceed|may proceed)\b", lower):
                status = "May proceed"
            elif re.search(r"\baccepted for filing\b", lower):
                status = "Accepted for filing"
            if status and not values["current_status"]:
                set_value("current_status", status, origin)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for line in lines:
            due = re.search(r"\b(?:next )?dsur (?:due date|due)\s*:\s*(.+)", line, re.I)
            if due:
                set_value("next_dsur_due_date", due.group(1).strip(), origin)
    if not values["next_dsur_due_date"]:
        for seq in request["sequences"]:
            for doc in seq["documents"]:
                path = Path(doc["path"])
                if any(path.resolve().is_relative_to(Path(root).resolve())
                       for root in request.get("excluded_document_roots", [])):
                    continue
                if not re.search(r"\bdsur\b|development safety update report",
                                 doc["title"] + " " + path.stem, re.I) or path.suffix.casefold() != ".pdf":
                    continue
                try:
                    content, _ = _pdf_content(path)
                    match = re.search(r"\b(?:next )?dsur (?:due date|due)\s*:\s*([^\r\n]+)", content, re.I)
                    if match:
                        set_value("next_dsur_due_date", match.group(1), "DSUR: " + str(path))
                        break
                except (OSError, RuntimeError, ValueError) as error:
                    errors.append("Unable to read DSUR {}: {}".format(path, error))
            if values["next_dsur_due_date"]:
                break
    return {"values": values, "sources": sources, "errors": errors}


