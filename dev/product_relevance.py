"""Conservative, review-only product identity checks."""

import hashlib
import json
import re
import sys
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from PySide6.QtCore import QSettings

import pypdfium2 as pdfium

from file_security import local_path
from input_limits import MAX_FILE_BYTES, MAX_PDF_PAGES, InputLimitError, checked_file
from non_ectd_content import EXTRACTABLE_SUFFIXES, extract_non_pdf_text
from icsr_reader import read_xml_source
from user_config import get_bridge
from user_entity_data import EntityDataBridge


_FIELDS = re.compile(
    r"(?im)^[ \t]*(product[ \t]+name|(?:fda[ \t]+)?application[ \t]+(?:number|no\.?|#))"
    r"[ \t]*:[ \t]*([^\r\n]{1,160})\r?$"
)
_PLACEHOLDERS = {"n/a", "na", "none", "not available", "not provided", "unknown", "unknown product"}


def _name(value: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", value.casefold(), re.UNICODE))


def _number(value: str) -> str:
    match = re.fullmatch(r"\s*(?:(?:nda|anda|bla|ind)\s*[-#]?\s*)?(\d[\d -]{2,12})\s*", value, re.I)
    if not match:
        return ""
    digits = re.sub(r"\D", "", match.group(1))
    return str(int(digits)) if 4 <= len(digits) <= 9 else ""


def is_application_number(value: str) -> bool:
    return bool(_number(value))


def has_comparable_identity(text: str, names: list[str], numbers: list[str]) -> bool:
    known_names = any(_name(value) for value in names)
    known_numbers = any(_number(value) for value in numbers)
    for match in _FIELDS.finditer(text):
        label, value = match.group(1), match.group(2).strip()
        if value.casefold() in _PLACEHOLDERS:
            continue
        if label.casefold().startswith("product") and known_names and _name(value):
            return True
        if not label.casefold().startswith("product") and known_numbers and _number(value):
            return True
    return False


def find_conflicts(text: str, names: list[str], numbers: list[str], location: str) -> list[dict]:
    known_names = {_name(value) for value in names if _name(value)}
    known_numbers = {_number(value) for value in numbers if _number(value)}
    findings = []
    for match in _FIELDS.finditer(text):
        label, value = match.group(1), match.group(2).strip()
        if value.casefold() in _PLACEHOLDERS:
            continue
        if label.casefold().startswith("product"):
            normalized = _name(value)
            if not normalized or not known_names or normalized in known_names:
                continue
            # A field listing several names can include a recognized alias.
            if any(re.search(r"(?<!\w){}(?!\w)".format(re.escape(name)), normalized)
                   for name in known_names):
                continue
            kind = "Product name"
        else:
            normalized = _number(value)
            if not normalized or not known_numbers or normalized in known_numbers:
                continue
            kind = "Application number"
        findings.append({"kind": kind, "value": value, "location": location,
                         "excerpt": "{}: {}".format(label, value)})
    return findings


def finding_id(path: str, finding: dict, names: list[str], numbers: list[str]) -> str:
    identity = [
        str(local_path(Path(path))).casefold(), finding["kind"], finding["value"].casefold(),
        finding["location"], sorted({_name(n) for n in names if _name(n)}),
        sorted({_number(n) for n in numbers if _number(n)}),
    ]
    return hashlib.sha256(json.dumps(identity, ensure_ascii=True).encode("utf-8")).hexdigest()


class RelevanceSettings:
    def __init__(self, settings: QSettings, prefix: str, entity_data: EntityDataBridge | None = None,
                 product_path: Path | None = None) -> None:
        self.settings = settings
        self.key = prefix + "/product_relevance"
        self.entity_data = entity_data
        self.product_path = product_path

    def load(self) -> dict:
        bridge = get_bridge(self.settings)
        raw = bridge.value(self.key, "") if bridge is not None else self.settings.value(self.key, "")
        if not raw:
            data = {"aliases": [], "dismissed": []}
            if self.entity_data is not None and self.product_path is not None:
                data.update(self.entity_data.read("products", self.product_path, {}))
            return {"aliases": data["aliases"], "dismissed": data["dismissed"]}
        try:
            data = json.loads(str(raw))
            if (not isinstance(data, dict) or set(data) != {"aliases", "dismissed"}
                    or any(not isinstance(data[key], list)
                           or any(not isinstance(value, str) for value in data[key])
                           for key in ("aliases", "dismissed"))):
                raise ValueError("Invalid relevance settings.")
            if self.entity_data is not None and self.product_path is not None:
                values = self.entity_data.read("products", self.product_path, {"aliases": data["aliases"]})
                data["aliases"] = values.get("aliases", [])
            return data
        except (ValueError, TypeError) as error:
            raise ValueError("Unable to read product relevance settings: {}".format(error)) from error

    def save(self, data: dict) -> None:
        existed = self.settings.contains(self.key)
        previous = self.settings.value(self.key)
        from contextlib import nullcontext
        transaction = (self.entity_data.write("products", self.product_path, {"aliases": data["aliases"]})
                       if self.entity_data is not None and self.product_path is not None else nullcontext())
        with transaction:
            bridge = get_bridge(self.settings)
            if bridge is not None:
                try:
                    bridge.set_values({self.key: json.dumps(data, ensure_ascii=True)})
                except OSError as error:
                    raise OSError("Unable to save product relevance settings.") from error
            else:
                self.settings.setValue(self.key, json.dumps(data, ensure_ascii=True))
                self.settings.sync()
                if self.settings.status() != QSettings.Status.NoError:
                    if existed:
                        self.settings.setValue(self.key, previous)
                    else:
                        self.settings.remove(self.key)
                    self.settings.sync()
                    raise OSError("Unable to save product relevance settings.")



def scan_record(record: dict, names: list[str], numbers: list[str]) -> tuple[list[dict], str]:
    """Return explicit identity conflicts and an assessment warning for one record."""
    try:
        path = local_path(Path(record["path"]))
    except (OSError, ValueError, TypeError) as error:
        return [], "Unable to assess product relevance: {}".format(error)
    suffix = path.suffix.casefold()
    if suffix != ".pdf" and suffix not in EXTRACTABLE_SUFFIXES:
        return [], "Unsupported file type for product relevance review ({}).".format(suffix or "no extension")
    if not path.is_file():
        return [], "Unable to assess product relevance: the file is missing or is not a file."
    if suffix == ".pdf":
        findings: list[dict] = []
        comparable = False
        try:
            path = checked_file(path, MAX_FILE_BYTES)
            with pdfium.PdfDocument(str(path)) as document:
                if len(document) > MAX_PDF_PAGES:
                    raise InputLimitError("PDF exceeds the safe page-count limit.")
                for index in range(len(document)):
                    page = document[index]
                    try:
                        text_page = page.get_textpage()
                        try:
                            text = text_page.get_text_range()
                        finally:
                            text_page.close()
                    finally:
                        page.close()
                    if has_comparable_identity(text, names, numbers):
                        comparable = True
                    findings.extend(find_conflicts(text, names, numbers, "Page {}".format(index + 1)))
        except (OSError, ValueError, RuntimeError) as error:
            return [], "Unable to assess product relevance: {}".format(error)
        if not comparable:
            return findings, ("Product relevance cannot be assessed: this record has no "
                              "explicit product name or application number.")
        return findings, ""
    try:
        text = extract_non_pdf_text(path)
    except (OSError, ValueError, RuntimeError) as error:
        return [], "Unable to assess product relevance: {}".format(error)
    if not has_comparable_identity(text, names, numbers):
        return [], ("Product relevance cannot be assessed: this record has no explicit "
                    "product name or application number.")
    return find_conflicts(text, names, numbers, "Document text"), ""


def relevance_worker() -> int:
    def send(message: dict) -> None:
        print(json.dumps(message, ensure_ascii=True), flush=True)

    try:
        request = json.load(sys.stdin)
        if (not isinstance(request, dict)
                or not isinstance(request.get("records"), list)
                or not isinstance(request.get("names"), list)
                or not isinstance(request.get("numbers"), list)
                or any(not isinstance(value, str) for value in request["names"])
                or any(not isinstance(value, str) for value in request["numbers"])
                or any(not isinstance(record, dict) or not isinstance(record.get("path"), str)
                       for record in request["records"])):
            raise ValueError("Invalid product relevance request.")
        records, names, numbers = request["records"], request["names"], request["numbers"]
        for index, record in enumerate(records, 1):
            findings, warning = scan_record(record, names, numbers)
            for finding in findings:
                finding["id"] = finding_id(record["path"], finding, names, numbers)
            send({"type": "record", "index": index, "findings": findings, "warning": warning})
        send({"type": "complete"})
        return 0
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        send({"type": "error", "error": str(error)})
        return 1
