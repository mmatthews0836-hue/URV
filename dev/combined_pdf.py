"""Generate a read-only, bookmarked review package from selected records."""

from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
import io
from pathlib import Path
from typing import Callable, Optional
import xml.etree.ElementTree as ET
import zipfile
import zlib

from defusedxml.common import DefusedXmlException
from openpyxl.utils.exceptions import InvalidFileException

from excel_viewer import read_workbook
from file_security import local_path
from define_metadata import read_define_metadata
from icsr_reader import is_icsr, parse_icsr, read_xml_source
from estar import inspect_estar
from non_ectd_content import extract_non_pdf_text
from spl_reader import is_spl, parse_spl
from study_tagging import is_stf, read_stf


URV_VERSION = "0.3"
PREVIEW_NOTICE = (
    "Converted from URV's preview. Formatting, images, charts, and email attachments "
    "may be omitted; consult the original record."
)


@dataclass(frozen=True)
class PackageRecord:
    path: Path
    title: str
    parents: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class PackageOptions:
    product_ids: tuple[str, ...]
    product_names: tuple[str, ...]
    application_numbers: tuple[str, ...]
    include_cover: bool = False
    include_toc: bool = False


def create_combined_pdf(records, options, progress: Optional[Callable[[int, int], None]] = None):
    """Combined-PDF generation is not restored in this build."""
    raise ValueError("Combined-PDF generation is temporarily unavailable.")


def _xml_preview(path: Path) -> str:
    if path.name.casefold() == "define.xml":
        metadata = read_define_metadata(path)
        parts = ["<h2>Dataset Inventory</h2>"]
        for dataset in metadata.datasets:
            parts.append("<h3>{} - {}</h3>".format(escape(dataset.name), escape(dataset.label)))
            parts.append("<p>{}</p>".format(escape(", ".join(dataset.variables))))
        return "".join(parts)
    if is_stf(path):
        study = read_stf(path)
        parts = ["<h2>{}</h2><p>Study ID: {}</p>".format(escape(study.title), escape(study.study_id))]
        for reference in study.references:
            parts.append("<p>{} - {}</p>".format(
                escape(reference.title or reference.href),
                escape("; ".join(tag.display for tag in reference.tags))))
        return "".join(parts)
    if is_spl(path):
        document = parse_spl(path, include_images=False)
        parts = []
        def append(sections) -> None:
            for section in sections:
                parts.append("<h2>" + escape(section.title) + "</h2>" + section.html)
                append(section.children)
        append(document.sections)
        if not parts:
            raise ValueError("The SPL has no rendered sections.")
        return "".join(parts)
    if is_icsr(path):
        cases = parse_icsr(path)
        parts = []
        for case in cases:
            for heading, fields in case.sections:
                parts.append("<h2>" + escape(heading) + "</h2>")
                parts.extend("<p><b>{}:</b> {}</p>".format(escape(label), escape(value))
                             for label, value in fields)
        if not parts:
            raise ValueError("The safety report contains no rendered cases.")
        return "".join(parts)
    return "<pre>" + escape(read_xml_source(path)) + "</pre>"








