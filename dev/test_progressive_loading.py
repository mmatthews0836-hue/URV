import logging
import os
import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

import privacy_logging
from progressive_loading import (
    ApplicationLoadState, ApplicationLoadingQueue, LoadPriority,
    STARTUP_CHECKPOINTS, checkpoint_timing_operation,
)


class ApplicationLoadingQueueTests(unittest.TestCase):
    def test_empty_queue_is_idle_and_has_no_states(self):
        queue = ApplicationLoadingQueue()
        self.assertTrue(queue.is_idle())
        self.assertEqual(queue.pending_keys(), [])
        self.assertEqual(queue.queued_keys(), [])
        self.assertEqual(queue.states(), {})
        self.assertIsNone(queue.status("a"))
        self.assertIsNone(queue.start_next())

    def test_enqueue_deduplicates_and_preserves_priority_order(self):
        queue = ApplicationLoadingQueue()
        first = queue.enqueue("a", LoadPriority.BACKGROUND)
        second = queue.enqueue("b", LoadPriority.BACKGROUND)
        foreground = queue.enqueue("c", LoadPriority.FOREGROUND)
        priority = queue.enqueue("d", LoadPriority.FIRST)
        self.assertEqual([first.generation, second.generation], [1, 2])
        self.assertEqual(queue.queued_keys(), ["c", "d", "a", "b"])
        self.assertEqual(queue.enqueue("a").generation, first.generation)
        self.assertEqual(queue.queued_keys(), ["c", "d", "a", "b"])
        self.assertEqual(foreground.state, ApplicationLoadState.QUEUED)
        self.assertEqual(priority.state, ApplicationLoadState.QUEUED)
        self.assertIs(queue.enqueue("c", LoadPriority.FOREGROUND), foreground)
        with self.assertRaises(ValueError):
            queue.enqueue("")

    def test_start_next_promote_and_generation_guards(self):
        queue = ApplicationLoadingQueue()
        a = queue.enqueue("a", LoadPriority.BACKGROUND)
        b = queue.enqueue("b", LoadPriority.BACKGROUND)
        self.assertTrue(queue.promote("b"))
        self.assertFalse(queue.promote("missing"))
        self.assertEqual(queue.queued_keys(), ["b", "a"])
        started = queue.start_next()
        self.assertIsNotNone(started)
        self.assertEqual(started.key, "b")
        self.assertEqual(started.generation, b.generation)
        self.assertEqual(started.state, ApplicationLoadState.LOADING)
        self.assertFalse(queue.is_idle())
        self.assertEqual(queue.queued_keys(), ["a"])
        self.assertTrue(queue.set_phase("b", "parsing"))
        self.assertEqual(queue.status("b").phase, "parsing")
        self.assertFalse(queue.promote("b"))
        self.assertEqual(queue.status("b").priority, LoadPriority.FOREGROUND)
        self.assertFalse(queue.mark_ready("b", a.generation))
        self.assertTrue(queue.mark_ready("b", b.generation))
        self.assertEqual(queue.status("b").state, ApplicationLoadState.READY)
        self.assertTrue(queue.enqueue("b").state is ApplicationLoadState.READY)
        next_started = queue.start_next()
        self.assertEqual(next_started.key, "a")
        self.assertTrue(queue.mark_failed("a", a.generation, "broken"))
        self.assertEqual(queue.status("a").state, ApplicationLoadState.FAILED)
        self.assertEqual(queue.status("a").error, "broken")
        self.assertTrue(queue.is_idle())

    def test_begin_starts_specific_queued_job(self):
        queue = ApplicationLoadingQueue()
        queue.enqueue("a", LoadPriority.BACKGROUND)
        b = queue.enqueue("b", LoadPriority.BACKGROUND)
        started = queue.begin("b")
        self.assertIsNotNone(started)
        self.assertEqual(started.key, "b")
        self.assertEqual(queue.status("b").state, ApplicationLoadState.LOADING)
        self.assertEqual(queue.queued_keys(), ["a"])
        self.assertIsNone(queue.begin("missing"))
        self.assertTrue(queue.mark_ready("b", b.generation))
        next_started = queue.start_next()
        self.assertEqual(next_started.key, "a")

    def test_failed_job_requires_explicit_retry_and_invalidate_ignores_stale_results(self):
        queue = ApplicationLoadingQueue()
        status = queue.enqueue("a")
        queue.start_next()
        self.assertTrue(queue.mark_failed("a", status.generation, "failed"))
        self.assertEqual(queue.queued_keys(), [])
        same = queue.enqueue("a")
        self.assertEqual(same.state, ApplicationLoadState.FAILED)
        self.assertEqual(same.generation, status.generation)
        retried = queue.enqueue("a", retry=True)
        self.assertEqual(retried.state, ApplicationLoadState.QUEUED)
        self.assertGreater(retried.generation, status.generation)
        self.assertFalse(queue.mark_ready("a", status.generation))
        started = queue.start_next()
        self.assertEqual(started.generation, retried.generation)
        self.assertTrue(queue.invalidate("a"))
        self.assertEqual(queue.status("a").state, ApplicationLoadState.NOT_LOADED)
        self.assertFalse(queue.mark_ready("a", started.generation))
        self.assertFalse(queue.invalidate("missing"))
        self.assertTrue(queue.is_idle())


class StartupCheckpointTests(unittest.TestCase):
    def test_checkpoint_names_and_timing_operations_are_registered(self):
        self.assertEqual(STARTUP_CHECKPOINTS, ("T0", "T1", "T2", "T3"))
        for checkpoint in STARTUP_CHECKPOINTS:
            operation = checkpoint_timing_operation(checkpoint)
            self.assertEqual(operation, "startup checkpoint " + checkpoint)
            self.assertIn(operation, privacy_logging.TIMING_OPERATIONS)
        with self.assertRaises(ValueError):
            checkpoint_timing_operation("T4")

    def test_run_gui_logs_t0_and_t1_and_passes_t0_to_window(self):
        from desktop_app import _run_gui
        application = MagicMock()
        application.exec.return_value = 0
        settings = MagicMock()
        settings.property.return_value = False
        window = MagicMock()
        splash = MagicMock()
        args = MagicMock(library_roots=[], library_root=None)
        with ExitStack() as temporary_files, \
             patch("desktop_app.EctdWindow", return_value=window) as window_class, \
             patch("desktop_app.QMessageBox") as message_box, \
             self.assertLogs("desktop_app", level=logging.INFO) as captured:
            message_box.StandardButton.Ok = object()
            message_box.return_value.exec.return_value = 0
            result = _run_gui(application, settings, args, temporary_files, splash)
        self.assertEqual(result, 0)
        self.assertEqual(window_class.call_args.kwargs["startup_t0"].__class__, float)
        operations = {getattr(record, "timing_operation", None) for record in captured.records}
        self.assertIn("startup checkpoint T0", operations)
        self.assertIn("startup checkpoint T1", operations)
        window.show.assert_called_once()


class StartupCheckpointWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_empty_workspace_logs_t3_not_t2(self):
        from desktop_app import ApplicationLibraryPanel, EctdWindow
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        settings = QSettings(str(Path(temporary.name) / "settings.ini"), QSettings.Format.IniFormat)
        settings.setFallbacksEnabled(False)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             self.assertLogs("desktop_app", level=logging.INFO) as captured:
            window = EctdWindow(settings=settings, startup_t0=time.perf_counter())
            self.addCleanup(window.deleteLater)
            window.close()
        operations = [getattr(record, "timing_operation", None) for record in captured.records]
        self.assertIn("startup checkpoint T3", operations)
        self.assertNotIn("startup checkpoint T2", operations)


if __name__ == "__main__":
    unittest.main()
