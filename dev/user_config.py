"""Store-backed bridge for remaining user configuration settings.

A QSettings object can carry the active UserDataManager as an in-memory
property. When present, managed QSettings keys are read from the user store
first and written to both the store and QSettings. Without the property (for
example old INI profiles and isolated tests), behavior stays legacy-only.
"""

import logging
import re
from typing import Any, Callable

from PySide6.QtCore import QSettings

from user_data_manager import UserDataManager

USER_DATA_MANAGER_PROPERTY = "urv_user_data_manager"
logger = logging.getLogger(__name__)

_EXACT_KEYS = frozenset({
    "workspace/applications",
    "workspace/session",
    "library/root_folders",
    "library/auto_search_common_folders",
    "record_links/project_folder",
    "license/tier",
    "dms_connections/profiles",
    "leafy/enabled",
    "leafy/frequency",
    "display/ectd",
    "display/folders",
    "display/estar",
    "display/non_ectd",
    "display/submissions_planning",
    "display/show_ectd_technical_files",
    "display/correspondence",
})
_PREFIXES = (
    "non_ectd_folders/",
    "dms_sources/",
    "features/",
)
_LEGACY_FOLDER = re.compile(r"^correspondence(?:_content)?/applications/[0-9a-f]{64}/(?:folder|enabled)$")


def is_managed_key(key: str) -> bool:
    if not isinstance(key, str) or not key:
        return False
    if key in _EXACT_KEYS:
        return True
    if key.startswith(_PREFIXES):
        return True
    if _LEGACY_FOLDER.fullmatch(key) is not None:
        return True
    return key.startswith("application_summary/") and key.endswith("/product_relevance")


def _json_value(value: Any) -> Any:
    """Return a JSON-safe copy, or raise ValueError for unsupported types."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    raise ValueError("Unsupported user configuration value type: {}".format(type(value).__name__))


def attach_user_data_manager(settings: QSettings, manager: UserDataManager | None) -> None:
    if manager is None or settings.property("urv_temporary_defaults"):
        return
    try:
        if manager.diagnostics()["manifest_status"] != "ok":
            return
    except OSError:
        return
    settings.setProperty(USER_DATA_MANAGER_PROPERTY, manager)


def get_bridge(settings: QSettings) -> "UserConfigBridge | None":
    if settings.property("urv_temporary_defaults"):
        return None
    manager = settings.property(USER_DATA_MANAGER_PROPERTY)
    if not isinstance(manager, UserDataManager):
        return None
    return UserConfigBridge(settings, manager)


class UserConfigBridge:
    """Store-first configuration with QSettings fallback, migration and dual writes."""

    def __init__(self, settings: QSettings, manager: UserDataManager) -> None:
        self.settings = settings
        self.manager = manager

    def _authoritative(self) -> bool:
        return self.manager.restore_authority.is_category_authoritative("settings")

    def _check(self, key: str) -> None:
        if not is_managed_key(key):
            raise ValueError("Unsupported user configuration key: " + str(key))

    def contains(self, key: str) -> bool:
        self._check(key)
        status, _ = self.manager.read_user_setting(key)
        if status == "ok":
            return True
        if status in ("invalid", "unreadable") and not self._authoritative():
            return self.settings.contains(key)
        if status == "missing" and not self._authoritative():
            return self.settings.contains(key)
        return False

    def value(self, key: str, default: Any = None, validator: Callable[[Any], Any] | None = None) -> Any:
        self._check(key)
        authoritative = self._authoritative()
        status, stored = self.manager.read_user_setting(key)
        if status == "ok":
            try:
                if validator is not None:
                    validator(stored)
                return stored
            except (TypeError, ValueError, KeyError):
                logger.warning("Invalid stored user configuration value.", extra={"user_config_event": "invalid"})
                if authoritative:
                    raise ValueError("Invalid saved user configuration: " + key)
                if self.settings.contains(key):
                    legacy = self.settings.value(key, default)
                    if validator is not None:
                        validator(legacy)
                    return legacy
                return default
        if status in ("invalid", "unreadable"):
            logger.warning("User configuration is unavailable.", extra={"user_config_event": "unavailable"})
            if authoritative:
                raise ValueError("User configuration store is unavailable: " + key)
            return self.settings.value(key, default) if self.settings.contains(key) else default
        if not authoritative and self.settings.contains(key):
            legacy = self.settings.value(key, default)
            if validator is not None:
                try:
                    validator(legacy)
                except (TypeError, ValueError, KeyError):
                    return legacy
            try:
                self.manager.update_user_settings({key: _json_value(legacy)}, migrated=(key,))
            except (TypeError, ValueError):
                logger.warning("User configuration value was not migrated.", extra={"user_config_event": "migration_error"})
            return legacy
        return self.settings.value(key, default) if not authoritative and self.settings.contains(key) else default

    def set_values(self, values: dict[str, Any]) -> bool:
        for key in values:
            self._check(key)
        encoded = {key: _json_value(value) for key, value in values.items()}
        authoritative = self._authoritative()
        previous_store: dict[str, tuple[str, Any]] = {}
        for key in encoded:
            previous_store[key] = self.manager.read_user_setting(key)
        saved_store = self.manager.update_user_settings(encoded)
        if authoritative and not saved_store:
            raise OSError("Unable to save authoritative user configuration.")
        previous_settings = {
            key: (self.settings.contains(key), self.settings.value(key)) for key in encoded
        }
        for key, value in values.items():
            self.settings.setValue(key, value)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            for key, (existed, value) in previous_settings.items():
                if existed:
                    self.settings.setValue(key, value)
                else:
                    self.settings.remove(key)
            self.settings.sync()
            if saved_store:
                changes = {}
                removed = []
                for key, (status, value) in previous_store.items():
                    if status == "ok":
                        changes[key] = value
                    else:
                        removed.append(key)
                self.manager.update_user_settings(changes, removed=tuple(removed))
            raise OSError("Unable to save user configuration.")
        return True

    def remove(self, key: str) -> None:
        self._check(key)
        authoritative = self._authoritative()
        status, previous_store = self.manager.read_user_setting(key)
        existed = self.settings.contains(key)
        previous = self.settings.value(key) if existed else None
        removed_store = self.manager.update_user_settings({}, removed=(key,))
        if authoritative and not removed_store:
            raise OSError("Unable to save authoritative user configuration.")
        self.settings.remove(key)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            if existed:
                self.settings.setValue(key, previous)
            self.settings.sync()
            if removed_store and status == "ok":
                self.manager.update_user_settings({key: previous_store})
            raise OSError("Unable to save user configuration.")

    def items(self, prefix: str) -> dict[str, Any]:
        """Return stored and legacy values for managed keys with this prefix."""
        if not isinstance(prefix, str):
            raise ValueError("A configuration prefix is required.")
        result: dict[str, Any] = {}
        authoritative = self._authoritative()
        if not authoritative:
            for key in self.settings.allKeys():
                if key.startswith(prefix) and is_managed_key(key):
                    result[key] = self.settings.value(key)
        data = self.manager.load_settings()
        values = data.get("user_settings", {})
        if isinstance(values, dict):
            for key, value in values.items():
                if isinstance(key, str) and key.startswith(prefix) and is_managed_key(key):
                    result[key] = value
        return result
