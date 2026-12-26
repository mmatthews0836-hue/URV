"""Quiescent, post-shutdown coordination for future backup and restore workers."""

from contextlib import contextmanager
import logging
import math
import os
import sys
import threading
import time
from typing import Any, Generator

from PySide6.QtCore import QCoreApplication, QSettings, QThreadPool

from backup_snapshot import materialize_snapshot
from restore_transaction import RestoreTransactionError, _verified_dead, coordination_guard
from session_manager import SessionManagerError
from user_data_manager import UserDataManager


class RestoreReadinessError(Exception):
    """A stable snapshot or isolated restore cannot be safely started."""


logger = logging.getLogger(__name__)


def capture_session(manager: UserDataManager) -> dict[str, Any]:
    """Capture the current session's process identity before initiating shutdown."""
    sessions = manager.session_manager
    with sessions._lock():
        data = sessions._read()
        entry = next((item for item in data["active_sessions"]
                      if item["session_id"] == sessions.session_id), None)
    if (entry is None or entry["pid"] != os.getpid()
            or sessions._is_stale(entry) or not entry["process_token"]):
        raise RestoreReadinessError("The current session process cannot be verified.")
    return dict(entry)


def wait_for_shutdown(predecessor: dict[str, Any], timeout: float = 120.0) -> None:
    """Wait for a captured predecessor process to exit, failing closed on uncertainty."""
    if (not isinstance(predecessor, dict) or type(predecessor.get("pid")) is not int
            or not 0 < predecessor["pid"] <= 0xFFFFFFFF or predecessor["pid"] == os.getpid()
            or not isinstance(predecessor.get("host"), str) or not predecessor["host"]
            or not isinstance(predecessor.get("process_token"), str)
            or not predecessor["process_token"] or isinstance(timeout, bool)
            or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout < 0):
        raise RestoreReadinessError("A different, verifiable predecessor session is required.")
    deadline = time.monotonic() + timeout
    while not _verified_dead(predecessor):
        if time.monotonic() >= deadline:
            raise RestoreReadinessError("The previous URV process is still running or cannot be verified.")
        time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))


def _check_worker() -> None:
    if (QCoreApplication.instance() is not None or len(threading.enumerate()) != 1
            or not QThreadPool.globalInstance().waitForDone(0)):
        raise RestoreReadinessError("Maintenance requires a dedicated, idle process without a Qt application.")


class QuiescentSession:
    """Operations for a dedicated worker after the originating GUI has exited."""

    def __init__(self, manager: UserDataManager, predecessor: dict[str, Any]) -> None:
        self.manager = manager
        self.predecessor = predecessor
        self._closed = False
        self._restored = False

    def _check(self) -> None:
        if self._closed or self._restored:
            raise RestoreReadinessError("The maintenance session is no longer usable.")
        _check_worker()
        if not _verified_dead(self.predecessor):
            raise RestoreReadinessError("The previous URV process cannot be verified as stopped.")

    def snapshot(self, settings: QSettings) -> dict[str, bytes]:
        self._check()
        try:
            with coordination_guard(self.manager.get_user_data_path()):
                self.manager.restore_transaction._check_exclusive(
                    self.manager.session_manager.session_id, recovering=False)
                self.manager.session_manager._acquire_maintenance_lock_under_guard("backup")
                try:
                    return materialize_snapshot(self.manager, settings)
                finally:
                    self.manager.session_manager._release_maintenance_lock_under_guard()
        except (OSError, SessionManagerError, RestoreTransactionError) as error:
            raise RestoreReadinessError("Unable to coordinate a quiescent snapshot.") from error

    def restore(self, replacements: dict[str, bytes]) -> None:
        """Invoke the existing transaction; the worker must exit after success."""
        self._check()
        self.manager.restore_transaction.execute(replacements)
        self._restored = True


@contextmanager
def quiescent_session(
    predecessor: dict[str, Any], *, timeout: float = 120.0,
) -> Generator[QuiescentSession, None, None]:
    """Enter from a fresh worker, after its captured GUI predecessor has exited.

    The worker must not start GUI, background, or other user-data writers, and
    must terminate after a successful restore. Unregistered external writers
    cannot be controlled by the session protocol.
    """
    _check_worker()
    wait_for_shutdown(predecessor, timeout)
    try:
        manager = UserDataManager(register_session=True, require_existing=True)
    except (OSError, ValueError, SessionManagerError, RestoreTransactionError) as error:
        raise RestoreReadinessError("Unable to register the maintenance worker.") from error
    session = QuiescentSession(manager, predecessor)
    try:
        try:
            with coordination_guard(manager.get_user_data_path()):
                manager.restore_transaction._check_exclusive(
                    manager.session_manager.session_id, recovering=False)
        except (OSError, SessionManagerError, RestoreTransactionError) as error:
            raise RestoreReadinessError("Unable to establish isolated maintenance.") from error
        yield session
    finally:
        session._closed = True
        operation_failed = sys.exc_info()[0] is not None
        try:
            manager.session_manager.release_session()
        except SessionManagerError as error:
            if operation_failed:
                # Preserve an operation's original failure if cleanup also fails.
                logger.error("Unable to release the maintenance session: %s", error)
            else:
                raise RestoreReadinessError("Unable to release the maintenance session.") from error
