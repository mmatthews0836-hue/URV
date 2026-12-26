import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).parent

PARENT = r"""
import json, sys
from pathlib import Path
import user_data_manager as u
from restore_readiness import capture_session
u._default_user_data_path = lambda: Path(sys.argv[1]) / 'store'
store = u.UserDataManager(register_session=True)
print(json.dumps(capture_session(store)), flush=True)
sys.stdin.readline()
store.update_preferences({'search': {'scope': 'Current Document'}})
store.session_manager.release_session()
"""

WORKER = r"""
import json, sys
from pathlib import Path
from PySide6.QtCore import QSettings
import user_data_manager as u
from restore_readiness import quiescent_session
root = Path(sys.argv[1])
u._default_user_data_path = lambda: root / 'store'
predecessor = json.loads(sys.argv[2])
with quiescent_session(predecessor, timeout=10) as session:
    settings = QSettings(str(root / 'legacy.ini'), QSettings.Format.IniFormat)
    snapshot = session.snapshot(settings)
    (root / 'snapshot.json').write_text(snapshot['settings.json'].decode(), encoding='utf-8')
    if sys.argv[3] == 'restore':
        state = json.dumps({
            'restore_authority': True, 'restored_categories': ['settings'],
            'restore_timestamp': '2026-01-01T00:00:00+00:00', 'restore_version': 1,
        }).encode()
        session.restore({'settings.json': b'{"search":{"scope":"All Loaded Applications"}}',
                         'restore_state.json': state})
"""


class RestoreReadinessTests(unittest.TestCase):
    def test_worker_waits_for_shutdown_then_snapshots_and_restores(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            parent = subprocess.Popen(
                [sys.executable, "-u", "-c", PARENT, str(root)], cwd=ROOT,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                lease = parent.stdout.readline().strip()
                self.assertTrue(lease, parent.stderr.read() if parent.poll() is not None else "No session")
                worker = subprocess.Popen(
                    [sys.executable, "-u", "-c", WORKER, str(root), lease, "restore"], cwd=ROOT,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                try:
                    time.sleep(0.5)
                    self.assertIsNone(worker.poll())
                    self.assertFalse((root / "snapshot.json").exists())
                    parent.communicate(input="close\n", timeout=10)
                    self.assertEqual(parent.returncode, 0)
                    stdout, stderr = worker.communicate(timeout=20)
                    self.assertEqual(worker.returncode, 0, stdout + stderr)
                finally:
                    if worker.poll() is None:
                        worker.kill()
                        worker.communicate()
                snapshot = json.loads((root / "snapshot.json").read_text(encoding="utf-8"))
                self.assertEqual(snapshot["search"]["scope"], "Current Document")
                result = json.loads((root / "store" / "settings.json").read_text(encoding="utf-8"))
                self.assertEqual(result["search"]["scope"], "All Loaded Applications")
                self.assertTrue(json.loads((root / "store" / "restore_state.json").read_text())["restore_authority"])
            finally:
                if parent.poll() is None:
                    parent.kill()
                    parent.communicate()

    def test_live_and_unverifiable_predecessors_fail_closed(self):
        from restore_readiness import RestoreReadinessError, capture_session, wait_for_shutdown
        import user_data_manager as u
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as name:
            with patch.object(u, "_default_user_data_path", return_value=Path(name) / "store"):
                store = u.UserDataManager(register_session=True)
                lease = capture_session(store)
                with self.assertRaises(RestoreReadinessError):
                    wait_for_shutdown(lease, 0)
                lease["pid"] += 1
                lease["host"] = "unverifiable-other-host"
                with self.assertRaises(RestoreReadinessError):
                    wait_for_shutdown(lease, 0)
                store.session_manager.release_session()

    def test_other_live_session_blocks_worker(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            first = subprocess.Popen(
                [sys.executable, "-u", "-c", PARENT, str(root)], cwd=ROOT,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            second = None
            try:
                lease = first.stdout.readline().strip()
                first.communicate(input="close\n", timeout=10)
                self.assertEqual(first.returncode, 0)
                second = subprocess.Popen(
                    [sys.executable, "-u", "-c", PARENT, str(root)], cwd=ROOT,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                self.assertTrue(second.stdout.readline().strip())
                original = (root / "store" / "settings.json").read_bytes()
                worker = subprocess.run(
                    [sys.executable, "-u", "-c", WORKER, str(root), lease, "restore"], cwd=ROOT,
                    capture_output=True, text=True, timeout=20,
                )
                self.assertNotEqual(worker.returncode, 0)
                self.assertIn("Unable to establish isolated maintenance", worker.stderr)
                self.assertFalse((root / "snapshot.json").exists())
                self.assertEqual((root / "store" / "settings.json").read_bytes(), original)
            finally:
                if first.poll() is None:
                    first.kill()
                    first.communicate()
                if second is not None and second.poll() is None:
                    second.communicate(input="close\n", timeout=10)

    def test_threads_block_worker_readiness(self):
        import threading
        from restore_readiness import RestoreReadinessError, _check_worker
        stop = threading.Event()
        thread = threading.Thread(target=stop.wait)
        thread.start()
        try:
            with self.assertRaises(RestoreReadinessError):
                _check_worker()
        finally:
            stop.set()
            thread.join()

    def test_worker_initialization_does_not_replace_missing_store_files(self):
        import user_data_manager as u
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "store"
            with patch.object(u, "_default_user_data_path", return_value=path):
                u.UserDataManager()
                (path / "notes.json").unlink()
                with self.assertRaisesRegex(OSError, "notes.json"):
                    u.UserDataManager(register_session=True, require_existing=True)
                self.assertFalse((path / "notes.json").exists())
                self.assertFalse((path / "sessions.json").exists())


if __name__ == "__main__":
    unittest.main()
