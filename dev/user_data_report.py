"""Read-only inventory of user data, including effective legacy overlays."""

import csv
import binascii
import json
import re
from pathlib import Path
from typing import Any, Iterable

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from PySide6.QtCore import QSettings

from backup_snapshot import SnapshotError, _entities, _review
from correspondence import RegulatoryMetadataStore
from file_security import atomic_export
from hidden_records import HiddenRecordStore
from identity_registry import IdentityRegistry, _inspect
from record_links import LinkManager
from spreadsheet_safety import spreadsheet_safe_text
from user_data_manager import PREFERENCE_SECTIONS, UserDataManager
from user_preferences import PREFERENCE_KEYS, _decode, _encode


SECTIONS = {
    "Summary": ("Metric", "Count"),
    "Scope": ("Information", "Details"),
    "Products": ("Product UUID", "Product Name", "Product ID", "Product Type", "Notes present", "Alias count"),
    "Applications": ("Application UUID", "Display Name", "Display Application ID", "Sponsor Override",
                     "Country Override", "Indication Override", "Status Override", "Notes present"),
    "Records": ("Record UUID", "Record Title", "Status", "Notes present", "Hidden state", "Stored identity"),
    "Links": ("Link UUID", "Relationship Type", "Source Record", "Target Record"),
    "Preferences": ("Category", "Setting", "Value"),
    "Record Overrides": ("Stored identity", "Field", "Value"),
}
NOTICE = ("Counts cover user-created or modified entries, including sequence notes and statuses. "
          "Hidden count is the number of explicitly hidden items. Only the current link project is included. "
          "Unavailable identities or titles cannot be resolved from stored data. "
          "Other legacy configuration, linked folders, and relevance dismissals are not included. "
          "This report is not a backup. Concurrent edits can change data during generation.")
_OVERRIDE = re.compile(
    r"^correspondence/applications/([0-9a-f]{64})/(events|sequences)/([^/]+)/([^/]+)$"
)


def _effective_preferences(data: dict[str, Any], settings: QSettings,
                           authoritative: bool) -> list[tuple[str, str, str]]:
    values = {section: dict(data.get(section, {})) for section in PREFERENCE_SECTIONS}
    window = values["window"]
    try:
        if "state" not in window or "state_version" not in window:
            raise ValueError("Incomplete window state.")
        _decode("bytes", window["state"])
        _decode("version", window["state_version"])
    except (ValueError, TypeError, binascii.Error):
        window.pop("state", None)
        window.pop("state_version", None)
        if not authoritative and settings.contains("window/state"):
            window["state"] = _encode("bytes", settings.value("window/state"))
            window["state_version"] = _encode("version", settings.value("window/state_version", 0))
    for key, (section, name, kind) in PREFERENCE_KEYS.items():
        if key in ("window/state", "window/state_version"):
            continue
        if name in values[section]:
            try:
                _decode(kind, values[section][name])
                continue
            except (ValueError, TypeError, binascii.Error):
                values[section].pop(name)
        if not authoritative and settings.contains(key):
            values[section][name] = _encode(kind, settings.value(key))
    return [(section, name, json.dumps(value, ensure_ascii=False))
            for section in PREFERENCE_SECTIONS
            for name, value in sorted(values[section].items())]


def build_user_data_report(
    manager: UserDataManager, settings: QSettings, link_manager: LinkManager | None = None,
    *, titles: dict[str, str] | None = None,
) -> dict[str, list[tuple[str, ...]]]:
    """Build a report without writing settings, identities, or user-store files."""
    if settings.property("urv_temporary_defaults") or settings.status() != QSettings.Status.NoError:
        raise ValueError("Persistent settings are unavailable.")
    diagnostics = manager.diagnostics()
    for key in ("manifest_status", "settings_status", "notes_status", "records_status", "products_status",
                "applications_status", "identity_status", "restore_state_status"):
        if diagnostics[key] != "ok":
            raise ValueError("User data cannot be reported: {} is {}.".format(key, diagnostics[key]))
    registry, info = _inspect(manager)
    if registry is None or info["identity_status"] != "ok":
        raise ValueError("The identity registry is unavailable.")
    original_ids = {kind: {entry["uuid"] for entry in registry[kind].values()}
                    for kind in ("products", "applications", "records")}
    documents: dict[str, dict[str, Any]] = {"identity_registry.json": registry}
    settings_data, settings_status = manager._read_json("settings.json")
    if settings_status != "ok" or not isinstance(settings_data, dict):
        raise ValueError("Unable to read settings.json")
    documents["settings.json"] = settings_data
    for filename in ("notes.json", "records.json", "products.json", "applications.json"):
        data, status = (manager.read_review_data(filename) if filename in ("notes.json", "records.json")
                        else manager.read_entity_data(filename))
        if data is None or status != "ok":
            raise ValueError("Unable to read " + filename)
        documents[filename] = data
    authority = {category: manager.restore_authority.is_category_authoritative(category)
                 for category in ("settings", "notes", "records", "products", "applications")}
    try:
        _review(documents, settings, authority)
        _entities(documents, settings, authority)
    except SnapshotError as error:
        raise ValueError(str(error)) from error
    indexes = {kind: IdentityRegistry._index(registry, kind)
               for kind in ("products", "applications", "records")}

    def shown(kind: str, identifier: str | None) -> str:
        return identifier if identifier in original_ids[kind] else "Unavailable"

    products = documents["products.json"]["products"]
    for key, value in documents["notes.json"].get("products", {}).items():
        if value is not None:
            identifier = indexes["products"].get("path-sha256:" + key)
            if identifier is None:
                identifier = "legacy:" + key
            products.setdefault(identifier, {}).setdefault("notes", value)
    product_rows = [
        (shown("products", identifier), entry.get("name", entry.get("product_name", "")),
         entry.get("product_id", ""), entry.get("type", ""),
         "Yes" if entry.get("notes") else "No", str(len(entry.get("aliases", []))))
        for identifier, entry in sorted(products.items()) if entry
    ]
    app_rows = [
        (shown("applications", identifier), entry.get("display_name", ""),
         entry.get("display_application_id", ""), entry.get("sponsor", ""),
         entry.get("country", ""), entry.get("indication", ""), entry.get("status", ""),
         "Yes" if entry.get("notes") else "No")
        for identifier, entry in sorted(documents["applications.json"]["applications"].items()) if entry
    ]
    notes = documents["notes.json"]
    records = documents["records.json"]
    entries: dict[tuple[str, str], dict[str, Any]] = {}
    record_overrides = []
    for section in ("records", "sequences"):
        for key, value in notes.get(section, {}).items():
            if value is not None:
                entries.setdefault((section, key), {})["note"] = value
        for key, value in records.get("statuses", {}).get(section, {}).items():
            if value:
                entries.setdefault((section, key), {})["status"] = value
    # Other locally edited correspondence fields also make a record user-modified.
    for key in settings.allKeys():
        match = _OVERRIDE.fullmatch(key)
        if match and match.group(4) not in ("user_notes", "status"):
            section = "records" if match.group(2) == "events" else "sequences"
            identity = match.group(1) + "/" + match.group(3)
            entry = entries.setdefault((section, identity), {})
            record_overrides.append((section + ":" + identity, match.group(4),
                                     str(settings.value(key, ""))))
            if match.group(4) == "title":
                entry["title"] = str(settings.value(key, ""))
    hidden = HiddenRecordStore._parse(records.get("hidden_records", {}).get("items", []))
    for item in hidden:
        app_hash = RegulatoryMetadataStore._identity(Path(item.application))
        if item.kind == "sequence":
            section, key = "sequences", app_hash + "/" + item.key
        elif item.kind in ("file", "folder"):
            section, key = "records", app_hash + "/" + RegulatoryMetadataStore._identity(Path(item.location))
        else:
            section, key = "hidden", app_hash + "/" + item.kind + "/" + item.key
        entry = entries.setdefault((section, key), {})
        entry["hidden"] = True
        entry.setdefault("title", item.name)
    record_rows = []
    for (section, key), entry in sorted(entries.items()):
        parts = key.split("/", 1)
        source_key = (("record-path-sha256:" if section == "records" else "sequence:")
                      + ":".join(parts)) if section != "hidden" and len(parts) == 2 else ""
        identifier = indexes["records"].get(source_key)
        title = entry.get("title") or (titles or {}).get(source_key, "") or "Unavailable"
        record_rows.append((shown("records", identifier), title, entry.get("status", ""),
                            "Yes" if entry.get("note") else "No",
                            "Yes" if entry.get("hidden") else "No", section + ":" + key))
    links = link_manager._load_links() if link_manager is not None else []
    link_rows = [(link.id, link.relationship, link.source.record.title, link.target.record.title)
                 for link in links]
    summary = [
        ("Product count", str(len(product_rows))),
        ("Application count", str(len(app_rows))),
        ("Record note count", str(sum(bool(entry.get("note")) for entry in entries.values()))),
        ("Status count", str(sum(bool(entry.get("status")) for entry in entries.values()))),
        ("Hidden record count", str(len(hidden))),
        ("Link count", str(len(link_rows))),
    ]
    if settings.status() != QSettings.Status.NoError:
        raise ValueError("Persistent settings became unavailable.")
    preferences = _effective_preferences(documents["settings.json"], settings, authority["settings"])
    if "product_order" in documents["products.json"]:
        preferences.append(("products", "product_order",
                            json.dumps(documents["products.json"]["product_order"])))
    return {"Summary": summary, "Scope": [("Report scope", NOTICE)],
            "Products": product_rows, "Applications": app_rows,
            "Records": record_rows, "Links": link_rows, "Preferences": preferences,
            "Record Overrides": record_overrides}


def export_user_data_report(
    report: dict[str, list[tuple[str, ...]]], path: Path, file_format: str,
    *, protected_roots: Iterable[Path] = (),
) -> None:
    if file_format not in ("csv", "xlsx"):
        raise ValueError("Unsupported report format.")
    for section, columns in SECTIONS.items():
        for row in report[section]:
            if len(row) != len(columns) or any(not isinstance(value, str) for value in row):
                raise ValueError("A user data report row does not match its columns.")
            if file_format == "xlsx" and any(len(value) > 32767 for value in row):
                raise ValueError("A user data report value exceeds Excel's cell limit.")
    with atomic_export(path, protected_roots) as destination:
        if file_format == "csv":
            with destination.open("w", encoding="utf-8-sig", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(("Section", "Field", "Value", "Field 2", "Value 2", "Field 3", "Value 3",
                                 "Field 4", "Value 4", "Field 5", "Value 5", "Field 6", "Value 6",
                                 "Field 7", "Value 7", "Field 8", "Value 8"))
                for section, columns in SECTIONS.items():
                    for row in report[section]:
                        values = [section, *(value for pair in zip(columns, row) for value in pair)]
                        values.extend([""] * (17 - len(values)))
                        writer.writerow([spreadsheet_safe_text(value) for value in values])
        else:
            workbook = Workbook(write_only=True)
            for section, columns in SECTIONS.items():
                sheet = workbook.create_sheet(section)
                sheet.freeze_panes = "A2"
                sheet.append(list(columns))
                for row in report[section]:
                    cells = []
                    for value in row:
                        cell = WriteOnlyCell(sheet, value=value)
                        cell.data_type = "s"
                        cells.append(cell)
                    sheet.append(cells)
            workbook.save(destination)
