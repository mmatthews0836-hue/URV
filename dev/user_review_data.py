"""Compatibility bridge for path-keyed notes, statuses, and hidden records."""

from contextlib import contextmanager, nullcontext
from copy import deepcopy
import json
import logging
import re
from typing import Any, Callable, Generator

from PySide6.QtCore import QLockFile, QSettings

from user_data_manager import UserDataManager


logger = logging.getLogger(__name__)
_PRODUCT = re.compile(r"^correspondence/products/([0-9a-f]{64})/user_notes$")
_EVENT = re.compile(
    r"^correspondence/applications/([0-9a-f]{64})/events/([0-9a-f]{64})/(user_notes|status)$"
)
_SEQUENCE = re.compile(
    r"^correspondence/applications/([0-9a-f]{64})/sequences/([^/]+)/(user_notes|status)$"
)


def _location(key: str) -> tuple[str, str, str] | None:
    product = _PRODUCT.fullmatch(key)
    if product:
        return "notes.json", "products", product.group(1)
    for pattern, section in ((_EVENT, "records"), (_SEQUENCE, "sequences")):
        match = pattern.fullmatch(key)
        if match:
            filename = "notes.json" if match.group(3) == "user_notes" else "records.json"
            return filename, section, match.group(1) + "/" + match.group(2)
    return None


def _entries(data: dict[str, Any], filename: str, section: str) -> dict[str, Any]:
    if filename == "notes.json":
        return data.setdefault(section, {})
    return data.setdefault("statuses", {}).setdefault(section, {})


class ReviewDataBridge:
    def __init__(self, settings: QSettings, manager: UserDataManager | None, *, migrate: bool = True) -> None:
        self.settings = settings
        self.authority = manager.restore_authority if manager is not None else None
        if manager is not None and manager.diagnostics()["manifest_status"] != "ok":
            logger.warning("User data manifest is unavailable or unsupported; using existing settings.",
                           extra={"review_event": "authority_manifest"
                                  if self.is_authoritative("notes") or self.is_authoritative("records")
                                  else "manifest"})
            manager = None
        self.manager = manager
        self._cache: dict[str, tuple[object, dict[str, Any] | None, str]] = {}
        if manager is not None and migrate:
            self.migrate_legacy()

    def is_authoritative(self, category: str) -> bool:
        return self.authority is not None and self.authority.is_category_authoritative(category)

    @contextmanager
    def _lock(self, filename: str) -> Generator[None, None, None]:
        if self.manager is None:
            yield
            return
        lock = QLockFile(str(self.manager.get_user_data_path() / (filename + ".lock")))
        if not lock.tryLock(5000):
            logger.error("Unable to lock user review data.", extra={"review_event": "write_error"})
            raise OSError("Unable to lock local review data.")
        try:
            yield
        finally:
            lock.unlock()

    def _load(self, filename: str) -> tuple[dict[str, Any] | None, str]:
        if self.manager is None:
            return None, "disabled"
        path = self.manager.get_user_data_path() / filename
        try:
            stat = path.stat()
            signature = (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            signature = None
        except OSError as error:
            logger.warning("Unable to inspect user review data (%s).", type(error).__name__,
                           extra={"review_event": "read_error"})
            return None, "unreadable"
        cached = self._cache.get(filename)
        if cached is not None and cached[0] == signature:
            return cached[1], cached[2]
        data, status = self.manager.read_review_data(filename)
        self._cache[filename] = (signature, data, status)
        return data, status

    def _migrate(self, filename: str, changes: dict[str, dict[str, Any]]) -> None:
        category = "notes" if filename == "notes.json" else "records"
        if self.manager is None or not changes or self.is_authoritative(category):
            return
        try:
            with self._lock(filename):
                data, _ = self.manager.read_review_data(filename)
                if data is None:
                    return
                markers = []
                for section, values in changes.items():
                    entries = _entries(data, filename, section)
                    for key, value in values.items():
                        if key not in entries:
                            entries[key] = value
                            markers.append(section + ":" + key)
                if markers:
                    marker_key = "notes" if filename == "notes.json" else "statuses"
                    migration = data.setdefault("_migration", {})
                    migration[marker_key] = list(dict.fromkeys([*migration.get(marker_key, []), *markers]))
                    if not self.manager.save_json(filename, data):
                        logger.warning("Unable to migrate user review data.", extra={"review_event": "write_error"})
                    self._cache.pop(filename, None)
        except OSError as error:
            logger.warning("Unable to migrate user review data (%s).", type(error).__name__,
                           extra={"review_event": "write_error"})

    def migrate_legacy(self) -> None:
        batches: dict[str, dict[str, dict[str, Any]]] = {"notes.json": {}, "records.json": {}}
        for key in self.settings.allKeys():
            location = _location(key)
            if location is None:
                continue
            filename, section, identity = location
            if (self.is_authoritative("notes" if filename == "notes.json" else "records")
                    or (section == "products" and self.is_authoritative("products"))):
                continue
            batches[filename].setdefault(section, {})[identity] = str(self.settings.value(key, ""))
        for filename, changes in batches.items():
            self._migrate(filename, changes)

    def read(self, key: str) -> tuple[bool, str]:
        location = _location(key)
        if location is None:
            raise ValueError("Unsupported review data key.")
        filename, section, identity = location
        data, _ = self._load(filename)
        if data is not None:
            entries = _entries(data, filename, section)
            if identity in entries:
                value = entries[identity]
                return (value is not None, value if value is not None else "")
        if (not self.is_authoritative("notes" if filename == "notes.json" else "records")
                and not (section == "products" and self.is_authoritative("products"))
                and self.settings.contains(key)):
            value = str(self.settings.value(key, ""))
            self._migrate(filename, {section: {identity: value}})
            return True, value
        return False, ""

    def product_note(self, key: str, *, allow_legacy: bool = True) -> tuple[bool, str | None]:
        location = _location(key)
        if location is None or location[:2] != ("notes.json", "products"):
            raise ValueError("Unsupported product note key.")
        data, _ = self._load("notes.json")
        if data is not None and location[2] in data.get("products", {}):
            return True, data["products"][location[2]]
        if (allow_legacy and not self.is_authoritative("notes")
                and not self.is_authoritative("products") and self.settings.contains(key)):
            return True, str(self.settings.value(key, ""))
        return False, None

    def notes_snapshot(self, application_hash: str, events: dict[str, str], sequences: dict[str, str]) -> None:
        data, _ = self._load("notes.json")
        if data is None:
            return
        prefix = application_hash + "/"
        for section, target in (("records", events), ("sequences", sequences)):
            for identity, value in _entries(data, "notes.json", section).items():
                if identity.startswith(prefix):
                    key = identity[len(prefix):]
                    if value is None:
                        target.pop(key, None)
                    else:
                        target[key] = value

    def hidden_items(self) -> tuple[bool, Any]:
        data, _ = self._load("records.json")
        if data is None:
            return (True, []) if self.is_authoritative("records") else (False, None)
        hidden = data.get("hidden_records", {})
        if "items" not in hidden and self.is_authoritative("records"):
            return True, []
        return ("items" in hidden, hidden.get("items"))

    def migrate_hidden(self, items: list[dict[str, str]]) -> None:
        if self.manager is None or self.is_authoritative("records"):
            return
        try:
            with self._lock("records.json"):
                data, _ = self.manager.read_review_data("records.json")
                if data is None:
                    return
                hidden = data.setdefault("hidden_records", {})
                if "items" in hidden:
                    return
                hidden["items"] = items
                migration = data.setdefault("_migration", {})
                markers = [
                    json.dumps([item["application"].casefold(), item["kind"], item["key"]], ensure_ascii=True)
                    for item in items
                ]
                migration["hidden_records"] = list(dict.fromkeys([
                    *migration.get("hidden_records", []), *markers,
                ]))
                if not self.manager.save_json("records.json", data):
                    logger.warning("Unable to migrate hidden records.", extra={"review_event": "write_error"})
                self._cache.pop("records.json", None)
        except OSError as error:
            logger.warning("Unable to migrate hidden records (%s).", type(error).__name__,
                           extra={"review_event": "write_error"})

    @contextmanager
    def write(self, key: str, value: str | None) -> Generator[None, None, None]:
        location = _location(key)
        if location is None:
            raise ValueError("Unsupported review data key.")
        filename, section, identity = location
        def mutate(data: dict[str, Any]) -> None:
            _entries(data, filename, section)[identity] = value

        with self._write_file(filename, mutate):
            yield

    @contextmanager
    def write_hidden(self, items: list[dict[str, str]], expected: list[dict[str, str]],
                     *, invalid_stored: bool = False) -> Generator[None, None, None]:
        if invalid_stored:
            if self.is_authoritative("records"):
                raise OSError("Unable to write invalid authoritative hidden records.")
            with nullcontext():
                yield
            return
        def mutate(data: dict[str, Any]) -> None:
            hidden = data.setdefault("hidden_records", {})
            if "items" in hidden and hidden["items"] != expected:
                raise OSError("Hidden records changed in another session; reopen before saving.")
            hidden["items"] = items

        with self._write_file("records.json", mutate):
            yield

    @contextmanager
    def _write_file(self, filename: str, mutate: Callable[[dict[str, Any]], None]) -> Generator[None, None, None]:
        authoritative = self.is_authoritative("notes" if filename == "notes.json" else "records")
        if self.manager is None:
            if authoritative:
                raise OSError("Authoritative review data is unavailable.")
            yield
            return
        with self._lock(filename):
            data, status = self.manager.read_review_data(filename)
            if data is None:
                if status == "unreadable" or authoritative:
                    raise OSError("Unable to read local review data before saving.")
                yield
                return
            original = deepcopy(data)
            mutate(data)
            if not self.manager.save_json(filename, data):
                raise OSError("Unable to save local review data.")
            self._cache.pop(filename, None)
            try:
                yield
            except Exception:
                if not self.manager.save_json(filename, original):
                    logger.critical("Unable to restore user review data after a settings failure.",
                                    extra={"review_event": "write_error"})
                    raise OSError("Unable to restore local review data after a settings failure.")
                self._cache.pop(filename, None)
                raise

    def legacy_is_preserved(self) -> bool:
        if self.manager is None:
            return False
        documents = {}
        for filename in ("notes.json", "records.json"):
            data, status = self.manager.read_review_data(filename)
            if data is None or status != "ok":
                return False
            documents[filename] = data
        for key in self.settings.allKeys():
            location = _location(key)
            if location is not None:
                filename, section, identity = location
                if identity not in _entries(documents[filename], filename, section):
                    return False
        if self.settings.contains("hidden_records/items"):
            if "items" not in documents["records.json"].get("hidden_records", {}):
                return False
        return True

    def has_legacy_review_data(self) -> bool:
        return (self.settings.contains("hidden_records/items")
                or any(_location(key) is not None for key in self.settings.allKeys()))
