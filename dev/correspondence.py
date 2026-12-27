"""Correspondence discovery, lifecycle events, and per-application settings."""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from email.utils import parsedate_to_datetime
import hashlib
import logging
from pathlib import Path, PurePosixPath
import re
from typing import Dict, List, Optional, Tuple
import zipfile

import pypdfium2 as pdfium

from PySide6.QtCore import QSettings
from non_ectd_content import EXTRACTABLE_SUFFIXES, extract_non_pdf_text, record_format, walk_content
from container_records import ContainedRecord
from email_records import read_email
from icsr_reader import is_icsr, parse_icsr, read_xml_source
from spl_reader import is_spl, parse_spl
import xml.etree.ElementTree as ET
from input_limits import MAX_FILE_BYTES, MAX_PDF_PAGES, MAX_TEXT_BYTES, checked_file, fromstring_xml
from estar import EStarInfo, inspect_estar
from file_security import local_path
from pdf_search import _PDFIUM_LOCK, inspect_pdf_structure
from date_evidence import DateEvidence, assess_date
from application_identifiers import (
    ApplicationIdConfidence, ApplicationIdEvidence, identify_application_ids, normalize_application_ids,
)
from privacy_logging import profile_iterator, profile_step, profile_timed
from user_review_data import ReviewDataBridge
from user_entity_data import EntityDataBridge

logger = logging.getLogger(__name__)

SOURCE_TYPES = ("eCTD", "Non-eCTD", "Correspondence", "ICSR", "Other")
_LEGACY_SOURCE_TYPES = {
    "ectd submission": "eCTD",
    "non-ectd folder": "Non-eCTD",
    "non-ectd content": "Non-eCTD",
    "email": "Non-eCTD",
    "fda correspondence": "Correspondence",
    "sponsor correspondence": "Correspondence",
    "general correspondence": "Correspondence",
}


def normalize_source_type(value: str) -> str:
    normalized = value.strip().casefold()
    for source_type in SOURCE_TYPES:
        if source_type.casefold() == normalized:
            return source_type
    return _LEGACY_SOURCE_TYPES.get(normalized, "Other")


def _validate_source_type(value: Optional[str]) -> None:
    if value is not None and value not in SOURCE_TYPES:
        raise ValueError("Invalid Source Type: {!r}".format(value))


_MONTH_DATE = re.compile(
    r"\b("
    r"January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
    r")\s+(\d{1,2}),?\s+(\d{4})\b",
    re.IGNORECASE,
)
_CONTENT_DATE = re.compile(
    r"(?P<numeric>\b\d{4}-\d{2}-\d{2}\b)|"
    r"(?P<month>\b(?:"
    r"January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
    r")\s+\d{1,2},?\s+\d{4}\b)",
    re.IGNORECASE,
)
_FILENAME_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:_|$)")
_SEQUENCE_NUMBER = re.compile(
    r"\bsequence\s*(?:(?:number|no\.?)\s*)?[:#-]?\s*(\d{4})\b",
    re.IGNORECASE,
)
_EVENT_OVERRIDE_FIELDS = (
    "date", "title", "type", "date_source", "source_type",
    "associated_sequence", "user_notes",
    "author", "description", "application_id", "date_confirmed",
)
_SEQUENCE_OVERRIDE_FIELDS = (
    "date", "descriptor", "title", "author", "associated_sequence", "application_id",
    "user_notes", "date_source", "source_type",
)


@dataclass
class RegulatorySummaryRecord:
    event_date: Optional[date]
    event_type: str
    event_title: str
    source_document: Path
    source_type: str
    associated_sequence: Optional[str] = None
    user_notes: Optional[str] = None
    author: Optional[str] = None
    description: Optional[str] = None
    original_extracted_values: Dict[str, Optional[str]] = field(
        default_factory=dict
    )
    user_override_values: Dict[str, str] = field(default_factory=dict)
    date_source: str = "unavailable"
    extraction_error: str = ""
    is_folder: bool = False
    format_override: Optional[str] = None
    record_identity: str = ""
    estar: Optional[EStarInfo] = None
    children: tuple[ContainedRecord, ...] = ()
    date_location: str = ""
    date_context: str = ""
    application_id_evidence: ApplicationIdEvidence = field(default_factory=ApplicationIdEvidence)
    pdf_page_count: Optional[int] = None

    @property
    def application_id(self) -> str:
        return self.user_override_values.get("application_id", self.application_id_evidence.identifier)

    @property
    def application_id_confidence(self) -> Optional[ApplicationIdConfidence]:
        if "application_id" in self.user_override_values:
            return ApplicationIdConfidence.USER_OVERRIDE
        if self.application_id and self.application_id_evidence.candidates:
            return min((candidate.confidence for candidate in self.application_id_evidence.candidates),
                       key=lambda confidence: (ApplicationIdConfidence.LOW, ApplicationIdConfidence.MEDIUM,
                                               ApplicationIdConfidence.HIGH).index(confidence))
        return None

    @property
    def date_evidence(self) -> DateEvidence:
        source = self.original_extracted_values.get("date_source") or self.date_source
        confirmed = (self.event_date is not None
                     and self.user_override_values.get("date_confirmed") == self.event_date.isoformat())
        entered = (self.event_date is not None
                   and self.user_override_values.get("date") == self.event_date.isoformat())
        evidence = assess_date(
            self.event_date, source, location=self.date_location, context=self.date_context,
            user_entered=(entered and not (confirmed
                          and self.original_extracted_values.get("date") == self.event_date.isoformat())),
        )
        if confirmed:
            return assess_date(self.event_date, evidence.date_source, location=evidence.date_location,
                               context=evidence.date_context, user_confirmed=True)
        return evidence

    @property
    def record_format(self) -> str:
        if self.format_override is not None:
            return self.format_override
        return record_format(self.source_document, is_folder=self.is_folder)


LifecycleEvent = RegulatorySummaryRecord


@dataclass
class CorrespondenceApplicationSettings:
    folder: Optional[Path]
    enabled: bool


class CorrespondenceError(Exception):
    """Raised when a configured correspondence folder cannot be read."""


def _word_headers(archive: zipfile.ZipFile) -> str:
    word_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    rel_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    package_ns = "{http://schemas.openxmlformats.org/package/2006/relationships}"

    def read_part(name: str) -> ET.Element:
        try:
            info = archive.getinfo(name)
        except KeyError as error:
            raise ValueError("Word document header part is missing.") from error
        if info.file_size > MAX_TEXT_BYTES:
            raise ValueError("Word document header metadata exceeds the size limit.")
        return fromstring_xml(archive.read(info))

    document = read_part("word/document.xml")
    references = {
        element.get(rel_ns + "id") for element in document.iter(word_ns + "headerReference")
        if element.get(rel_ns + "id")
    }
    if not references:
        return ""
    relationships = read_part("word/_rels/document.xml.rels")
    targets = {}
    for relation in relationships.findall(package_ns + "Relationship"):
        if relation.get("Id") not in references:
            continue
        if (relation.get("TargetMode") == "External"
                or not relation.get("Type", "").endswith("/header")):
            raise ValueError("Invalid Word document header relationship.")
        target = PurePosixPath(relation.get("Target") or "")
        if target.is_absolute() or ".." in target.parts or not target.name:
            raise ValueError("Invalid Word document header path.")
        targets[relation.get("Id")] = "word/" + target.as_posix()
    if set(targets) != references:
        raise ValueError("Word document header relationship is missing.")
    names = tuple(dict.fromkeys(targets.values()))
    try:
        total_size = sum(archive.getinfo(name).file_size for name in names)
    except KeyError as error:
        raise ValueError("Word document header part is missing.") from error
    if total_size > MAX_TEXT_BYTES:
        raise ValueError("Word document headers exceed the size limit.")
    return "\n".join(
        "".join(element.text or "" for element in paragraph.iter(word_ns + "t"))
        for name in names for paragraph in read_part(name).iter(word_ns + "p")
    )


class RegulatoryMetadataStore:
    """Shared regulatory metadata persistence, without content scanning."""

    def __init__(self, settings: QSettings, review_data: Optional[ReviewDataBridge] = None,
                 entity_data: Optional[EntityDataBridge] = None) -> None:
        self._settings = settings
        self._review_data = review_data
        self._entity_data = entity_data

    def _review_value(self, key: str) -> Tuple[bool, str]:
        if self._review_data is not None:
            return self._review_data.read(key)
        if self._settings.contains(key):
            return True, str(self._settings.value(key, ""))
        return False, ""

    @contextmanager
    def _review_write(self, key: str, value: Optional[str]):
        if self._review_data is None:
            yield
            return
        try:
            with self._review_data.write(key, value):
                yield
        except OSError as error:
            raise CorrespondenceError("Unable to save review data in local settings.") from error

    @staticmethod
    def _identity(path: Path) -> str:
        normalized = str(path.resolve()).casefold()
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def _application_key(self, application_path: Path) -> str:
        return "correspondence/applications/{}".format(
            self._identity(application_path)
        )

    def _folder_key(self, application_path: Path) -> str:
        return self._application_key(application_path)

    def get_user_notes(
        self, application_path: Path, record_path: Path, sequence_number: Optional[str] = None,
    ) -> str:
        key = (self._sequence_key(application_path, sequence_number) if sequence_number is not None
               else self._event_key(application_path, record_path))
        return self._review_value(key + "/user_notes")[1]

    def get_product_notes(self, product_path: Path) -> str:
        key = "correspondence/products/{}/user_notes".format(self._identity(product_path))
        if self._entity_data is not None:
            authoritative = self._entity_data.is_authoritative("products")
            if self._review_data is not None:
                present, note = self._review_data.product_note(key, allow_legacy=not authoritative)
            else:
                present = not authoritative and self._settings.contains(key)
                note = str(self._settings.value(key, "")) if present else None
            values = self._entity_data.read("products", product_path, {"notes": note} if present else {})
            if "notes" in values:
                return values["notes"] or ""
            if authoritative:
                return (note or "") if present else ""
        return self._review_value(key)[1]

    def save_product_notes(self, product_path: Path, notes: str) -> None:
        key = "correspondence/products/{}/user_notes".format(self._identity(product_path))
        if self._entity_data is None:
            self._save_notes(key, notes)
            return
        try:
            with self._entity_data.write("products", product_path, {"notes": notes if notes else None}):
                self._save_notes(key, notes)
        except OSError as error:
            raise CorrespondenceError("Unable to save product notes in local settings.") from error

    def get_user_notes_snapshot(self, application_path: Path) -> Tuple[Dict[str, str], Dict[str, str]]:
        events: Dict[str, str] = {}
        sequences: Dict[str, str] = {}
        if self._review_data is None or not self._review_data.is_authoritative("notes"):
            self._settings.beginGroup(self._application_key(application_path))
            try:
                for key in self._settings.allKeys():
                    parts = key.split("/")
                    if len(parts) != 3 or parts[2] != "user_notes":
                        continue
                    if parts[0] == "events":
                        events[parts[1]] = str(self._settings.value(key, ""))
                    elif parts[0] == "sequences":
                        sequences[parts[1]] = str(self._settings.value(key, ""))
            finally:
                self._settings.endGroup()
        if self._review_data is not None:
            self._review_data.notes_snapshot(self._identity(application_path), events, sequences)
        return events, sequences

    def save_user_notes(
        self, application_path: Path, record_path: Path, notes: str,
        sequence_number: Optional[str] = None,
    ) -> None:
        key = (self._sequence_key(application_path, sequence_number) if sequence_number is not None
               else self._event_key(application_path, record_path))
        self._save_notes(key + "/user_notes", notes)

    def _save_notes(self, key: str, notes: str) -> None:
        existed = self._settings.contains(key)
        previous = self._settings.value(key)
        with self._review_write(key, notes if notes else None):
            if notes:
                self._settings.setValue(key, notes)
            else:
                self._settings.remove(key)
            self._settings.sync()
            if self._settings.status() != QSettings.Status.NoError:
                if existed:
                    self._settings.setValue(key, previous)
                else:
                    self._settings.remove(key)
                self._settings.sync()
                raise CorrespondenceError("Unable to save user notes in local settings.")

    def _status_key(
        self, application_path: Path, record_path: Optional[Path] = None,
        sequence_number: Optional[str] = None,
    ) -> str:
        if sequence_number is not None:
            return self._sequence_key(application_path, sequence_number) + "/status"
        if record_path is None:
            raise ValueError("A record path is required for status metadata.")
        return self._event_key(application_path, record_path) + "/status"

    def get_status(
        self, application_path: Path, record_path: Optional[Path] = None,
        sequence_number: Optional[str] = None, *, default_status: str = "Completed",
    ) -> str:
        key = self._status_key(application_path, record_path, sequence_number)
        return self._review_value(key)[1] or default_status

    def save_status(
        self, application_path: Path, status: str, record_path: Optional[Path] = None,
        sequence_number: Optional[str] = None,
    ) -> None:
        key = self._status_key(application_path, record_path, sequence_number)
        existed = self._settings.contains(key)
        previous = self._settings.value(key)
        with self._review_write(key, status):
            if status:
                self._settings.setValue(key, status)
            else:
                self._settings.remove(key)
            self._settings.sync()
            if self._settings.status() != QSettings.Status.NoError:
                if existed:
                    self._settings.setValue(key, previous)
                else:
                    self._settings.remove(key)
                self._settings.sync()
                raise CorrespondenceError("Unable to save status in local settings.")

    def get_application_settings(
        self, application_path: Path
    ) -> CorrespondenceApplicationSettings:
        key = self._folder_key(application_path)
        folder_value = self._settings.value("{}/folder".format(key), "")
        folder = Path(str(folder_value)) if folder_value else None
        enabled = self._settings.value(
            "{}/enabled".format(key), True, type=bool
        )
        return CorrespondenceApplicationSettings(folder=folder, enabled=enabled)

    def set_folder(self, application_path: Path, folder: Path) -> None:
        if not folder.is_dir():
            raise CorrespondenceError(
                "Correspondence folder does not exist: {}".format(folder)
            )
        self._settings.setValue(
            "{}/folder".format(self._folder_key(application_path)),
            str(folder.resolve()),
        )
        self._settings.sync()

    def remove_folder(self, application_path: Path) -> None:
        key = self._folder_key(application_path)
        self._settings.remove("{}/folder".format(key))
        self._settings.remove("{}/enabled".format(key))
        self._settings.sync()

    def set_enabled(self, application_path: Path, enabled: bool) -> None:
        self._settings.setValue(
            "{}/enabled".format(self._folder_key(application_path)),
            enabled,
        )
        self._settings.sync()

    def get_sequence_overrides(
        self, application_path: Path, sequence_number: str
    ) -> Dict[str, str]:
        key = self._sequence_key(application_path, sequence_number)
        overrides = {}
        for field_name in _SEQUENCE_OVERRIDE_FIELDS:
            setting_key = "{}/{}".format(key, field_name)
            present, value = (self._review_value(setting_key) if field_name == "user_notes"
                              else (self._settings.contains(setting_key), str(self._settings.value(setting_key, ""))))
            if present:
                if field_name == "application_id":
                    try:
                        value = normalize_application_ids(value)
                    except ValueError as error:
                        raise CorrespondenceError("Invalid saved application ID for sequence {}: {}".format(
                            sequence_number, error
                        )) from error
                overrides[field_name] = value
        overrides.update(self._legacy_source_types(key))
        return overrides

    def _legacy_source_types(self, key: str) -> Dict[str, str]:
        values = {}
        index = 1
        while True:
            name = "legacy_source_type" + ("_{}".format(index) if index > 1 else "")
            setting_key = "{}/{}".format(key, name)
            if not self._settings.contains(setting_key):
                return values
            values[name] = str(self._settings.value(setting_key, ""))
            index += 1

    def _preserve_legacy_source_type(self, key: str) -> None:
        source_key = "{}/source_type".format(key)
        if self._settings.contains(source_key):
            value = str(self._settings.value(source_key, ""))
            if value not in SOURCE_TYPES:
                legacy_values = self._legacy_source_types(key)
                if value not in legacy_values.values():
                    index = len(legacy_values) + 1
                    name = "legacy_source_type" + ("_{}".format(index) if index > 1 else "")
                    self._settings.setValue("{}/{}".format(key, name), value)

    def save_sequence_override(
        self,
        application_path: Path,
        sequence_number: str,
        field_name: str,
        value: str,
    ) -> None:
        if field_name not in _SEQUENCE_OVERRIDE_FIELDS:
            raise ValueError(
                "Unsupported sequence override: {}".format(field_name)
            )
        if field_name == "user_notes":
            self.save_sequence_overrides(application_path, sequence_number, {field_name: value})
            return
        if field_name == "source_type":
            _validate_source_type(value)
            self._preserve_legacy_source_type(self._sequence_key(application_path, sequence_number))
        if field_name == "application_id":
            value = normalize_application_ids(value)
        self._settings.setValue(
            "{}/{}".format(
                self._sequence_key(application_path, sequence_number),
                field_name,
            ),
            value,
        )
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            raise CorrespondenceError("Unable to save sequence metadata settings.")

    def save_sequence_overrides(
        self, application_path: Path, sequence_number: str,
        values: Dict[str, Optional[str]],
    ) -> None:
        invalid = set(values) - set(_SEQUENCE_OVERRIDE_FIELDS)
        if invalid:
            raise ValueError("Unsupported sequence overrides: {}".format(sorted(invalid)))
        if "source_type" in values:
            _validate_source_type(values["source_type"])
        if values.get("application_id") is not None:
            values = dict(values, application_id=normalize_application_ids(values["application_id"]))
        key = self._sequence_key(application_path, sequence_number)
        if "source_type" in values:
            self._preserve_legacy_source_type(key)
        previous = {field_name: (self._settings.contains("{}/{}".format(key, field_name)),
                                 self._settings.value("{}/{}".format(key, field_name)))
                    for field_name in values}
        with ExitStack() as stack:
            if "user_notes" in values:
                stack.enter_context(self._review_write(key + "/user_notes", values["user_notes"]))
            for field_name, value in values.items():
                path = "{}/{}".format(key, field_name)
                if value is None:
                    self._settings.remove(path)
                else:
                    self._settings.setValue(path, value)
            self._settings.sync()
            if self._settings.status() != QSettings.Status.NoError:
                for field_name, (existed, value) in previous.items():
                    path = "{}/{}".format(key, field_name)
                    if existed:
                        self._settings.setValue(path, value)
                    else:
                        self._settings.remove(path)
                self._settings.sync()
                raise CorrespondenceError("Unable to save sequence metadata settings.")

    def clear_sequence_override(
        self,
        application_path: Path,
        sequence_number: str,
        field_name: str,
    ) -> None:
        if field_name not in _SEQUENCE_OVERRIDE_FIELDS:
            raise ValueError(
                "Unsupported sequence override: {}".format(field_name)
            )
        if field_name == "user_notes":
            self.save_sequence_overrides(application_path, sequence_number, {field_name: None})
            return
        if field_name == "source_type":
            self._preserve_legacy_source_type(self._sequence_key(application_path, sequence_number))
        self._settings.remove(
            "{}/{}".format(
                self._sequence_key(application_path, sequence_number),
                field_name,
            )
        )
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            raise CorrespondenceError("Unable to save sequence metadata settings.")

    def save_override(
        self,
        application_path: Path,
        event: LifecycleEvent,
        field_name: str,
        value: str,
    ) -> None:
        if field_name == "date":
            self.save_overrides(application_path, event, {field_name: value})
            return
        if field_name == "user_notes":
            self.save_overrides(application_path, event, {field_name: value})
            return
        if field_name not in _EVENT_OVERRIDE_FIELDS:
            raise ValueError("Unsupported correspondence override: {}".format(field_name))
        key = self._event_key(application_path, event.source_document)
        if field_name == "source_type":
            _validate_source_type(value)
            self._preserve_legacy_source_type(key)
        if field_name == "application_id":
            value = normalize_application_ids(value)
        self._settings.setValue("{}/{}".format(key, field_name), value)
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            raise CorrespondenceError("Unable to save correspondence metadata settings.")

    def save_overrides(
        self, application_path: Path, event: LifecycleEvent,
        values: Dict[str, Optional[str]],
    ) -> None:
        invalid = set(values) - set(_EVENT_OVERRIDE_FIELDS)
        if invalid:
            raise ValueError("Unsupported correspondence overrides: {}".format(sorted(invalid)))
        if "source_type" in values:
            _validate_source_type(values["source_type"])
        if values.get("application_id") is not None:
            values = dict(values, application_id=normalize_application_ids(values["application_id"]))
        key = self._event_key(application_path, event.source_document)
        if "date" in values and "date_confirmed" not in values:
            confirmed = str(self._settings.value("{}/date_confirmed".format(key), ""))
            if values["date"] is None or values["date"] != confirmed:
                values = dict(values, date_confirmed=None)
        if "source_type" in values:
            self._preserve_legacy_source_type(key)
        previous = {
            field_name: (self._settings.contains("{}/{}".format(key, field_name)),
                         self._settings.value("{}/{}".format(key, field_name)))
            for field_name in values
        }
        with ExitStack() as stack:
            if "user_notes" in values:
                stack.enter_context(self._review_write(key + "/user_notes", values["user_notes"]))
            for field_name, value in values.items():
                path = "{}/{}".format(key, field_name)
                if value is None:
                    self._settings.remove(path)
                else:
                    self._settings.setValue(path, value)
            self._settings.sync()
            if self._settings.status() != QSettings.Status.NoError:
                for field_name, (existed, value) in previous.items():
                    path = "{}/{}".format(key, field_name)
                    if existed:
                        self._settings.setValue(path, value)
                    else:
                        self._settings.remove(path)
                self._settings.sync()
                raise CorrespondenceError(
                    "Unable to save correspondence metadata settings."
                )

    def confirm_record_date(self, application_path: Path, event: LifecycleEvent) -> None:
        available = event.source_document.is_dir() if event.is_folder else event.source_document.is_file()
        if event.event_date is None or not available:
            raise CorrespondenceError("The record and its displayed date must be available to confirm.")
        value = event.event_date.isoformat()
        self.save_overrides(application_path, event, {"date": value, "date_confirmed": value})

    def clear_override(
        self,
        application_path: Path,
        event: LifecycleEvent,
        field_name: str,
    ) -> None:
        if field_name == "date":
            self.save_overrides(application_path, event, {field_name: None})
            return
        if field_name == "user_notes":
            self.save_overrides(application_path, event, {field_name: None})
            return
        key = self._event_key(application_path, event.source_document)
        if field_name == "source_type":
            self._preserve_legacy_source_type(key)
        self._settings.remove("{}/{}".format(key, field_name))
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            raise CorrespondenceError("Unable to save correspondence metadata settings.")

    def _event_key(self, application_path: Path, document_path: Path) -> str:
        return "{}/events/{}".format(
            self._application_key(application_path),
            self._identity(document_path),
        )

    def _sequence_key(
        self, application_path: Path, sequence_number: str
    ) -> str:
        return "{}/sequences/{}".format(
            self._application_key(application_path), sequence_number
        )


class CorrespondenceService(RegulatoryMetadataStore):
    """Optional folder discovery and content extraction, with shared metadata."""

    def __init__(self, settings: QSettings, namespace: str = "correspondence",
                 review_data: Optional[ReviewDataBridge] = None, *,
                 retain_loaded: bool = False) -> None:
        super().__init__(settings, review_data)
        self.namespace = namespace
        self._active_metadata_cache = None
        self._retain_loaded = retain_loaded
        self.reusing_loaded = False
        self._loaded_sources: Dict[Tuple[Path, bool], LifecycleEvent] = {}
        self._loaded_folders: Dict[Path, LifecycleEvent] = {}
        self._loaded_event_keys: Dict[Tuple[Path, Path], str] = {}
        self._loaded_scans: Dict[Tuple[Path, Tuple[Path, ...], bool],
                                 Tuple[Tuple[Path, ...], Tuple[str, ...]]] = {}
        self._loaded_directories: Dict[Tuple[Path, Tuple[Path, ...]],
                                       Tuple[Tuple[Tuple[Path, Tuple[str, ...]], ...],
                                             Tuple[str, ...]]] = {}

    @contextmanager
    def loaded_snapshot(self, reuse: bool):
        """Reuse retained source metadata while applying current local overrides."""
        previous = self.reusing_loaded
        self.reusing_loaded = reuse and self._retain_loaded
        try:
            yield
        finally:
            self.reusing_loaded = previous

    def _event_key(self, application_path: Path, document_path: Path) -> str:
        key = (application_path, document_path)
        if self.reusing_loaded and key in self._loaded_event_keys:
            return self._loaded_event_keys[key]
        value = super()._event_key(application_path, document_path)
        if self._retain_loaded:
            self._loaded_event_keys[key] = value
        return value

    @staticmethod
    def _copy_loaded_event(event: LifecycleEvent) -> LifecycleEvent:
        # Nested evidence and attachments are immutable; isolate the mutable maps.
        return replace(
            event, original_extracted_values=dict(event.original_extracted_values),
            user_override_values=dict(event.user_override_values),
        )

    def source_is_folder(self, path: Path) -> bool:
        if self.reusing_loaded:
            if path in self._loaded_folders:
                return True
            if (path, False) in self._loaded_sources:
                return False
        return path.is_dir()

    def source_is_file(self, path: Path) -> bool:
        if self.reusing_loaded and any((path, mode) in self._loaded_sources for mode in (False, True)):
            return True
        return path.is_file()

    def folder_directories(
        self, folder: Path, scan_errors: List[str], *, excluded_roots: Tuple[Path, ...] = (),
    ) -> Tuple[Tuple[Path, Tuple[str, ...]], ...]:
        key = (folder, excluded_roots)
        if self.reusing_loaded and key in self._loaded_directories:
            directories, errors = self._loaded_directories[key]
            scan_errors.extend(errors)
            return directories
        errors: List[str] = []
        def onerror(error: OSError) -> None:
            logger.error("Unable to scan non-eCTD folder: %s", error)
            errors.append(str(error))
        directories = tuple(
            (Path(directory), tuple(sorted(names, key=str.casefold)))
            for directory, names, _files in profile_iterator(
                walk_content(folder, onerror=onerror, excluded_roots=excluded_roots),
                "scan directory enumeration",
            )
        )
        scan_errors.extend(errors)
        if self._retain_loaded:
            self._loaded_directories[key] = (directories, tuple(errors))
        return directories

    def _snapshot_events(
        self, application_path: Path, key: Tuple[Path, Tuple[Path, ...], bool],
        scan_errors: List[str],
    ) -> List[LifecycleEvent]:
        paths, errors = self._loaded_scans[key]
        scan_errors.extend(errors)
        events = []
        for path in paths:
            event = self._read_cached_source_event(path, metadata_only=key[2])
            self._apply_overrides(application_path, event)
            events.append(event)
        return sorted(events, key=lambda event: (
            event.event_date or date.max, event.source_document.name.casefold(),
        ))

    @contextmanager
    def metadata_cache(self, *source_roots: Path):
        if self.reusing_loaded or self._active_metadata_cache is not None:
            yield
            return
        from metadata_cache import MetadataCache
        try:
            cache = MetadataCache(self._settings, source_roots)
        except (OSError, ValueError) as error:
            logger.warning("Chronology cache unavailable; source metadata will be re-extracted: %s",
                           type(error).__name__)
            yield
            return
        with cache:
            self._active_metadata_cache = cache
            try:
                yield
            finally:
                self._active_metadata_cache = None

    def _read_cached_source_event(self, path: Path, *, metadata_only: bool = False) -> LifecycleEvent:
        key = (path, metadata_only)
        if self.reusing_loaded and key in self._loaded_sources:
            return self._copy_loaded_event(self._loaded_sources[key])
        if path.suffix.casefold() not in EXTRACTABLE_SUFFIXES | {".xlsx", ".xlsm"}:
            event = self._read_source_event(path, metadata_only=metadata_only)
        else:
            with self.metadata_cache(path.parent):
                cache = self._active_metadata_cache
                if cache is None:
                    event = self._read_source_event(path, metadata_only=metadata_only)
                else:
                    event = cache.read(path, metadata_only,
                                       lambda: self._read_source_event(path, metadata_only=metadata_only))
        if self._retain_loaded:
            self._loaded_sources[key] = self._copy_loaded_event(event)
        return event

    def _folder_key(self, application_path: Path) -> str:
        return "{}/applications/{}".format(self.namespace, self._identity(application_path))

    def estar_events(
        self, application_path: Path, folder: Path, scan_errors: List[str],
        *, excluded_roots: Tuple[Path, ...] = (),
    ) -> List[LifecycleEvent]:
        key = (folder, excluded_roots, True)
        if self.reusing_loaded and key in self._loaded_scans:
            return self._snapshot_events(application_path, key, scan_errors)
        errors: List[str] = []
        with self.metadata_cache(application_path, folder):
            events = self._estar_events(application_path, folder, errors, excluded_roots=excluded_roots)
        scan_errors.extend(errors)
        if self._retain_loaded:
            self._loaded_scans[key] = (tuple(event.source_document for event in events), tuple(errors))
        return events

    def _estar_events(
        self, application_path: Path, folder: Path, scan_errors: List[str],
        *, excluded_roots: Tuple[Path, ...] = (),
    ) -> List[LifecycleEvent]:
        if not folder.is_dir():
            raise CorrespondenceError("eSTAR folder does not exist: {}".format(folder))
        events = []
        def onerror(error: OSError) -> None:
            scan_errors.append(str(error))
        for directory, _, filenames in profile_iterator(
                walk_content(folder, onerror=onerror, excluded_roots=excluded_roots),
                "scan directory enumeration"):
            for name in sorted(filenames, key=str.casefold):
                path = Path(directory) / name
                if path.suffix.casefold() != ".pdf":
                    continue
                try:
                    event = self._read_cached_source_event(path, metadata_only=True)
                    if event.extraction_error:
                        scan_errors.append("{}: {}".format(path, event.extraction_error))
                    elif event.estar is not None:
                        self._apply_overrides(application_path, event)
                        events.append(event)
                except (OSError, RuntimeError, ValueError) as error:
                    scan_errors.append("{}: {}".format(path, error))
        return sorted(events, key=lambda event: (
            event.event_date or date.max, event.source_document.name.casefold(),
        ))

    def correspondence_events(
        self, application_path: Path, folder: Path,
        scan_errors: Optional[List[str]] = None,
        *, excluded_roots: Tuple[Path, ...] = (),
    ) -> List[LifecycleEvent]:
        key = (folder, excluded_roots, False)
        errors: List[str] = []
        if self.reusing_loaded and key in self._loaded_scans:
            events = self._snapshot_events(application_path, key, errors)
        else:
            with self.metadata_cache(application_path, folder):
                events = self._correspondence_events(application_path, folder, errors, excluded_roots=excluded_roots)
            if self._retain_loaded:
                self._loaded_scans[key] = (tuple(event.source_document for event in events), tuple(errors))
        if errors:
            if scan_errors is None:
                raise CorrespondenceError("Unable to inspect some non-eCTD content:\n" + "\n".join(errors))
            scan_errors.extend(errors)
        return events

    def correspondence_inventory(
        self, application_path: Path, folder: Path, scan_errors: List[str],
        *, excluded_roots: Tuple[Path, ...] = (),
    ) -> Tuple[List[LifecycleEvent], Tuple[Tuple[Path, Tuple[str, ...]], ...]]:
        key = (folder, excluded_roots, False)
        if self.reusing_loaded and key in self._loaded_scans:
            events = self.correspondence_events(
                application_path, folder, scan_errors, excluded_roots=excluded_roots,
            )
            directories = self.folder_directories(folder, scan_errors, excluded_roots=excluded_roots)
            return events, directories
        errors: List[str] = []
        directory_errors: List[str] = []
        directory_list: List[Tuple[Path, Tuple[str, ...]]] = []
        with self.metadata_cache(application_path, folder):
            events = self._correspondence_events(
                application_path, folder, errors, excluded_roots=excluded_roots,
                directories=directory_list, directory_errors=directory_errors,
            )
        directories = tuple(directory_list)
        scan_errors.extend(errors)
        if self._retain_loaded:
            self._loaded_scans[key] = (tuple(event.source_document for event in events), tuple(errors))
            self._loaded_directories[(folder, excluded_roots)] = (directories, tuple(directory_errors))
        return events, directories

    def _correspondence_events(
        self, application_path: Path, folder: Path,
        scan_errors: Optional[List[str]] = None,
        *, excluded_roots: Tuple[Path, ...] = (),
        directories: Optional[List[Tuple[Path, Tuple[str, ...]]]] = None,
        directory_errors: Optional[List[str]] = None,
    ) -> List[LifecycleEvent]:
        if not folder.is_dir():
            raise CorrespondenceError(
                "Correspondence folder does not exist: {}".format(folder)
            )

        events = []
        errors: List[str] = []
        def onerror(error: OSError) -> None:
            errors.append(str(error))
            if directory_errors is not None:
                directory_errors.append(str(error))
        for directory, names, filenames in profile_iterator(
                walk_content(folder, onerror=onerror, excluded_roots=excluded_roots),
                "scan directory enumeration"):
            if directories is not None:
                directories.append((Path(directory), tuple(sorted(names, key=str.casefold))))
            for name in sorted(filenames, key=str.casefold):
                path = Path(directory) / name
                try:
                    events.append(self._read_event(application_path, path))
                except (OSError, RuntimeError, ValueError) as error:
                    errors.append("{}: {}".format(path, error))
        from performance_metrics import metrics_manager
        metrics_manager.count_records(len(events))
        if errors:
            if scan_errors is None:
                raise CorrespondenceError("Unable to inspect some non-eCTD content:\n" + "\n".join(errors))
            scan_errors.extend(errors)

        return sorted(
            events,
            key=lambda event: (
                event.event_date or date.max,
                event.source_document.name.casefold(),
            ),
        )


    def _read_event(
        self, application_path: Path, pdf_path: Path
    ) -> LifecycleEvent:
        if self.source_is_folder(pdf_path):
            return self.read_folder_record(application_path, pdf_path)
        with self.metadata_cache(application_path, pdf_path.parent):
            event = self._read_cached_source_event(pdf_path)
        self._apply_overrides(application_path, event)
        return event



    def read_folder_record(self, application_path: Path, folder: Path) -> LifecycleEvent:
        if self.reusing_loaded and folder in self._loaded_folders:
            event = self._copy_loaded_event(self._loaded_folders[folder])
            self._apply_overrides(application_path, event)
            return event
        extraction_error = ""
        try:
            record_date = datetime.fromtimestamp(folder.stat().st_mtime).date()
        except OSError as error:
            logger.warning("Unable to read folder metadata for %s: %s", folder, error)
            record_date = None
            extraction_error = str(error)
        event = LifecycleEvent(
            event_date=record_date, event_type="Folder", event_title=folder.name,
            source_document=folder.absolute(), source_type="Non-eCTD",
            original_extracted_values={
                "date": record_date.isoformat() if record_date else None,
                "date_source": "file_modified" if record_date else "unavailable",
                "event_type": "Folder", "event_title": folder.name,
                "source_type": "Non-eCTD", "associated_sequence": None,
                "user_notes": None, "author": None, "description": None,
            },
            date_source="file_modified" if record_date else "unavailable",
            extraction_error=extraction_error,
            is_folder=True,
        )
        if self._retain_loaded:
            self._loaded_folders[folder] = self._copy_loaded_event(event)
        self._apply_overrides(application_path, event)
        return event


    @profile_timed("scan settings overrides")
    def _apply_overrides(
        self, application_path: Path, event: LifecycleEvent
    ) -> None:
        key = self._event_key(application_path, event.source_document)
        event.record_identity = key.rsplit("/", 1)[-1]
        event.user_override_values.update(self._legacy_source_types(key))
        for field_name in _EVENT_OVERRIDE_FIELDS:
            setting_key = "{}/{}".format(key, field_name)
            present, value = (self._review_value(setting_key) if field_name == "user_notes"
                              else (self._settings.contains(setting_key), str(self._settings.value(setting_key, ""))))
            if not present:
                continue
            if field_name == "date_confirmed":
                try:
                    if date.fromisoformat(value).isoformat() != value:
                        raise ValueError("Invalid date format")
                except ValueError as error:
                    raise CorrespondenceError("Invalid saved record date confirmation.") from error
            if field_name == "application_id":
                try:
                    value = normalize_application_ids(value)
                except ValueError as error:
                    raise CorrespondenceError("Invalid saved application ID for {}: {}".format(
                        event.source_document, error
                    )) from error
            event.user_override_values[field_name] = value
            if field_name == "date":
                if value:
                    try:
                        event.event_date = date.fromisoformat(value)
                    except ValueError as error:
                        raise CorrespondenceError(
                            "Invalid saved event date {!r} for {}".format(
                                value, event.source_document
                            )
                        ) from error
                else:
                    event.event_date = None
                event.date_source = "user_override"
            elif field_name == "title":
                event.event_title = value
            elif field_name == "type":
                event.event_type = value
            elif field_name == "date_source":
                event.date_source = value
            elif field_name == "source_type":
                event.source_type = normalize_source_type(value)
            elif field_name == "associated_sequence":
                event.associated_sequence = value
            elif field_name == "user_notes":
                event.user_notes = value
            elif field_name == "author":
                event.author = value
            elif field_name == "description":
                event.description = value


    @staticmethod
    def _pdf_text_content(path: Path) -> str:
        """Extract bounded page text from a PDF for metadata and classification."""
        checked_file(path, MAX_FILE_BYTES)
        with _PDFIUM_LOCK:
            with pdfium.PdfDocument(str(path)) as document:
                if len(document) > MAX_PDF_PAGES:
                    raise ValueError("PDF exceeds the safe page-count limit.")
                parts: List[str] = []
                total = 0
                for index in range(len(document)):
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

    @staticmethod
    def _office_metadata(path: Path) -> Dict[str, str]:
        """Read bounded Word core properties, returning PDF-style metadata keys."""
        values: Dict[str, str] = {}
        try:
            with zipfile.ZipFile(path) as archive:
                if "docProps/core.xml" not in archive.namelist():
                    return values
                info = archive.getinfo("docProps/core.xml")
                if info.file_size > MAX_TEXT_BYTES:
                    return values
                root = fromstring_xml(archive.read(info))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError):
            return values
        fields: Dict[str, str] = {}
        for element in root.iter():
            name = element.tag.rsplit("}", 1)[-1]
            text = (element.text or "").strip()
            if text:
                fields[name] = text
        if fields.get("title"):
            values["title"] = fields["title"]
        if fields.get("creator"):
            values["author"] = fields["creator"]
        for source_name, target_name in (("created", "creationDate"), ("modified", "modDate")):
            match = re.match(r"(\d{4})-(\d{2})-(\d{2})", fields.get(source_name, ""))
            if match:
                values[target_name] = "D:{}{}{}".format(*match.groups())
        return values

    @staticmethod
    def _sections_lookup(case, section_title: str, field_name: str) -> str:
        for title, rows in case.sections:
            if title != section_title:
                continue
            for name, value in rows:
                if name == field_name:
                    return value
        return ""

    @classmethod
    def _read_source_event(cls, path: Path, *, metadata_only: bool = False) -> LifecycleEvent:
        """Read bounded metadata for one file source without changing the source."""
        del metadata_only
        target = local_path(Path(path))
        if not target.is_file():
            raise FileNotFoundError("The source file is not available.")
        suffix = target.suffix.casefold()
        limit = MAX_FILE_BYTES if suffix in {".pdf", ".xlsx", ".xlsm"} else MAX_TEXT_BYTES
        target = checked_file(target, limit)
        filename = target.name
        content = ""
        metadata: Dict[str, str] = {}
        author = ""
        title = ""
        description = ""
        event_type = ""
        source_type = "Non-eCTD"
        estar: Optional[EStarInfo] = None
        format_override: Optional[str] = None
        children: tuple = ()
        pdf_page_count: Optional[int] = None
        extraction_error = ""
        application_sources: List[Tuple[str, str, ApplicationIdConfidence]] = []
        complete = True
        event_date: Optional[date] = None
        date_source = "unavailable"
        date_location = ""
        date_context = ""
        try:
            if suffix == ".pdf":
                try:
                    structure = inspect_pdf_structure(target)
                    if type(structure.page_count) is int and structure.page_count >= 0:
                        pdf_page_count = structure.page_count
                    metadata = {
                        "creationDate": structure.metadata.creation_date or "",
                        "modDate": structure.metadata.modification_date or "",
                        "author": structure.metadata.author or "",
                        "title": structure.metadata.title or "",
                    }
                    title = metadata["title"].strip()
                    author = metadata["author"].strip()
                except (OSError, ValueError, RuntimeError) as error:
                    extraction_error = str(error)
                try:
                    estar = inspect_estar(target)
                except (OSError, ValueError, RuntimeError) as error:
                    if not extraction_error:
                        extraction_error = str(error)
                if estar is not None:
                    source_type = "Other"
                    event_type = "eSTAR Submission"
                    title = title or estar.title
                    if estar.application_id_texts:
                        application_sources.append(("eSTAR", "\n".join(estar.application_id_texts),
                                                    ApplicationIdConfidence.HIGH))
                try:
                    content = cls._pdf_text_content(target)
                except (OSError, ValueError, RuntimeError) as error:
                    if not extraction_error:
                        extraction_error = str(error)
                    complete = False
                if content:
                    application_sources.append(("Document text", content, ApplicationIdConfidence.LOW))
                elif metadata.get("author") or metadata.get("title"):
                    application_sources.append((
                        "PDF metadata", "{} {}".format(metadata.get("author", ""), metadata.get("title", "")),
                        ApplicationIdConfidence.MEDIUM,
                    ))
            elif suffix == ".docx":
                metadata = cls._office_metadata(target)
                title = metadata.get("title", "").strip()
                author = metadata.get("author", "").strip()
                content = extract_non_pdf_text(target)
                try:
                    with zipfile.ZipFile(target) as archive:
                        headers = _word_headers(archive)
                    if headers:
                        content = headers + "\n" + content
                except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError):
                    pass
                content = content[:MAX_TEXT_BYTES]
                application_sources.append(("Document text", content, ApplicationIdConfidence.LOW))
            elif suffix in {".eml", ".msg"}:
                email = read_email(target)
                author = email.sender.strip()
                title = email.subject.strip()
                description = email.subject.strip()
                children = email.children
                content = email.preview()[:MAX_TEXT_BYTES]
                if email.date:
                    try:
                        event_date = parsedate_to_datetime(email.date).date()
                        date_source = "email_date"
                        date_location = "Date header"
                        date_context = email.date
                    except (ValueError, TypeError, IndexError, OverflowError):
                        event_date = None
                if email.application_headers:
                    application_sources.append(("Email headers", "\n".join(email.application_headers),
                                                ApplicationIdConfidence.MEDIUM))
                application_sources.append(("Document text", content, ApplicationIdConfidence.LOW))
                event_type = cls._classify_event(filename, content)
                source_type = "Non-eCTD"
            elif suffix in EXTRACTABLE_SUFFIXES:
                if suffix == ".xml":
                    try:
                        if is_spl(target):
                            document = parse_spl(target, include_images=False)
                            fields = dict(document.fields)
                            format_override = "SPL Document"
                            event_type = "Structured Product Labeling"
                            source_type = "Non-eCTD"
                            field_title = fields.get("Document Title", "").strip()
                            title = "" if field_title in {"", "Not Available"} else field_title
                            labeler = fields.get("Labeler", "").strip()
                            author = "" if labeler in {"", "Not Available"} else labeler
                            effective = fields.get("Effective Date", "").strip()
                            if effective:
                                try:
                                    event_date = date.fromisoformat(effective)
                                    date_source = "spl_effective_date"
                                    date_location = "SPL Effective Date"
                                    date_context = effective
                                except ValueError:
                                    pass
                            content = extract_non_pdf_text(target)[:MAX_TEXT_BYTES]
                            fields_text = "\n".join("{}: {}".format(k, v) for k, v in document.fields)
                            application_sources.append(("SPL metadata", fields_text,
                                                        ApplicationIdConfidence.HIGH))
                        elif is_icsr(target):
                            cases = parse_icsr(target)
                            content = read_xml_source(target)[:MAX_TEXT_BYTES]
                            if cases:
                                case = cases[0]
                                source_type = "ICSR"
                                event_type = "Safety Report"
                                title = cls._sections_lookup(case, "Case Information", "Case ID")
                                author = cls._sections_lookup(case, "Reporter Information", "Name")
                                recent = cls._sections_lookup(
                                    case, "Case Information", "Most Recent Information Date")
                                receipt = cls._sections_lookup(case, "Case Information", "Receipt Date")
                                for value, candidate_source in (
                                    (recent, "icsr_most_recent_information"),
                                    (receipt, "icsr_receipt_date"),
                                ):
                                    if not value:
                                        continue
                                    try:
                                        event_date = date.fromisoformat(value[:10])
                                        date_source = candidate_source
                                        date_location = ("Most Recent Information Date" if candidate_source
                                                         == "icsr_most_recent_information" else "Receipt Date")
                                        date_context = value
                                        break
                                    except ValueError:
                                        continue
                            application_sources.append(("ICSR XML", content,
                                                        ApplicationIdConfidence.MEDIUM))
                        else:
                            content = extract_non_pdf_text(target)[:MAX_TEXT_BYTES]
                            application_sources.append(("Document text", content,
                                                        ApplicationIdConfidence.LOW))
                    except (OSError, ValueError, RuntimeError, ET.ParseError) as error:
                        extraction_error = str(error)
                        complete = False
                else:
                    content = extract_non_pdf_text(target)[:MAX_TEXT_BYTES]
                    application_sources.append(("Document text", content, ApplicationIdConfidence.LOW))
            else:
                source_type = "Other"
                complete = False
        except (OSError, ValueError, RuntimeError, ET.ParseError) as error:
            if not extraction_error:
                extraction_error = str(error)
            complete = False

        if not event_type:
            event_type = cls._classify_event(filename, content)
        if source_type == "Non-eCTD" and event_type not in {"General Correspondence", "Structured Product Labeling"}:
            if event_type == "Safety Report":
                source_type = "ICSR"
            else:
                source_type = "Correspondence"
        if estar is not None:
            source_type = "Other"
        if not title:
            title = cls._title_from_filename(target)
        if not event_date:
            content_date, snippet = cls._date_from_content_evidence(content)
            if content_date is not None and date_source != "spl_effective_date":
                event_date = content_date
                date_source = "content"
                date_location = "Document text"
                date_context = snippet
        if not event_date and source_type not in {"ICSR", "eCTD"}:
            metadata_date = cls._date_from_metadata(metadata)
            if metadata_date is not None:
                event_date = metadata_date
                date_source = "pdf_metadata" if suffix == ".pdf" else "document_metadata"
                date_location = "PDF metadata" if suffix == ".pdf" else "Office document metadata"
                date_context = metadata.get("creationDate") or metadata.get("modDate") or ""
        if not event_date and suffix not in {".eml", ".msg"} and not event_type == "Safety Report":
            filename_match = _FILENAME_DATE.match(filename)
            if filename_match:
                try:
                    event_date = date.fromisoformat(filename_match.group(1))
                    date_source = "filename"
                    date_location = "Filename"
                    date_context = filename
                except ValueError:
                    pass
        if not event_date:
            try:
                record_date = datetime.fromtimestamp(target.stat().st_mtime).date()
                event_date = record_date
                date_source = "file_modified"
                date_location = "Filesystem metadata"
                date_context = "File modification time"
            except OSError:
                event_date = None
        evidence = identify_application_ids(application_sources, complete=complete)
        original_values = {
            "date": event_date.isoformat() if event_date else None,
            "date_source": date_source,
            "event_type": event_type,
            "event_title": title,
            "source_type": source_type,
            "associated_sequence": None,
            "user_notes": None,
            "author": author or None,
            "description": description or None,
            "application_id": evidence.identifier or None,
        }
        return LifecycleEvent(
            event_date=event_date,
            event_type=event_type,
            event_title=title,
            source_document=target.absolute(),
            source_type=source_type,
            author=author or None,
            description=description or None,
            original_extracted_values=original_values,
            date_source=date_source,
            extraction_error=extraction_error,
            format_override=format_override,
            estar=estar,
            children=children,
            date_location=date_location,
            date_context=date_context,
            application_id_evidence=evidence,
            pdf_page_count=pdf_page_count,
        )

    @classmethod
    def _extract_date(
        cls, content: str, metadata: Dict[str, str], filename: str
    ) -> Tuple[Optional[date], str]:
        if Path(filename).suffix.casefold() == ".eml":
            header_date = re.search(r"^Date:\s*(.+)$", content, re.MULTILINE | re.IGNORECASE)
            if header_date:
                try:
                    return parsedate_to_datetime(header_date.group(1)).date(), "email_date"
                except (ValueError, TypeError, IndexError, OverflowError):
                    logger.warning("Invalid email date in %s", filename)
        content_date = cls._date_from_content(content)
        if content_date is not None:
            return content_date, "content"

        metadata_date = cls._date_from_metadata(metadata)
        if metadata_date is not None:
            return metadata_date, "pdf_metadata"

        filename_match = _FILENAME_DATE.match(filename)
        if filename_match:
            try:
                return date.fromisoformat(filename_match.group(1)), "filename"
            except ValueError:
                pass
        return None, "unavailable"


    @staticmethod
    def _date_from_content(content: str) -> Optional[date]:
        return CorrespondenceService._date_from_content_evidence(content)[0]

    @staticmethod
    def _date_from_content_evidence(content: str) -> Tuple[Optional[date], str]:
        # A labeled date is a stronger signal than dates mentioned in the body.
        labeled = re.search(
            r"\bdate\s*:\s*([^\r\n]+)", content, re.IGNORECASE
        )
        candidates = ([(labeled.group(1), labeled.start(1))] if labeled else []) + [
            (content[:2500], 0)
        ]
        for candidate, offset in candidates:
            for match in _CONTENT_DATE.finditer(candidate):
                position = offset + match.start()
                line_start = max(content.rfind("\n", 0, position) + 1, position - 100)
                line_end = content.find("\n", offset + match.end())
                if line_end < 0:
                    line_end = len(content)
                snippet = " ".join(content[line_start:min(line_end, offset + match.end() + 100)].split())
                if match.group("numeric"):
                    year, month_value, day_value = (
                        int(part)
                        for part in match.group("numeric").split("-")
                    )
                    try:
                        return date(year, month_value, day_value), snippet
                    except ValueError:
                        continue
                month_match = _MONTH_DATE.fullmatch(match.group("month") or "")
                if month_match is None:
                    continue
                try:
                    month, day_value, year = month_match.groups()
                    for month_format in ("%B", "%b"):
                        try:
                            return datetime.strptime(
                                "{} {} {}".format(month, day_value, year),
                                "{} %d %Y".format(month_format),
                            ).date(), snippet
                        except ValueError:
                            continue
                except ValueError:
                    pass
        return None, ""


    @staticmethod
    def _date_from_metadata(metadata: Dict[str, str]) -> Optional[date]:
        for field_name in ("creationDate", "modDate"):
            value = metadata.get(field_name, "")
            match = re.match(r"D:(\d{4})(\d{2})(\d{2})", value)
            if match:
                try:
                    return date(
                        int(match.group(1)),
                        int(match.group(2)),
                        int(match.group(3)),
                    )
                except ValueError:
                    continue
        return None


    @staticmethod
    def _title_from_filename(pdf_path: Path) -> str:
        title = _FILENAME_DATE.sub("", pdf_path.stem)
        title = re.sub(r"[_-]+", " ", title).strip()
        title = re.sub(r"^(?:FDA|Sponsor)\s+", "", title, flags=re.IGNORECASE)
        return title or pdf_path.stem


    @staticmethod
    def _classify_event(filename: str, content: str) -> str:
        normalized_filename = re.sub(r"[_-]+", " ", filename).casefold()
        text = "{} {}".format(
            normalized_filename, content[:5000].casefold()
        )
        rules = (
            (("approval letter", "approves nda", "approval of regulafil"), "FDA Approval Letter"),
            (("late-cycle meeting minutes", "late cycle meeting minutes"), "FDA Late-Cycle Meeting Minutes"),
            (("labeling response", "labelling response"), "Labeling Response"),
            (("labeling comments", "labelling comments"), "FDA Labeling Comments"),
            (("mid-cycle communication", "mid cycle communication"), "FDA Mid-Cycle Communication"),
            (("filing communication", "accepted for filing"), "FDA Filing Communication"),
            (("clinical hold release", "release of clinical hold"), "Clinical Hold Release"),
            (("clinical hold",), "Clinical Hold"),
            (("fast track",), "Fast Track Decision"),
            (("may proceed", "safe to proceed"), "FDA May Proceed Letter"),
            (("annual report", "annual-report"), "Annual Report Acknowledgement"),
            (("type c", "type-c"), "Type C Meeting Granted"),
            (("cmc", "manufacturing process"), "CMC Information Request"),
            (("information request", "request for additional information"), "FDA Information Request"),
            (("sponsor response", "response to information request", "response to fda"), "Sponsor Response"),
            (("protocol amendment",), "Protocol Amendment Acknowledgement"),
            (("initial ind", "ind acknowledgement", "ind acknowledgment"), "Initial IND Acknowledgement"),
        )
        for needles, classification in rules:
            if any(needle in text for needle in needles):
                if classification == "Clinical Hold":
                    if any(
                        phrase in text
                        for phrase in (
                            "no clinical hold",
                            "not a clinical hold",
                            "not imposed",
                            "not been imposed",
                        )
                    ):
                        continue
                    if not any(
                        phrase in text
                        for phrase in (
                            "clinical hold is imposed",
                            "clinical hold has been imposed",
                            "placed on clinical hold",
                            "placing the investigation on hold",
                        )
                    ):
                        continue
                if classification == "Annual Report Acknowledgement" and "acknowledg" not in text:
                    continue
                if classification == "Type C Meeting Granted" and not any(
                    word in text for word in ("grant", "granted", "schedule")
                ):
                    continue
                if classification == "Fast Track Decision" and not any(
                    word in text for word in ("denial", "deny", "designation")
                ):
                    continue
                if classification == "CMC Information Request" and not any(
                    word in text for word in ("request", "clarification", "question")
                ):
                    continue
                if (
                    classification == "CMC Information Request"
                    and "cmc" not in normalized_filename
                ):
                    continue
                if (
                    classification == "CMC Information Request"
                    and "sponsor response" in text
                ):
                    continue
                if classification == "FDA Information Request" and "sponsor response" in text:
                    continue
                return classification
        return "General Correspondence"


    @staticmethod
    def _correspondence_origin(filename: str, content: str) -> str:
        normalized_filename = re.sub(r"[_-]+", " ", filename).casefold()
        text = "{} {}".format(normalized_filename, content[:2500]).casefold()
        if (
            normalized_filename.startswith("sponsor ")
            or "sponsor response" in normalized_filename
            or "sponsor labeling" in normalized_filename
            or "fake drug company x submits" in text
        ):
            return "Sponsor Correspondence"
        if (
            "food and drug administration" in text
            or "fda_" in filename.casefold()
            or re.search(r'(?im)^from:\s*(?:"?FDA\b|[^<\n]*<[^@\s>]+@fda\.gov>)', content[:2500])
        ):
            return "FDA Correspondence"
        return "Correspondence"


    @staticmethod
    def _extract_sequence(content: str) -> Optional[str]:
        match = _SEQUENCE_NUMBER.search(content[:10000])
        return match.group(1) if match else None
