"""Infrastructure for the local user data store; existing settings remain separate."""

import json
import logging
import os
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
import tempfile
from typing import Any, Callable, Generator
from uuid import UUID, uuid4

from PySide6.QtCore import QLockFile

from file_security import local_path
from restore_authority import RestoreAuthority, default_restore_state, RESTORE_STATE_FILE
from session_manager import SessionManager
from restore_transaction import FILES, RestoreTransaction, coordination_guard


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
PREFERENCE_SECTIONS = ("navigator", "display", "search", "view", "window")
USER_SETTINGS_SECTION = "user_settings"
REVIEW_DEFAULTS = {
    "notes.json": {"products": {}, "records": {}, "sequences": {}},
    "records.json": {"statuses": {"records": {}, "sequences": {}}, "hidden_records": {}},
}
IDENTITY_FILE = "identity_registry.json"
ENTITY_DEFAULTS = {"products.json": {"products": {}}, "applications.json": {"applications": {}}}


class UserDataLocationConflict(OSError):
    """Multiple user stores require an explicit resolution."""


def _darwin_user_data_path(home: Path) -> Path:
    legacy = home / ".local" / "share" / "URV"
    current = home / "Library" / "Application Support" / "URV"
    # Never choose between two stores or silently move recovery evidence.
    def present(path: Path) -> bool:
        try:
            path.lstat()
            return True
        except FileNotFoundError:
            return False

    old_exists, new_exists = present(legacy), present(current)
    if new_exists and current.is_dir() and not current.is_symlink():
        # A worker may have created only the shared temporary directory.
        entries = list(current.iterdir())
        new_exists = bool(entries) and not (
            len(entries) == 1
            and entries[0].name == "Temporary"
            and entries[0].is_dir()
            and not entries[0].is_symlink()
        )
    if old_exists and new_exists:
        raise UserDataLocationConflict(
            "Both legacy and macOS URV user data stores exist. Resolve the conflict before starting URV."
        )
    return local_path(legacy if old_exists else current)


def _default_user_data_path() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        if not base:
            raise OSError("LOCALAPPDATA is not configured.")
        return local_path(Path(base) / "URV")
    if sys.platform == "darwin":
        return _darwin_user_data_path(Path.home())
    return local_path(Path.home() / ".local" / "share" / "URV")


class UserDataManager:
    """Manage JSON files without altering existing URV persistence."""

    def __init__(self, *, register_session: bool = False, require_existing: bool = False) -> None:
        self._path = _default_user_data_path()
        self.restore_authority = RestoreAuthority(self)
        self.session_manager = SessionManager(self)
        self.restore_transaction = RestoreTransaction(self)
        location = ("location_windows" if os.name == "nt" else
                    "location_macos" if sys.platform == "darwin" else "location_other")
        logger.info("User data location selected.", extra={"user_store_event": location})
        try:
            self._path.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            logger.warning("Unable to create user data folder (%s).", type(error).__name__,
                           extra={"user_store_event": "unavailable"})
            if register_session or require_existing:
                raise
            return
        with coordination_guard(self._path):
            self.restore_transaction.recover_under_guard()
            if require_existing:
                for name in FILES:
                    path = self._path / name
                    if path.is_symlink() or not path.is_file():
                        raise OSError("A required user-store file is missing or is a link: " + name)
            if not (self._path / "manifest.json").exists():
                manifest = {
                    "schema_version": 1,
                    "created_utc": datetime.now(timezone.utc).isoformat(),
                    "store_id": str(uuid4()),
                }
                if self._write_json("manifest.json", manifest, create_only=True):
                    logger.info("Created user data store.", extra={"user_store_event": "created"})
            if not (self._path / "settings.json").exists():
                self._write_json("settings.json", {}, create_only=True)
            for filename, initial in REVIEW_DEFAULTS.items():
                if not (self._path / filename).exists():
                    self._write_json(filename, initial, create_only=True)
            for filename, initial in ENTITY_DEFAULTS.items():
                if not (self._path / filename).exists():
                    self._write_json(filename, initial, create_only=True)
            if not (self._path / IDENTITY_FILE).exists():
                self._write_json(IDENTITY_FILE, {"products": {}, "applications": {}, "records": {}},
                                 create_only=True)
            if not (self._path / RESTORE_STATE_FILE).exists():
                self._write_json(RESTORE_STATE_FILE, default_restore_state(), create_only=True)
            if register_session:
                self.session_manager._create_session_under_guard()

    def get_user_data_path(self) -> Path:
        return self._path

    def _file_path(self, filename: str) -> Path:
        if (not isinstance(filename, str) or not filename or filename in {".", ".."}
                or "/" in filename or "\\" in filename or ":" in filename
                or PureWindowsPath(filename).name != filename
                or not filename.casefold().endswith(".json")):
            raise ValueError("A plain JSON filename is required.")
        return self._path / filename

    def _read_json(
        self, filename: str, *, object_pairs_hook: Callable[[list[tuple[str, Any]]], dict[str, Any]] | None = None,
    ) -> tuple[Any, str]:
        path = self._file_path(filename)
        try:
            with path.open("r", encoding="utf-8") as source:
                return json.load(source, object_pairs_hook=object_pairs_hook), "ok"
        except FileNotFoundError:
            logger.warning("User data file is missing.", extra={"user_store_event": "missing"})
            return None, "missing"
        except (UnicodeError, ValueError, RecursionError) as error:
            logger.warning("Unable to read user data file (%s).", type(error).__name__,
                           extra={"user_store_event": "read_error"})
            return None, "invalid"
        except OSError as error:
            logger.warning("Unable to read user data file (%s).", type(error).__name__,
                           extra={"user_store_event": "read_error"})
            return None, "unreadable"

    def load_json(self, filename: str) -> Any:
        """Return parsed JSON, or None when the file is missing or unreadable."""
        return self._read_json(filename)[0]

    def _write_json(self, filename: str, data: Any, *, create_only: bool = False) -> bool:
        path = self._file_path(filename)
        temporary_path = None
        try:
            encoded = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", prefix=".urv-data-",
                suffix=".tmp", dir=self._path, delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(encoded)
                temporary.flush()
                os.fsync(temporary.fileno())
            if create_only:
                if os.name == "nt":
                    os.rename(temporary_path, path)
                else:
                    os.link(temporary_path, path)
            else:
                os.replace(temporary_path, path)
            return True
        except FileExistsError:
            if create_only:
                return False
            logger.warning("Unable to write user data file.",
                           extra={"user_store_event": "write_error"})
            return False
        except (OSError, TypeError, ValueError, OverflowError, RecursionError) as error:
            logger.warning("Unable to write user data file (%s).", type(error).__name__,
                           extra={"user_store_event": "write_error"})
            return False
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError as error:
                    logger.warning("Unable to remove temporary user data file (%s).", type(error).__name__,
                                   extra={"user_store_event": "cleanup_error"})

    def save_json(self, filename: str, data: Any) -> bool:
        return self._write_json(filename, data)

    def read_review_data(self, filename: str) -> tuple[dict[str, Any] | None, str]:
        if filename not in REVIEW_DEFAULTS:
            raise ValueError("Unknown review data file.")
        data, status = self._read_json(filename)
        if status == "missing":
            return json.loads(json.dumps(REVIEW_DEFAULTS[filename])), status
        valid = isinstance(data, dict)
        if valid and filename == "notes.json":
            for section in ("products", "records", "sequences"):
                entries = data.get(section, {})
                if (not isinstance(entries, dict) or any(
                        not isinstance(key, str) or (value is not None and not isinstance(value, str))
                        for key, value in entries.items())):
                    valid = False
        elif valid:
            statuses = data.get("statuses", {})
            hidden = data.get("hidden_records", {})
            valid = isinstance(statuses, dict) and isinstance(hidden, dict)
            if valid:
                for section in ("records", "sequences"):
                    entries = statuses.get(section, {})
                    if (not isinstance(entries, dict) or any(
                            not isinstance(key, str) or not isinstance(value, str)
                            for key, value in entries.items())):
                        valid = False
                if "items" in hidden:
                    items = hidden["items"]
                    fields = {"application", "kind", "key", "name", "record_type", "location", "hidden_at"}
                    if (not isinstance(items, list) or any(
                            not isinstance(item, dict) or set(item) != fields
                            or any(not isinstance(value, str) for value in item.values())
                            for item in items)):
                        valid = False
        if valid:
            migration = data.get("_migration", {})
            markers = ("notes",) if filename == "notes.json" else ("statuses", "hidden_records")
            if (not isinstance(migration, dict) or any(
                    not isinstance(migration.get(key, []), list)
                    or not all(isinstance(item, str) for item in migration.get(key, []))
                    for key in markers)):
                valid = False
        if status != "ok" or not valid:
            if status == "ok":
                logger.warning("User review data has an invalid structure.",
                               extra={"user_store_event": "read_error"})
                status = "invalid"
            return None, status
        return data, "ok"

    def read_entity_data(self, filename: str) -> tuple[dict[str, Any] | None, str]:
        from identity_registry import _unique_object

        if filename not in ENTITY_DEFAULTS:
            raise ValueError("Unknown entity data file.")
        data, status = self._read_json(filename, object_pairs_hook=_unique_object)
        if status == "missing":
            return json.loads(json.dumps(ENTITY_DEFAULTS[filename])), status
        section = filename[:-5]
        fields = ({"name", "product_name", "product_id", "type", "notes", "aliases"} if section == "products"
                  else {"display_name", "display_application_id", "sponsor", "country", "indication", "status", "notes"})
        valid = isinstance(data, dict) and isinstance(data.get(section), dict)
        if valid and section == "products" and "product_order" in data:
            order = data["product_order"]
            try:
                if (not isinstance(order, list)
                        or any(not isinstance(item, str) or str(UUID(item)) != item for item in order)
                        or len(order) != len(set(order))):
                    raise ValueError
            except (TypeError, ValueError, AttributeError):
                valid = False
        if valid and section == "applications" and "_product_only_overrides_authoritative" in data:
            valid = isinstance(data["_product_only_overrides_authoritative"], bool)
        if valid:
            try:
                for key, entry in data[section].items():
                    if str(UUID(key)) != key or not isinstance(entry, dict) or set(entry) - fields:
                        raise ValueError
                    for field, value in entry.items():
                        if field == "aliases":
                            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                                raise ValueError
                        elif not isinstance(value, str) and not (field == "notes" and value is None):
                            raise ValueError
                migration = data.get("_migration", [])
                if not isinstance(migration, list) or not all(isinstance(item, str) for item in migration):
                    raise ValueError
            except (TypeError, ValueError, AttributeError):
                valid = False
        if status != "ok" or not valid:
            if status == "ok":
                logger.warning("User entity data has an invalid structure.",
                               extra={"user_store_event": "read_error"})
                status = "invalid"
            return None, status
        return data, "ok"

    @contextmanager
    def _settings_lock(self) -> Generator[None, None, None]:
        lock = QLockFile(str(self._path / ("settings.json" + ".lock")))
        if not lock.tryLock(5000):
            raise OSError("Unable to lock user settings.")
        try:
            yield
        finally:
            lock.unlock()

    def _read_settings(self) -> dict[str, Any] | None:
        data, status = self._read_json("settings.json")
        if status == "missing":
            return {}
        if status == "ok" and isinstance(data, dict):
            return data
        if status == "ok":
            logger.warning("User settings must be a JSON object.",
                           extra={"user_store_event": "read_error"})
        return None

    def load_settings(self) -> dict[str, Any]:
        data = self._read_settings()
        return data if data is not None else {}

    def save_settings(self, data: dict[str, Any]) -> bool:
        if not isinstance(data, dict):
            logger.warning("User settings must be a JSON object.",
                           extra={"user_store_event": "write_error"})
            return False
        return self.save_json("settings.json", data)

    def get_setting(self, key: str, default: Any = None) -> Any:
        return self.load_settings().get(key, default)

    def set_setting(self, key: str, value: Any) -> bool:
        data = self._read_settings()
        if data is None:
            logger.warning("User setting was not saved; existing settings are unreadable.",
                           extra={"user_store_event": "write_error"})
            return False
        data[key] = value
        return self.save_settings(data)

    def ensure_preference_sections(self) -> bool:
        data = self._read_settings()
        if data is None:
            return False
        if any(section in data and not isinstance(data[section], dict) for section in PREFERENCE_SECTIONS):
            logger.warning("A user preference section is invalid.", extra={"user_store_event": "read_error"})
            return False
        missing = [section for section in PREFERENCE_SECTIONS if section not in data]
        if not missing:
            return True
        data.update({section: {} for section in missing})
        return self.save_settings(data)

    def lookup_preference(self, section: str, key: str) -> tuple[str, Any]:
        if section not in PREFERENCE_SECTIONS:
            raise ValueError("Unknown preference section.")
        data = self._read_settings()
        if data is None:
            return "invalid", None
        values = data.get(section, {})
        if not isinstance(values, dict):
            logger.warning("A user preference section is invalid.", extra={"user_store_event": "read_error"})
            return "invalid", None
        if key not in values:
            return "missing", None
        return "ok", values[key]

    def update_preferences(
        self, changes: dict[str, dict[str, Any]], *,
        removed: dict[str, tuple[str, ...]] | None = None,
        migrated: tuple[str, ...] = (),
        unmigrated: tuple[str, ...] = (),
    ) -> bool:
        try:
            with self._settings_lock():
                return self._update_preferences_locked(changes, removed, migrated, unmigrated)
        except OSError as error:
            logger.warning("Preferences were not saved (%s).", type(error).__name__,
                           extra={"user_store_event": "write_error"})
            return False

    def _update_preferences_locked(
        self, changes: dict[str, dict[str, Any]],
        removed: dict[str, tuple[str, ...]] | None,
        migrated: tuple[str, ...],
        unmigrated: tuple[str, ...],
    ) -> bool:
        data = self._read_settings()
        if data is None:
            logger.warning("Preferences were not saved; user settings are unreadable.",
                           extra={"user_store_event": "write_error"})
            return False
        removed = removed or {}
        if any(section not in PREFERENCE_SECTIONS for section in (*changes, *removed)):
            raise ValueError("Unknown preference section.")
        if any(section in data and not isinstance(data[section], dict) for section in PREFERENCE_SECTIONS):
            logger.warning("A user preference section is invalid.", extra={"user_store_event": "write_error"})
            return False
        migration = data.get("_migration", {})
        if (not isinstance(migration, dict)
                or not isinstance(migration.get("migrated_settings", []), list)
                or not all(isinstance(item, str) for item in migration.get("migrated_settings", []))):
            logger.warning("User preference migration metadata is invalid.",
                           extra={"user_store_event": "write_error"})
            return False
        for section in PREFERENCE_SECTIONS:
            data.setdefault(section, {})
        for section, keys in removed.items():
            for key in keys:
                data[section].pop(key, None)
        for section, values in changes.items():
            data[section].update(values)
        if migrated or unmigrated:
            existing = migration.get("migrated_settings", [])
            migration["migrated_settings"] = [
                key for key in dict.fromkeys([*existing, *migrated]) if key not in unmigrated
            ]
            data["_migration"] = migration
        return self.save_settings(data)

    def read_user_setting(self, key: str) -> tuple[str, Any]:
        """Return the stored consolidated configuration value for a QSettings-style key."""
        if not isinstance(key, str) or not key:
            raise ValueError("A configuration key is required.")
        data = self._read_settings()
        if data is None:
            return "invalid", None
        values = data.get(USER_SETTINGS_SECTION)
        if values is None:
            return "missing", None
        if not isinstance(values, dict):
            logger.warning("User configuration section is invalid.",
                           extra={"user_store_event": "read_error"})
            return "invalid", None
        if key not in values:
            return "missing", None
        return "ok", values[key]

    def update_user_settings(
        self, changes: dict[str, Any], *,
        removed: tuple[str, ...] = (),
        migrated: tuple[str, ...] = (),
        unmigrated: tuple[str, ...] = (),
    ) -> bool:
        """Atomically update consolidated configuration and migration markers."""
        if not isinstance(changes, dict) or any(not isinstance(key, str) or not key for key in changes):
            raise ValueError("Configuration updates must be a mapping of keys to values.")
        try:
            with self._settings_lock():
                data = self._read_settings()
                if data is None:
                    logger.warning("Configuration was not saved; user settings are unreadable.",
                                   extra={"user_store_event": "write_error"})
                    return False
                values = data.get(USER_SETTINGS_SECTION)
                if values is None:
                    values = {}
                elif not isinstance(values, dict):
                    logger.warning("User configuration section is invalid.",
                                   extra={"user_store_event": "write_error"})
                    return False
                migration = data.get("_migration", {})
                if (not isinstance(migration, dict)
                        or not isinstance(migration.get("migrated_settings", []), list)
                        or not all(isinstance(item, str) for item in migration.get("migrated_settings", []))):
                    logger.warning("User preference migration metadata is invalid.",
                                   extra={"user_store_event": "write_error"})
                    return False
                values = dict(values)
                for key in removed:
                    values.pop(key, None)
                values.update(changes)
                data[USER_SETTINGS_SECTION] = values
                if migrated or unmigrated:
                    existing = migration.get("migrated_settings", [])
                    migration["migrated_settings"] = [
                        key for key in dict.fromkeys([*existing, *migrated]) if key not in unmigrated
                    ]
                    data["_migration"] = migration
                return self.save_settings(data)
        except OSError as error:
            logger.warning("Configuration was not saved (%s).", type(error).__name__,
                           extra={"user_store_event": "write_error"})
            return False

    def reset_user_settings(self) -> bool:
        """Remove consolidated user configuration while keeping review and entity data."""
        try:
            with self._settings_lock():
                data = self._read_settings()
                if data is None:
                    return False
                from user_config import is_managed_key
                data.pop(USER_SETTINGS_SECTION, None)
                migration = data.get("_migration")
                if isinstance(migration, dict) and isinstance(migration.get("migrated_settings"), list):
                    migration["migrated_settings"] = [
                        key for key in migration["migrated_settings"]
                        if not (isinstance(key, str) and is_managed_key(key))
                    ]
                return self.save_settings(data)
        except OSError as error:
            logger.warning("User configuration was not reset (%s).", type(error).__name__,
                           extra={"user_store_event": "write_error"})
            return False

    def diagnostics(self) -> dict[str, Any]:
        """Report store health and the number of distinct migrated preference keys."""
        from identity_registry import identity_diagnostics

        manifest, manifest_status = self._read_json("manifest.json")
        version = manifest.get("schema_version") if isinstance(manifest, dict) else None
        if type(version) is not int:
            version = None
        if manifest_status == "ok":
            try:
                if not isinstance(manifest, dict) or version is None:
                    raise ValueError("Invalid manifest.")
                UUID(manifest["store_id"])
                created = datetime.fromisoformat(manifest["created_utc"])
                if created.utcoffset() is None or created.utcoffset().total_seconds() != 0:
                    raise ValueError("Invalid creation timestamp.")
                if version != 1:
                    manifest_status = "unsupported"
            except (KeyError, TypeError, ValueError, AttributeError):
                manifest_status = "invalid"
        settings, settings_status = self._read_json("settings.json")
        count = 0
        if settings_status == "ok":
            if not isinstance(settings, dict):
                settings_status = "invalid"
            else:
                migration = settings.get("_migration", {})
                migrated = migration.get("migrated_settings", []) if isinstance(migration, dict) else None
                if (not isinstance(migrated, list) or not all(isinstance(item, str) for item in migrated)
                        or any(section in settings and not isinstance(settings[section], dict)
                               for section in PREFERENCE_SECTIONS)
                        or (USER_SETTINGS_SECTION in settings
                            and not isinstance(settings[USER_SETTINGS_SECTION], dict))):
                    settings_status = "invalid"
                else:
                    count = len(set(migrated))
        notes, notes_status = self.read_review_data("notes.json")
        records, records_status = self.read_review_data("records.json")
        note_count = len(set(notes.get("_migration", {}).get("notes", []))) if notes is not None else 0
        record_count = len(set(records.get("_migration", {}).get("statuses", []))) if records is not None else 0
        hidden_count = len(set(records.get("_migration", {}).get("hidden_records", []))) if records is not None else 0
        products, products_status = self.read_entity_data("products.json")
        applications, applications_status = self.read_entity_data("applications.json")
        restore_state = self.restore_authority.get_restore_state()
        return {
            "schema_version": version,
            "manifest_status": manifest_status,
            "settings_status": settings_status,
            "migrated_settings": count,
            "notes_status": notes_status,
            "records_status": records_status,
            "migrated_notes": note_count,
            "migrated_records": record_count,
            "migrated_hidden_records": hidden_count,
            "products_status": products_status,
            "applications_status": applications_status,
            "migrated_products": len(set(products.get("_migration", []))) if products is not None else 0,
            "migrated_applications": len(set(applications.get("_migration", []))) if applications is not None else 0,
            "restore_state_status": self.restore_authority.status(),
            **restore_state,
            **identity_diagnostics(self),
            "session_manager": self.session_manager.diagnostics(),
            "restore_transaction": self.restore_transaction.diagnostics(),
        }
