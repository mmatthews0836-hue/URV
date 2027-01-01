"""Compatibility bridge for the Phase 2 layout and preference settings."""

import base64
import binascii
import json
import logging
from typing import Any, Callable

from PySide6.QtCore import QByteArray, QSettings

from skins import SKINS
from user_data_manager import UserDataManager


logger = logging.getLogger(__name__)
UI_ZOOM_LEVELS = (90, 100, 110, 125, 150, 175, 200)
SEARCH_SCOPES = ("Current Document", "Current Sequence", "Current Application", "All Loaded Applications")
NAVIGATOR_HEADERS = {
    "date": "Date",
    "sn": "SN",
    "title": "Title",
    "application_id": "Application ID",
    "region": "Region",
}
PREFERENCE_KEYS = {
    "navigator/columns": ("navigator", "columns", "columns"),
    "display/panel_expanded": ("display", "panel_expanded", "boolean"),
    "display/skin": ("display", "skin", "skin"),
    "search/scope": ("search", "scope", "scope"),
    "display/ui_zoom": ("view", "ui_zoom", "zoom"),
    "window/geometry": ("window", "geometry", "bytes"),
    "window/state": ("window", "state", "bytes"),
    "window/state_version": ("window", "state_version", "version"),
    "window/document_viewer_state": ("window", "document_viewer_state", "bytes"),
    "viewer/bookmarks_width": ("window", "bookmarks_width", "width"),
}


def parse_navigator_columns(
    raw: object, fields: set[str], maximum_width: int,
) -> tuple[list[str], list[str], dict[str, int]]:
    data = json.loads(str(raw))
    if not isinstance(data, dict):
        raise ValueError("Column settings must be an object.")
    order, hidden, widths = data.get("order"), data.get("hidden"), data.get("widths")
    if (not isinstance(order, list) or not all(isinstance(item, str) for item in order)
            or not order or len(order) != len(set(order)) or not set(order) <= fields
            or not isinstance(hidden, list) or not all(isinstance(item, str) for item in hidden)
            or len(hidden) != len(set(hidden)) or not set(hidden) < set(order)
            or not isinstance(widths, dict) or set(widths) != set(order)
            or any(type(value) is not int or not 1 <= value <= maximum_width
                   for value in widths.values())):
        raise ValueError("Column settings are invalid.")
    return order, hidden, widths


def _encode(kind: str, value: Any) -> Any:
    if kind == "columns":
        data = json.loads(value) if isinstance(value, str) else value
        if not isinstance(data, dict):
            raise ValueError("Invalid column settings.")
        return data
    if kind == "bytes":
        if not isinstance(value, (QByteArray, bytes)):
            raise ValueError("Invalid window state.")
        return base64.b64encode(bytes(value)).decode("ascii")
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, (str, int)) and str(value).casefold() in {"true", "false", "1", "0"}:
            return str(value).casefold() in {"true", "1"}
        raise ValueError("Invalid boolean preference.")
    if kind == "scope":
        if not isinstance(value, str) or value not in SEARCH_SCOPES:
            raise ValueError("Invalid search scope.")
        return value
    if kind == "skin":
        if not isinstance(value, str) or value not in {skin.key for skin in SKINS}:
            raise ValueError("Invalid display skin.")
        return value
    if kind in {"zoom", "version", "width"}:
        if isinstance(value, bool):
            raise ValueError("Invalid numeric preference.")
        text = str(value).strip()
        number = int(text)
        if ((kind == "zoom" and text not in {str(level) for level in UI_ZOOM_LEVELS})
                or (kind == "width" and number <= 0)):
            raise ValueError("Invalid numeric preference.")
        return number
    raise ValueError("Unknown preference type.")


def _decode(kind: str, value: Any) -> Any:
    if kind == "bytes":
        if not isinstance(value, str):
            raise ValueError("Invalid encoded window state.")
        return QByteArray(base64.b64decode(value, validate=True))
    if kind == "columns":
        return json.dumps(_encode(kind, value))
    if kind == "boolean" and not isinstance(value, bool):
        raise ValueError("Invalid stored boolean preference.")
    if kind == "skin":
        if not isinstance(value, str):
            raise ValueError("Invalid stored display skin.")
        return value
    if kind in {"zoom", "version", "width"} and type(value) is not int:
        raise ValueError("Invalid stored numeric preference.")
    return _encode(kind, value)


class PreferenceSettings:
    def __init__(self, settings: QSettings, manager: UserDataManager | None) -> None:
        self.settings = settings
        self.authority = manager.restore_authority if manager is not None else None
        if manager is not None:
            if manager.diagnostics()["manifest_status"] != "ok":
                logger.warning("User data manifest is unavailable or unsupported; using existing settings.",
                               extra={"preference_event": "authority_manifest" if self.is_authoritative()
                                      else "manifest"})
                manager = None
            else:
                manager.ensure_preference_sections()
        self.manager = manager

    def is_authoritative(self) -> bool:
        return self.authority is not None and self.authority.is_category_authoritative("settings")

    def reset(self) -> bool:
        if self.manager is None:
            return True
        removed: dict[str, tuple[str, ...]] = {}
        for section, name, _ in PREFERENCE_KEYS.values():
            removed[section] = (*removed.get(section, ()), name)
        if not self.manager.update_preferences({}, removed=removed, unmigrated=tuple(PREFERENCE_KEYS)):
            return False
        return self.manager.reset_user_settings()

    def value(
        self, key: str, default: Any = None,
        validator: Callable[[Any], Any] | None = None,
    ) -> Any:
        section, name, kind = PREFERENCE_KEYS[key]
        if self.manager is not None:
            status, stored = self.manager.lookup_preference(section, name)
            if status == "ok":
                try:
                    value = _decode(kind, stored)
                    if validator is not None:
                        validator(value)
                    return value
                except (ValueError, TypeError, binascii.Error, RecursionError):
                    logger.warning("Invalid stored preference.",
                                   extra={"preference_event": "authority_invalid" if self.is_authoritative()
                                          else "invalid"})
                    if self.is_authoritative():
                        return default
                    return self.settings.value(key, default)
            if status == "missing" and not self.is_authoritative() and self.settings.contains(key):
                value = self.settings.value(key, default)
                try:
                    encoded = _encode(kind, value)
                    if validator is not None:
                        validator(value)
                except (ValueError, TypeError, RecursionError):
                    return value
                self.manager.update_preferences({section: {name: encoded}}, migrated=(key,))
                return value
        if self.is_authoritative():
            return default
        return self.settings.value(key, default)

    def window_state(self) -> tuple[Any, Any, str]:
        if self.manager is None:
            if self.is_authoritative():
                return None, 0, "store"
            return self.settings.value("window/state"), self.settings.value("window/state_version", 0), "legacy"
        state_status, stored_state = self.manager.lookup_preference("window", "state")
        version_status, stored_version = self.manager.lookup_preference("window", "state_version")
        if state_status == version_status == "ok":
            try:
                return _decode("bytes", stored_state), _decode("version", stored_version), "store"
            except (ValueError, TypeError, binascii.Error):
                pass
        if self.is_authoritative():
            if state_status != "missing" or version_status != "missing":
                logger.warning("Invalid or incomplete authoritative window state.",
                               extra={"preference_event": "authority_invalid"})
            return None, 0, "store"
        state = self.settings.value("window/state")
        version = self.settings.value("window/state_version", 0)
        if state_status == version_status == "missing":
            changes: dict[str, Any] = {}
            migrated = []
            try:
                if self.settings.contains("window/state"):
                    changes["state"] = _encode("bytes", state)
                    changes["state_version"] = _encode("version", version)
                    migrated.append("window/state")
                    if self.settings.contains("window/state_version"):
                        migrated.append("window/state_version")
                if changes:
                    self.manager.update_preferences({"window": changes}, migrated=tuple(migrated))
            except (ValueError, TypeError):
                logger.warning("Invalid legacy window state; it was not migrated.",
                               extra={"preference_event": "invalid"})
            return state, version, "legacy"
        logger.warning("Invalid or incomplete saved window state; using existing settings.",
                       extra={"preference_event": "invalid"})
        return state, version, "fallback"

    def set_values(
        self, values: dict[str, Any], *, rollback_on_failure: bool = False, write_store: bool = True,
    ) -> bool:
        if self.is_authoritative() and (self.manager is None or not write_store):
            logger.error("Unable to write authoritative user preferences.",
                         extra={"preference_event": "authority_write"})
            return False
        old_qsettings = {
            key: (self.settings.contains(key), self.settings.value(key))
            for key in values
        } if rollback_on_failure else {}
        previous: dict[str, tuple[str, Any]] = {}
        saved_store = False
        if self.manager is not None and write_store:
            changes: dict[str, dict[str, Any]] = {}
            try:
                for key, value in values.items():
                    section, name, kind = PREFERENCE_KEYS[key]
                    if rollback_on_failure:
                        previous[key] = self.manager.lookup_preference(section, name)
                    changes.setdefault(section, {})[name] = _encode(kind, value)
                saved_store = self.manager.update_preferences(changes)
            except (ValueError, TypeError, RecursionError):
                logger.warning("Unable to encode user preferences; using existing settings.",
                               extra={"preference_event": "write_error"})
        if self.is_authoritative() and not saved_store:
            logger.error("Unable to write authoritative user preferences.",
                         extra={"preference_event": "authority_write"})
            return False
        for key, value in values.items():
            self.settings.setValue(key, value)
        self.settings.sync()
        if self.settings.status() == QSettings.Status.NoError:
            return True
        if rollback_on_failure:
            for key, (existed, value) in old_qsettings.items():
                if existed:
                    self.settings.setValue(key, value)
                else:
                    self.settings.remove(key)
            self.settings.sync()
            if saved_store and self.manager is not None:
                changes = {}
                removed: dict[str, tuple[str, ...]] = {}
                for key, (status, value) in previous.items():
                    section, name, _ = PREFERENCE_KEYS[key]
                    if status == "ok":
                        changes.setdefault(section, {})[name] = value
                    elif status == "missing":
                        removed[section] = (*removed.get(section, ()), name)
                self.manager.update_preferences(changes, removed=removed)
        return False
