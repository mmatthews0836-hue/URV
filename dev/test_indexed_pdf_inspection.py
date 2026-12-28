"""Focused R2 validation for indexed PDF inspection, caching and eCTD loading."""

from contextlib import redirect_stdout
import io
import json
import os
import os as _os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pypdf import PdfReader, PdfWriter
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import desktop_app as desktop_app_module
import metadata_cache
from metadata_cache import MetadataCache
from desktop_app import (
    ApplicationLibraryPanel, EctdWindow, IndexedPdfInspectionRequest,
    IndexedPdfInspectionWorker, SubmissionParseDialog, inspect_indexed_pdf_entries,
)
from pdf_test_fixtures import text_pdf
from submission_model import load_submission
from test_document_lifecycle import leaf, write_sequence
from test_pdf_restoration import ESTAR_DATASETS, xfa_pdf
from user_data_manager import UserDataManager


def estar_pdf():
    return xfa_pdf(ESTAR_DATASETS, title="electronic Submission Template And Resource")


def encrypted_pdf(data: bytes, password: str) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    writer.encrypt(password, algorithm="AES-256")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


class InspectIndexedPdfEntriesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.plain = self.root / "plain.pdf"
        self.plain.write_bytes(text_pdf("Standard cover letter"))
        self.estar = self.root / "estar.pdf"
        self.estar.write_bytes(estar_pdf())
        self.missing = self.root / "missing.pdf"
        self.corrupt = self.root / "corrupt.pdf"
        self.corrupt.write_bytes(b"not a pdf")
        self.empty = self.root / "empty.pdf"
        self.empty.write_bytes(b"")

    def entries(self):
        return [
            {"path": str(self.plain), "cached": None},
            {"path": str(self.estar), "cached": None},
            {"path": str(self.missing), "cached": None},
            {"path": str(self.corrupt), "cached": None},
            {"path": str(self.empty), "cached": None},
        ]

    def test_standard_estar_missing_corrupt_empty_and_unchanged_sources(self):
        originals = {path: path.read_bytes() for path in (self.plain, self.estar, self.corrupt, self.empty)}
        progress = []
        results = inspect_indexed_pdf_entries(self.entries(), progress.append)
        self.assertEqual(progress, [1, 2, 3, 4, 5])
        self.assertEqual(len(results), 5)
        plain, estar, missing, corrupt, empty = results
        self.assertEqual((plain["status"], plain["detected"]), ("checked", False))
        self.assertEqual(plain["stamp"], [self.plain.stat().st_mtime_ns, self.plain.stat().st_size])
        self.assertEqual((estar["status"], estar["detected"]), ("checked", True))
        self.assertEqual(estar["stamp"], [self.estar.stat().st_mtime_ns, self.estar.stat().st_size])
        self.assertEqual(missing, {"status": "missing"})
        for result in (corrupt, empty):
            self.assertEqual(result["status"], "error")
            self.assertTrue(result["error"])
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)

    def test_encrypted_pdfs_are_handled_without_exceptions(self):
        locked = self.root / "locked.pdf"
        locked.write_bytes(encrypted_pdf(text_pdf("secret"), "secret"))
        results = inspect_indexed_pdf_entries([{"path": str(locked), "cached": None}])
        self.assertEqual(results[0]["status"], "error")
        self.assertIn("password", results[0]["error"].lower())

        open_encrypted = self.root / "open-encrypted.pdf"
        open_encrypted.write_bytes(encrypted_pdf(text_pdf("open"), ""))
        results = inspect_indexed_pdf_entries([{"path": str(open_encrypted), "cached": None}])
        self.assertEqual(results[0]["status"], "checked")
        self.assertFalse(results[0]["detected"])

    def test_bounded_multi_page_pdf_and_multiple_sources(self):
        pages = ["Page {}\n{}".format(number, "text " * 20) for number in range(12)]
        large = self.root / "bounded.pdf"
        large.write_bytes(text_pdf(*pages))
        original = large.read_bytes()
        entries = [{"path": str(large), "cached": None}] + [
            {"path": str(self.plain), "cached": None} for _ in range(9)
        ]
        results = inspect_indexed_pdf_entries(entries)
        self.assertEqual(len(results), 10)
        self.assertTrue(all(result["status"] == "checked" for result in results))
        self.assertTrue(all(result["detected"] is False for result in results))
        self.assertEqual(large.read_bytes(), original)

    def test_invalid_requests_and_entries_raise_value_error(self):
        for request in ({}, "not a list", None):
            with self.assertRaises(ValueError):
                inspect_indexed_pdf_entries(request)
        for entry in ({}, {"path": 4}, "plain.pdf"):
            with self.assertRaises(ValueError):
                inspect_indexed_pdf_entries([entry])

    def test_cache_hit_reuse_and_invalid_cache_entries(self):
        first = inspect_indexed_pdf_entries([{"path": str(self.estar), "cached": None}])[0]
        stamp = first["stamp"]
        with patch("desktop_app.inspect_estar", side_effect=AssertionError("must not inspect")):
            hit = inspect_indexed_pdf_entries([
                {"path": str(self.estar), "cached": [stamp, True]},
            ])
        self.assertEqual(hit, [{"status": "checked", "stamp": stamp, "detected": True}])

        for cached in (
            None,
            [[1, 2], "yes"],
            [[True, stamp[1]], True],
            [[stamp[0], stamp[1], 0], True],
            [[stamp[0] + 1, stamp[1]], True],
            [stamp, 1],
        ):
            with patch("desktop_app.inspect_estar", return_value=None) as inspect:
                result = inspect_indexed_pdf_entries([{"path": str(self.estar), "cached": cached}])
            inspect.assert_called_once()
            self.assertEqual(result[0]["detected"], False)

        with patch("desktop_app.inspect_estar", side_effect=AssertionError("must not inspect")):
            missing = inspect_indexed_pdf_entries([
                {"path": str(self.missing), "cached": [stamp, True]},
            ])
        self.assertEqual(missing, [{"status": "missing"}])

    def test_modified_pdf_invalidates_cache(self):
        first = inspect_indexed_pdf_entries([{"path": str(self.estar), "cached": None}])[0]
        self.assertTrue(first["detected"])
        changed = self.root / "changing.pdf"
        changed.write_bytes(text_pdf("plain initially"))
        initial = inspect_indexed_pdf_entries([{"path": str(changed), "cached": None}])[0]
        self.assertFalse(initial["detected"])
        changed.write_bytes(estar_pdf())
        updated = inspect_indexed_pdf_entries([
            {"path": str(changed), "cached": [initial["stamp"], initial["detected"]]},
        ])[0]
        self.assertTrue(updated["detected"])
        self.assertNotEqual(updated["stamp"], initial["stamp"])

        # A timestamp-only change also invalidates the cached classification.
        stat = self.plain.stat()
        _os.utime(self.plain, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
        with patch("desktop_app.inspect_estar", return_value=None) as inspect:
            refreshed = inspect_indexed_pdf_entries([
                {"path": str(self.plain), "cached": [[stat.st_mtime_ns, stat.st_size], True]},
            ])
        inspect.assert_called_once()
        self.assertFalse(refreshed[0]["detected"])
        self.assertEqual(refreshed[0]["stamp"][0], stat.st_mtime_ns + 1_000_000)

    def test_worker_entry_point_request_response_and_errors(self):
        originals = {path: path.read_bytes() for path in (self.plain, self.estar)}
        request = [
            {"path": str(self.plain), "cached": None},
            {"path": str(self.estar), "cached": None},
            {"path": str(self.missing), "cached": None},
            {"path": str(self.corrupt), "cached": None},
        ]
        completed = self.run_worker(json.dumps(request))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        lines = [json.loads(line) for line in completed.stdout.splitlines()]
        self.assertEqual([line.get("processed") for line in lines[:-1]], [1, 2, 3, 4])
        results = lines[-1]["results"]
        self.assertEqual([result["status"] for result in results],
                         ["checked", "checked", "missing", "error"])
        self.assertEqual([results[0]["detected"], results[1]["detected"]], [False, True])
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)

        for payload in ("not json", "{}", '[{"path": 4}]'):
            failed = self.run_worker(payload)
            self.assertEqual(failed.returncode, 1)
            message = json.loads(failed.stdout.splitlines()[-1])
            self.assertIn("error", message)
            self.assertTrue(message["error"])

    def run_worker(self, payload: str):
        command = [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")),
                   "--indexed-pdf-inspection-worker"]
        environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(command, input=payload, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60, env=environment, text=True)


class IndexedPdfEctdLoadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patch("user_data_manager._default_user_data_path",
              return_value=self.root / "store").start()
        self.addCleanup(patch.stopall)
        self.manager = UserDataManager()
        self.application_root = self.root / "nda123456"
        write_sequence(
            self.application_root, "0000",
            m2=leaf("plain", "new", "plain.pdf", title="Plain PDF") +
               leaf("estar", "new", "estar.pdf", title="eSTAR PDF"),
        )
        self.plain = self.application_root / "0000" / "plain.pdf"
        self.estar = self.application_root / "0000" / "estar.pdf"
        self.plain.write_bytes(text_pdf("plain indexed pdf"))
        self.estar.write_bytes(estar_pdf())
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.settings.setValue("license/tier", "professional")

    def window(self):
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
        self.addCleanup(self.close_window, window)
        return window

    @staticmethod
    def close_window(window):
        window.close()
        window.deleteLater()
        QTest.qWait(20)

    def model(self):
        return load_submission(self.application_root)

    @staticmethod
    def tree_texts(item):
        texts = [item.text(0)]
        for index in range(item.childCount()):
            texts.extend(IndexedPdfEctdLoadingTests.tree_texts(item.child(index)))
        return texts

    def test_synchronous_ectd_loading_inspects_pdf_cache_and_sources(self):
        originals = (self.plain.read_bytes(), self.estar.read_bytes())
        window = self.window()
        model = self.model()
        window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        self.assertEqual(state.indexed_estar_errors, [])
        self.assertEqual([path.name for path, _sequence in state.indexed_estar_sources],
                         ["estar.pdf"])
        self.assertEqual(state.indexed_estar_sources[0][1].number, "0000")
        self.assertEqual(window._estar_index_cache[self.plain],
                         ((self.plain.stat().st_mtime_ns, self.plain.stat().st_size), False))
        self.assertEqual(window._estar_index_cache[self.estar],
                         ((self.estar.stat().st_mtime_ns, self.estar.stat().st_size), True))
        self.assertEqual((self.plain.read_bytes(), self.estar.read_bytes()), originals)

        # Repeated build reuses the cache and still finds the same source.
        with patch("desktop_app.inspect_estar", side_effect=AssertionError("must not inspect")):
            window._refresh_lifecycle_tree(model)
        state = window._loaded_applications[window._application_key(model)]
        self.assertEqual([path.name for path, _sequence in state.indexed_estar_sources],
                         ["estar.pdf"])
        self.assertEqual(state.indexed_estar_errors, [])

        # A changed source is re-inspected instead of reusing stale cache data.
        self.estar.write_bytes(text_pdf("no longer eSTAR"))
        window._refresh_lifecycle_tree(model)
        state = window._loaded_applications[window._application_key(model)]
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertFalse(window._estar_index_cache[self.estar][1])
        self.assertEqual(state.indexed_estar_errors, [])

    def test_inspection_failure_does_not_block_ectd_loading(self):
        window = self.window()
        model = self.model()
        with patch("desktop_app.inspect_indexed_pdf_entries",
                   side_effect=RuntimeError("worker unavailable")):
            window._load_library_application(model)
        key = window._application_key(model)
        self.assertIn(key, window._loaded_applications)
        state = window._loaded_applications[key]
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertTrue(any("worker unavailable" in message for message in state.indexed_estar_errors))
        self.assertTrue(any("worker unavailable" in message for message in state.content_scan_errors))
        self.assertIn("Plain PDF", self.tree_texts(state.tree_item))
        self.assertEqual(window._estar_index_cache, {})

    def test_invalid_inspection_results_do_not_block_ectd_loading(self):
        window = self.window()
        model = self.model()
        with patch("desktop_app.inspect_indexed_pdf_entries", return_value=[]):
            window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertTrue(any("invalid inspection results" in message
                            for message in state.indexed_estar_errors))

    def test_background_worker_dialog_loads_ectd_application(self):
        window = self.window()
        dialog = SubmissionParseDialog(
            window, str(self.application_root), True,
            window._prepare_open_submission_discovery, window._finish_open_submission,
        )
        window._submission_parse_dialog = dialog
        try:
            with patch.object(EctdWindow, "_schedule_document_index"), \
                 patch.object(EctdWindow, "_start_summary_refresh"):
                dialog.start()
                for _ in range(1800):
                    QTest.qWait(50)
                    if dialog.completed:
                        break
            window._submission_parse_dialog = None
            self.assertTrue(dialog.completed, "loading did not finish")
            self.assertEqual(dialog.error, "")
            self.assertIsNotNone(dialog.application)
            key = window._application_key(dialog.application)
            state = window._loaded_applications[key]
            self.assertEqual(state.indexed_estar_errors, [])
            self.assertEqual([path.name for path, _sequence in state.indexed_estar_sources],
                             ["estar.pdf"])
            self.assertTrue(window._estar_index_cache[self.estar][1])
            self.assertFalse(window._estar_index_cache[self.plain][1])
        finally:
            if not dialog.completed:
                dialog.abandoned = True
            window._submission_parse_dialog = None
            dialog.deleteLater()

    def test_worker_start_failure_does_not_block_ectd_loading(self):
        window = self.window()
        dialog = SubmissionParseDialog(
            window, str(self.application_root), True,
            window._prepare_open_submission_discovery, window._finish_open_submission,
        )
        window._submission_parse_dialog = dialog
        missing_executable = str(self.root / "missing-python.exe")
        try:
            with patch.object(EctdWindow, "_schedule_document_index"), \
                 patch.object(EctdWindow, "_start_summary_refresh"), \
                 patch.object(sys, "executable", missing_executable):
                dialog.start()
                for _ in range(1800):
                    QTest.qWait(50)
                    if dialog.completed:
                        break
            window._submission_parse_dialog = None
            self.assertTrue(dialog.completed, "loading did not finish")
            self.assertEqual(dialog.error, "")
            self.assertIsNotNone(dialog.application)
            state = window._loaded_applications[window._application_key(dialog.application)]
            self.assertTrue(any("inspection" in message.lower()
                                for message in state.indexed_estar_errors))
            self.assertEqual(state.indexed_estar_sources, [])
            self.assertEqual(window._estar_index_cache, {})
        finally:
            if not dialog.completed:
                dialog.abandoned = True
            window._submission_parse_dialog = None
            dialog.deleteLater()



class PersistentIndexedPdfWorkerProtocolTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.plain = self.root / "plain.pdf"
        self.plain.write_bytes(text_pdf("Plain indexed PDF"))
        self.estar = self.root / "estar.pdf"
        self.estar.write_bytes(estar_pdf())
        self.missing = self.root / "missing.pdf"
        self.corrupt = self.root / "corrupt.pdf"
        self.corrupt.write_bytes(b"not a pdf")

    def command(self):
        return [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")),
                "--indexed-pdf-inspection-worker", "--persistent"]

    def run_worker(self, requests):
        environment = dict(os.environ, QT_QPA_PLATFORM="offscreen",
                           PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            self.command(), input="".join(json.dumps(item) + "\n" for item in requests),
            capture_output=True, text=True, encoding="utf-8", timeout=60, env=environment,
        )

    def test_multiple_sequential_requests_progress_ids_and_shutdown(self):
        originals = {path: path.read_bytes() for path in (self.plain, self.estar, self.corrupt)}
        completed = self.run_worker([
            {"id": "req-a", "type": "inspect", "entries": [
                {"path": str(self.estar), "cached": None},
                {"path": str(self.plain), "cached": None},
            ]},
            {"id": "req-b", "type": "inspect", "entries": [
                {"path": str(self.missing), "cached": None},
                {"path": str(self.corrupt), "cached": None},
            ]},
            {"id": "req-c", "type": "shutdown"},
        ])
        self.assertEqual(completed.returncode, 0, completed.stderr)
        messages = [json.loads(line) for line in completed.stdout.splitlines()]
        self.assertEqual([m["processed"] for m in messages
                          if m.get("id") == "req-a" and "processed" in m], [1, 2])
        first = next(m["results"] for m in messages
                     if m.get("id") == "req-a" and "results" in m)
        self.assertEqual([item["status"] for item in first], ["checked", "checked"])
        self.assertEqual([item["detected"] for item in first], [True, False])
        self.assertEqual([m["processed"] for m in messages
                          if m.get("id") == "req-b" and "processed" in m], [1, 2])
        second = next(m["results"] for m in messages
                      if m.get("id") == "req-b" and "results" in m)
        self.assertEqual(second[0], {"status": "missing"})
        self.assertEqual(second[1]["status"], "error")
        self.assertTrue(second[1]["error"])
        self.assertTrue(any(m.get("id") == "req-c" and m.get("shutdown") is True
                            for m in messages))
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)

    def test_malformed_messages_are_rejected_and_worker_continues(self):
        completed = subprocess.run(
            self.command(),
            input="not json\n"
                  + json.dumps({"id": "bad-entry", "type": "inspect",
                                "entries": [{"path": 4}]}) + "\n"
                  + json.dumps({"id": "bad-type", "type": "other", "entries": []}) + "\n"
                  + json.dumps({"id": 4, "type": "inspect", "entries": []}) + "\n"
                  + json.dumps({"id": "good", "type": "inspect",
                                "entries": [{"path": str(self.plain), "cached": None}]}) + "\n",
            capture_output=True, text=True, encoding="utf-8", timeout=60,
            env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1"),
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        messages = [json.loads(line) for line in completed.stdout.splitlines()]
        self.assertTrue(any("error" in m and "id" not in m for m in messages))
        for request_id in ("bad-entry", "bad-type"):
            self.assertTrue(any(m.get("id") == request_id and "error" in m
                                for m in messages))
        self.assertTrue(any("error" in m and m.get("id") is None for m in messages))
        good = next(m["results"] for m in messages
                    if m.get("id") == "good" and "results" in m)
        self.assertEqual(good[0]["status"], "checked")
        self.assertFalse(good[0]["detected"])

    def test_oversized_protocol_message_is_rejected(self):
        class FakeStdin:
            def __init__(self, data):
                self.buffer = io.BytesIO(data)
        data = (b'{"id":"oversized","type":"inspect","entries":[]}\n'
                b'{"id":"ok","type":"inspect","entries":[]}\n')
        output = io.StringIO()
        with patch.object(desktop_app_module, "INDEXED_PDF_INSPECTION_MAX_MESSAGE_BYTES", 48), \
             patch.object(desktop_app_module.sys, "stdin", FakeStdin(data)), \
             redirect_stdout(output):
            code = desktop_app_module._indexed_pdf_inspection_worker(persistent=True)
        self.assertEqual(code, 0)
        messages = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertTrue(any("exceeds" in m.get("error", "") for m in messages))
        self.assertTrue(any(m.get("id") == "ok" and m.get("results") == [] for m in messages))


class PersistentIndexedPdfInspectionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patch("user_data_manager._default_user_data_path",
              return_value=self.root / "store").start()
        patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_schedule_document_index").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        self.addCleanup(patch.stopall)
        self.manager = UserDataManager()
        self.windows = []
        self.addCleanup(self.close_windows)
        self.plain = self.root / "plain.pdf"
        self.plain.write_bytes(text_pdf("Plain indexed PDF"))

    def close_windows(self):
        for window in self.windows:
            try:
                window.close()
                window.deleteLater()
            except RuntimeError:
                pass
        QTest.qWait(80)

    def wait_until(self, condition, timeout=30000):
        waited = 0
        while waited < timeout:
            if condition():
                return
            QTest.qWait(20)
            waited += 20
        self.fail("Timed out waiting for persistent inspection state")

    def make_application(self, name, *, indexed_pdf=None):
        root = self.root / name
        if indexed_pdf is None:
            write_sequence(root, "0000", m2=leaf("doc", "new", "doc.txt"))
            (root / "0000" / "doc.txt").write_text("Document content", encoding="utf-8")
            return root
        is_estar = "estar" in indexed_pdf
        write_sequence(root, "0000", m2=leaf(
            "doc", "new", indexed_pdf,
            title="eSTAR PDF" if is_estar else "Plain PDF",
        ))
        target = root / "0000" / indexed_pdf
        target.write_bytes(estar_pdf() if is_estar else text_pdf("Plain indexed PDF"))
        return root

    def make_settings(self, name, paths):
        settings = QSettings(str(self.root / name), QSettings.Format.IniFormat)
        settings.setFallbacksEnabled(False)
        settings.setValue("license/tier", "professional")
        settings.setValue("features/enable_progressive_startup", True)
        settings.setValue("workspace/session", json.dumps({
            "paths": [str(path) for path in paths],
            "expanded": [], "selected": str(paths[0]) if paths else "",
            "local_applications": [],
        }))
        settings.sync()
        return settings

    def window(self, settings):
        window = EctdWindow(settings=settings, user_data_manager=self.manager)
        self.windows.append(window)
        return window

    def wait_restored(self, window, timeout=60000):
        self.wait_until(lambda: not window._restoring_workspace
                        and window._progressive_restore_dialog is None, timeout=timeout)

    @staticmethod
    def request(paths):
        return IndexedPdfInspectionRequest([(path, None) for path in paths])

    def run_owner_request(self, worker, request):
        holder = {"done": False, "results": None, "error": None, "progress": [], "id": ""}
        def progress(request_id, processed):
            holder["progress"].append(processed)
        def finished(request_id, results, error):
            holder.update(done=True, results=results, error=error, id=request_id)
        holder["id"] = worker.inspect(request, progress, finished)
        return holder

    def make_owner(self):
        worker = IndexedPdfInspectionWorker()
        self.addCleanup(worker.shutdown)
        return worker

    def test_progressive_restore_reuses_one_worker_for_multiple_applications(self):
        first = self.make_application("nda900001", indexed_pdf="estar_one.pdf")
        second = self.make_application("nda900002", indexed_pdf="estar_two.pdf")
        settings = self.make_settings("reuse.ini", [first, second])
        window = self.window(settings)
        window.show()
        worker = window._indexed_pdf_inspection_worker
        self.wait_restored(window)
        self.assertEqual(worker.worker_start_count, 1)
        expected = [(first, "estar_one.pdf"), (second, "estar_two.pdf")]
        for app_root, file_name in expected:
            model = load_submission(app_root)
            state = window._loaded_applications[window._application_key(model)]
            self.assertEqual(state.indexed_estar_errors, [])
            self.assertEqual([path.name for path, _sequence in state.indexed_estar_sources],
                             [file_name])
        self.assertTrue(worker.is_running())
        window.close()
        QTest.qWait(50)
        self.assertFalse(worker.is_running())
        self.assertIsNone(worker._process)

    def test_no_worker_started_when_no_indexed_pdf_requires_inspection(self):
        app_root = self.make_application("nda900003")
        settings = self.make_settings("no-pdf.ini", [app_root])
        window = self.window(settings)
        window.show()
        worker = window._indexed_pdf_inspection_worker
        self.wait_restored(window)
        self.assertEqual(worker.worker_start_count, 0)
        self.assertFalse(worker.is_running())
        self.assertIsNone(worker._process)

    def test_warm_restart_skips_worker_when_persistent_cache_covers_indexed_pdfs(self):
        app_root = self.make_application("nda900010", indexed_pdf="estar_warm.pdf")
        settings = self.make_settings("warm-cache.ini", [app_root])
        first = self.window(settings)
        first.show()
        worker = first._indexed_pdf_inspection_worker
        self.wait_restored(first)
        self.assertEqual(worker.worker_start_count, 1)
        first.close()
        QTest.qWait(50)

        restarted = QSettings(str(self.root / "warm-cache.ini"), QSettings.Format.IniFormat)
        restarted.setFallbacksEnabled(False)
        second = self.window(restarted)
        second.show()
        second_worker = second._indexed_pdf_inspection_worker
        self.wait_restored(second)
        self.assertEqual(second_worker.worker_start_count, 0)
        self.assertFalse(second_worker.is_running())
        self.assertIsNone(second_worker._process)
        model = load_submission(app_root)
        state = second._loaded_applications[second._application_key(model)]
        self.assertEqual([path.name for path, _sequence in state.indexed_estar_sources],
                         ["estar_warm.pdf"])
        self.assertEqual(state.indexed_estar_errors, [])

    def test_partial_detection_cache_starts_worker_for_missing_entry_and_caches_both(self):
        root = self.root / "nda900012"
        write_sequence(root, "0000", m2=(
            leaf("plain", "new", "plain_partial.pdf", title="Plain PDF") +
            leaf("estar", "new", "estar_partial.pdf", title="eSTAR PDF")
        ))
        plain = root / "0000" / "plain_partial.pdf"
        estar = root / "0000" / "estar_partial.pdf"
        plain.write_bytes(text_pdf("Plain indexed PDF"))
        estar.write_bytes(estar_pdf())
        settings = self.make_settings("partial-cache.ini", [root])
        prefill = QSettings(str(self.root / "partial-cache.ini"), QSettings.Format.IniFormat)
        prefill.setFallbacksEnabled(False)
        with MetadataCache(prefill, (root,)) as cache:
            _detected, fingerprint = cache.read_detection(estar)
            cache.write_detection(estar, True, fingerprint)
        warnings = []
        original_warning = metadata_cache.logger.warning

        def capture(message, *args, **kwargs):
            warnings.append(message % args if args else message)
            return original_warning(message, *args, **kwargs)

        with patch.object(metadata_cache.logger, "warning", side_effect=capture):
            window = self.window(settings)
            window.show()
            worker = window._indexed_pdf_inspection_worker
            self.wait_restored(window)
        self.assertEqual(worker.worker_start_count, 1)
        model = load_submission(root)
        state = window._loaded_applications[window._application_key(model)]
        self.assertEqual([path.name for path, _sequence in state.indexed_estar_sources],
                         ["estar_partial.pdf"])
        self.assertEqual(state.indexed_estar_errors, [])
        self.assertEqual(warnings, [])
        with MetadataCache(settings, (root,)) as cache:
            rows = cache.connection.execute("SELECT detected FROM detections").fetchall()
        self.assertEqual(sorted(row[0] for row in rows), [0, 1])
        window.close()
        QTest.qWait(50)

        restarted = QSettings(str(self.root / "partial-cache.ini"), QSettings.Format.IniFormat)
        restarted.setFallbacksEnabled(False)
        with patch.object(metadata_cache.logger, "warning", side_effect=capture):
            second = self.window(restarted)
            second.show()
            second_worker = second._indexed_pdf_inspection_worker
            self.wait_restored(second)
        self.assertEqual(second_worker.worker_start_count, 0)
        model = load_submission(root)
        state = second._loaded_applications[second._application_key(model)]
        self.assertEqual([path.name for path, _sequence in state.indexed_estar_sources],
                         ["estar_partial.pdf"])
        self.assertEqual(state.indexed_estar_errors, [])
        self.assertEqual(warnings, [])

    def test_same_size_same_timestamp_replacement_invalidates_persistent_cache(self):
        app_root = self.make_application("nda900011", indexed_pdf="estar_replace.pdf")
        estar = app_root / "0000" / "estar_replace.pdf"
        original = estar.read_bytes()
        original_stat = estar.stat()
        settings = self.make_settings("replace-cache.ini", [app_root])
        first = self.window(settings)
        first.show()
        self.wait_restored(first)
        self.assertEqual(first._indexed_pdf_inspection_worker.worker_start_count, 1)
        first.close()
        QTest.qWait(50)

        replacement = original.replace(b"Template And Resource)", b"Template And ResourcX)", 1)
        self.assertEqual(len(replacement), len(original))
        self.assertNotEqual(replacement, original)
        estar.write_bytes(replacement)
        os.utime(estar, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
        current = estar.stat()
        self.assertEqual(current.st_size, original_stat.st_size)
        self.assertEqual(current.st_mtime_ns, original_stat.st_mtime_ns)

        restarted = QSettings(str(self.root / "replace-cache.ini"), QSettings.Format.IniFormat)
        restarted.setFallbacksEnabled(False)
        second = self.window(restarted)
        second.show()
        second_worker = second._indexed_pdf_inspection_worker
        self.wait_restored(second)
        self.assertEqual(second_worker.worker_start_count, 1)
        model = load_submission(app_root)
        state = second._loaded_applications[second._application_key(model)]
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertEqual(state.indexed_estar_errors, [])
        second.close()
        QTest.qWait(50)

        third_settings = QSettings(str(self.root / "replace-cache.ini"),
                                   QSettings.Format.IniFormat)
        third_settings.setFallbacksEnabled(False)
        third = self.window(third_settings)
        third.show()
        third_worker = third._indexed_pdf_inspection_worker
        self.wait_restored(third)
        self.assertEqual(third_worker.worker_start_count, 0)
        model = load_submission(app_root)
        self.assertEqual(third._loaded_applications[third._application_key(model)].indexed_estar_sources, [])

    def test_request_timeout_discards_worker_and_replacement_request_succeeds(self):
        worker = self.make_owner()
        with patch.object(desktop_app_module, "INDEXED_PDF_INSPECTION_REQUEST_TIMEOUT_MS", 80):
            holder = self.run_owner_request(worker, self.request([self.plain]))
            self.wait_until(lambda: holder["done"])
        self.assertIn("timed out", holder["error"])
        self.assertIsNone(holder["results"])
        self.assertEqual(worker.worker_start_count, 1)
        self.assertFalse(worker.is_running())
        self.assertIsNone(worker._process)
        second = self.run_owner_request(worker, self.request([self.plain]))
        self.wait_until(lambda: second["done"])
        self.assertEqual(second["error"], "")
        self.assertEqual(second["results"][0]["status"], "checked")
        self.assertFalse(second["results"][0]["detected"])
        self.assertEqual(worker.worker_start_count, 2)

    def test_worker_crash_during_active_request_is_reported_and_next_request_restarts(self):
        worker = self.make_owner()
        holder = self.run_owner_request(worker, self.request([self.plain]))
        self.wait_until(lambda: worker.is_running())
        QTest.qWait(50)
        process = worker._process
        self.assertIsNotNone(process)
        process.kill()
        self.wait_until(lambda: holder["done"])
        self.assertIn("did not complete", holder["error"])
        self.assertIsNone(holder["results"])
        self.assertEqual(worker.worker_start_count, 1)
        self.assertIsNone(worker._process)
        second = self.run_owner_request(worker, self.request([self.plain]))
        self.wait_until(lambda: second["done"])
        self.assertEqual(second["error"], "")
        self.assertEqual(worker.worker_start_count, 2)

    def test_worker_startup_failure_is_reported_and_next_request_restarts(self):
        worker = self.make_owner()
        missing_executable = str(self.root / "missing-python.exe")
        with patch.object(desktop_app_module.sys, "executable", missing_executable):
            holder = self.run_owner_request(worker, self.request([self.plain]))
            self.wait_until(lambda: holder["done"])
        self.assertEqual(holder["error"], "Unable to start the PDF inspection worker.")
        self.assertIsNone(holder["results"])
        self.assertEqual(worker.worker_start_count, 1)
        second = self.run_owner_request(worker, self.request([self.plain]))
        self.wait_until(lambda: second["done"])
        self.assertEqual(second["error"], "")
        self.assertEqual(worker.worker_start_count, 2)

    def test_invalid_response_id_and_truncated_response_fail_safely_without_stale_results(self):
        worker = self.make_owner()
        bad_id = self.root / "bad_id_worker.py"
        bad_id.write_text("import sys\nsys.stdin.readline()\n"
                          "print('{\"id\": \"wrong\", \"results\": []}', flush=True)\n",
                          encoding="utf-8")
        truncated = self.root / "truncated_worker.py"
        truncated.write_text("import sys\nsys.stdin.readline()\n"
                             "sys.stdout.write('{\"id\": \"x\", \"results\": [')\n"
                             "sys.stdout.flush()\n",
                             encoding="utf-8")
        for script in (bad_id, truncated):
            with patch.object(desktop_app_module, "_indexed_pdf_inspection_arguments",
                              side_effect=lambda persistent=True, script=script: ["-B", str(script)]):
                holder = self.run_owner_request(worker, self.request([self.plain]))
                self.wait_until(lambda: holder["done"])
            self.assertIsNone(holder["results"])
            self.assertTrue(holder["error"])
            self.assertIsNone(worker._process)
        second = self.run_owner_request(worker, self.request([self.plain]))
        self.wait_until(lambda: second["done"])
        self.assertEqual(second["error"], "")
        self.assertEqual(worker.worker_start_count, 3)

    def test_cancel_active_request_discards_worker_without_callback_and_next_request_restarts(self):
        worker = self.make_owner()
        calls = []
        request = self.request([self.plain])
        request_id = worker.inspect(
            request, lambda *_args: None,
            lambda *_args: calls.append(_args),
        )
        self.wait_until(lambda: worker.is_running())
        worker.cancel(request_id)
        QTest.qWait(100)
        self.assertEqual(calls, [])
        self.assertFalse(worker.is_running())
        self.assertEqual(worker.active_request_id, "")
        self.assertIsNone(worker._process)
        holder = self.run_owner_request(worker, self.request([self.plain]))
        self.wait_until(lambda: holder["done"])
        self.assertEqual(holder["error"], "")
        self.assertEqual(worker.worker_start_count, 2)

    def test_window_close_during_inspection_stops_worker_without_blocks(self):
        app_root = self.make_application("nda900004", indexed_pdf="estar_close.pdf")
        settings = self.make_settings("close-active.ini", [app_root])
        window = self.window(settings)
        window.show()
        worker = window._indexed_pdf_inspection_worker
        self.wait_until(lambda: worker.active_request_id != "")
        self.assertTrue(worker.is_running())
        window.close()
        QTest.qWait(80)
        self.assertFalse(worker.is_running())
        self.assertIsNone(worker._process)
        self.assertEqual(worker.active_request_id, "")

    def test_window_close_while_worker_idle_shuts_down_worker(self):
        app_root = self.make_application("nda900005", indexed_pdf="estar_idle.pdf")
        settings = self.make_settings("close-idle.ini", [app_root])
        window = self.window(settings)
        window.show()
        worker = window._indexed_pdf_inspection_worker
        self.wait_restored(window)
        self.assertTrue(worker.is_running())
        self.assertEqual(worker.active_request_id, "")
        window.close()
        QTest.qWait(80)
        self.assertFalse(worker.is_running())
        self.assertIsNone(worker._process)

    def test_display_change_cancels_progressive_inspection(self):
        app_root = self.make_application("nda900006", indexed_pdf="estar_display.pdf")
        settings = self.make_settings("display-change.ini", [app_root])
        window = self.window(settings)
        window.show()
        worker = window._indexed_pdf_inspection_worker
        self.wait_until(lambda: worker.active_request_id != "")
        self.assertTrue(worker.is_running())
        with patch("desktop_app.QMessageBox.warning"):
            window.display_checkboxes["folders"].setChecked(False)
        QTest.qWait(80)
        self.assertFalse(worker.is_running())
        self.assertIsNone(worker._process)
        self.assertFalse(window._progressive_restore_active)

    def test_inspect_indexed_pdf_entries_inaccessible_path_reports_error(self):
        original = desktop_app_module.local_path
        def blocked(path):
            if Path(path).name == "blocked.pdf":
                raise OSError("Access is denied")
            return original(path)
        with patch.object(desktop_app_module, "local_path", side_effect=blocked):
            result = inspect_indexed_pdf_entries([
                {"path": str(self.root / "blocked.pdf"), "cached": None},
            ])
        self.assertEqual(result[0]["status"], "error")
        self.assertIn("Access is denied", result[0]["error"])


if __name__ == "__main__":
    unittest.main()
