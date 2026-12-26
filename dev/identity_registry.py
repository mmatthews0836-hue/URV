"""Persistent UUIDs and explicit source-key aliases, independent of application matching."""

from contextlib import contextmanager
from datetime import datetime, timezone
import logging
from typing import Any, Generator, Literal
from uuid import UUID, uuid4

from PySide6.QtCore import QLockFile

from user_data_manager import IDENTITY_FILE, UserDataManager


IdentityKind = Literal["products", "applications", "records"]
KINDS: tuple[IdentityKind, ...] = ("products", "applications", "records")
logger = logging.getLogger(__name__)


class IdentityRegistryError(Exception):
    """The registry cannot be read or safely updated."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member.")
        result[key] = value
    return result


def _inspect(manager: UserDataManager) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    data, status = manager._read_json(IDENTITY_FILE, object_pairs_hook=_unique_object)
    result: dict[str, Any] = {
        "identity_status": status,
        "product_uuid_count": None,
        "application_uuid_count": None,
        "record_uuid_count": None,
        "duplicate_identity_checks": {"duplicate_uuids": None, "duplicate_source_keys": None},
    }
    if status != "ok":
        return None, result
    try:
        if not isinstance(data, dict):
            raise ValueError("Registry must be an object.")
        seen_uuids: set[str] = set()
        duplicate_uuids = 0
        duplicate_keys = 0
        counts = {}
        for kind in KINDS:
            entries = data.get(kind)
            if not isinstance(entries, dict):
                raise ValueError("Registry section must be an object.")
            aliases: set[str] = set()
            section_uuids: set[str] = set()
            for entry_key, entry in entries.items():
                if not isinstance(entry_key, str) or not entry_key or not isinstance(entry, dict):
                    raise ValueError("Invalid registry entry.")
                identifier = entry["uuid"]
                if not isinstance(identifier, str) or str(UUID(identifier)) != identifier:
                    raise ValueError("Invalid UUID.")
                created = datetime.fromisoformat(entry["created_utc"])
                if created.utcoffset() is None or created.utcoffset().total_seconds() != 0:
                    raise ValueError("Invalid timestamp.")
                keys = entry["source_keys"]
                if not isinstance(keys, list) or not keys or any(
                        not isinstance(key, str) or not key for key in keys):
                    raise ValueError("Invalid source keys.")
                duplicate_uuids += int(identifier in seen_uuids)
                seen_uuids.add(identifier)
                section_uuids.add(identifier)
                for key in keys:
                    duplicate_keys += int(key in aliases)
                    aliases.add(key)
            counts[kind] = len(section_uuids)
        result.update(
            identity_status="duplicate" if duplicate_uuids or duplicate_keys else "ok",
            product_uuid_count=counts["products"],
            application_uuid_count=counts["applications"],
            record_uuid_count=counts["records"],
            duplicate_identity_checks={
                "duplicate_uuids": duplicate_uuids,
                "duplicate_source_keys": duplicate_keys,
            },
        )
        return data, result
    except (KeyError, TypeError, ValueError, OverflowError):
        logger.warning("Identity registry has an invalid structure.",
                       extra={"identity_event": "invalid"})
        result["identity_status"] = "invalid"
        return None, result


def identity_diagnostics(manager: UserDataManager) -> dict[str, Any]:
    return _inspect(manager)[1]


def _check_key(source_key: str) -> None:
    if not isinstance(source_key, str) or not source_key or not source_key.strip():
        raise ValueError("A nonempty source key is required.")


class IdentityRegistry:
    def __init__(self, manager: UserDataManager) -> None:
        if manager.diagnostics()["manifest_status"] != "ok":
            raise IdentityRegistryError("The user data manifest is unavailable or unsupported.")
        self.manager = manager

    @contextmanager
    def _lock(self) -> Generator[None, None, None]:
        lock = QLockFile(str(self.manager.get_user_data_path() / (IDENTITY_FILE + ".lock")))
        if not lock.tryLock(5000):
            raise IdentityRegistryError("Unable to lock the identity registry.")
        try:
            yield
        finally:
            lock.unlock()

    def _read(self) -> dict[str, Any]:
        data, diagnostics = _inspect(self.manager)
        if data is None or diagnostics["identity_status"] != "ok":
            raise IdentityRegistryError("The identity registry is unavailable, invalid, or contains duplicates.")
        return data

    @staticmethod
    def _index(data: dict[str, Any], kind: IdentityKind) -> dict[str, str]:
        return {
            key: entry["uuid"]
            for entry in data[kind].values()
            for key in entry["source_keys"]
        }

    def _lookup(self, kind: IdentityKind, source_key: str) -> str | None:
        _check_key(source_key)
        return self._index(self._read(), kind).get(source_key)

    def lookup_product_id(self, source_key: str) -> str | None:
        return self._lookup("products", source_key)

    def lookup_application_id(self, source_key: str) -> str | None:
        return self._lookup("applications", source_key)

    def lookup_record_id(self, source_key: str) -> str | None:
        return self._lookup("records", source_key)

    def record_identity_index(self) -> dict[str, str]:
        return self._index(self._read(), "records")

    def get_or_create_product_id(self, source_key: str) -> str:
        return self.ensure_identities({"products": [source_key]})["products"][source_key]

    def get_or_create_application_id(self, source_key: str) -> str:
        return self.ensure_identities({"applications": [source_key]})["applications"][source_key]

    def get_or_create_record_id(self, source_key: str) -> str:
        return self.ensure_identities({"records": [source_key]})["records"][source_key]

    def ensure_identities(self, source_keys: dict[IdentityKind, list[str]]) -> dict[IdentityKind, dict[str, str]]:
        if any(kind not in KINDS for kind in source_keys):
            raise ValueError("Unknown identity type.")
        for keys in source_keys.values():
            for key in keys:
                _check_key(key)

        def find(data: dict[str, Any]) -> dict[IdentityKind, dict[str, str]]:
            return {kind: self._index(data, kind) for kind in source_keys}

        indexes = find(self._read())
        if all(key in indexes[kind] for kind, keys in source_keys.items() for key in keys):
            return {kind: {key: indexes[kind][key] for key in keys} for kind, keys in source_keys.items()}
        with self._lock():
            data = self._read()
            indexes = find(data)
            existing = {entry["uuid"] for kind in KINDS for entry in data[kind].values()}
            changed = False
            for kind, keys in source_keys.items():
                for key in keys:
                    if key in indexes[kind]:
                        continue
                    identifier = str(uuid4())
                    while identifier in existing:
                        identifier = str(uuid4())
                    existing.add(identifier)
                    data[kind][identifier] = {
                        "uuid": identifier,
                        "created_utc": datetime.now(timezone.utc).isoformat(),
                        "source_keys": [key],
                    }
                    indexes[kind][key] = identifier
                    changed = True
            if changed and not self.manager.save_json(IDENTITY_FILE, data):
                raise IdentityRegistryError("Unable to save the identity registry.")
            return {kind: {key: indexes[kind][key] for key in keys} for kind, keys in source_keys.items()}

    def register_alias(self, kind: IdentityKind, identifier: str, source_key: str) -> None:
        if kind not in KINDS:
            raise ValueError("Unknown identity type.")
        _check_key(source_key)
        with self._lock():
            data = self._read()
            entries = data[kind].values()
            entry = next((item for item in entries if item["uuid"] == identifier), None)
            if entry is None:
                raise ValueError("Unknown identity.")
            owner = self._index(data, kind).get(source_key)
            if owner == identifier:
                return
            if owner is not None:
                raise IdentityRegistryError("Source key is already associated with another identity.")
            entry["source_keys"].append(source_key)
            if not self.manager.save_json(IDENTITY_FILE, data):
                raise IdentityRegistryError("Unable to save the identity registry.")
