"""Local session leases and exclusive maintenance coordination."""

from contextlib import contextmanager
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import socket
import sys
from typing import TYPE_CHECKING, Any, Generator
from uuid import UUID, uuid4

from PySide6.QtCore import QLockFile

if TYPE_CHECKING:
    from user_data_manager import UserDataManager


SESSION_FILE = "sessions.json"
OPERATIONS = ("backup", "restore", "migration")
logger = logging.getLogger(__name__)


class SessionManagerError(Exception):
    """Session coordination cannot be completed safely."""


def _darwin_process_token(pid: int) -> str | None:
    import ctypes

    if type(pid) is not int or not 0 < pid <= 0x7FFFFFFF:
        return None

    # libproc returns the birth timestamp with the PID in one kernel snapshot.
    class ProcessInfo(ctypes.Structure):
        _fields_ = [
            ("flags", ctypes.c_uint32), ("status", ctypes.c_uint32),
            ("xstatus", ctypes.c_uint32), ("pid", ctypes.c_uint32),
            ("ppid", ctypes.c_uint32), ("uid", ctypes.c_uint32),
            ("gid", ctypes.c_uint32), ("ruid", ctypes.c_uint32),
            ("rgid", ctypes.c_uint32), ("svuid", ctypes.c_uint32),
            ("svgid", ctypes.c_uint32), ("reserved", ctypes.c_uint32),
            ("comm", ctypes.c_char * 16), ("name", ctypes.c_char * 32),
            ("nfiles", ctypes.c_uint32), ("pgid", ctypes.c_uint32),
            ("pjobc", ctypes.c_uint32), ("tdev", ctypes.c_uint32),
            ("tpgid", ctypes.c_uint32), ("nice", ctypes.c_int32),
            ("start_sec", ctypes.c_uint64), ("start_usec", ctypes.c_uint64),
        ]

    try:
        libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
        query = libproc.proc_pidinfo
        query.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64,
                          ctypes.c_void_p, ctypes.c_int]
        query.restype = ctypes.c_int
        info = ProcessInfo()
        size = ctypes.sizeof(info)
        if query(pid, 3, 0, ctypes.byref(info), size) != size:
            return None
        if info.pid != pid or not info.start_sec or info.start_usec >= 1_000_000:
            return None
        return "darwin:{}:{}".format(info.start_sec, info.start_usec)
    except (OSError, AttributeError):
        return None


def _darwin_verified_dead(pid: int, token: str) -> bool:
    import errno
    import re

    if (type(pid) is not int or not 0 < pid <= 0x7FFFFFFF or not isinstance(token, str)
            or re.fullmatch(r"darwin:[1-9][0-9]*:(?:0|[1-9][0-9]{0,5})", token) is None):
        return False
    current = _darwin_process_token(pid)
    if current is not None:
        return current != token
    # An inaccessible process is not evidence that the lease owner has exited.
    try:
        os.kill(pid, 0)
    except OSError as error:
        return error.errno == errno.ESRCH
    return False


def _process_token(pid: int) -> str | None:
    """Return a process-birth identity, or None when ownership cannot be verified."""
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
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return None
        try:
            created, exited, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
            if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited),
                                          ctypes.byref(kernel_time), ctypes.byref(user_time)):
                return None
            if exited.dwHighDateTime or exited.dwLowDateTime:
                return None
            return str((created.dwHighDateTime << 32) | created.dwLowDateTime)
        finally:
            kernel.CloseHandle(handle)
    if sys.platform == "darwin":
        return _darwin_process_token(pid)
    if os.name == "posix":
        try:
            boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
            stat = Path("/proc").joinpath(str(pid), "stat").read_text(encoding="ascii")
            fields = stat.rsplit(")", 1)[1].split()
            if fields[0] in ("Z", "X"):
                return None
            start = fields[19]
            return boot + ":" + start
        except (OSError, UnicodeError, IndexError):
            return None
    return None


def _utc_timestamp(value: Any) -> bool:
    try:
        timestamp = datetime.fromisoformat(value)
        return timestamp.utcoffset() is not None and timestamp.utcoffset().total_seconds() == 0
    except (TypeError, ValueError, OverflowError):
        return False


def _uuid(value: Any) -> bool:
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        return False


class SessionManager:
    def __init__(self, manager: "UserDataManager") -> None:
        self.manager = manager
        self.session_id: str | None = None
        self._initialized = False
        self._last_error: str | None = None

    @contextmanager
    def _lock(self) -> Generator[None, None, None]:
        lock = QLockFile(str(self.manager.get_user_data_path() / (SESSION_FILE + ".lock")))
        lock.setStaleLockTime(0)
        if not lock.tryLock(5000):
            raise SessionManagerError("Unable to lock the session store.")
        try:
            yield
        finally:
            lock.unlock()

    def _read(self) -> dict[str, Any]:
        from identity_registry import _unique_object

        if not self._initialized:
            try:
                (self.manager.get_user_data_path() / SESSION_FILE).stat()
            except FileNotFoundError:
                return {"version": 1, "active_sessions": [], "maintenance_lock": None}
            except OSError:
                pass
        data, status = self.manager._read_json(SESSION_FILE, object_pairs_hook=_unique_object)
        if status == "missing" and not self._initialized:
            return {"version": 1, "active_sessions": [], "maintenance_lock": None}
        if status != "ok" or not isinstance(data, dict):
            raise SessionManagerError("Session store is missing, invalid, or unreadable.")
        sessions = data.get("active_sessions")
        maintenance = data.get("maintenance_lock")
        if type(data.get("version")) is not int or data["version"] != 1 or not isinstance(sessions, list):
            raise SessionManagerError("Session store has an invalid or unsupported structure.")
        ids: set[str] = set()
        for session in sessions:
            if (not isinstance(session, dict) or not _uuid(session.get("session_id"))
                    or session["session_id"] in ids or not _utc_timestamp(session.get("started_utc"))
                    or type(session.get("pid")) is not int or not 0 < session["pid"] <= 0xFFFFFFFF
                    or not isinstance(session.get("host"), str) or not session["host"]
                    or (session.get("process_token") is not None
                        and (not isinstance(session["process_token"], str) or not session["process_token"]))):
                raise SessionManagerError("Session store has an invalid session.")
            ids.add(session["session_id"])
        if maintenance is not None and (
                not isinstance(maintenance, dict) or maintenance.get("operation") not in OPERATIONS
                or not _uuid(maintenance.get("owner_session_id")) or maintenance["owner_session_id"] not in ids
                or not _utc_timestamp(maintenance.get("acquired_utc"))):
            raise SessionManagerError("Session store has an invalid maintenance lock.")
        return data

    def _save(self, data: dict[str, Any]) -> None:
        if not self.manager.save_json(SESSION_FILE, data):
            raise SessionManagerError("Unable to save the session store.")
        self._initialized = True

    def _error(self, error: SessionManagerError) -> None:
        self._last_error = str(error)
        logger.error("%s", error, extra={"session_event": "error"})

    def create_session(self) -> str:
        from restore_transaction import RestoreTransactionError, coordination_guard

        try:
            with coordination_guard(self.manager.get_user_data_path()):
                self.manager.restore_transaction.recover_under_guard()
                return self._create_session_under_guard()
        except (OSError, RestoreTransactionError) as error:
            failure = SessionManagerError("Unable to coordinate session startup.")
            self._error(failure)
            raise failure from error

    def _create_session_under_guard(self) -> str:
        if self.session_id is not None:
            return self.session_id
        identifier = str(uuid4())
        try:
            host = socket.gethostname()
            if not host:
                raise SessionManagerError("Unable to identify the session host.")
            with self._lock():
                if self.session_id is not None:
                    return self.session_id
                data = self._read()
                if any(item["session_id"] == identifier for item in data["active_sessions"]):
                    raise SessionManagerError("Generated session identity already exists.")
                data["active_sessions"].append({
                    "session_id": identifier, "started_utc": datetime.now(timezone.utc).isoformat(),
                    "pid": os.getpid(), "host": host, "process_token": _process_token(os.getpid()),
                })
                self._save(data)
                self.session_id = identifier
            self._last_error = None
            logger.info("Registered user data session.", extra={"session_event": "registered"})
            return identifier
        except OSError as error:
            failure = SessionManagerError("Unable to identify the session host or process.")
            self._error(failure)
            raise failure from error
        except SessionManagerError as error:
            self._error(error)
            raise

    def release_session(self) -> None:
        from restore_transaction import coordination_guard

        try:
            with coordination_guard(self.manager.get_user_data_path()):
                self._release_session_under_guard()
        except OSError as error:
            failure = SessionManagerError("Unable to coordinate session shutdown.")
            self._error(failure)
            raise failure from error

    def _release_session_under_guard(self) -> None:
        if self.session_id is None:
            return
        try:
            from restore_transaction import RestoreTransactionError, _exists
            try:
                pending = _exists(self.manager.restore_transaction.journal_path)
            except RestoreTransactionError as error:
                raise SessionManagerError("Unable to inspect pending restore recovery.") from error
            if pending:
                raise SessionManagerError("Restore recovery is required before releasing the session.")
            with self._lock():
                data = self._read()
                owner = next((item for item in data["active_sessions"]
                              if item["session_id"] == self.session_id), None)
                if owner is None or owner["pid"] != os.getpid():
                    raise SessionManagerError("Current session is missing from the session store.")
                lock = data["maintenance_lock"]
                if lock is not None and lock["owner_session_id"] == self.session_id:
                    raise SessionManagerError("Release the maintenance lock before releasing its session.")
                data["active_sessions"] = [
                    item for item in data["active_sessions"] if item["session_id"] != self.session_id
                ]
                self._save(data)
            self.session_id = None
            self._last_error = None
            logger.info("Released user data session.", extra={"session_event": "released"})
        except SessionManagerError as error:
            self._error(error)
            raise

    @staticmethod
    def _is_stale(session: dict[str, Any]) -> bool:
        try:
            return (session["host"] != socket.gethostname() or session["process_token"] is None
                    or _process_token(session["pid"]) != session["process_token"])
        except OSError:
            return True

    def list_sessions(self) -> list[dict[str, Any]]:
        data = self._read()
        return [{**session, "stale": self._is_stale(session)} for session in data["active_sessions"]]

    def acquire_maintenance_lock(self, operation: str) -> None:
        from restore_transaction import RestoreTransactionError, _exists, coordination_guard

        try:
            with coordination_guard(self.manager.get_user_data_path()):
                if _exists(self.manager.restore_transaction.journal_path):
                    raise SessionManagerError("Restore recovery is required before maintenance.")
                self._acquire_maintenance_lock_under_guard(operation)
        except (OSError, RestoreTransactionError) as error:
            failure = SessionManagerError("Unable to coordinate maintenance.")
            self._error(failure)
            raise failure from error

    def _acquire_maintenance_lock_under_guard(self, operation: str) -> None:
        if operation not in OPERATIONS:
            raise SessionManagerError("Unknown maintenance operation.")
        try:
            with self._lock():
                data = self._read()
                owner = next((item for item in data["active_sessions"]
                              if item["session_id"] == self.session_id), None)
                if owner is None or owner["pid"] != os.getpid() or self._is_stale(owner):
                    raise SessionManagerError("A verifiable registered session is required.")
                if data["maintenance_lock"] is not None:
                    raise SessionManagerError("Another maintenance operation holds the lock.")
                data["maintenance_lock"] = {
                    "operation": operation, "owner_session_id": self.session_id,
                    "acquired_utc": datetime.now(timezone.utc).isoformat(),
                }
                self._save(data)
            self._last_error = None
        except SessionManagerError as error:
            self._error(error)
            raise

    def release_maintenance_lock(self) -> None:
        from restore_transaction import coordination_guard

        try:
            with coordination_guard(self.manager.get_user_data_path()):
                self._release_maintenance_lock_under_guard()
        except OSError as error:
            failure = SessionManagerError("Unable to coordinate maintenance.")
            self._error(failure)
            raise failure from error

    def _release_maintenance_lock_under_guard(self) -> None:
        try:
            with self._lock():
                data = self._read()
                lock = data["maintenance_lock"]
                if lock is None:
                    raise SessionManagerError("No maintenance operation holds the lock.")
                if self.session_id is None or lock["owner_session_id"] != self.session_id:
                    raise SessionManagerError("The maintenance lock belongs to another session.")
                owner = next(item for item in data["active_sessions"] if item["session_id"] == self.session_id)
                if owner["pid"] != os.getpid() or self._is_stale(owner):
                    raise SessionManagerError("The maintenance lock owner cannot be verified.")
                data["maintenance_lock"] = None
                self._save(data)
            self._last_error = None
        except SessionManagerError as error:
            self._error(error)
            raise

    def is_maintenance_active(self) -> bool:
        return self._read()["maintenance_lock"] is not None

    def diagnostics(self) -> dict[str, Any]:
        try:
            data = self._read()
            sessions = data["active_sessions"]
            lock = data["maintenance_lock"]
            stale = sum(self._is_stale(item) for item in sessions)
            return {
                "status": "ok" if (self.manager.get_user_data_path() / SESSION_FILE).exists() else "missing",
                "active_session_count": len(sessions) - stale,
                "stale_session_count": stale,
                "current_session_id": self.session_id,
                "maintenance_status": lock["operation"] if lock is not None else "unlocked",
                "lock_owner": lock["owner_session_id"] if lock is not None else None,
                "last_error": self._last_error,
            }
        except SessionManagerError as error:
            logger.error("%s", error, extra={"session_event": "error"})
            return {
                "status": "unavailable", "active_session_count": None, "stale_session_count": None,
                "current_session_id": self.session_id, "maintenance_status": "unknown",
                "lock_owner": None, "last_error": self._last_error or str(error),
            }

    def diagnostic_summary(self) -> str:
        result = self.diagnostics()
        return ("Session store: {status}; active: {active_session_count}; stale: {stale_session_count}; "
                "current: {current_session_id}; maintenance: {maintenance_status}; "
                "owner: {lock_owner}; error: {last_error}").format(**result)
