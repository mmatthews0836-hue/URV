"""Local product identifiers and conservative cover-letter name detection."""

import json
import logging
import re
from pathlib import Path

from PySide6.QtCore import QSettings

import pypdfium2 as pdfium

from application_identifiers import structured_application_ids
from correspondence import RegulatoryMetadataStore
from input_limits import MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT_BYTES, checked_file
from non_ectd_content import EXTRACTABLE_SUFFIXES, extract_non_pdf_text
from submission_model import DocumentNode, SectionNode, SubmissionModel, SubmissionSequence
from user_entity_data import EntityDataBridge

logger = logging.getLogger(__name__)


def cover_letter(sequence: SubmissionSequence) -> DocumentNode | None:
    def find(nodes, in_cover=False):
        for node in nodes:
            if isinstance(node, SectionNode):
                matches = (in_cover or bool(re.match(
                    r"^m1-2-cover-letters?(?:-|$)", node.label, re.IGNORECASE
                )) or node.metadata.attributes.get("code") == "us_1.2")
                found = find(node.children, matches)
                if found is not None:
                    return found
            elif in_cover and node.has_reference:
                return node
        return None

    return find(sequence.nodes)



_PRODUCT_NAME = re.compile(
    r"(?im)^[ \t]*product[ \t]+name[ \t]*:[ \t]*([^\r\n]{1,160})\r?$"
)
_PLACEHOLDER_NAMES = {"n/a", "na", "none", "not available", "not provided", "unknown", "unknown product"}
_COVER_PDF_PAGES = 5


def _cover_text(path: Path) -> str:
    target = checked_file(Path(path), MAX_FILE_BYTES)
    if target.suffix.casefold() == ".pdf":
        with pdfium.PdfDocument(str(target)) as document:
            if len(document) > MAX_PDF_PAGES:
                raise ValueError("PDF exceeds the safe page-count limit.")
            parts: list[str] = []
            total = 0
            for index in range(min(len(document), _COVER_PDF_PAGES)):
                page = document[index]
                try:
                    text_page = page.get_textpage()
                    try:
                        text = text_page.get_text_range()[:MAX_TEXT_BYTES + 1 - total]
                    finally:
                        text_page.close()
                finally:
                    page.close()
                parts.append(text)
                total += len(text)
                if total >= MAX_TEXT_BYTES:
                    break
            return "\n".join(parts)[:MAX_TEXT_BYTES]
    if target.suffix.casefold() not in EXTRACTABLE_SUFFIXES:
        raise ValueError("Unsupported cover letter file type.")
    return extract_non_pdf_text(target)[:MAX_TEXT_BYTES]


def detected_product_name(application: SubmissionModel) -> str:
    """Read a product name from the first available cover letter, if explicit."""
    node = None
    for sequence in application.sequences:
        node = cover_letter(sequence)
        if node is not None:
            break
    if node is None or node.document_path is None:
        return ""
    text = _cover_text(node.document_path)
    for match in _PRODUCT_NAME.finditer(text):
        value = " ".join(match.group(1).split())
        if value and value.casefold() not in _PLACEHOLDER_NAMES:
            return value
    return ""


def application_number(application: SubmissionModel) -> str:
    for metadata in [application.metadata] + [seq.metadata for seq in application.sequences]:
        if metadata:
            for record in metadata.applications:
                if record.application_number:
                    return record.application_number
    return "Not provided"


def application_display_id(application: SubmissionModel) -> str:
    for metadata in [application.metadata] + [seq.metadata for seq in application.sequences]:
        if metadata:
            for record in metadata.applications:
                if record.application_number:
                    return structured_application_ids([(
                        record.application_type or "", record.application_number,
                    )]).identifier
    return ""


def submission_type(application: SubmissionModel) -> str:
    for metadata in [application.metadata] + [seq.metadata for seq in application.sequences]:
        if metadata:
            for record in metadata.applications:
                if record.submission_type:
                    return record.submission_type
    return "Not provided"


class ProductIdentityStore:
    def __init__(self, settings: QSettings, entity_data: EntityDataBridge | None = None):
        self.settings = settings
        self.entity_data = entity_data

    def prefix(self, application: SubmissionModel) -> str:
        return "application_summary/{}".format(
            RegulatoryMetadataStore._identity(application.folder_path)
        )

    def display_name(self, application: SubmissionModel) -> str:
        key = self.prefix(application) + "/display_name"
        authoritative = self.entity_data is not None and self.entity_data.is_authoritative("products")
        legacy = {"name": str(self.settings.value(key))} if not authoritative and self.settings.contains(key) else {}
        if application.workspace_product and not legacy and not authoritative:
            legacy["name"] = application.product_id or application.display_name
        values = self.entity_data.read("products", application.folder_path, legacy) if self.entity_data else legacy
        return values.get("name", application.product_id or application.display_name)

    def rename(self, application: SubmissionModel, name: str) -> str:
        name = name.strip()
        if not name:
            raise ValueError("Enter a product name.")
        key = self.prefix(application) + "/display_name"
        existed, previous = self.settings.contains(key), self.settings.value(key)
        from contextlib import nullcontext
        transaction = self.entity_data.write("products", application.folder_path, {"name": name}) if self.entity_data else nullcontext()
        with transaction:
            self.settings.setValue(key, name)
            self.settings.sync()
            if self.settings.status() != QSettings.Status.NoError:
                if existed:
                    self.settings.setValue(key, previous)
                else:
                    self.settings.remove(key)
                self.settings.sync()
                raise OSError("Unable to save product name.")
        return name

    def initialize(self, application: SubmissionModel) -> None:
        prefix = self.prefix(application)
        override = prefix + "/overrides/product_id"
        initial = prefix + "/product_id"
        authoritative = self.entity_data is not None and self.entity_data.is_authoritative("products")
        if self.entity_data is not None and self.entity_data.manager is not None:
            legacy = ({"product_id": str(self.settings.value(override, ""))}
                      if not authoritative and self.settings.contains(override) else {})
            if application.workspace_product and not legacy and not authoritative:
                legacy["product_id"] = (str(self.settings.value(initial, ""))
                                        if self.settings.contains(initial) else application.product_id)
            values = self.entity_data.read("products", application.folder_path, legacy)
            if "product_id" in values:
                application.product_id = values["product_id"]
                application.product_identity_pending = False
                return
        if not authoritative and self.settings.contains(override):
            application.product_id = str(self.settings.value(override, ""))
            application.product_identity_pending = False
            return
        if not authoritative and self.settings.contains(initial):
            application.product_id = str(self.settings.value(initial, ""))
            application.product_identity_pending = False
            return
        legacy = "" if authoritative else str(self.settings.value(prefix + "/overrides/product_name", "")).strip()
        if not legacy and not authoritative:
            for profile in ("11", "10", "01", "00"):
                raw = self.settings.value(prefix + "/non_ectd_v2/display_{}/suggestions".format(profile), "")
                if raw:
                    try:
                        legacy = str(json.loads(str(raw)).get("values", {}).get("product_name", "")).strip()
                    except (ValueError, TypeError, AttributeError) as error:
                        application.product_identity_error = "Unable to read saved Product Name: {}".format(error)
                        logger.warning("%s", application.product_identity_error)
                        break
                    if legacy:
                        break
        if not application.records_loaded and not legacy:
            if not application.product_id:
                application.product_identity_pending = True
            application.product_id = application.product_id or "Unknown Product"
            return
        name = legacy or ("" if application.product_identity_pending else application.product_id)
        if not name:
            try:
                name = detected_product_name(application)
            except (OSError, RuntimeError, ValueError) as error:
                message = "Unable to read first cover letter: {}".format(error)
                application.product_identity_error = "; ".join(filter(None, (application.product_identity_error, message)))
                logger.warning("%s", message)
        number = application_number(application)
        application.product_id = name or (number if number != "Not provided" else "Unknown Product")
        application.product_identity_pending = False
        self.settings.setValue(initial, application.product_id)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            self.settings.remove(initial)
            self.settings.sync()
            raise OSError("Unable to save Product ID.")
