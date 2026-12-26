"""Persistent per-category policy for legacy settings fallback."""

from contextlib import contextmanager
from datetime import datetime, timezone
import logging
from typing import TYPE_CHECKING, Generator, Iterable, TypedDict

from PySide6.QtCore import QLockFile

if TYPE_CHECKING:
    from user_data_manager import UserDataManager


RESTORE_STATE_FILE = "restore_state.json"
RESTORE_CATEGORIES = ("settings", "notes", "records", "products", "applications")
RESTORE_VERSION = 1
logger = logging.getLogger(__name__)


class RestoreState(TypedDict):
    restore_authority: bool
    restored_categories: list[str]
    restore_timestamp: str | None
    restore_version: int | None


def default_restore_state() -> RestoreState:
    return {
        "restore_authority": False,
        "restored_categories": [],
        "restore_timestamp": None,
        "restore_version": None,
    }


class RestoreAuthority:
    def __init__(self, manager: "UserDataManager | None") -> None:
        self.manager = manager
        self._cache: tuple[object, RestoreState, str] | None = None

    def _read(self) -> tuple[RestoreState, str]:
        if self.manager is None:
            return default_restore_state(), "disabled"
        path = self.manager.get_user_data_path() / RESTORE_STATE_FILE
        try:
            stat = path.stat()
            signature = (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            signature = None
        except OSError:
            signature = "unreadable"
        if self._cache is not None and self._cache[0] == signature:
            return self._cache[1], self._cache[2]
        from identity_registry import _unique_object
        data, status = self.manager._read_json(RESTORE_STATE_FILE, object_pairs_hook=_unique_object)
        try:
            if status != "ok" or not isinstance(data, dict):
                raise ValueError("Restore authority is unavailable.")
            enabled = data["restore_authority"]
            categories = data["restored_categories"]
            timestamp = data.get("restore_timestamp")
            version = data.get("restore_version")
            if (not isinstance(enabled, bool) or not isinstance(categories, list)
                    or any(not isinstance(item, str) or item not in RESTORE_CATEGORIES for item in categories)
                    or len(categories) != len(set(categories))
                    or (version is not None and (type(version) is not int or version != RESTORE_VERSION))):
                raise ValueError("Invalid restore authority.")
            if timestamp is not None:
                parsed = datetime.fromisoformat(timestamp)
                if parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0:
                    raise ValueError("Invalid restore timestamp.")
            state: RestoreState = {
                "restore_authority": enabled, "restored_categories": categories,
                "restore_timestamp": timestamp, "restore_version": version,
            }
        except (KeyError, TypeError, ValueError, OverflowError):
            if status == "ok":
                status = "invalid"
            logger.warning("Restore authority is unavailable or invalid; legacy fallback is blocked.",
                           extra={"restore_authority_event": "invalid"})
            state = {
                "restore_authority": True, "restored_categories": list(RESTORE_CATEGORIES),
                "restore_timestamp": None, "restore_version": None,
            }
        self._cache = (signature, state, status)
        return state, status

    def get_restore_state(self) -> RestoreState:
        state, _ = self._read()
        return {**state, "restored_categories": list(state["restored_categories"])}

    def status(self) -> str:
        return self._read()[1]

    def diagnostic_summary(self) -> str:
        state = self.get_restore_state()
        return "Restore authority: {}; categories: {}; timestamp: {}; version: {}; status: {}".format(
            "enabled" if state["restore_authority"] else "disabled",
            ", ".join(state["restored_categories"]) or "none",
            state["restore_timestamp"] or "none",
            state["restore_version"] if state["restore_version"] is not None else "none",
            self.status(),
        )

    def is_restore_authoritative(self) -> bool:
        return self._read()[0]["restore_authority"]

    def is_category_authoritative(self, category: str) -> bool:
        if category not in RESTORE_CATEGORIES:
            raise ValueError("Unknown restore authority category.")
        state, _ = self._read()
        return state["restore_authority"] and category in state["restored_categories"]

    @contextmanager
    def _lock(self) -> Generator[None, None, None]:
        if self.manager is None:
            raise OSError("The user data store is unavailable.")
        lock = QLockFile(str(self.manager.get_user_data_path() / (RESTORE_STATE_FILE + ".lock")))
        if not lock.tryLock(5000):
            raise OSError("Unable to lock restore authority.")
        try:
            yield
        finally:
            lock.unlock()

    def _save(self, state: RestoreState) -> None:
        with self._lock():
            self._cache = None
            if self.status() != "ok":
                raise OSError("Restore authority is invalid or unavailable; existing data was preserved.")
            assert self.manager is not None
            if not self.manager.save_json(RESTORE_STATE_FILE, state):
                raise OSError("Unable to save restore authority.")
            self._cache = None

    def enable_restore_authority(self, categories: Iterable[str]) -> None:
        if isinstance(categories, str):
            raise ValueError("Categories must be a collection.")
        values = list(categories)
        if (any(not isinstance(value, str) or value not in RESTORE_CATEGORIES for value in values)
                or len(values) != len(set(values))):
            raise ValueError("Invalid restore authority categories.")
        self._save({
            "restore_authority": True, "restored_categories": values,
            "restore_timestamp": datetime.now(timezone.utc).isoformat(),
            "restore_version": RESTORE_VERSION,
        })

    def disable_restore_authority(self) -> None:
        self._save(default_restore_state())
