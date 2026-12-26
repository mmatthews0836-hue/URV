"""Read selected case information from HL7 E2B(R3) messages."""

from dataclasses import dataclass
import codecs
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from input_limits import checked_file, iterparse_xml, parse_xml, read_bytes, MAX_TEXT_BYTES

H = "{urn:hl7-org:v3}"
ICH = "2.16.840.1.113883.3.989."
MEDDRA = "2.16.840.1.113883.6.163"


@dataclass(frozen=True)
class SafetyCase:
    sections: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    sender: str = ""


def _text(element: ET.Element | None) -> str:
    return "".join(element.itertext()).strip() if element is not None else ""


def _node(parent: ET.Element | None, path: str) -> ET.Element | None:
    return parent.find(path, {"h": H[1:-1]}) if parent is not None else None


def _nodes(parent: ET.Element | None, path: str) -> list[ET.Element]:
    return parent.findall(path, {"h": H[1:-1]}) if parent is not None else []


def _display(element: ET.Element | None) -> str:
    if element is None or element.get("nullFlavor"):
        return ""
    original = _text(_node(element, "h:originalText"))
    return element.get("displayName", "") or original or (
        "Code: " + element.get("code", "") if element.get("code") else _text(element)
    )


def _date(value: str) -> str:
    return value[:4] + "-" + value[4:6] + "-" + value[6:8] if len(value) >= 8 and value[:8].isdigit() else value


def _date_node(element: ET.Element | None) -> str:
    return _date(element.get("value", "")) if element is not None else ""


def _id(parent: ET.Element | None, root: str) -> str:
    for item in _nodes(parent, "h:id"):
        if item.get("root") == root:
            return item.get("extension", "")
    return ""


def _coded_value(parent: ET.Element | None, path: str, code: str, system: str = ICH + "2.1.1.19") -> ET.Element | None:
    for element in _nodes(parent, path):
        coding = _node(element, "h:code")
        if coding is not None and coding.get("code") == code and coding.get("codeSystem") == system:
            return _node(element, "h:value")
    return None


def _enum(element: ET.Element | None, labels: dict[str, str]) -> str:
    if element is None or element.get("nullFlavor"):
        return ""
    code = element.get("code", "")
    return labels.get(code, _display(element))


def _event_name(element: ET.Element | None) -> str:
    if element is None or element.get("nullFlavor"):
        return ""
    display = element.get("displayName", "")
    code = element.get("code", "")
    original = _text(_node(element, "h:originalText"))
    if display:
        return display
    if code:
        return "MedDRA code " + code + ((" (reported: " + original + ")") if original else "")
    return original


def is_icsr(path: Path | bytes) -> bool:
    """Recognize the HL7 message root without interpreting ordinary XML."""
    import io
    with (io.BytesIO(path) if isinstance(path, bytes) else checked_file(path, MAX_TEXT_BYTES).open("rb")) as source:
        try:
            _, root = next(iterparse_xml(source, events=("start",)))
        except (ET.ParseError, StopIteration):
            return False
    return root.tag in (H + "MCCI_IN200100UV01", H + "PORR_IN049016UV")


def parse_icsr(path: Path | bytes) -> tuple[SafetyCase, ...]:
    import io
    root = parse_xml(io.BytesIO(path) if isinstance(path, bytes) else path).getroot()
    events = _nodes(root, ".//h:controlActProcess/h:subject/h:investigationEvent")
    return tuple(_parse_case(event) for event in events)


def read_xml_source(path: Path | bytes) -> str:
    if isinstance(path, bytes):
        if len(path) > MAX_TEXT_BYTES:
            raise ValueError("XML exceeds the safe processing size limit.")
        data = path
    else:
        data = read_bytes(path)
    if data.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        encoding = "utf-32"
    elif data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    elif data.startswith(codecs.BOM_UTF8):
        encoding = "utf-8-sig"
    elif data.startswith(b"\x00\x00\x00<"):
        encoding = "utf-32-be"
    elif data.startswith(b"<\x00\x00\x00"):
        encoding = "utf-32-le"
    elif data.startswith(b"\x00<\x00?"):
        encoding = "utf-16-be"
    elif data.startswith(b"<\x00?\x00"):
        encoding = "utf-16-le"
    else:
        declaration = re.match(br'\s*<\?xml\s+[^?]*encoding\s*=\s*["\']([^"\']+)', data[:1024])
        encoding = declaration.group(1).decode("ascii") if declaration else "utf-8"
    return data.decode(encoding)


def _reference_key(element: ET.Element | None) -> tuple[str, str]:
    return (element.get("root", ""), element.get("extension", "")) if element is not None else ("", "")


def _parse_case(event: ET.Element) -> SafetyCase:
    sections: list[tuple[str, tuple[tuple[str, str], ...]]] = []

    def add(title: str, rows: list[tuple[str, str]]) -> None:
        available = tuple((name, value) for name, value in rows if value)
        if available:
            sections.append((title, available))

    characteristic = "h:subjectOf2/h:investigationCharacteristic"
    report_type = _enum(_coded_value(event, characteristic, "1", ICH + "2.1.1.23"),
                        {"1": "Spontaneous", "2": "Report from study", "3": "Other", "4": "Unknown"})
    expedited = _coded_value(event, "h:component/h:observationEvent", "23")
    expedited_text = {"true": "Yes", "false": "No"}.get(expedited.get("value", ""), "") if expedited is not None else ""
    add("Case Information", [
        ("Case ID", _id(event, ICH + "2.1.3.1")),
        ("Worldwide Case ID", _id(event, ICH + "2.1.3.2")),
        ("Report Type", report_type),
        ("Receipt Date", _date_node(_node(event, "h:effectiveTime/h:low"))),
        ("Most Recent Information Date", _date_node(_node(event, "h:availabilityTime"))),
        ("Expedited Reporting Status", expedited_text),
    ])
    assessment = _node(event, "h:component/h:adverseEventAssessment")
    patient = _node(assessment, "h:subject1/h:primaryRole")
    person = _node(patient, "h:player1")
    age = _coded_value(patient, "h:subjectOf2/h:observation", "3")
    age_text = ""
    if age is not None and not age.get("nullFlavor") and age.get("value"):
        age_text = age.get("value", "") + " " + {"a": "years", "mo": "months", "wk": "weeks", "d": "days", "h": "hours"}.get(age.get("unit", ""), age.get("unit", ""))
    history = []
    concurrent = []
    unspecified_history = []
    history_text = []
    for organizer in _nodes(patient, "h:subjectOf2/h:organizer"):
        code = _node(organizer, "h:code")
        if code is not None and code.get("code") == "1" and code.get("codeSystem") == ICH + "2.1.1.20":
            for obs in _nodes(organizer, "h:component/h:observation"):
                coding = _node(obs, "h:code")
                if coding is None:
                    continue
                if coding.get("codeSystem") == MEDDRA:
                    name = _event_name(coding)
                    continuing = _coded_value(obs, "h:inboundRelationship/h:observation", "13")
                    if name:
                        status_value = continuing.get("value", "") if continuing is not None else ""
                        if status_value == "true":
                            concurrent.append(name)
                        elif status_value == "false":
                            history.append(name)
                        else:
                            unspecified_history.append(name)
                elif coding.get("code") == "18" and coding.get("codeSystem") == ICH + "2.1.1.19":
                    text = _display(_node(obs, "h:value"))
                    if text:
                        history_text.append(text)
    add("Patient", [
        ("Age", age_text.strip()), ("Sex", _enum(_node(person, "h:administrativeGenderCode"), {"1": "Male", "2": "Female", "0": "Unknown"})),
        ("Age Group", _enum(_coded_value(patient, "h:subjectOf2/h:observation", "4"),
                            {"1": "Neonate", "2": "Infant", "3": "Child", "4": "Adolescent", "5": "Adult", "6": "Elderly"})),
        ("Relevant Medical History", "; ".join(history)),
        ("Concurrent Conditions", "; ".join(concurrent)),
        ("Medical History / Conditions", "; ".join(unspecified_history)),
        ("Medical History / Conditions Text", "; ".join(history_text)),
    ])
    reactions: dict[tuple[str, str], str] = {}
    criteria = {"34": "Death", "21": "Life-threatening", "33": "Hospitalization", "35": "Disability", "12": "Congenital anomaly", "26": "Other medically important condition"}
    for observation in _nodes(patient, "h:subjectOf2/h:observation"):
        code = _node(observation, "h:code")
        if code is None or code.get("code") != "29" or code.get("codeSystem") != ICH + "2.1.1.19":
            continue
        value = _node(observation, "h:value")
        name = _event_name(value)
        identifier = _node(observation, "h:id")
        if identifier is not None:
            reactions[_reference_key(identifier)] = name
        start = _node(observation, "h:effectiveTime/h:low")
        if start is None:
            start = _node(observation, "h:effectiveTime/h:comp/h:low")
        seriousness = []
        for item in _nodes(observation, "h:outboundRelationship2/h:observation"):
            coding, value_node = _node(item, "h:code"), _node(item, "h:value")
            if coding is not None and coding.get("codeSystem") == ICH + "2.1.1.19" and value_node is not None and value_node.get("value") == "true":
                label = criteria.get(coding.get("code", ""))
                if label:
                    seriousness.append(label)
        add("Reactions / Events", [
            ("Preferred Term" if value is not None and value.get("displayName") else "Reported Event / MedDRA Code", name),
            ("Event Start Date", _date(start.get("value", "")) if start is not None else ""),
            ("Outcome", _enum(_coded_value(observation, "h:outboundRelationship2/h:observation", "27"),
                              {"1": "Recovered / resolved", "2": "Recovering / resolving", "3": "Not recovered / ongoing", "4": "Recovered with sequelae", "5": "Fatal", "0": "Unknown"})),
            ("Seriousness Criteria", ", ".join(seriousness)),
            ("Country of Occurrence", _display(_node(observation, "h:location/h:locatedEntity/h:locatedPlace/h:code"))),
        ])
    roles: dict[tuple[str, str], str] = {}
    for item in _nodes(assessment, "h:component/h:causalityAssessment"):
        code = _node(item, "h:code")
        if code is not None and code.get("code") == "20":
            ref = _node(item, "h:subject2/h:productUseReference/h:id")
            if ref is not None:
                roles[_reference_key(ref)] = _enum(_node(item, "h:value"), {"1": "Suspect", "2": "Concomitant", "3": "Interacting"})
    products: dict[tuple[str, str], str] = {}
    for organizer in _nodes(patient, "h:subjectOf2/h:organizer"):
        code = _node(organizer, "h:code")
        if code is None or code.get("code") != "4" or code.get("codeSystem") != ICH + "2.1.1.20":
            continue
        for drug in _nodes(organizer, "h:component/h:substanceAdministration"):
            product = _node(drug, "h:consumable/h:instanceOfKind/h:kindOfProduct")
            name = _text(_node(product, "h:name"))
            identity = _node(drug, "h:id")
            key = _reference_key(identity)
            if identity is not None:
                products[key] = name
            approvals = _nodes(product, "h:asManufacturedProduct/h:subjectOf/h:approval")
            indications = []
            for observation in _nodes(drug, "h:inboundRelationship/h:observation"):
                coding = _node(observation, "h:code")
                if coding is not None and coding.get("code") == "19" and coding.get("codeSystem") == ICH + "2.1.1.19":
                    indication = _display(_node(observation, "h:value"))
                    if indication:
                        indications.append(indication)
            add("Products", [
                ("Product Name", name), ("Role", roles.get(key, "")),
                ("Indication", "; ".join(indications)),
                ("Route", "; ".join(filter(None, (_display(r) for r in _nodes(drug, "h:outboundRelationship2/h:substanceAdministration/h:routeCode"))))),
                ("Authorization/Application Number", "; ".join(filter(None, (_id(a, ICH + "2.1.3.4") for a in approvals)))),
                ("Marketing Authorization Holder", "; ".join(filter(None, (_text(_node(a, "h:holder/h:role/h:playingOrganization/h:name")) for a in approvals)))),
            ])
    for item in _nodes(assessment, "h:component/h:causalityAssessment"):
        code = _node(item, "h:code")
        if code is None or code.get("code") != "39":
            continue
        drug_ref = _node(item, "h:subject2/h:productUseReference/h:id")
        event_ref = _node(item, "h:subject1/h:adverseEffectReference/h:id")
        add("Causality Assessments", [
            ("Product", products.get(_reference_key(drug_ref), "") if drug_ref is not None else ""),
            ("Event", reactions.get(_reference_key(event_ref), "") if event_ref is not None else ""),
            ("Source", _text(_node(item, "h:author/h:assignedEntity/h:code/h:originalText"))),
            ("Method", _text(_node(item, "h:methodCode/h:originalText"))),
            ("Assessment", _display(_node(item, "h:value"))),
        ])
    add("Narrative", [("Clinical narrative", _text(_node(event, "h:text")))])
    for related in _nodes(event, "h:outboundRelationship/h:relatedInvestigation"):
        code = _node(related, "h:code")
        if code is None or code.get("code") != "2" or code.get("codeSystem") != ICH + "2.1.1.22":
            continue
        reporter = _node(related, "h:subjectOf2/h:controlActEvent/h:author/h:assignedEntity")
        p = _node(reporter, "h:assignedPerson")
        add("Reporter Information", [
            ("Name", " ".join(filter(None, (_text(n) for n in _nodes(p, "h:name/*"))))),
            ("Qualification", _enum(_node(p, "h:asQualifiedEntity/h:code"), {"1": "Physician", "2": "Pharmacist", "3": "Other health professional", "4": "Lawyer", "5": "Consumer or other non-health professional"})),
            ("Country", _display(_node(p, "h:asLocatedEntity/h:location/h:code"))),
            ("Organization", _text(_node(reporter, "h:representedOrganization/h:assignedEntity/h:representedOrganization/h:name"))),
        ])
    sender = _node(event, "h:subjectOf1/h:controlActEvent/h:author/h:assignedEntity")
    sender_name = _text(_node(sender, "h:representedOrganization/h:assignedEntity/h:representedOrganization/h:name"))
    if not sender_name:
        person_name = _node(sender, "h:assignedPerson/h:name")
        sender_name = " ".join(filter(None, (_text(part) for part in person_name))) if person_name is not None and len(person_name) else _text(person_name)
    return SafetyCase(tuple(sections), sender_name)
