"""Read FDA 1571 form fields without depending on the desktop UI."""

from pathlib import Path
import re
from typing import Dict, Optional

from form_extractors.xfa_extractor import _packet_xml
from input_limits import fromstring_xml
from pdf_form_fields import read_widget_values
from pdf_structural_data import PdfStructuralData


def extract_fda_1571_xfa_fields(document_path: Path) -> Optional[Dict[str, str]]:
    with PdfStructuralData(document_path) as document:
        dataset_stream = _packet_xml(document, "datasets")
        if not dataset_stream:
            return None

    dataset_root = fromstring_xml(dataset_stream)
    data_element = next(
        (element for element in dataset_root.iter()
         if element.tag.rsplit("}", 1)[-1] == "data"),
        None,
    )
    if data_element is None:
        return None
    fields: Dict[str, str] = {}
    for element in data_element.iter():
        field_name = element.tag.rsplit("}", 1)[-1]
        if element is data_element or field_name == "topmostSubform":
            continue
        value = " ".join("".join(element.itertext()).split())
        if value:
            fields[field_name] = value
    return fields


def fda_1571_submission_date_fields(document_path: Path) -> list[str]:
    fields = extract_fda_1571_xfa_fields(document_path)
    if fields and fields.get("db_sbmsn_date"):
        return [fields["db_sbmsn_date"]]
    def is_submission_date(name: str) -> bool:
        return re.sub(r"\[\d+\]$", "", name.rsplit(".", 1)[-1]) == "db_sbmsn_date"

    return [value.strip() for _, value in read_widget_values(document_path, is_submission_date) if value]
