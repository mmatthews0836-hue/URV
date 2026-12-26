"""Read-only, bounded Structured Product Labeling document model."""

from __future__ import annotations

import base64
import binascii
import io
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
import xml.etree.ElementTree as ET
import re
from typing import Callable

from file_security import relative_reference
from input_limits import InputLimitError, iterparse_xml, parse_xml, read_bytes

H = "{urn:hl7-org:v3}"
NDC = "2.16.840.1.113883.6.69"
UNII = "2.16.840.1.113883.4.9"
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_IMAGES = 128


@dataclass(frozen=True)
class SplSection:
    key: str
    title: str
    html: str
    text: str
    children: tuple[SplSection, ...]


@dataclass(frozen=True)
class SplDocument:
    fields: tuple[tuple[str, str], ...]
    sections: tuple[SplSection, ...]
    images: tuple[tuple[str, bytes], ...]
    table_count: int
    image_count: int
    ndc_count: int
    package_count: int
    warnings: tuple[str, ...]

    def all_sections(self) -> tuple[SplSection, ...]:
        result: list[SplSection] = []

        def append(sections: tuple[SplSection, ...]) -> None:
            for section in sections:
                result.append(section)
                append(section.children)

        append(self.sections)
        return tuple(result)

    def summary_rows(self) -> tuple[tuple[str, str], ...]:
        fields = dict(self.fields)
        return (
            ("Product Name", fields["Product Name"]),
            ("Labeling Type", fields["Document Type"]),
            ("Labeler", fields["Labeler"]),
            ("Effective Date", fields["Effective Date"]),
            ("Version Number", fields["Version Number"]),
            ("Number of Sections", str(len(self.all_sections()))),
            ("Number of Tables", str(self.table_count)),
            ("Number of Images", str(self.image_count)),
            ("NDC Count", str(self.ndc_count)),
            ("Packaging Count", str(self.package_count)),
        )


def is_spl(path: Path | bytes) -> bool:
    """Distinguish SPL's HL7 document/structured-body shape from other XML."""
    root = None
    try:
        for event, element in iterparse_xml(io.BytesIO(path) if isinstance(path, bytes) else path, events=("start",)):
            if root is None:
                root = element
                if root.tag != H + "document":
                    return False
            elif element.tag == H + "structuredBody":
                return True
    except ET.ParseError:
        return False
    return False


def _text(element: ET.Element | None) -> str:
    return " ".join("".join(element.itertext()).split()) if element is not None else ""


def _display(element: ET.Element | None) -> str:
    if element is None or element.get("nullFlavor"):
        return ""
    return element.get("displayName", "") or _text(element) or element.get("code", "")


def _join(values: list[str]) -> str:
    return "; ".join(dict.fromkeys(value.strip() for value in values if value.strip())) or "Not Available"


def _date(value: str) -> str:
    if len(value) >= 8 and value[:8].isdigit():
        try:
            return datetime.strptime(value[:8], "%Y%m%d").date().isoformat()
        except ValueError:
            return value
    return value


def parse_spl(path: Path | bytes, *, include_images: bool = True,
              read_reference: Callable[[str, int], bytes] | None = None) -> SplDocument:
    root = parse_xml(io.BytesIO(path) if isinstance(path, bytes) else path).getroot()
    if root.tag != H + "document" or root.find(".//" + H + "structuredBody") is None:
        raise ValueError("This XML does not have an SPL document structure.")
    body = root.find(".//" + H + "structuredBody")
    assert body is not None
    products = root.findall(".//" + H + "subject/" + H + "manufacturedProduct/" + H + "manufacturedProduct")
    names = [_text(product.find(H + "name")) for product in products]
    established = [_text(node) for product in products for node in
                   product.findall(".//" + H + "genericMedicine/" + H + "name")]
    labelers = [_text(node) for node in root.findall(
        "./" + H + "author/" + H + "assignedEntity/" + H + "representedOrganization/" + H + "name")]
    forms = [_display(product.find(H + "formCode")) for product in products]
    routes = [_display(node) for node in root.findall(".//" + H + "routeCode")]
    categories = [_display(node) for node in root.findall(".//" + H + "marketingAct/" + H + "code")]
    ndcs = [node.get("code", "") for node in root.iter(H + "code") if node.get("codeSystem") == NDC]
    uniis = [node.get("code", "") for node in root.iter(H + "code") if node.get("codeSystem") == UNII]
    packages = root.findall(".//" + H + "asContent")
    package_info = []
    for package in packages:
        code = package.find(".//" + H + "containerPackagedProduct/" + H + "code")
        form = package.find(".//" + H + "containerPackagedProduct/" + H + "formCode")
        quantity = package.find(H + "quantity")
        package_info.append(" ".join(filter(None, (
            code.get("code", "") if code is not None else "",
            _display(form),
            ((quantity.get("value", "") + " " + quantity.get("unit", "")).strip()
             if quantity is not None else ""),
        ))))
    set_id = root.find(H + "setId")
    version = root.find(H + "versionNumber")
    effective = root.find(H + "effectiveTime")
    document_type = _display(root.find(H + "code"))
    fields = (
        ("Product Name", _join(names)),
        ("Proprietary Name", _join(names)),
        ("Established Name", _join(established)),
        ("Document Title", _join([_text(root.find(H + "title"))])),
        ("Document Type", _join([document_type])),
        ("Labeler", _join(labelers)),
        ("Set ID", _join([set_id.get("root", "") if set_id is not None else ""])),
        ("Version Number", _join([version.get("value", "") if version is not None else ""])),
        ("Effective Date", _join([_date(effective.get("value", "")) if effective is not None else ""])),
        ("Marketing Category", _join(categories)),
        ("Dosage Form", _join(forms)),
        ("Route of Administration", _join(routes)),
        ("NDC(s)", _join(ndcs)),
        ("UNII(s)", _join(uniis)),
        ("Package Information", _join(package_info)),
    )
    warnings: list[str] = []
    images: list[tuple[str, bytes]] = []
    media: dict[str, str] = {}
    total = 0
    for element in root.iter(H + "observationMedia") if include_images else ():
        media_id = element.get("ID", "")
        value = element.find(H + "value")
        if not media_id or value is None or not value.get("mediaType", "").casefold().startswith("image/"):
            continue
        if len(images) >= MAX_IMAGES:
            raise InputLimitError("SPL contains too many embedded images.")
        reference = value.find(H + "reference")
        try:
            if reference is not None:
                if isinstance(path, bytes):
                    if read_reference is None:
                        raise ValueError("SPL image references in contained records are not available.")
                    data = read_reference(reference.get("value", ""), MAX_IMAGE_BYTES)
                else:
                    image_path = relative_reference(path.parent, reference.get("value", ""), path.parent)
                    data = read_bytes(image_path, MAX_IMAGE_BYTES)
            else:
                encoded = "".join((value.text or "").split())
                if len(encoded) > (MAX_IMAGE_BYTES + 2) // 3 * 4:
                    raise InputLimitError("An SPL image exceeds the supported size limit.")
                data = base64.b64decode(encoded, validate=True)
            total += len(data)
            if total > MAX_IMAGE_BYTES:
                raise InputLimitError("SPL images exceed the supported size limit.")
        except (OSError, ValueError, binascii.Error) as error:
            if isinstance(error, InputLimitError):
                raise
            warnings.append("An SPL image could not be loaded: " + str(error))
            continue
        if media_id in media:
            warnings.append("A duplicate SPL image identifier was ignored.")
            continue
        uri = "urv-image:{}".format(len(images))
        media[media_id] = uri
        images.append((uri, data))

    def narrative(node: ET.Element) -> str:
        tag = node.tag.removeprefix(H)
        attrs = ""
        if node.get("ID"):
            attrs = '<a name="{}"></a>'.format(escape(node.get("ID", ""), quote=True))
        content = escape(node.text or "")
        for child in node:
            content += narrative(child) + escape(child.tail or "")
        if tag == "renderMultiMedia":
            uri = media.get(node.get("referencedObject", "").lstrip("#"))
            return attrs + ('<img src="{}">'.format(uri) if uri else "[Image unavailable]")
        if tag in {"linkHtml", "link"}:
            href = node.get("href", "")
            return attrs + ('<a href="{}">{}</a>'.format(escape(href, quote=True), content)
                            if href.startswith("#") else content)
        if tag == "content":
            styles = set(node.get("styleCode", "").casefold().split())
            for style, html_tag in (("bold", "b"), ("italics", "i"), ("underline", "u")):
                if style in styles:
                    content = "<{0}>{1}</{0}>".format(html_tag, content)
            return attrs + content
        tags = {"paragraph": "p", "item": "li", "table": "table", "thead": "thead",
                "tbody": "tbody", "tfoot": "tfoot", "tr": "tr", "th": "th", "td": "td",
                "sup": "sup", "sub": "sub", "caption": "caption", "br": "br"}
        html_tag = ("ol" if node.get("listType", "").casefold() == "ordered" else "ul") if tag == "list" else tags.get(tag)
        if html_tag == "br":
            return attrs + "<br>"
        if html_tag:
            table_attrs = ' border="1" cellspacing="0" cellpadding="4"' if html_tag == "table" else ""
            if html_tag in {"td", "th"}:
                for name in ("colspan", "rowspan"):
                    value = node.get(name, "")
                    if re.fullmatch(r"[1-9][0-9]{0,2}", value):
                        table_attrs += ' {}="{}"'.format(name, value)
            return "<{0}{1}>{2}{3}</{0}>".format(html_tag, table_attrs, attrs, content)
        return attrs + content

    def sections(parent: ET.Element, prefix: str = "") -> tuple[SplSection, ...]:
        result = []
        for index, component in enumerate(parent.findall(H + "component")):
            section = component.find(H + "section")
            if section is None:
                continue
            key = prefix + str(index)
            title = _text(section.find(H + "title")) or _display(section.find(H + "code")) or "Untitled Section"
            text = section.find(H + "text")
            result.append(SplSection(
                key, title, narrative(text) if text is not None else "",
                _text(text), sections(section, key + "."),
            ))
        return tuple(result)

    trees = sections(body)
    texts = [node.find(H + "text") for node in body.iter(H + "section")]
    return SplDocument(fields, trees, tuple(images),
                       sum(len(list(node.iter(H + "table"))) for node in texts if node is not None),
                       sum(len(list(node.iter(H + "renderMultiMedia"))) for node in texts if node is not None),
                       len(set(filter(None, ndcs))), len(packages), tuple(warnings))
