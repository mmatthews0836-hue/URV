"""Journaled, local restore transactions. No archive or restore UI is provided."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import sys
from typing import TYPE_CHECKING, Any, Generator
from uuid import UUID, uuid4

from PySide6.QtCore import QLockFile

if TYPE_CHECKING:
    from user_data_manager import UserDataManager


FILES = (
    "manifest.json", "settings.json", "notes.json", "records.json", "products.json",
    "applications.json", "identity_registry.json", "restore_state.json",
)
STATES = ("preparing", "prepared", "committing", "committed", "rollback_required", "rollback_complete")
DIRECTORY = ".restore-transaction"
HISTORY = "restore_transaction_status.json"
logger = logging.getLogger(__name__)


class RestoreTransactionError(Exception):
    """The transaction or recovery cannot safely continue."""


@contextmanager
def coordination_guard(root: Path) -> Generator[None, None, None]:
    lock = QLockFile(str(root / ".restore-coordination.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(5000):
        raise OSError("Unable to coordinate the user data store.")
    try:
        yield
    finally:
        lock.unlock()


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member.")
        result[key] = value
    return result


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sync_directory(path: Path) -> None:
    if os.name != "nt":
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _replace(source: Path, destination: Path) -> None:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.MoveFileExW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        kernel.MoveFileExW.restype = wintypes.BOOL
        if not kernel.MoveFileExW(str(source), str(destination), 0x1 | 0x8):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.replace(source, destination)
    _sync_directory(destination.parent)


def _write_atomic(path: Path, data: bytes, temporary: Path) -> None:
    if temporary.exists() or temporary.is_symlink():
        if temporary.is_symlink() or not temporary.is_file():
            raise RestoreTransactionError("Unexpected transaction temporary file.")
        temporary.unlink()
    try:
        with temporary.open("xb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
        _replace(temporary, path)
    except OSError as error:
        raise RestoreTransactionError("Unable to persist transaction data.") from error


def _write_json(path: Path, value: Any) -> None:
    encoded = (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    _write_atomic(path, encoded, path.with_name(path.name + ".tmp"))


def _read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as source:
            return json.load(source, object_pairs_hook=_unique, parse_constant=_reject_constant)
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        raise RestoreTransactionError("Transaction metadata is missing, invalid, or unreadable.") from error


def _exists(path: Path) -> bool:
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False
    except OSError as error:
        raise RestoreTransactionError("Unable to inspect transaction data.") from error


def _reject_constant(value: str) -> None:
    raise ValueError("Invalid JSON constant: " + value)


def _verified_dead(session: dict[str, Any]) -> bool:
    from session_manager import _process_token
    import socket

    try:
        if session["host"] != socket.gethostname() or not session["process_token"]:
            return False
        if sys.platform == "darwin":
            from session_manager import _darwin_verified_dead
            return _darwin_verified_dead(session["pid"], session["process_token"])
        token = _process_token(session["pid"])
        if token is not None:
            return token != session["process_token"]
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.GetProcessTimes.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
                ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
            ]
            kernel.GetProcessTimes.restype = wintypes.BOOL
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = kernel.OpenProcess(0x1000, False, session["pid"])
            if not handle:
                return ctypes.get_last_error() == 87
            try:
                created, exited, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
                return bool(kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited),
                                                  ctypes.byref(kernel_time), ctypes.byref(user_time))
                            and (exited.dwHighDateTime or exited.dwLowDateTime))
            finally:
                kernel.CloseHandle(handle)
        if os.name == "posix":
            boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
            if not session["process_token"].startswith(boot + ":"):
                return True
            try:
                stat = Path("/proc").joinpath(str(session["pid"]), "stat").read_text(encoding="ascii")
            except FileNotFoundError:
                return True
            return stat.rsplit(")", 1)[1].split()[0] in ("Z", "X")
    except (OSError, UnicodeError, IndexError):
        return False
    return False


class RestoreTransaction:
    def __init__(self, manager: "UserDataManager") -> None:
        self.manager = manager
        self.root = manager.get_user_data_path()
        self.directory = self.root / DIRECTORY
        self.journal_path = self.directory / "journal.json"
        self.recovery_status = "not_needed"

    def _journal(self) -> dict[str, Any]:
        from session_manager import _utc_timestamp, _uuid

        data = _read_json(self.journal_path)
        if (not isinstance(data, dict) or type(data.get("journal_version")) is not int
                or data["journal_version"] != 1 or data.get("state") not in STATES
                or not _uuid(data.get("operation_id")) or not _uuid(data.get("owner_session_id"))
                or not _utc_timestamp(data.get("started_utc"))
                or not isinstance(data.get("affected_files"), dict) or not data["affected_files"]):
            raise RestoreTransactionError("Restore journal has an invalid or unsupported structure.")
        for name, info in data["affected_files"].items():
            if (name not in FILES or not isinstance(info, dict) or type(info.get("existed")) is not bool
                    or not self._hash_valid(info.get("staged_sha256"))
                    or (info["existed"] and not self._hash_valid(info.get("before_sha256")))
                    or (not info["existed"] and info.get("before_sha256") is not None)):
                raise RestoreTransactionError("Restore journal has invalid file metadata.")
        return data

    @staticmethod
    def _hash_valid(value: Any) -> bool:
        return (isinstance(value, str) and len(value) == 64
                and all(character in "0123456789abcdef" for character in value))

    def _set_state(self, journal: dict[str, Any], state: str) -> None:
        journal["state"] = state
        _write_json(self.journal_path, journal)

    def _check_exclusive(self, owner_id: str | None, *, recovering: bool) -> None:
        from session_manager import SESSION_FILE, SessionManagerError

        sessions = self.manager.session_manager
        try:
            with sessions._lock():
                if recovering and not (self.root / SESSION_FILE).is_file():
                    raise RestoreTransactionError("Session coordination data is missing.")
                data = sessions._read()
                if recovering and not any(item["session_id"] == owner_id for item in data["active_sessions"]):
                    raise RestoreTransactionError("The restore owner is missing from session coordination.")
                for session in data["active_sessions"]:
                    if not recovering and session["session_id"] == owner_id:
                        if session["pid"] != os.getpid() or sessions._is_stale(session):
                            raise RestoreTransactionError("The restore session cannot be verified.")
                    elif not _verified_dead(session):
                        raise RestoreTransactionError("Another session is active or cannot be verified.")
                lock = data["maintenance_lock"]
                if recovering and lock is not None and (
                        lock["operation"] != "restore" or lock["owner_session_id"] != owner_id):
                    raise RestoreTransactionError("Another maintenance operation holds the lock.")
                if not recovering and lock is not None:
                    raise RestoreTransactionError("Another maintenance operation holds the lock.")
        except SessionManagerError as error:
            raise RestoreTransactionError("Session coordination is unavailable.") from error

    def _clear_recovered_lock(self, journal: dict[str, Any]) -> None:
        from session_manager import SessionManagerError

        sessions = self.manager.session_manager
        try:
            with sessions._lock():
                data = sessions._read()
                lock = data["maintenance_lock"]
                if lock is not None:
                    owner = next(item for item in data["active_sessions"]
                                 if item["session_id"] == lock["owner_session_id"])
                    if (lock["operation"] != "restore" or lock["owner_session_id"] != journal["owner_session_id"]
                            or not _verified_dead(owner)):
                        raise RestoreTransactionError("Restore lock ownership cannot be safely recovered.")
                    data["maintenance_lock"] = None
                    sessions._save(data)
        except SessionManagerError as error:
            raise RestoreTransactionError("Unable to release recovered maintenance lock.") from error

    def _history(self) -> dict[str, Any]:
        path = self.root / HISTORY
        if not _exists(path):
            return {"version": 1, "rollback_count": 0, "last_rollback_time": None, "last_rollback_id": None}
        if path.is_symlink():
            raise RestoreTransactionError("Restore transaction diagnostics must not be a link.")
        data = _read_json(path)
        from session_manager import _utc_timestamp, _uuid
        if (not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1
                or type(data.get("rollback_count")) is not int or data["rollback_count"] < 0
                or (data.get("last_rollback_time") is not None and not _utc_timestamp(data["last_rollback_time"]))
                or (data.get("last_rollback_id") is not None and not _uuid(data["last_rollback_id"]))):
            raise RestoreTransactionError("Restore transaction diagnostics are invalid.")
        return data

    def _record_rollback(self, journal: dict[str, Any]) -> None:
        history = self._history()
        if history["last_rollback_id"] != journal["operation_id"]:
            history["rollback_count"] += 1
            history["last_rollback_time"] = datetime.now(timezone.utc).isoformat()
            history["last_rollback_id"] = journal["operation_id"]
            _write_json(self.root / HISTORY, history)

    def _validate_staged(self, journal: dict[str, Any]) -> None:
        from identity_registry import identity_diagnostics
        from restore_authority import RestoreAuthority
        from user_data_manager import PREFERENCE_SECTIONS, UserDataManager

        probe = object.__new__(UserDataManager)
        probe._path = self.directory / "staged"
        names = journal["affected_files"]
        for name in names:
            data = _read_json(probe._path / name)
            if not isinstance(data, dict):
                raise RestoreTransactionError("Staged data must be a JSON object.")
            if name == "manifest.json":
                try:
                    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
                        raise ValueError
                    UUID(data["store_id"])
                    created = datetime.fromisoformat(data["created_utc"])
                    if created.utcoffset() is None or created.utcoffset().total_seconds() != 0:
                        raise ValueError
                except (KeyError, TypeError, ValueError, OverflowError):
                    raise RestoreTransactionError("Staged manifest is invalid or unsupported.")
            elif name == "settings.json" and any(
                    section in data and not isinstance(data[section], dict) for section in PREFERENCE_SECTIONS):
                raise RestoreTransactionError("Staged settings are invalid.")
            elif name == "settings.json":
                migration = data.get("_migration", {})
                migrated = migration.get("migrated_settings", []) if isinstance(migration, dict) else None
                if (not isinstance(migrated, list) or not all(isinstance(item, str) for item in migrated)
                        or ("user_settings" in data and not isinstance(data["user_settings"], dict))):
                    raise RestoreTransactionError("Staged settings migration metadata is invalid.")
            elif name in ("notes.json", "records.json") and probe.read_review_data(name)[1] != "ok":
                raise RestoreTransactionError("Staged review data is invalid.")
            elif name in ("products.json", "applications.json") and probe.read_entity_data(name)[1] != "ok":
                raise RestoreTransactionError("Staged entity data is invalid.")
            elif name == "identity_registry.json" and identity_diagnostics(probe)["identity_status"] != "ok":
                raise RestoreTransactionError("Staged identity registry is invalid.")
            elif name == "restore_state.json" and RestoreAuthority(probe).status() != "ok":
                raise RestoreTransactionError("Staged restore authority is invalid.")
        categories = {name[:-5] for name in names if name in (
            "settings.json", "notes.json", "records.json", "products.json", "applications.json")}
        if categories:
            if "restore_state.json" not in names:
                raise RestoreTransactionError("Restored categories require a staged restore authority policy.")
            state = _read_json(probe._path / "restore_state.json")
            if not state["restore_authority"] or not categories.issubset(state["restored_categories"]):
                raise RestoreTransactionError("Staged restore authority must cover restored categories.")

    def _preflight(self, journal: dict[str, Any], *, preparing: bool = False) -> None:
        self._check_directories()
        for name, info in journal["affected_files"].items():
            before = self.directory / "before" / name
            staged = self.directory / "staged" / name
            if before.is_symlink() or staged.is_symlink():
                raise RestoreTransactionError("Transaction files must not be links.")
            if preparing:
                current = self.root / name
                if info["existed"]:
                    try:
                        if _digest(current.read_bytes()) != info["before_sha256"]:
                            raise RestoreTransactionError("Original data changed during preparation.")
                    except OSError as error:
                        raise RestoreTransactionError("Original data is unavailable during preparation.") from error
                elif _exists(current):
                    raise RestoreTransactionError("Original data changed during preparation.")
                continue
            try:
                if info["existed"] and _digest(before.read_bytes()) != info["before_sha256"]:
                    raise RestoreTransactionError("Original transaction data is corrupt.")
                if _digest(staged.read_bytes()) != info["staged_sha256"]:
                    raise RestoreTransactionError("Staged transaction data is corrupt.")
            except OSError as error:
                raise RestoreTransactionError("Transaction data is missing or unreadable.") from error

    def _rollback(self, journal: dict[str, Any]) -> None:
        preparing = journal["state"] == "preparing"
        self._preflight(journal, preparing=preparing)
        if not preparing:
            self._set_state(journal, "rollback_required")
            for name, info in journal["affected_files"].items():
                target = self.root / name
                if info["existed"]:
                    content = (self.directory / "before" / name).read_bytes()
                    _write_atomic(target, content, self._target_temporary(journal, name))
                else:
                    try:
                        target.unlink(missing_ok=True)
                        _sync_directory(self.root)
                    except OSError as error:
                        raise RestoreTransactionError("Unable to remove a restored file during rollback.") from error
        self._record_rollback(journal)
        self._set_state(journal, "rollback_complete")

    def _target_temporary(self, journal: dict[str, Any], name: str) -> Path:
        return self.root / (".restore-" + journal["operation_id"] + "-" + name + ".tmp")

    def _check_directories(self) -> None:
        for path in (self.directory, self.directory / "before", self.directory / "staged"):
            if path.is_symlink() or path.is_junction():
                raise RestoreTransactionError("Transaction directory must not be a link.")

    def _cleanup(self, journal: dict[str, Any]) -> None:
        self._check_directories()
        names = journal["affected_files"]
        try:
            allowed = {"journal.json", "journal.json.tmp", "before", "staged"}
            if any(path.name not in allowed or path.is_symlink() for path in self.directory.iterdir()):
                raise RestoreTransactionError("Unexpected transaction artifacts were preserved.")
            for section in ("before", "staged"):
                folder = self.directory / section
                if folder.exists():
                    allowed_files = set(names) | {name + ".tmp" for name in names}
                    if any(path.name not in allowed_files or path.is_symlink() or not path.is_file()
                           for path in folder.iterdir()):
                        raise RestoreTransactionError("Unexpected transaction artifacts were preserved.")
            for section in ("before", "staged"):
                folder = self.directory / section
                if folder.exists():
                    for name in names:
                        (folder / name).unlink(missing_ok=True)
                        (folder / (name + ".tmp")).unlink(missing_ok=True)
                    folder.rmdir()
            for name in names:
                temporary = self._target_temporary(journal, name)
                if temporary.is_symlink() or (temporary.exists() and not temporary.is_file()):
                    raise RestoreTransactionError("Unexpected transaction temporary file.")
                temporary.unlink(missing_ok=True)
            (self.directory / "journal.json.tmp").unlink(missing_ok=True)
            self.journal_path.unlink()
            self.directory.rmdir()
            _sync_directory(self.root)
        except OSError as error:
            raise RestoreTransactionError("Unable to clean transaction artifacts.") from error

    def recover_under_guard(self) -> None:
        try:
            self._check_directories()
            if self.journal_path.is_symlink():
                raise RestoreTransactionError("Restore journal must not be a link.")
            if not _exists(self.journal_path):
                return
            journal = self._journal()
            self._check_exclusive(journal["owner_session_id"], recovering=True)
            if journal["state"] not in ("committed", "rollback_complete"):
                self._rollback(journal)
                self.recovery_status = "rolled_back"
            else:
                self.recovery_status = "cleaned"
            self._clear_recovered_lock(journal)
            self._cleanup(journal)
        except (OSError, RestoreTransactionError) as error:
            self.recovery_status = "failed"
            logger.error("Restore recovery failed; transaction data was preserved.",
                         extra={"restore_transaction_event": "recovery_failed"})
            if isinstance(error, RestoreTransactionError):
                raise
            raise RestoreTransactionError("Restore recovery could not access transaction data.") from error

    def execute(self, replacements: dict[str, bytes]) -> None:
        from session_manager import SessionManagerError

        if (not isinstance(replacements, dict) or not replacements
                or any(name not in FILES or not isinstance(value, bytes) for name, value in replacements.items())):
            raise RestoreTransactionError("Restore replacements must be supported JSON files as bytes.")
        try:
            with coordination_guard(self.root):
                owner = self.manager.session_manager.session_id
                if owner is None:
                    raise RestoreTransactionError("A registered session is required.")
                self._check_exclusive(owner, recovering=False)
                if self.directory.is_dir() and not self.directory.is_symlink() and not any(self.directory.iterdir()):
                    self.directory.rmdir()
                if self.directory.exists():
                    raise RestoreTransactionError("A restore transaction or its artifacts already exist.")
                journal: dict[str, Any] | None = None
                lock_held = False
                try:
                    affected: dict[str, Any] = {}
                    for name, content in replacements.items():
                        path = self.root / name
                        try:
                            original = path.read_bytes()
                        except FileNotFoundError:
                            original = None
                        affected[name] = {
                            "existed": original is not None,
                            "before_sha256": _digest(original) if original is not None else None,
                            "staged_sha256": _digest(content),
                        }
                    self.directory.mkdir()
                    (self.directory / "before").mkdir()
                    (self.directory / "staged").mkdir()
                    _sync_directory(self.root)
                    journal = {
                        "journal_version": 1, "operation_id": str(uuid4()),
                        "owner_session_id": owner, "started_utc": datetime.now(timezone.utc).isoformat(),
                        "state": "preparing", "affected_files": affected,
                    }
                    _write_json(self.journal_path, journal)
                    self.manager.session_manager._acquire_maintenance_lock_under_guard("restore")
                    lock_held = True
                    for name, content in replacements.items():
                        info = affected[name]
                        if info["existed"]:
                            original = (self.root / name).read_bytes()
                            if _digest(original) != info["before_sha256"]:
                                raise RestoreTransactionError("Original data changed during preparation.")
                            target = self.directory / "before" / name
                            _write_atomic(target, original, target.with_name(name + ".tmp"))
                        target = self.directory / "staged" / name
                        _write_atomic(target, content, target.with_name(name + ".tmp"))
                    self._preflight(journal)
                    self._validate_staged(journal)
                    self._preflight(journal, preparing=True)
                    self._set_state(journal, "prepared")
                    self._set_state(journal, "committing")
                    for name in affected:
                        content = (self.directory / "staged" / name).read_bytes()
                        _write_atomic(self.root / name, content, self._target_temporary(journal, name))
                    self._set_state(journal, "committed")
                    self.manager.session_manager._release_maintenance_lock_under_guard()
                    lock_held = False
                    self._cleanup(journal)
                except (OSError, RestoreTransactionError, SessionManagerError) as error:
                    if journal is not None and self.journal_path.exists():
                        persisted = self._journal()
                        if persisted["state"] != "committed":
                            try:
                                self._rollback(persisted)
                                if lock_held:
                                    self.manager.session_manager._release_maintenance_lock_under_guard()
                                    lock_held = False
                                self._cleanup(persisted)
                            except (OSError, RestoreTransactionError, SessionManagerError) as rollback_error:
                                raise RestoreTransactionError("Restore failed; recovery is required.") from rollback_error
                        else:
                            raise RestoreTransactionError("Restore committed; cleanup is required.") from error
                    raise RestoreTransactionError("Restore transaction failed.") from error
        except (OSError, SessionManagerError) as error:
            raise RestoreTransactionError("Restore coordination failed.") from error

    def diagnostics(self) -> dict[str, Any]:
        try:
            history = self._history()
            self._check_directories()
            journal = self._journal() if _exists(self.journal_path) else None
            orphaned = journal is None and self.directory.is_dir() and any(self.directory.iterdir())
            return {
                "active_transaction": journal is not None,
                "transaction_state": journal["state"] if journal is not None else "orphaned" if orphaned else None,
                "rollback_count": history["rollback_count"],
                "last_rollback_time": history["last_rollback_time"],
                "recovery_status": "orphaned" if orphaned else self.recovery_status,
            }
        except (OSError, RestoreTransactionError):
            return {"active_transaction": None, "transaction_state": "unknown", "rollback_count": None,
                    "last_rollback_time": None, "recovery_status": "unavailable"}
