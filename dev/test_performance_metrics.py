import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdf_test_fixtures import text_pdf
from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from correspondence import CorrespondenceService
from desktop_app import ApplicationLibraryPanel, EctdWindow
from non_ectd_content import walk_content
from performance_metrics import MetricsManager, metrics_manager, process_memory
from privacy_logging import timing


class MetricsManagerTests(unittest.TestCase):
    def test_aggregate_reset_and_inflight_measurements(self):
        manager = MetricsManager()
        token = manager.token()
        manager.record_search(token, 20.0, 3)
        manager.record_search(token, 40.0, 5)
        self.assertEqual(manager.snapshot()["average_search_ms"], 30.0)
        self.assertEqual(manager.snapshot()["search_result_count"], 5)
        manager.begin_search()
        self.assertIsNone(manager.snapshot()["search_result_count"])
        self.assertEqual(manager.snapshot()["average_search_ms"], 30.0)
        file_token = manager.begin_file(".private-patient-filename")
        manager.finish_file(file_token, 12.0)
        self.assertEqual(manager.snapshot()["file_type"], "other")
        manager.reset()
        manager.record_search(token, 99.0, 99)
        manager.finish_file(file_token, 99.0)
        self.assertIsNone(manager.snapshot()["search_ms"])
        self.assertIsNone(manager.snapshot()["file_load_ms"])

    def test_startup_loads_stop_accumulating_after_reset(self):
        manager = MetricsManager()
        manager.record_timing("application loading", 10.0)
        manager.record_timing("product loading", 5.0)
        manager.record_timing("startup", 40.0)
        manager.record_timing("application loading", 20.0)
        self.assertEqual(manager.snapshot()["application_load_ms"], 15.0)
        manager.reset()
        manager.record_timing("application loading", 20.0)
        self.assertIsNone(manager.snapshot()["application_load_ms"])

    def test_nested_scans_do_not_double_count_duration(self):
        metrics_manager.reset()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "one.txt").write_text("unchanged", encoding="utf-8")
            with timing("record scanning"):
                with timing("record scanning"):
                    self.assertEqual(len(list(walk_content(root, lambda error: self.fail(str(error))))), 1)
                    metrics_manager.count_records(1)
                    time.sleep(0.01)
            data = metrics_manager.snapshot()
            self.assertEqual(data["files_scanned"], 1)
            self.assertEqual(data["scanned_records"], 1)
            self.assertGreaterEqual(data["scan_ms"], 10)
            self.assertLess(data["scan_ms"], 1000)
            self.assertEqual((root / "one.txt").read_text(encoding="utf-8"), "unchanged")

    def test_correspondence_scan_counts_processed_records(self):
        metrics_manager.reset()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            root.mkdir()
            (root / "one.txt").write_text("content", encoding="utf-8")
            settings = QSettings(str(Path(directory) / "settings.ini"), QSettings.Format.IniFormat)
            service = CorrespondenceService(settings)
            with timing("record scanning"):
                events = service.correspondence_events(root, root)
            data = metrics_manager.snapshot()
            self.assertEqual(len(events), 1)
            self.assertEqual(data["files_scanned"], 1)
            self.assertEqual(data["scanned_records"], 1)
            self.assertGreater(data["records_per_second"], 0)

    def test_process_memory_is_positive_when_available(self):
        current, peak = process_memory()
        if current is not None and peak is not None:
            self.assertGreater(current, 0)
            self.assertGreaterEqual(peak, current)


class PerformanceMetricsUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.document = self.source / "private-document-name.txt"
        self.document.write_text("private-query private-query", encoding="utf-8")
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            self.window = EctdWindow(settings=settings)
        self.addCleanup(self.close_window)
        self.window.show()
        metrics_manager.reset()

    def close_window(self):
        self.window.close()
        while self.window.document_tabs.count():
            self.window._close_document_tab(0)
        QTest.qWait(50)

    def test_menu_search_file_export_and_reset(self):
        pane = self.window.document_tabs.currentWidget()
        pane.set_document(self.document)
        pane.set_search_query("private-query")
        for _ in range(500):
            QTest.qWait(10)
            if metrics_manager.snapshot()["search_result_count"] is not None:
                break
        data = metrics_manager.snapshot()
        self.assertEqual(data["search_result_count"], 2)
        self.assertIsNotNone(data["search_ms"])
        self.assertIsNotNone(data["file_load_ms"])
        action = next(
            action for menu in self.window.menuBar().actions() if menu.menu()
            for action in menu.menu().actions() if action.text() == "Performance Metrics"
        )
        action.trigger()
        dialog = self.window._metrics_dialog
        self.assertEqual(dialog.values["query"].text(), "private-query")
        self.assertEqual(dialog.values["filename"].text(), self.document.name)
        pane.set_search_query("")
        dialog.refresh()
        self.assertEqual(dialog.values["query"].text(), "private-query")
        output = self.root / "metrics.json"
        with patch("performance_metrics_ui.QFileDialog.getSaveFileName", return_value=(str(output), "")):
            dialog.export()
        text = output.read_text(encoding="utf-8")
        self.assertNotIn("private-query", text)
        self.assertNotIn("private-document-name", text)
        self.assertEqual(json.loads(text)["metrics"]["search_result_count"], 2)
        self.assertEqual(self.document.read_text(encoding="utf-8"), "private-query private-query")
        dialog.reset()
        self.assertEqual(dialog.values["query"].text(), "Unavailable")
        self.assertIsNone(metrics_manager.snapshot()["search_ms"])

    def test_export_rejects_source_folder(self):
        self.window.document_tabs.currentWidget().set_document(self.document)
        self.window._show_performance_metrics()
        dialog = self.window._metrics_dialog
        destination = self.source / "metrics.json"
        with patch("performance_metrics_ui.QFileDialog.getSaveFileName", return_value=(str(destination), "")), \
             patch.object(QMessageBox, "warning") as warning:
            dialog.export()
        warning.assert_called_once()
        self.assertFalse(destination.exists())

    def test_async_image_load_and_stale_search(self):
        image_path = self.source / "image.png"
        image = QImage(10, 10, QImage.Format.Format_RGB32)
        image.fill(0)
        self.assertTrue(image.save(str(image_path)))
        pane = self.window.document_tabs.currentWidget()
        pane.set_document(image_path)
        for _ in range(500):
            QTest.qWait(10)
            if metrics_manager.snapshot()["file_load_ms"] is not None:
                break
        self.assertEqual(metrics_manager.snapshot()["file_type"], "png")
        self.assertIsNotNone(metrics_manager.snapshot()["file_load_ms"])
        pane.set_document(self.document)
        with patch.object(self.window, "_launch_search_task"):
            pane.set_search_query("first")
            stale = self.window._search_generation
            pane.set_search_query("second")
            current = self.window._search_generation
            self.window._on_search_completed(stale, "Current Document", [], {}, [])
            self.assertIsNone(metrics_manager.snapshot()["search_result_count"])
            self.window._on_search_completed(current, "Current Document", [], {}, [])
            self.assertEqual(metrics_manager.snapshot()["search_result_count"], 0)

    def test_pdf_search_reports_only_after_completion(self):
        path = self.source / "document.pdf"
        path.write_bytes(text_pdf("needletest needletest"))
        pane = self.window.document_tabs.currentWidget()
        pane.set_document(path)
        pane.set_search_query("needletest")
        for _ in range(500):
            QTest.qWait(10)
            if metrics_manager.snapshot()["search_result_count"] is not None:
                break
        data = metrics_manager.snapshot()
        self.assertEqual(data["search_result_count"], 2)
        self.assertIsNotNone(data["search_ms"])
