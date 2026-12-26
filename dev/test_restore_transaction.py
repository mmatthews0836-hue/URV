import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from restore_transaction import RestoreTransactionError
from user_data_manager import UserDataManager


class RestoreTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "URV"
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.path)
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.store = UserDataManager()
        self.original = (self.path / "settings.json").read_bytes()
        self.policy_original = (self.path / "restore_state.json").read_bytes()
        self.staged = {
            "settings.json": b'{"search": {"scope": "restored"}}\n',
            "restore_state.json": json.dumps({
                "restore_authority": True, "restored_categories": ["settings"],
                "restore_timestamp": "2026-01-01T00:00:00+00:00", "restore_version": 1,
            }).encode("utf-8"),
        }

    def child_crash(self, point):
        script = """
import json, os, sys
from pathlib import Path
import user_data_manager as u
import restore_transaction as r
u._default_user_data_path = lambda: Path(sys.argv[1])
store = u.UserDataManager(register_session=True)
replacements = {
    'settings.json': b'{"search": {"scope": "restored"}}\\n',
    'restore_state.json': json.dumps({
        'restore_authority': True, 'restored_categories': ['settings'],
        'restore_timestamp': '2026-01-01T00:00:00+00:00', 'restore_version': 1
    }).encode('utf-8'),
}
original_write = r._write_atomic
original_state = r.RestoreTransaction._set_state
original_release = store.session_manager._release_maintenance_lock_under_guard
def write(path, data, temporary):
    original_write(path, data, temporary)
    if sys.argv[2] == 'preparing' and path.name == 'journal.json':
        os._exit(37)
    if sys.argv[2] == 'partial' and path == Path(sys.argv[1]) / 'settings.json':
        os._exit(37)
def state(self, journal, value):
    original_state(self, journal, value)
    if sys.argv[2] == value:
        os._exit(37)
r._write_atomic = write
r.RestoreTransaction._set_state = state
def release():
    original_release()
    if sys.argv[2] == 'lock_released':
        os._exit(37)
store.session_manager._release_maintenance_lock_under_guard = release
store.restore_transaction.execute(replacements)
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.path), point],
                                cwd=Path(__file__).parent, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 37, result.stderr.decode(errors="replace"))
        journal = self.path / ".restore-transaction" / "journal.json"
        self.assertTrue(journal.is_file())
        return json.loads(journal.read_text(encoding="utf-8"))

    def test_commit_and_state_transitions(self):
        self.store.session_manager.create_session()
        self.assertFalse(self.store.restore_authority.is_restore_authoritative())
        states = []
        from restore_transaction import RestoreTransaction
        original = RestoreTransaction._set_state

        def capture(transaction, journal, state):
            original(transaction, journal, state)
            states.append(state)
            self.assertEqual(json.loads(transaction.journal_path.read_text())["state"], state)

        with patch.object(RestoreTransaction, "_set_state", capture):
            self.store.restore_transaction.execute(self.staged)
        self.assertEqual(states, ["prepared", "committing", "committed"])
        self.assertEqual((self.path / "settings.json").read_bytes(), self.staged["settings.json"])
        self.assertTrue(self.store.restore_authority.is_category_authoritative("settings"))
        self.assertFalse((self.path / ".restore-transaction").exists())
        self.assertFalse(self.store.session_manager.is_maintenance_active())
        self.store.session_manager.release_session()

    def test_startup_recovery_after_interruption(self):
        for point in ("preparing", "prepared", "committing", "partial"):
            with self.subTest(point=point), tempfile.TemporaryDirectory() as name:
                root = Path(name) / "URV"
                with patch("user_data_manager._default_user_data_path", return_value=root):
                    self.path = root
                    UserDataManager()
                    original = (root / "settings.json").read_bytes()
                    policy = (root / "restore_state.json").read_bytes()
                    journal = self.child_crash(point)
                    self.assertIn(journal["state"], ("preparing", "prepared", "committing"))
                    recovered = UserDataManager(register_session=True)
                    self.assertEqual((root / "settings.json").read_bytes(), original)
                    self.assertEqual((root / "restore_state.json").read_bytes(), policy)
                    diagnostic = recovered.diagnostics()["restore_transaction"]
                    self.assertEqual(diagnostic["recovery_status"], "rolled_back")
                    self.assertEqual(diagnostic["rollback_count"], 1)
                    self.assertIsNotNone(diagnostic["last_rollback_time"])
                    self.assertFalse((root / ".restore-transaction").exists())
                    self.assertFalse(recovered.session_manager.is_maintenance_active())
                    recovered.session_manager.release_session()
                    self.assertEqual(UserDataManager().restore_transaction.diagnostics()["rollback_count"], 1)

    def test_committed_transaction_is_cleaned_not_rolled_back(self):
        for point in ("committed", "lock_released"):
            with self.subTest(point=point), tempfile.TemporaryDirectory() as name:
                root = Path(name) / "URV"
                with patch("user_data_manager._default_user_data_path", return_value=root):
                    self.path = root
                    UserDataManager()
                    self.child_crash(point)
                    recovered = UserDataManager(register_session=True)
                    self.assertEqual((root / "settings.json").read_bytes(), self.staged["settings.json"])
                    self.assertEqual(recovered.restore_transaction.diagnostics()["recovery_status"], "cleaned")
                    self.assertEqual(recovered.restore_transaction.diagnostics()["rollback_count"], 0)
                    self.assertFalse((root / ".restore-transaction").exists())
                    self.assertFalse(recovered.session_manager.is_maintenance_active())
                    recovered.session_manager.release_session()

    def test_missing_staged_file_stops_recovery_and_preserves_data(self):
        self.child_crash("partial")
        directory = self.path / ".restore-transaction"
        (directory / "staged" / "settings.json").unlink()
        before = (self.path / "settings.json").read_bytes()
        journal = (directory / "journal.json").read_bytes()
        with self.assertRaises(RestoreTransactionError):
            UserDataManager()
        self.assertEqual((self.path / "settings.json").read_bytes(), before)
        self.assertEqual((directory / "journal.json").read_bytes(), journal)
        self.assertTrue((directory / "before" / "settings.json").is_file())

    def test_corrupt_journal_stops_recovery_without_changes(self):
        self.child_crash("partial")
        journal = self.path / ".restore-transaction" / "journal.json"
        journal.write_bytes(b"{broken")
        before = (self.path / "settings.json").read_bytes()
        with self.assertRaises(RestoreTransactionError):
            UserDataManager()
        self.assertEqual(journal.read_bytes(), b"{broken")
        self.assertEqual((self.path / "settings.json").read_bytes(), before)
        diagnostic = self.store.restore_transaction.diagnostics()
        self.assertIsNone(diagnostic["active_transaction"])
        self.assertEqual(diagnostic["transaction_state"], "unknown")

    def test_invalid_staging_rolls_back_and_requires_authority(self):
        self.store.session_manager.create_session()
        for replacement in (
                {"settings.json": b'{"search": []}', "restore_state.json": self.staged["restore_state.json"]},
                {"settings.json": b'{"search": {}}'},
                {"settings.json": b"{bad", "restore_state.json": self.staged["restore_state.json"]}):
            with self.subTest(replacement=replacement), self.assertRaises(RestoreTransactionError):
                self.store.restore_transaction.execute(replacement)
            self.assertEqual((self.path / "settings.json").read_bytes(), self.original)
            self.assertEqual((self.path / "restore_state.json").read_bytes(), self.policy_original)
            self.assertFalse(self.store.session_manager.is_maintenance_active())
        self.store.session_manager.release_session()

    def test_other_session_blocks_restore_without_modifying_store(self):
        self.store.session_manager.create_session()
        other = UserDataManager()
        other.session_manager.create_session()
        with self.assertRaises(RestoreTransactionError):
            self.store.restore_transaction.execute(self.staged)
        self.assertEqual((self.path / "settings.json").read_bytes(), self.original)
        self.assertFalse((self.path / ".restore-transaction").exists())
        other.session_manager.release_session()
        self.store.session_manager.release_session()

    def test_pending_cleanup_keeps_session_evidence(self):
        from session_manager import SessionManagerError

        self.store.session_manager.create_session()
        with patch.object(self.store.restore_transaction, "_cleanup", side_effect=RestoreTransactionError("test")):
            with self.assertRaises(RestoreTransactionError):
                self.store.restore_transaction.execute(self.staged)
        self.assertEqual(self.store.restore_transaction.diagnostics()["transaction_state"], "committed")
        with self.assertRaises(SessionManagerError):
            self.store.session_manager.release_session()
        self.assertIsNotNone(self.store.session_manager.session_id)

    def test_startup_is_blocked_while_transaction_is_in_progress(self):
        root = Path(self.temporary.name)
        ready, release = root / "ready", root / "release"
        script = """
import json, sys, time
from pathlib import Path
import user_data_manager as u
import restore_transaction as r
u._default_user_data_path = lambda: Path(sys.argv[1])
store = u.UserDataManager(register_session=True)
original = r.RestoreTransaction._set_state
def state(self, journal, value):
    original(self, journal, value)
    if value == 'prepared':
        Path(sys.argv[2]).touch()
        while not Path(sys.argv[3]).exists():
            time.sleep(0.01)
r.RestoreTransaction._set_state = state
policy = json.dumps({'restore_authority': True, 'restored_categories': ['settings'],
                     'restore_timestamp': '2026-01-01T00:00:00+00:00', 'restore_version': 1}).encode()
store.restore_transaction.execute({'settings.json': b'{}', 'restore_state.json': policy})
store.session_manager.release_session()
"""
        child = subprocess.Popen([sys.executable, "-c", script, str(self.path), str(ready), str(release)],
                                 cwd=Path(__file__).parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 30
            while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(ready.exists(), "Restore did not reach the prepared state.")
            with self.assertRaises(OSError):
                UserDataManager(register_session=True)
            self.assertEqual((self.path / "settings.json").read_bytes(), self.original)
        finally:
            release.touch()
            output, error = child.communicate(timeout=30)
            self.assertEqual(child.returncode, 0, output + error)

    def test_missing_before_image_stops_recovery(self):
        self.child_crash("partial")
        directory = self.path / ".restore-transaction"
        (directory / "before" / "restore_state.json").unlink()
        before = (self.path / "settings.json").read_bytes()
        with self.assertRaises(RestoreTransactionError):
            UserDataManager()
        self.assertEqual((self.path / "settings.json").read_bytes(), before)
        self.assertTrue((directory / "journal.json").exists())

    def test_unverifiable_session_blocks_recovery(self):
        self.child_crash("partial")
        journal = self.path / ".restore-transaction" / "journal.json"
        before = (self.path / "settings.json").read_bytes()
        with patch("restore_transaction._verified_dead", return_value=False):
            with self.assertRaises(RestoreTransactionError):
                UserDataManager()
        self.assertTrue(journal.exists())
        self.assertEqual((self.path / "settings.json").read_bytes(), before)
        recovered = UserDataManager()
        self.assertEqual(recovered.restore_transaction.diagnostics()["rollback_count"], 1)

    def test_orphan_artifacts_without_journal_are_preserved(self):
        directory = self.path / ".restore-transaction"
        directory.mkdir()
        evidence = directory / "unexpected"
        evidence.write_bytes(b"evidence")
        reopened = UserDataManager()
        self.assertEqual(reopened.restore_transaction.diagnostics()["recovery_status"], "orphaned")
        self.assertEqual(evidence.read_bytes(), b"evidence")
        reopened.session_manager.create_session()
        with self.assertRaises(RestoreTransactionError):
            reopened.restore_transaction.execute(self.staged)
        reopened.session_manager.release_session()

    def test_interrupted_rollback_retries_idempotently(self):
        self.child_crash("partial")
        script = """
import os, sys
from pathlib import Path
import user_data_manager as u
import restore_transaction as r
u._default_user_data_path = lambda: Path(sys.argv[1])
original = r._write_atomic
def write(path, data, temporary):
    original(path, data, temporary)
    if path == Path(sys.argv[1]) / 'settings.json':
        os._exit(37)
r._write_atomic = write
u.UserDataManager()
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.path)],
                                cwd=Path(__file__).parent, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 37, result.stderr.decode(errors="replace"))
        journal = self.path / ".restore-transaction" / "journal.json"
        self.assertEqual(json.loads(journal.read_text())["state"], "rollback_required")
        recovered = UserDataManager()
        self.assertEqual((self.path / "settings.json").read_bytes(), self.original)
        self.assertEqual((self.path / "restore_state.json").read_bytes(), self.policy_original)
        self.assertEqual(recovered.restore_transaction.diagnostics()["rollback_count"], 1)

    def test_interrupted_rollback_count_is_not_duplicated(self):
        self.child_crash("partial")
        script = """
import os, sys
from pathlib import Path
import user_data_manager as u
import restore_transaction as r
u._default_user_data_path = lambda: Path(sys.argv[1])
original = r._write_json
def write(path, data):
    original(path, data)
    if path.name == r.HISTORY:
        os._exit(37)
r._write_json = write
u.UserDataManager()
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.path)],
                                cwd=Path(__file__).parent, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 37, result.stderr.decode(errors="replace"))
        recovered = UserDataManager()
        self.assertEqual(recovered.restore_transaction.diagnostics()["rollback_count"], 1)
        self.assertEqual((self.path / "settings.json").read_bytes(), self.original)

    def test_corrupt_journal_stops_gui_before_store_initialization(self):
        import desktop_app

        self.child_crash("partial")
        journal = self.path / ".restore-transaction" / "journal.json"
        journal.write_bytes(b"{broken")
        missing = self.path / "products.json"
        missing.unlink()
        with (patch.object(desktop_app, "QApplication"),
              patch.object(desktop_app, "QIcon"),
              patch.object(desktop_app, "StartupSplash"),
              patch.object(desktop_app, "_validate_runtime_resources"),
              patch.object(desktop_app, "QMessageBox") as message_box,
              patch.object(desktop_app, "_prepare_startup_settings") as prepare):
            self.assertEqual(desktop_app.main([]), 1)
            message_box.critical.assert_called_once()
            prepare.assert_not_called()
        self.assertFalse(missing.exists())
        self.assertEqual(journal.read_bytes(), b"{broken")

    def test_failed_commit_rolls_back_all_supported_files_exactly(self):
        from restore_transaction import FILES
        import restore_transaction

        self.store.session_manager.create_session()
        originals = {name: (self.path / name).read_bytes() for name in FILES}
        replacements = dict(originals)
        replacements["settings.json"] = b'{"search": {"scope": "new"}}\n'
        replacements["notes.json"] = b'{"products": {"test": "\\u00e9"}, "records": {}, "sequences": {}}\n'
        replacements["restore_state.json"] = json.dumps({
            "restore_authority": True,
            "restored_categories": ["settings", "notes", "records", "products", "applications"],
            "restore_timestamp": "2026-01-01T00:00:00+00:00", "restore_version": 1,
        }).encode()
        source = Path(self.temporary.name) / "source.txt"
        source.write_bytes(b"source remains unchanged")
        real_replace = restore_transaction._replace
        failed = False

        def fail_after_replace(source_path, target_path):
            nonlocal failed
            real_replace(source_path, target_path)
            if target_path == self.path / "notes.json" and not failed:
                failed = True
                raise OSError("injected failure")

        with patch("restore_transaction._replace", side_effect=fail_after_replace):
            with self.assertRaises(RestoreTransactionError):
                self.store.restore_transaction.execute(replacements)
        self.assertTrue(failed)
        self.assertEqual({name: (self.path / name).read_bytes() for name in FILES}, originals)
        self.assertEqual(source.read_bytes(), b"source remains unchanged")
        self.assertEqual(self.store.restore_transaction.diagnostics()["rollback_count"], 1)
        self.store.session_manager.release_session()


if __name__ == "__main__":
    unittest.main()
