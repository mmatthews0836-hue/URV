"""Extract stored XFA datasets without evaluating form scripts."""

import logging
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

from input_limits import InputLimitError, fromstring_xml
from pdf_structural_data import PdfStructuralData

from .base_extractor import ExtractedAttachment, ExtractedField, ExtractedForm
from .xfa_template import template_fields

logger = logging.getLogger(__name__)




def is_xfa(document: PdfStructuralData | Path | bytes) -> bool:
    if isinstance(document, PdfStructuralData):
        return document.is_xfa
    with PdfStructuralData(document) as opened:
        return opened.is_xfa


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _packet_xml(document: PdfStructuralData, packet: str) -> bytes | None:
    return document.xfa_packet(packet)


def extract_xfa(source: Path | bytes) -> ExtractedForm:
    with PdfStructuralData(source) as document:
        if not is_xfa(document):
            raise ValueError("This PDF does not contain an XFA form.")
        datasets_xml = _packet_xml(document, "datasets")
        if datasets_xml is None:
            raise ValueError("The XFA datasets packet is not available.")
        root = fromstring_xml(datasets_xml)
        datasets = next((node for node in root.iter()
                         if _local_name(node.tag) == "datasets"), None)
        data = (next((node for node in datasets
                      if _local_name(node.tag) == "data"), None)
                if datasets is not None else None)
        if data is None:
            raise ValueError("The XFA data element is not available.")

        fields: list[ExtractedField] = []

        def visit(parent: ET.Element, path: str) -> None:
            children = list(parent)
            for name, value in parent.attrib.items():
                fields.append(ExtractedField("@" + _local_name(name), value, f"{path}/@{name}"))
            if not children:
                fields.append(ExtractedField(_local_name(parent.tag), parent.text or "", path))
                return
            mixed = bool((parent.text or "").strip() or
                         any((child.tail or "").strip() for child in children))
            text_number = 0
            if mixed and parent.text is not None:
                text_number += 1
                fields.append(ExtractedField(_local_name(parent.tag), parent.text, f"{path}/text()[{text_number}]"))
            counts: dict[str, int] = {}
            for child in children:
                name = _local_name(child.tag)
                counts[name] = counts.get(name, 0) + 1
                visit(child, f"{path}/{name}[{counts[name]}]")
                if mixed and child.tail is not None:
                    text_number += 1
                    fields.append(ExtractedField(_local_name(parent.tag), child.tail, f"{path}/text()[{text_number}]"))

        counts: dict[str, int] = {}
        for child in data:
            name = _local_name(child.tag)
            counts[name] = counts.get(name, 0) + 1
            visit(child, f"xfa.datasets/data/{name}[{counts[name]}]")
        if not fields:
            raise ValueError("The XFA data element contains no fields.")
        try:
            template_xml = _packet_xml(document, "template")
            if template_xml is not None:
                template_root = fromstring_xml(template_xml)
                template = next((node for node in template_root.iter()
                                 if _local_name(node.tag) == "template"), None)
                if template is not None:
                    labels = template_fields(template, fields)
                    fields = [replace(field, **labels[field.source])
                              if field.source in labels else field for field in fields]
        except (ET.ParseError, ValueError, RuntimeError) as error:
            logger.warning("Unable to read XFA template labels; using field names: %s", error)
        attachments = tuple(
            ExtractedAttachment(item.name, item.description, item.size, item.key)
            for item in document.attachments()
        )
        names = {field.name for field in fields}
        title = document.title or ""
        if "electronic submission template and resource" in " ".join(title.casefold().split()):
            title = "eSTAR (Extracted Data)"
        elif {"db_ind_id", "db_sponsor_name"} <= names:
            title = "FDA Form 1571 (Extracted Data)"
        else:
            title = "Unknown Dynamic Form (Extracted Data)"
        return ExtractedForm(title, tuple(fields), attachments)


def read_attachment(source: Path | bytes, attachment: ExtractedAttachment) -> bytes:
    with PdfStructuralData(source) as document:
        current = next((item for item in document.attachments() if item.key == attachment.key), None)
        if current is None or current.name != attachment.name or current.size != attachment.size:
            raise ValueError("The attachment has changed. Reopen the source document.")
        return document.read_attachment(attachment.key)






