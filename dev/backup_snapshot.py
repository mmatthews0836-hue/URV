"""Build a user-store snapshot without modifying live store or legacy settings.

The caller must first quiesce all writers and coordinate other URV sessions.
This module does not create an archive or start a restore.
"""

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any
from uuid import uuid4

from PySide6.QtCore import QSettings

from correspondence import RegulatoryMetadataStore
from file_security import local_path
from hidden_records import HiddenRecordStore, SETTINGS_KEY as HIDDEN_KEY
from identity_registry import IdentityRegistry
from restore_transaction import FILES, RestoreTransactionError, _read_json
from user_config import _json_value, is_managed_key
from user_data_manager import PREFERENCE_SECTIONS, USER_SETTINGS_SECTION, UserDataManager
from user_preferences import NAVIGATOR_HEADERS, PREFERENCE_KEYS, _decode, _encode, parse_navigator_columns
from user_review_data import _entries, _location
from workspace_applications import REGISTRY_KEY, parse_applications, read_session


class SnapshotError(Exception):
    """A complete, readable snapshot cannot safely be produced."""


_SUMMARY = re.compile(r"^application_summary/([0-9a-f]{64})/(.+)$")
_PRODUCT_FIELDS = {"product_name": "product_name", "product_id": "product_id"}
_APPLICATION_FIELDS = {
    "application_id": "display_application_id", "sponsor": "sponsor",
    "country": "country", "indication": "indication", "current_status": "status",
}


def _encoded_preference(key: str, kind: str, value: Any) -> Any:
    try:
        encoded = _encode(kind, value)
        if key == "navigator/columns":
            parse_navigator_columns(json.dumps(encoded), set(NAVIGATOR_HEADERS), 1048575)
        return encoded
    except (TypeError, ValueError, RecursionError) as error:
        raise SnapshotError("Invalid preference: " + key) from error


def _preferences(documents: dict[str, dict[str, Any]], settings: QSettings, authoritative: bool) -> None:
    data = documents["settings.json"]
    for section in PREFERENCE_SECTIONS:
        data.setdefault(section, {})
    for key, (section, name, kind) in PREFERENCE_KEYS.items():
        if key in ("window/state", "window/state_version"):
            continue
        values = data[section]
        if name in values:
            try:
                decoded = _decode(kind, values[name])
                _encoded_preference(key, kind, decoded)
            except (SnapshotError, TypeError, ValueError) as error:
                raise SnapshotError("Invalid stored preference: " + key) from error
            else:
                if (kind == "bytes" and not authoritative and settings.contains(key)
                        and _encoded_preference(key, kind, settings.value(key)) != values[name]):
                    raise SnapshotError("Conflicting window layouts require validation: " + key)
                continue
        if not authoritative and settings.contains(key):
            values[name] = _encoded_preference(key, kind, settings.value(key))

    window = data["window"]
    valid_pair = False
    if "state" in window and "state_version" in window:
        try:
            _decode("bytes", window["state"])
            _decode("version", window["state_version"])
            if not authoritative and settings.contains("window/state"):
                legacy_state = _encoded_preference("window/state", "bytes", settings.value("window/state"))
                legacy_version = _encoded_preference(
                    "window/state_version", "version", settings.value("window/state_version", 0))
                if legacy_state != window["state"] or legacy_version != window["state_version"]:
                    raise SnapshotError("Conflicting window layouts require validation: window/state")
            valid_pair = True
        except (TypeError, ValueError):
            pass
    if valid_pair:
        return
    if "state" in window or "state_version" in window:
        raise SnapshotError("The stored window state is incomplete or invalid.")
    if ("state" not in window and "state_version" not in window
            and (authoritative or not settings.contains("window/state"))):
        if not authoritative and settings.contains("window/state_version"):
            raise SnapshotError("The legacy window state is incomplete.")
        return
    if authoritative or not settings.contains("window/state"):
        raise SnapshotError("The saved window state is incomplete or invalid.")
    window["state"] = _encoded_preference("window/state", "bytes", settings.value("window/state"))
    window["state_version"] = _encoded_preference(
        "window/state_version", "version", settings.value("window/state_version", 0))


def _review(documents: dict[str, dict[str, Any]], settings: QSettings, authority: dict[str, bool]) -> None:
    for key in settings.allKeys():
        location = _location(key)
        if location is None:
            continue
        filename, section, identity = location
        category = filename[:-5]
        if authority[category] or (section == "products" and authority["products"]):
            continue
        entries = _entries(documents[filename], filename, section)
        if identity not in entries:
            entries[identity] = str(settings.value(key, ""))
    records = documents["records.json"]
    hidden = records.setdefault("hidden_records", {})
    if "items" in hidden:
        try:
            HiddenRecordStore._parse(hidden["items"])
        except (TypeError, ValueError, OSError) as error:
            raise SnapshotError("Invalid stored hidden-record settings.") from error
    if not authority["records"] and "items" not in hidden and settings.contains(HIDDEN_KEY):
        try:
            hidden["items"] = [asdict(item) for item in HiddenRecordStore._parse(
                json.loads(str(settings.value(HIDDEN_KEY))))]
        except (TypeError, ValueError, OSError) as error:
            raise SnapshotError("Invalid legacy hidden-record settings.") from error


def _entities(documents: dict[str, dict[str, Any]], settings: QSettings, authority: dict[str, bool]) -> None:
    registry = documents["identity_registry.json"]
    indexes = {kind: IdentityRegistry._index(registry, kind) for kind in ("products", "applications")}
    used = {entry["uuid"] for kind in ("products", "applications", "records")
            for entry in registry[kind].values()}

    def put(kind: str, source_hash: str, values: dict[str, Any], *, replace: bool = False) -> None:
        if (authority[kind] and not replace) or (not values and not replace):
            return
        alias = "path-sha256:" + source_hash
        identifier = indexes[kind].get(alias)
        if identifier is None and not values:
            return
        if identifier is None:
            identifier = str(uuid4())
            while identifier in used:
                identifier = str(uuid4())
            used.add(identifier)
            registry[kind][identifier] = {
                "uuid": identifier, "created_utc": datetime.now(timezone.utc).isoformat(),
                "source_keys": [alias],
            }
            indexes[kind][alias] = identifier
        entry = documents[kind + ".json"][kind].setdefault(identifier, {})
        if replace:
            for field in _APPLICATION_FIELDS.values():
                if field in entry and (field not in values or entry[field] != values[field]):
                    raise SnapshotError("Product-only application overrides have conflicting stored data.")
        for field, value in values.items():
            entry.setdefault(field, value)

    registered = parse_applications(settings.value(REGISTRY_KEY)) if settings.contains(REGISTRY_KEY) else []
    product_only = {RegulatoryMetadataStore._identity(item.folder_path)
                    for item in registered if item.workspace_product}
    known_apps = {RegulatoryMetadataStore._identity(item.folder_path)
                  for item in registered if not item.workspace_product}
    session = read_session(settings)
    if session is not None:
        known_apps.update(RegulatoryMetadataStore._identity(Path(entry["path"]))
                          for entry in session["local_applications"])
    product_only_authoritative = (
        authority["applications"]
        and documents["applications.json"].get("_product_only_overrides_authoritative") is True
    )

    summaries: dict[str, dict[str, Any]] = {}
    for key in settings.allKeys():
        match = _SUMMARY.fullmatch(key)
        if match:
            summaries.setdefault(match.group(1), {})[match.group(2)] = settings.value(key)

    # Explicit summary overrides precede registration defaults.
    for identity, values in summaries.items():
        product = {}
        if "display_name" in values:
            product["name"] = str(values["display_name"])
        for legacy, target in _PRODUCT_FIELDS.items():
            key = "overrides/" + legacy
            if key in values:
                product[target] = str(values[key])
        if "product_relevance" in values and not authority["products"]:
            raw = values["product_relevance"]
            if raw:
                try:
                    relevance = json.loads(str(raw))
                    if (not isinstance(relevance, dict) or set(relevance) != {"aliases", "dismissed"}
                            or any(not isinstance(relevance[key], list)
                                   or any(not isinstance(value, str) for value in relevance[key])
                                   for key in ("aliases", "dismissed"))):
                        raise ValueError("Invalid relevance settings.")
                    product["aliases"] = relevance["aliases"]
                except (TypeError, ValueError) as error:
                    raise SnapshotError("Invalid legacy product aliases.") from error
        put("products", identity, product)
        app_values = {
            target: str(values["overrides/" + legacy])
            for legacy, target in _APPLICATION_FIELDS.items() if "overrides/" + legacy in values
        }
        if identity in product_only and not product_only_authoritative:
            put("applications", identity, app_values, replace=True)
        elif identity not in product_only and not product_only_authoritative:
            if authority["applications"] and identity not in known_apps and app_values:
                raise SnapshotError("An orphaned legacy override has ambiguous restore authority.")
            if not authority["applications"] and identity not in known_apps and app_values:
                identifier = indexes["applications"].get("path-sha256:" + identity)
                existing = documents["applications.json"]["applications"].get(identifier, {})
                if any(field in existing and (field not in app_values or existing[field] != app_values[field])
                       for field in _APPLICATION_FIELDS.values()):
                    raise SnapshotError("An orphaned legacy override has ambiguous precedence.")
            put("applications", identity, app_values)
        else:
            put("applications", identity, app_values)

    if not product_only_authoritative:
        for identity in product_only - summaries.keys():
            put("applications", identity, {}, replace=True)
    documents["applications.json"]["_product_only_overrides_authoritative"] = True

    for item in registered:
        identity = RegulatoryMetadataStore._identity(item.folder_path)
        if item.workspace_product:
            values = summaries.get(identity, {})
            initial = str(values["product_id"]) if "product_id" in values else item.product_id
            alias = "path-sha256:" + identity
            existing = indexes["products"].get(alias)
            if existing is not None:
                initial = documents["products.json"]["products"].get(existing, {}).get("product_id", initial)
            put("products", identity, {
                "name": initial or item.display_name, "product_name": item.product_name,
                "product_id": initial, "type": item.product_type,
            })
        else:
            put("applications", identity, {"display_name": item.display_name})
            put("products", identity, {"product_id": item.product_id})

    if session is not None:
        registered_keys = {str(item.folder_path).casefold() for item in registered}
        for entry in session["local_applications"]:
            path = local_path(Path(entry["path"]))
            if str(path).casefold() in registered_keys:
                continue
            identity = RegulatoryMetadataStore._identity(path)
            put("products", identity, {"product_id": entry["product_id"]})
            put("applications", identity, {"display_name": entry["name"]})


def _user_config(documents: dict[str, dict[str, Any]], settings: QSettings, authoritative: bool) -> None:
    stored = documents["settings.json"].get(USER_SETTINGS_SECTION, {})
    if not isinstance(stored, dict):
        raise SnapshotError("Invalid stored user configuration.")
    stored = dict(stored)
    if not authoritative:
        for key in settings.allKeys():
            if not is_managed_key(key) or key in stored:
                continue
            try:
                stored[key] = _json_value(settings.value(key))
            except (TypeError, ValueError) as error:
                raise SnapshotError("Invalid legacy user configuration: " + key) from error
    if stored:
        documents["settings.json"][USER_SETTINGS_SECTION] = stored


def materialize_snapshot(manager: UserDataManager, settings: QSettings) -> dict[str, bytes]:
    """Return registered files with effective legacy overlays, leaving both inputs unchanged.

    The caller must guarantee a stable view of the store and QSettings for the entire call.
    Missing, corrupt, unsupported or ambiguous input raises SnapshotError.
    """
    if settings.property("urv_temporary_defaults"):
        raise SnapshotError("Temporary settings cannot be backed up as the persistent profile.")
    if settings.status() != QSettings.Status.NoError:
        raise SnapshotError("Legacy settings are unavailable.")
    root = manager.get_user_data_path()
    documents: dict[str, dict[str, Any]] = {}
    try:
        for name in FILES:
            path = root / name
            if path.is_symlink() or not path.is_file():
                raise SnapshotError("A required user-store file is missing or is a link: " + name)
            value = _read_json(path)
            if not isinstance(value, dict):
                raise SnapshotError("A required user-store file is not an object: " + name)
            documents[name] = value
        diagnostics = manager.diagnostics()
        for key in ("manifest_status", "settings_status", "notes_status", "records_status",
                    "products_status", "applications_status", "identity_status", "restore_state_status"):
            if diagnostics[key] != "ok":
                raise SnapshotError("User-store validation failed: " + key)
        authority = {category: manager.restore_authority.is_category_authoritative(category)
                     for category in ("settings", "notes", "records", "products", "applications")}
        _preferences(documents, settings, authority["settings"])
        _user_config(documents, settings, authority["settings"])
        _review(documents, settings, authority)
        _entities(documents, settings, authority)
        if settings.status() != QSettings.Status.NoError:
            raise SnapshotError("Legacy settings became unavailable while building the snapshot.")
        return {name: (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
                for name, data in documents.items()}
    except (RestoreTransactionError, OSError, TypeError, ValueError, RecursionError) as error:
        raise SnapshotError("Unable to materialize the complete user-data snapshot.") from error
