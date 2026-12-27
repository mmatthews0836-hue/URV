"""Focused R2 validation for indexed PDF inspection, caching and eCTD loading."""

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

from desktop_app import (
    ApplicationLibraryPanel, EctdWindow, IndexedPdfInspectionRequest,
    SubmissionParseDialog, inspect_indexed_pdf_entries,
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


if __name__ == "__main__":
    unittest.main()
