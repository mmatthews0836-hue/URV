"""UUID-backed product and application overlays with legacy fallback."""

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import logging
import sys
from pathlib import Path
from typing import Any, Callable, Generator, Literal
from uuid import UUID

from PySide6.QtCore import QLockFile

from identity_registry import IdentityRegistry, IdentityRegistryError
from user_data_manager import UserDataManager


logger = logging.getLogger(__name__)
EntityKind = Literal["products", "applications"]


class EntityDataBridge:
    def __init__(self, registry: IdentityRegistry | None, manager: UserDataManager | None = None) -> None:
        self.registry = registry
        self.manager = registry.manager if registry is not None else manager

    def is_authoritative(self, kind: EntityKind) -> bool:
        return self.manager is not None and self.manager.restore_authority.is_category_authoritative(kind)

    def product_only_applications_authoritative(self) -> bool:
        if not self.is_authoritative("applications"):
            return False
        assert self.manager is not None
        data, status = self.manager.read_entity_data("applications.json")
        if status != "ok" or data is None:
            return True
        return data.get("_product_only_overrides_authoritative") is True

    def _identity(self, kind: EntityKind, path: Path) -> str | None:
        if self.registry is None:
            return None
        key = "path-sha256:" + hashlib.sha256(
            str(path.resolve()).casefold().encode("utf-8")
        ).hexdigest()
        try:
            if kind == "products":
                return self.registry.get_or_create_product_id(key)
            if kind == "applications":
                return self.registry.get_or_create_application_id(key)
            raise ValueError("Unknown entity type.")
        except IdentityRegistryError:
            logger.warning("Identity registry unavailable.",
                           extra={"identity_event": "authority_unavailable" if self.is_authoritative(kind)
                                  else "unavailable"})
            return None

    @contextmanager
    def _lock(self, filename: str) -> Generator[None, None, None]:
        assert self.manager is not None
        lock = QLockFile(str(self.manager.get_user_data_path() / (filename + ".lock")))
        if not lock.tryLock(5000):
            raise OSError("Unable to lock local entity data.")
        try:
            yield
        finally:
            lock.unlock()

    def product_order(self) -> list[str]:
        if self.manager is None:
            raise OSError("The user data store is unavailable.")
        data, status = self.manager.read_entity_data("products.json")
        if status != "ok" or data is None:
            raise OSError("Unable to read the saved product order.")
        return list(data.get("product_order", []))

    @contextmanager
    def update_product_order(
        self, update: Callable[[list[str]], list[str]],
    ) -> Generator[None, None, None]:
        if self.manager is None:
            raise OSError("The user data store is unavailable.")
        with self._lock("products.json"):
            data, status = self.manager.read_entity_data("products.json")
            if status != "ok" or data is None:
                raise OSError("Unable to read the saved product order.")
            previous = deepcopy(data)
            order = list(data.get("product_order", []))
            changed = update(list(order))
            try:
                if (not isinstance(changed, list)
                        or any(not isinstance(item, str) or str(UUID(item)) != item for item in changed)
                        or len(changed) != len(set(changed))):
                    raise ValueError
            except (TypeError, ValueError, AttributeError) as error:
                raise ValueError("Invalid product order.") from error
            if changed != order:
                data["product_order"] = changed
                if not self.manager.save_json("products.json", data):
                    raise OSError("Unable to save the product order.")
            try:
                yield
            finally:
                error = sys.exc_info()[1]
                if error is not None and changed != order and not self.manager.save_json("products.json", previous):
                    logger.critical("Unable to restore the previous product order.")
                    raise OSError("Unable to restore the product order after the operation failed.") from error

    def read(self, kind: EntityKind, path: Path, legacy: dict[str, Any]) -> dict[str, Any]:
        authoritative = self.is_authoritative(kind)
        if authoritative:
            if self.registry is None or self.manager is None:
                logger.warning("Authoritative entity data is unavailable.",
                               extra={"identity_event": "authority_unavailable"})
                return {}
            key = "path-sha256:" + hashlib.sha256(
                str(path.resolve()).casefold().encode("utf-8")
            ).hexdigest()
            try:
                identifier = (self.registry.lookup_product_id(key) if kind == "products"
                              else self.registry.lookup_application_id(key))
            except IdentityRegistryError:
                logger.warning("Authoritative identity registry is unavailable.",
                               extra={"identity_event": "authority_unavailable"})
                return {}
            if identifier is None:
                return {}
            data, _ = self.manager.read_entity_data(kind + ".json")
            return dict(data[kind].get(identifier, {})) if data is not None else {}
        identifier = self._identity(kind, path)
        if identifier is None or self.manager is None:
            return dict(legacy)
        filename = kind + ".json"
        data, _ = self.manager.read_entity_data(filename)
        if data is None:
            return dict(legacy)
        entry = data[kind].get(identifier, {})
        missing = {key: value for key, value in legacy.items() if key not in entry}
        if missing:
            try:
                with self._lock(filename):
                    data, _ = self.manager.read_entity_data(filename)
                    if data is not None:
                        entry = data[kind].setdefault(identifier, {})
                        migrated = False
                        for key, value in missing.items():
                            if key not in entry:
                                entry[key] = value
                                migrated = True
                        if migrated:
                            markers = data.setdefault("_migration", [])
                            if identifier not in markers:
                                markers.append(identifier)
                            if not self.manager.save_json(filename, data):
                                logger.warning("Unable to migrate entity data.")
                        return {**legacy, **entry}
            except OSError:
                logger.warning("Unable to lock entity data during migration.")
        return {**legacy, **entry}

    @contextmanager
    def write(self, kind: EntityKind, path: Path, changes: dict[str, Any]) -> Generator[None, None, None]:
        if not changes:
            yield
            return
        identifier = self._identity(kind, path)
        if identifier is None or self.manager is None:
            if self.is_authoritative(kind):
                raise OSError("Authoritative entity data or its identity registry is unavailable.")
            yield
            return
        filename = kind + ".json"
        with self._lock(filename):
            data, status = self.manager.read_entity_data(filename)
            if data is None:
                if status == "unreadable" or self.is_authoritative(kind):
                    raise OSError("Unable to read local entity data.")
                yield
                return
            original = deepcopy(data)
            data[kind].setdefault(identifier, {}).update(changes)
            if not self.manager.save_json(filename, data):
                raise OSError("Unable to save local entity data.")
            try:
                yield
            except Exception:
                if not self.manager.save_json(filename, original):
                    logger.critical("Unable to restore entity data after a settings failure.")
                raise
