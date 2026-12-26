"""Read eCTD 4.0 messages into URV's shared, read-only submission model."""

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from threading import local
import xml.etree.ElementTree as ET

from file_security import relative_reference
from input_limits import parse_xml
from submission_model import (
    DocumentNode, NodeMetadata, SectionNode, SubmissionApplicationMetadata, SubmissionContact,
    SubmissionMetadata, SubmissionNode, SubmissionSequence,
)


NS = "{urn:hl7-org:v3}"
FORWARD_COMPATIBILITY_OID = "2.16.840.1.113883.3.989.2.2.1.13.1"
MODULES = {
    "1": "m1-administrative-information-and-prescribing-information",
    "2": "m2-common-technical-document-summaries",
    "3": "m3-quality",
    "4": "m4-nonclinical-study-reports",
    "5": "m5-clinical-study-reports",
}


_context_labels_cache = local()


def _context_labels() -> dict[str, dict[str, str]]:
    labels = getattr(_context_labels_cache, "labels", None)
    if labels is None:
        path = Path(__file__).parent / "config" / "ectd_v4_contexts.json"
        with path.open(encoding="utf-8") as file:
            labels = json.load(file)
        _context_labels_cache.labels = labels
    return labels


@dataclass(frozen=True)
class _Document:
    title: str
    path: Path | None
    path_error: str | None
    attributes: dict[str, str] = field(default_factory=dict)


def _id(element: ET.Element | None) -> tuple[str, str]:
    if element is None:
        return "", ""
    root = element.get("root", "").strip()
    if re.fullmatch(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}", root):
        root = root.lower()
    return root, element.get("extension", "").strip()


def _find(element: ET.Element, path: str) -> ET.Element | None:
    return element.find("/".join(NS + name for name in path.split("/")))


def _findall(element: ET.Element, path: str) -> list[ET.Element]:
    return element.findall("/".join(NS + name for name in path.split("/")))


def _attr(element: ET.Element | None, name: str) -> str:
    return element.get(name, "").strip() if element is not None else ""


def _legacy_documents(sequences: list[SubmissionSequence]) -> dict[str, list[_Document]]:
    result: dict[str, list[_Document]] = {}
    def visit(nodes: list[SubmissionNode], sequence: SubmissionSequence) -> None:
        for node in nodes:
            if isinstance(node, SectionNode):
                visit(node.children, sequence)
            elif node.source_path is not None:
                leaf_id = node.metadata.attributes.get("ID", "")
                source = node.source_path.name.casefold()
                kind = "ich" if source == "index.xml" else source.removesuffix(".xml")
                if leaf_id:
                    key = f"{sequence.number}.{kind}#{leaf_id}"
                    result.setdefault(key, []).append(_Document(node.title, node.document_path, node.path_error))
    for sequence in sequences:
        visit(sequence.nodes, sequence)
    return result


def _metadata(unit: ET.Element, number: str) -> SubmissionMetadata:
    title = _attr(_find(unit, "title"), "value")
    applications = []
    sponsors = []
    contacts = []
    unit_code = _find(unit, "code")
    raw = {
        "format": "eCTD 4.0", "submission_unit_id": _id(_find(unit, "id"))[0],
        "submission_unit_code": _attr(unit_code, "code"),
        "submission_unit_code_system": _attr(unit_code, "codeSystem"),
        "submission_unit_status": _attr(_find(unit, "statusCode"), "code"),
    }
    for relation_index, relation in enumerate(_findall(unit, "componentOf1"), 1):
        submission = _find(relation, "submission")
        if submission is None:
            continue
        prefix = "submission[{}]".format(relation_index)
        sub_code = _find(submission, "code")
        raw[prefix + "/code"] = _attr(sub_code, "code")
        raw[prefix + "/codeSystem"] = _attr(sub_code, "codeSystem")
        for id_index, item in enumerate(_findall(submission, "id/item"), 1):
            root, extension = _id(item)
            raw["{}/id[{}]".format(prefix, id_index)] = root + ("#" + extension if extension else "")
        submission_id = next(
            (_attr(item, "root") for item in _findall(submission, "id/item") if _attr(item, "root")),
            "",
        )
        for party in _findall(submission, "callBackContact/contactParty"):
            person = _find(party, "contactPerson")
            if person is None:
                continue
            names = [_attr(part, "value") for part in _findall(person, "name/part")]
            values = [_attr(item, "value") for item in _findall(person, "telecom/item")]
            contacts.append(SubmissionContact(
                name=" ".join(name for name in names if name) or None,
                telephone_numbers=[value[4:] for value in values if value.casefold().startswith("tel:")],
                email_addresses=[value[7:] for value in values if value.casefold().startswith("mailto:")],
            ))
        for link in _findall(submission, "componentOf"):
            app = _find(link, "application")
            if app is None:
                continue
            app_id = next(iter(_findall(app, "id/item")), None)
            app_number = _attr(app_id, "extension") or _attr(app_id, "root")
            app_code = _attr(_find(app, "code"), "code")
            applications.append(SubmissionApplicationMetadata(
                application_number=app_number or None,
                submission_id=submission_id or None,
                sequence_number=number,
                application_type=app_code or None,
                submission_type=_attr(sub_code, "code") or None,
            ))
            for part in _findall(app, "holder/applicant/sponsorOrganization/name/part"):
                value = _attr(part, "value")
                if value:
                    sponsors.append(value)
    return SubmissionMetadata(
        sponsor=sponsors[0] if sponsors and len(set(sponsors)) == 1 else None,
        submission_description=title or None,
        contacts=contacts,
        applications=applications,
        raw_attributes=raw,
    )


def load_v4_sequences(
    root: Path, directories: list[Path], v3_sequences: list[SubmissionSequence],
) -> list[SubmissionSequence]:
    definitions: dict[tuple[str, str], _Document] = {}
    legacy = _legacy_documents(v3_sequences)
    result = []
    for directory in sorted(directories, key=lambda path: int(path.name)):
        source = relative_reference(directory, "submissionunit.xml", root)
        message = parse_xml(source).getroot()
        if message.tag != NS + "PORP_IN000001UV" or message.get("ITSVersion") != "XML_1.0":
            raise ValueError("Unsupported eCTD 4.0 message: {}".format(source))
        units = _findall(message, "controlActProcess/subject/submissionUnit")
        if len(units) != 1:
            raise ValueError("Expected one eCTD 4.0 submission unit in {}".format(source))
        unit = units[0]
        relations = _findall(unit, "componentOf1")
        numbers = [_attr(_find(relation, "sequenceNumber"), "value") for relation in relations]
        if not any(value.isdecimal() and int(value) == int(directory.name) for value in numbers):
            raise ValueError("Sequence number does not match the submission unit folder: {}".format(source))

        for relation in relations:
            submission = _find(relation, "submission")
            if submission is None:
                continue
            for link in _findall(submission, "componentOf"):
                app = _find(link, "application")
                if app is None:
                    continue
                for component in _findall(app, "component"):
                    doc = _find(component, "document")
                    if doc is None:
                        continue
                    doc_id = _id(_find(doc, "id"))
                    if not doc_id[0]:
                        raise ValueError("Document definition is missing its identifier in {}".format(source))
                    title = _attr(_find(doc, "title"), "value")
                    reference = _attr(_find(doc, "text/reference"), "value")
                    previous = definitions.get(doc_id)
                    if not reference and previous is not None:
                        definitions[doc_id] = _Document(
                            title or previous.title, previous.path, previous.path_error, previous.attributes,
                        )
                        continue
                    if previous is not None:
                        raise ValueError("Duplicate eCTD 4.0 document definition: {}".format(doc_id[0]))
                    path = None
                    error = None
                    if reference:
                        try:
                            path = relative_reference(directory, reference, root)
                        except ValueError as exc:
                            error = str(exc)
                    else:
                        error = "Document definition has no file reference."
                    text = _find(doc, "text")
                    integrity = _find(doc, "text/integrityCheck")
                    attributes = {
                        "document-reference": reference,
                        "document-integrity-algorithm": _attr(text, "integrityCheckAlgorithm"),
                        "document-integrity-value": (integrity.text or "").strip() if integrity is not None else "",
                    }
                    definitions[doc_id] = _Document(title, path, error, attributes)

        modules: dict[str, SectionNode] = {}
        section_nodes: dict[tuple[str, str, str], SectionNode] = {}
        nodes: list[SubmissionNode] = []
        for component in _findall(unit, "component"):
            cou = _find(component, "contextOfUse")
            if cou is None:
                continue
            cou_id = _id(_find(cou, "id"))
            code_element = _find(cou, "code")
            code = _attr(code_element, "code")
            status = _attr(_find(cou, "statusCode"), "code")
            doc_id = _id(_find(cou, "derivedFrom/documentReference/id"))
            document = definitions.get(doc_id)
            if doc_id[0] == FORWARD_COMPATIBILITY_OID:
                matches = legacy.get(doc_id[1], [])
                number = doc_id[1].split(".", 1)[0]
                if number.isdecimal() and int(number) < int(directory.name) and len(matches) == 1:
                    document = matches[0]
            error = document.path_error if document else None
            if doc_id[0] and document is None:
                error = "Document reference could not be resolved in the loaded application: {}{}".format(
                    doc_id[0], "#" + doc_id[1] if doc_id[1] else "",
                )
            elif not doc_id[0] and status.casefold() != "suspended":
                error = "Context of use has no document reference."
            attributes = {
                "ID": cou_id[0] + ("#" + cou_id[1] if cou_id[1] else ""),
                "context-id-extension": cou_id[1],
                "context-code": code, "context-code-system": _attr(code_element, "codeSystem"),
                "context-status": status, "document-id": doc_id[0],
                "document-id-extension": doc_id[1],
                "priority": _attr(_find(component, "priorityNumber"), "value"),
            }
            if document is not None:
                attributes.update(document.attributes)
            replacements = [
                "#".join(part for part in _id(_find(item, "relatedContextOfUse/id")) if part)
                for item in _findall(cou, "replacementOf")
            ]
            if replacements:
                attributes["replaces-context"] = ", ".join(replacements)
            for keyword in _findall(cou, "referencedBy/keyword/code"):
                attributes.setdefault("keywords", "")
                attributes["keywords"] += (", " if attributes["keywords"] else "") + _attr(keyword, "code")
            title = document.title if document and document.title else (
                "Context of use {} ({})".format(code or cou_id[0] or "unknown", status or "unknown status")
            )
            node = DocumentNode(
                title=title, document_path=document.path if document else None,
                has_reference=bool(doc_id[0]), path_error=error,
                metadata=NodeMetadata(attributes=attributes), source_path=source,
            )
            match = re.match(r"^(?:ich|us)_([1-5])(?:\.|$)", code, re.IGNORECASE)
            if match is None:
                module_key = "other"
                module_label = "Other contexts of use"
            else:
                module_key = match.group(1)
                module_label = MODULES[module_key]
            if module_key not in modules:
                modules[module_key] = SectionNode(module_label, NodeMetadata())
                nodes.append(modules[module_key])
            code_system = _attr(code_element, "codeSystem")
            section_key = (module_key, code or "(no context code)", code_system)
            if section_key not in section_nodes:
                description = _context_labels().get(code_system, {}).get(code)
                section_nodes[section_key] = SectionNode(
                    label=code or "(no context code)",
                    xml_title="{} [{}]".format(description, code) if description else None,
                    metadata=NodeMetadata(attributes={"code": code, "codeSystem": code_system}),
                )
                modules[module_key].children.append(section_nodes[section_key])
            section_nodes[section_key].children.append(node)
        nodes.sort(key=lambda node: next(
            (int(key) for key, value in modules.items() if value is node and key.isdecimal()), 6
        ))
        result.append(SubmissionSequence(
            directory.name, directory, nodes, _metadata(unit, directory.name), format_version="4.0",
        ))
    return result
