import json
import errno
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import UUID

from session_manager import (
    SessionManager, SessionManagerError, _darwin_process_token, _darwin_verified_dead,
)
from user_data_manager import UserDataManager


class DarwinProcessIdentityTests(unittest.TestCase):
    def test_libproc_birth_identity_requires_a_complete_matching_snapshot(self):
        import ctypes
        from types import SimpleNamespace

        class Query:
            def __init__(self, result_size=True, returned_pid=42):
                self.result_size = result_size
                self.returned_pid = returned_pid

            def __call__(self, pid, flavor, argument, pointer, size):
                info = pointer._obj
                info.pid = self.returned_pid
                info.start_sec = 1700000000
                info.start_usec = 123456
                return size if self.result_size else 0

        with patch.object(ctypes, "CDLL", return_value=SimpleNamespace(proc_pidinfo=Query())):
            self.assertEqual(_darwin_process_token(42), "darwin:1700000000:123456")
        for query in (Query(result_size=False), Query(returned_pid=43)):
            with self.subTest(query=query), \
                 patch.object(ctypes, "CDLL", return_value=SimpleNamespace(proc_pidinfo=query)):
                self.assertIsNone(_darwin_process_token(42))

    def test_death_verification_fails_closed_and_detects_pid_reuse(self):
        token = "darwin:1700000000:123456"
        with patch("session_manager._darwin_process_token", return_value=token):
            self.assertFalse(_darwin_verified_dead(42, token))
        with patch("session_manager._darwin_process_token", return_value="darwin:1700000001:0"):
            self.assertTrue(_darwin_verified_dead(42, token))
        with patch("session_manager._darwin_process_token", return_value=None):
            with patch("session_manager.os.kill", side_effect=ProcessLookupError(errno.ESRCH, "missing")):
                self.assertTrue(_darwin_verified_dead(42, token))
                self.assertFalse(_darwin_verified_dead(42, "invalid"))
            with patch("session_manager.os.kill", side_effect=PermissionError(errno.EPERM, "denied")):
                self.assertFalse(_darwin_verified_dead(42, token))
            with patch("session_manager.os.kill", return_value=None):
                self.assertFalse(_darwin_verified_dead(42, token))

    def test_restore_uses_the_same_macos_death_verifier(self):
        import socket
        import restore_transaction

        entry = {"host": socket.gethostname(), "pid": 42, "process_token": "darwin:1700000000:1"}
        with patch.object(restore_transaction.sys, "platform", "darwin"), \
             patch("session_manager._darwin_verified_dead", return_value=False) as verify:
            self.assertFalse(restore_transaction._verified_dead(entry))
            verify.assert_called_once_with(42, entry["process_token"])
        with patch.object(restore_transaction.sys, "platform", "darwin"), \
             patch("session_manager._darwin_verified_dead", return_value=True):
            self.assertTrue(restore_transaction._verified_dead(entry))

    @unittest.skipUnless(sys.platform == "darwin", "Requires macOS libproc")
    def test_live_and_exited_child_identity(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            token = _darwin_process_token(child.pid)
            self.assertIsNotNone(token)
            self.assertFalse(_darwin_verified_dead(child.pid, token))
        finally:
            child.terminate()
            child.wait(timeout=10)
        self.assertTrue(_darwin_verified_dead(child.pid, token))


class SessionManagerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "URV"
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.path)
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.store = UserDataManager()
        self.manager = self.store.session_manager

    def test_registration_release_and_diagnostics(self):
        identifier = self.manager.create_session()
        self.assertEqual(str(UUID(identifier)), identifier)
        self.assertEqual(self.manager.create_session(), identifier)
        second = SessionManager(self.store)
        other = second.create_session()
        sessions = self.manager.list_sessions()
        self.assertEqual({entry["session_id"] for entry in sessions}, {identifier, other})
        self.assertTrue(all(not entry["stale"] for entry in sessions))
        diagnostic = self.store.diagnostics()["session_manager"]
        self.assertEqual(diagnostic["active_session_count"], 2)
        self.assertEqual(diagnostic["stale_session_count"], 0)
        self.assertEqual(diagnostic["current_session_id"], identifier)
        self.assertEqual(diagnostic["maintenance_status"], "unlocked")
        self.assertIn("active: 2", self.manager.diagnostic_summary())
        second.release_session()
        self.manager.release_session()
        self.assertEqual(self.manager.list_sessions(), [])
        self.assertIsNone(self.manager.session_id)

    def test_maintenance_contention_and_ownership(self):
        owner = self.manager.create_session()
        other = SessionManager(self.store)
        other.create_session()
        self.manager.acquire_maintenance_lock("backup")
        self.assertTrue(other.is_maintenance_active())
        newcomer = SessionManager(self.store)
        newcomer.create_session()
        newcomer.release_session()
        diagnostic = other.diagnostics()
        self.assertEqual(diagnostic["maintenance_status"], "backup")
        self.assertEqual(diagnostic["lock_owner"], owner)
        with self.assertRaises(SessionManagerError):
            other.acquire_maintenance_lock("restore")
        with self.assertRaises(SessionManagerError):
            other.release_maintenance_lock()
        with self.assertRaises(SessionManagerError):
            self.manager.release_session()
        self.assertTrue(self.manager.is_maintenance_active())
        self.manager.release_maintenance_lock()
        other.acquire_maintenance_lock("migration")
        other.release_maintenance_lock()
        other.release_session()
        self.manager.release_session()

    def test_unverifiable_process_is_stale_and_not_removed(self):
        identifier = self.manager.create_session()
        before = (self.path / "sessions.json").read_bytes()
        with patch("session_manager._process_token", return_value=None):
            self.assertTrue(self.manager.list_sessions()[0]["stale"])
            diagnostic = self.manager.diagnostics()
            self.assertEqual((diagnostic["active_session_count"], diagnostic["stale_session_count"]), (0, 1))
            with self.assertRaises(SessionManagerError):
                self.manager.acquire_maintenance_lock("restore")
        with patch("session_manager._process_token", return_value="different-birth-identity"):
            self.assertTrue(self.manager.list_sessions()[0]["stale"])
        self.assertEqual((self.path / "sessions.json").read_bytes(), before)
        self.assertEqual(self.manager.list_sessions()[0]["session_id"], identifier)
        self.manager.release_session()

    def test_corrupt_store_is_preserved_and_never_appears_unlocked(self):
        path = self.path / "sessions.json"
        for damaged in (b"{broken", b'{"active_sessions": [], "active_sessions": []}',
                        b'{"version": 1, "active_sessions": [], "maintenance_lock": []}',
                        b'{"version": 1, "active_sessions": [], "maintenance_lock": '
                        b'{"operation":"backup","owner_session_id":[],"acquired_utc":null}}',
                        b'{"version": 2, "active_sessions": [], "maintenance_lock": null}'):
            with self.subTest(damaged=damaged):
                path.write_bytes(damaged)
                manager = SessionManager(self.store)
                with self.assertRaises(SessionManagerError):
                    manager.create_session()
                with self.assertRaises(SessionManagerError):
                    manager.acquire_maintenance_lock("backup")
                with self.assertRaises(SessionManagerError):
                    manager.is_maintenance_active()
                diagnostic = manager.diagnostics()
                self.assertEqual(diagnostic["status"], "unavailable")
                self.assertEqual(diagnostic["maintenance_status"], "unknown")
                self.assertIsNotNone(diagnostic["last_error"])
                self.assertEqual(path.read_bytes(), damaged)

    def test_failed_registration_is_reported_without_claiming_session(self):
        with patch.object(self.store, "save_json", return_value=False):
            with self.assertRaises(SessionManagerError):
                self.manager.create_session()
        self.assertIsNone(self.manager.session_id)
        self.assertIn("Unable to save", self.manager.diagnostics()["last_error"])

    def test_deleted_live_store_fails_closed(self):
        self.manager.create_session()
        path = self.path / "sessions.json"
        path.unlink()
        with self.assertRaises(SessionManagerError):
            self.manager.acquire_maintenance_lock("backup")
        self.assertFalse(path.exists())
        self.assertEqual(self.manager.diagnostics()["maintenance_status"], "unknown")

    def test_crashed_process_stays_stale_and_lock_remains_held(self):
        script = (
            "from pathlib import Path; import user_data_manager as u; "
            f"u._default_user_data_path=lambda:Path({str(self.path)!r}); "
            "s=u.UserDataManager().session_manager; s.create_session(); "
            "s.acquire_maintenance_lock('restore')"
        )
        subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).parent,
                       check=True, capture_output=True, timeout=30)
        self.manager.create_session()
        sessions = self.manager.list_sessions()
        self.assertEqual(sum(session["stale"] for session in sessions), 1)
        self.assertTrue(self.manager.is_maintenance_active())
        self.assertEqual(self.manager.diagnostics()["maintenance_status"], "restore")
        with self.assertRaises(SessionManagerError):
            self.manager.acquire_maintenance_lock("backup")
        self.manager.release_session()
        self.assertEqual(len(self.manager.list_sessions()), 1)

    def test_cross_process_maintenance_contention(self):
        ready = Path(self.temporary.name) / "ready"
        script = (
            "from pathlib import Path; import sys; import user_data_manager as u; "
            f"u._default_user_data_path=lambda:Path({str(self.path)!r}); "
            "s=u.UserDataManager().session_manager; s.create_session(); "
            "s.acquire_maintenance_lock('backup'); "
            f"Path({str(ready)!r}).write_text('ready'); "
            "sys.stdin.readline(); s.release_maintenance_lock(); s.release_session()"
        )
        process = subprocess.Popen([sys.executable, "-c", script], cwd=Path(__file__).parent,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True)
        try:
            deadline = time.monotonic() + 30
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(ready.exists(), "Child did not acquire the maintenance lock.")
            self.manager.create_session()
            self.assertEqual(self.manager.diagnostics()["active_session_count"], 2)
            with self.assertRaises(SessionManagerError):
                self.manager.acquire_maintenance_lock("restore")
            output, error = process.communicate("\n", timeout=30)
            self.assertEqual(process.returncode, 0, output + error)
            self.manager.acquire_maintenance_lock("restore")
            self.manager.release_maintenance_lock()
            self.manager.release_session()
        finally:
            if process.poll() is None:
                process.communicate("\n", timeout=30)

    def test_simultaneous_processes_have_one_maintenance_owner(self):
        root = Path(self.temporary.name)
        gate, release = root / "start", root / "release"
        script = """
import sys, time
from pathlib import Path
import user_data_manager as u
from session_manager import SessionManagerError
path, root, name = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
u._default_user_data_path = lambda: path
manager = u.UserDataManager().session_manager
manager.create_session()
(root / ('ready' + name)).touch()
while not (root / 'start').exists():
    time.sleep(0.01)
try:
    manager.acquire_maintenance_lock('backup')
    acquired = True
except SessionManagerError:
    acquired = False
(root / ('result' + name)).write_text('acquired' if acquired else 'busy')
while not (root / 'release').exists():
    time.sleep(0.01)
if acquired:
    manager.release_maintenance_lock()
manager.release_session()
"""
        processes = [
            subprocess.Popen([sys.executable, "-c", script, str(self.path), str(root), str(index)],
                             cwd=Path(__file__).parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for index in range(2)
        ]
        try:
            deadline = time.monotonic() + 30
            while not all((root / ("ready" + str(i))).exists() for i in range(2)):
                if time.monotonic() > deadline or any(p.poll() is not None for p in processes):
                    self.fail("Concurrent sessions failed to start.")
                time.sleep(0.02)
            gate.touch()
            deadline = time.monotonic() + 30
            while not all((root / ("result" + str(i))).exists() for i in range(2)):
                if time.monotonic() > deadline or any(p.poll() is not None for p in processes):
                    self.fail("Concurrent maintenance attempts did not complete.")
                time.sleep(0.02)
            outcomes = [(root / ("result" + str(i))).read_text() for i in range(2)]
            self.assertCountEqual(outcomes, ["acquired", "busy"])
        finally:
            gate.touch()
            release.touch()
            for process in processes:
                output, error = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 0, output + error)


class SessionStartupTests(unittest.TestCase):
    def test_startup_registers_and_releases_session(self):
        import desktop_app

        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "URV"
            observed = []

            def run_gui(*args):
                manager = args[6].session_manager
                observed.append(manager.diagnostics())
                return 0

            with (patch("user_data_manager._default_user_data_path", return_value=path),
                  patch.object(desktop_app, "QApplication"),
                  patch.object(desktop_app, "QIcon"),
                  patch.object(desktop_app, "StartupSplash"),
                  patch.object(desktop_app, "_validate_runtime_resources"),
                  patch.object(desktop_app, "QSettings"),
                  patch.object(desktop_app, "_prepare_startup_settings"),
                  patch.object(desktop_app, "_run_gui", side_effect=run_gui)):
                self.assertEqual(desktop_app.main([]), 0)
            self.assertEqual(observed[0]["active_session_count"], 1)
            self.assertIsNotNone(observed[0]["current_session_id"])
            self.assertEqual(json.loads((path / "sessions.json").read_text())["active_sessions"], [])

    def test_startup_stops_if_registration_fails(self):
        import desktop_app

        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "URV"
            path.mkdir()
            (path / "sessions.json").write_text("{invalid", encoding="utf-8")
            with (patch("user_data_manager._default_user_data_path", return_value=path),
                  patch.object(desktop_app, "QApplication"),
                  patch.object(desktop_app, "QIcon"),
                  patch.object(desktop_app, "StartupSplash"),
                  patch.object(desktop_app, "_validate_runtime_resources"),
                  patch.object(desktop_app, "QSettings"),
                  patch.object(desktop_app, "_prepare_startup_settings"),
                  patch.object(desktop_app, "QMessageBox") as message_box,
                  patch.object(desktop_app, "_run_gui") as run_gui):
                self.assertEqual(desktop_app.main([]), 1)
                message_box.critical.assert_called_once()
                run_gui.assert_not_called()
            self.assertEqual((path / "sessions.json").read_text(), "{invalid")

    def test_startup_error_releases_registered_session(self):
        import desktop_app

        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "URV"
            with (patch("user_data_manager._default_user_data_path", return_value=path),
                  patch.object(desktop_app, "QApplication"),
                  patch.object(desktop_app, "QIcon"),
                  patch.object(desktop_app, "StartupSplash"),
                  patch.object(desktop_app, "_validate_runtime_resources"),
                  patch.object(desktop_app, "QSettings"),
                  patch.object(desktop_app, "_prepare_startup_settings"),
                  patch.object(desktop_app, "_run_gui", side_effect=RuntimeError("test"))):
                with self.assertRaises(RuntimeError):
                    desktop_app.main([])
            self.assertEqual(json.loads((path / "sessions.json").read_text())["active_sessions"], [])


if __name__ == "__main__":
    unittest.main()
