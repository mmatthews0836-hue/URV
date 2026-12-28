import json
import logging
import os
import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt, QThreadPool, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QTreeWidgetItem

import desktop_app
from desktop_app import ApplicationLibraryPanel, EctdWindow, _run_gui
from feature_flags import FeatureFlags
from progressive_loading import ApplicationLoadState, LoadPriority
from submission_model import load_submission
from test_document_lifecycle import leaf, write_sequence
from workspace_applications import read_session

SESSION_KEY = "workspace/session"
PROGRESSIVE_KEY = "features/enable_progressive_startup"


class ProgressiveStartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.scan_mock = patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        patch.object(EctdWindow, "_schedule_document_index").start()
        self.addCleanup(patch.stopall)
        self.windows = []
        self.addCleanup(self.close_windows)

    def close_windows(self):
        for window in self.windows:
            try:
                if window.isVisible():
                    window.close()
                window.deleteLater()
            except RuntimeError:
                pass
        QTest.qWait(100)

    def make_settings(self, name="settings.ini", progressive=True):
        settings = QSettings(str(self.root / name), QSettings.Format.IniFormat)
        settings.setFallbacksEnabled(False)
        settings.setValue("license/tier", "professional")
        settings.setValue(PROGRESSIVE_KEY, progressive)
        return settings

    def make_application(self, name):
        root = self.root / name
        write_sequence(root, "0000", m2=leaf("doc", "new", "doc.txt"))
        (root / "0000" / "doc.txt").write_text("Document content", encoding="utf-8")
        return root

    def set_session(self, settings, paths, *, selected="", expanded=None, local_applications=None):
        settings.setValue(SESSION_KEY, json.dumps({
            "paths": [str(path) for path in paths],
            "expanded": [str(path) for path in (expanded or [])],
            "selected": str(selected) if selected else "",
            "local_applications": local_applications or [],
        }))

    def window(self, settings, **kwargs):
        window = EctdWindow(settings=settings, **kwargs)
        self.windows.append(window)
        return window

    def wait_until(self, condition, timeout=15000):
        waited = 0
        while waited < timeout:
            if condition():
                return
            QTest.qWait(20)
            waited += 20
        self.fail("Timed out waiting for progressive startup")

    def test_progressive_flag_defaults_on_and_reads_setting(self):
        settings = self.make_settings("flag.ini")
        settings.remove(PROGRESSIVE_KEY)
        self.assertTrue(FeatureFlags.from_settings(settings).enable_progressive_startup)
        settings.setValue(PROGRESSIVE_KEY, False)
        self.assertFalse(FeatureFlags.from_settings(settings).enable_progressive_startup)
        settings.setValue(PROGRESSIVE_KEY, True)
        self.assertTrue(FeatureFlags.from_settings(settings).enable_progressive_startup)

    def test_window_shows_before_restore_and_app_becomes_ready(self):
        settings = self.make_settings()
        app_root = self.make_application("nda100001")
        self.set_session(settings, [app_root])
        window = self.window(settings, startup_t0=time.perf_counter())
        self.assertEqual(window._loaded_applications, {})
        self.assertIsNotNone(window._progressive_restore_plan)
        self.assertTrue(window._restoring_workspace)
        self.assertTrue(any(window._document_key(Path(path)) == window._document_key(app_root)
                            for path in window._unrestored_workspace_paths))
        window.show()
        self.assertTrue(any(window._document_key(Path(path)) == window._document_key(app_root)
                            for path in window._unrestored_workspace_paths))
        self.wait_until(lambda: not window._restoring_workspace
                        and window._progressive_restore_dialog is None)
        self.assertIn(window._application_key(load_submission(app_root)), window._loaded_applications)
        self.assertGreaterEqual(window.tree.topLevelItemCount(), 1)
        self.assertIsNotNone(window.application)
        self.assertFalse(window._progressive_restore_active)
        self.assertFalse(window._restoring_workspace)
        self.assertFalse(any(window._document_key(Path(path)) == window._document_key(app_root)
                             for path in window._unrestored_workspace_paths))

    def test_run_gui_logs_t1_before_t2_and_t3(self):
        settings = self.make_settings()
        app_root = self.make_application("nda100002")
        self.set_session(settings, [app_root], selected=app_root)
        splash = MagicMock()

        def fake_exec(*_args, **_kwargs):
            self.wait_until(lambda: any(
                isinstance(widget, EctdWindow) and not widget._restoring_workspace
                for widget in self.app.topLevelWidgets()
            ))
            return 0

        with ExitStack() as temporary_files, \
             patch("desktop_app.QMessageBox") as message_box, \
             patch.object(self.app, "exec", side_effect=fake_exec), \
             self.assertLogs("desktop_app", level=logging.INFO) as captured:
            message_box.StandardButton.Ok = object()
            message_box.return_value.exec.return_value = 0
            result = _run_gui(self.app, settings, MagicMock(library_roots=[], library_root=None),
                              temporary_files, splash)
        self.assertEqual(result, 0)
        windows = [widget for widget in self.app.topLevelWidgets()
                   if isinstance(widget, EctdWindow)]
        self.assertTrue(windows)
        self.windows.extend(windows)
        operations = [getattr(record, "timing_operation", None) for record in captured.records]
        checkpoints = [operation for operation in operations if operation in {
            "startup checkpoint T0", "startup checkpoint T1",
            "startup checkpoint T2", "startup checkpoint T3",
        }]
        self.assertEqual(checkpoints, [
            "startup checkpoint T0", "startup checkpoint T1",
            "startup checkpoint T2", "startup checkpoint T3",
        ])

    def test_close_before_restore_preserves_pending_session(self):
        settings = self.make_settings()
        first = self.make_application("nda100003")
        second = self.make_application("nda100004")
        self.set_session(settings, [first, second], selected=second, expanded=[first])
        window = self.window(settings)
        window.show()
        window.close()
        self.assertFalse(window.isVisible())
        session = read_session(settings)
        self.assertIsNotNone(session)
        self.assertEqual({Path(path).name for path in session["paths"]},
                         {first.name, second.name})
        self.assertEqual(Path(session["selected"]).name, second.name)
        self.assertEqual([Path(path).name for path in session["expanded"]], [first.name])
        self.assertEqual(window._progressive_placeholders, {})
        self.assertIsNone(window._progressive_load_queue)

    def test_close_while_worker_active_is_allowed_and_preserves_session(self):
        settings = self.make_settings()
        first = self.make_application("nda100005")
        second = self.make_application("nda100006")
        self.set_session(settings, [first, second], selected=second, expanded=[first])
        original_run = desktop_app.SubmissionParseTask.run

        def slow_run(task):
            time.sleep(0.25)
            original_run(task)

        window = self.window(settings)
        window.show()
        with patch.object(desktop_app.SubmissionParseTask, "run", slow_run):
            self.wait_until(lambda: window._progressive_restore_dialog is not None)
            self.assertTrue(window._progressive_restore_active)
            window.close()
            self.assertFalse(window.isVisible())
            QThreadPool.globalInstance().waitForDone(5000)
            QTest.qWait(100)
        session = read_session(settings)
        self.assertIsNotNone(session)
        self.assertEqual({Path(path).name for path in session["paths"]},
                         {first.name, second.name})
        self.assertEqual(Path(session["selected"]).name, second.name)
        self.assertFalse(window._progressive_restore_active)

    def test_failed_application_is_isolated_without_modal_warning(self):
        settings = self.make_settings()
        missing = self.root / "missing-application"
        valid = self.make_application("nda100007")
        self.set_session(settings, [missing, valid])
        window = self.window(settings)
        window.show()
        with patch("desktop_app.QMessageBox.warning") as warning:
            self.wait_until(lambda: not window._restoring_workspace
                            and window._progressive_restore_dialog is None)
        warning.assert_not_called()
        self.assertIn(window._application_key(load_submission(valid)), window._loaded_applications)
        self.assertIn(window._document_key(missing), window._unavailable_workspace_items)
        self.assertTrue(window._workspace_restore_issues)
        self.assertIn("Some workspace items could not be restored",
                      window.statusBar().currentMessage())
        missing_key = window._document_key(missing)
        valid_key = window._document_key(valid)
        queue = window._progressive_load_queue
        self.assertIs(queue.status(missing_key).state, ApplicationLoadState.FAILED)
        self.assertIs(queue.status(valid_key).state, ApplicationLoadState.READY)
        self.assertNotIn(missing_key, window._progressive_placeholders)
        self.assertEqual(
            window.library_panel._application_load_status.get(missing_key, (None, ""))[0],
            ApplicationLoadState.FAILED,
        )
        self.assertIn("(Unavailable)",
                      window._unavailable_workspace_items[missing_key].text(0))

    def test_background_load_does_not_steal_selection(self):
        settings = self.make_settings(progressive=False)
        first = self.make_application("nda100008")
        second = self.make_application("nda100009")
        window = self.window(settings)
        model_one = load_submission(first)
        model_two = load_submission(second)
        window._load_library_application(model_one)
        selected_item = window.tree.currentItem()
        self.assertIsNotNone(selected_item)
        self.assertIs(window.application, model_one)
        window._progressive_restore_active = True
        try:
            window._load_library_application(model_two)
        finally:
            window._progressive_restore_active = False
        self.assertIs(window.tree.currentItem(), selected_item)
        self.assertIs(window.application, model_one)
        self.assertIn(window._application_key(model_two), window._loaded_applications)

    def test_flag_off_scans_library_during_construction(self):
        settings = self.make_settings(progressive=False)
        window = self.window(settings)
        self.assertTrue(self.scan_mock.called)
        self.assertFalse(window._deferred_library_scan_scheduled)

    def test_library_scan_starts_only_after_first_application_is_ready(self):
        settings = self.make_settings()
        app_root = self.make_application("nda200001")
        self.set_session(settings, [app_root])
        library_root = self.root / "library-root"
        library_root.mkdir()
        settings.setValue("library/root_folders", [str(library_root)])
        calls = []
        holder = {}

        def recording_start(panel, *args, **kwargs):
            window = holder.get("window")
            calls.append(window is not None and window.application is not None
                         and window.tree.topLevelItemCount() > 0)
            return True

        with patch.object(ApplicationLibraryPanel, "start_deferred_scan", recording_start):
            window = self.window(settings)
            holder["window"] = window
            window.show()
            self.assertEqual(calls, [])
            self.assertFalse(self.scan_mock.called)
            self.wait_until(lambda: not window._restoring_workspace
                            and window._progressive_restore_dialog is None)
            self.wait_until(lambda: calls)
        self.assertEqual(calls, [True])
        self.assertFalse(self.scan_mock.called)

    def test_background_library_scan_completes_without_modal_dialog(self):
        settings = self.make_settings()
        library_root = self.root / "library-root"
        library_root.mkdir()
        settings.setValue("library/root_folders", [str(library_root)])
        window = self.window(settings)
        window.show()
        with patch("application_library_ui.LibraryScanDialog") as scan_dialog, \
             patch("desktop_app.QMessageBox.warning") as warning:
            self.wait_until(lambda: "Found 0 application(s)" in window.library_panel.status_label.text())
        scan_dialog.assert_not_called()
        warning.assert_not_called()
        self.assertTrue(window.library_panel._scan_succeeded)
        self.assertFalse(self.scan_mock.called)

    def test_background_library_scan_issues_are_non_modal(self):
        settings = self.make_settings()
        settings.setValue("library/root_folders", [str(self.root / "missing-library-root")])
        window = self.window(settings)
        window.show()
        with patch("application_library_ui.LibraryScanDialog") as scan_dialog, \
             patch("desktop_app.QMessageBox.warning") as warning:
            self.wait_until(lambda: "could not be found" in window.library_panel.status_label.text())
        scan_dialog.assert_not_called()
        warning.assert_not_called()
        self.assertFalse(window.library_panel._scan_succeeded)
        self.assertIn("finished with issues", window.statusBar().currentMessage())

    def test_queued_application_selection_promotes_without_blocking(self):
        settings = self.make_settings()
        first = self.make_application("nda300001")
        second = self.make_application("nda300002")
        third = self.make_application("nda300003")
        self.set_session(settings, [first, second, third])
        window = self.window(settings)
        window.show()
        keys = [window._document_key(path) for path in (first, second, third)]
        self.assertEqual(window.tree.topLevelItemCount(), 3)
        for index in range(3):
            self.assertTrue(window.tree.topLevelItem(index).text(0).endswith("(Queued)"))
        queue = window._progressive_load_queue
        self.assertTrue(all(
            queue.status(key).state is ApplicationLoadState.QUEUED for key in keys
        ))
        self.assertEqual(
            window.library_panel._application_load_status[keys[0]][0],
            ApplicationLoadState.QUEUED,
        )
        self.wait_until(lambda: window._progressive_restore_dialog is not None
                        and queue.status(keys[0]).state is ApplicationLoadState.LOADING)
        self.assertEqual(
            window._progressive_placeholders[keys[0]].data(
                0, Qt.ItemDataRole.UserRole).key,
            keys[0],
        )
        self.assertIn("(Loading...)", window._progressive_placeholders[keys[0]].text(0))
        third_item = window._progressive_placeholders[keys[2]]
        window.tree.setCurrentItem(third_item)
        self.assertEqual(queue.status(keys[2]).priority, LoadPriority.FOREGROUND)
        dialog = window._progressive_restore_dialog
        self.assertEqual(
            window._document_key(dialog._jobs[dialog._job_index + 1].path), keys[2]
        )
        self.wait_until(lambda: not window._restoring_workspace
                        and window._progressive_restore_dialog is None, timeout=120000)
        self.assertEqual(set(window._loaded_applications), set(keys))
        self.assertEqual(window._progressive_placeholders, {})
        tree_order = [
            window._application_key(
                window.tree.topLevelItem(index).data(0, Qt.ItemDataRole.UserRole)
            )
            for index in range(window.tree.topLevelItemCount())
        ]
        self.assertEqual(tree_order, [keys[0], keys[2], keys[1]])
        self.assertIsNotNone(window.application)
        self.assertEqual(window._application_key(window.application), keys[2])

    def test_remove_loading_application_ignores_inflight_result(self):
        settings = self.make_settings()
        first = self.make_application("nda300004")
        second = self.make_application("nda300005")
        self.set_session(settings, [first, second])
        window = self.window(settings)
        window.show()
        first_key = window._document_key(first)
        second_key = window._document_key(second)
        queue = window._progressive_load_queue
        self.wait_until(lambda: window._progressive_restore_dialog is not None
                        and queue.status(first_key).state is ApplicationLoadState.LOADING)
        payload = window._progressive_placeholders[first_key].data(
            0, Qt.ItemDataRole.UserRole)
        self.assertIsInstance(payload, desktop_app.LoadingWorkspaceApplication)
        with patch("desktop_app.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.Yes):
            window._remove_loading_workspace_application(payload)
        self.assertIs(queue.status(first_key).state, ApplicationLoadState.NOT_LOADED)
        self.assertNotIn(first_key, window._progressive_placeholders)
        self.assertFalse(any(window._document_key(Path(path)) == first_key
                             for path in window._unrestored_workspace_paths))
        self.wait_until(lambda: not window._restoring_workspace
                        and window._progressive_restore_dialog is None)
        self.assertNotIn(first_key, window._loaded_applications)
        self.assertIn(second_key, window._loaded_applications)
        snapshot = window._workspace_snapshot()
        snapshot_keys = {window._document_key(Path(path)) for path in snapshot["paths"]}
        self.assertEqual(snapshot_keys, {second_key})
        self.assertEqual(window.tree.topLevelItemCount(), 1)
        payload = window.tree.topLevelItem(0).data(0, Qt.ItemDataRole.UserRole)
        self.assertEqual(window._application_key(payload), second_key)

    def test_library_load_state_indicators_are_subtle(self):
        settings = self.make_settings(progressive=False)
        window = self.window(settings)
        panel = window.library_panel
        key = window._document_key(self.root / "library-demo")
        item = QTreeWidgetItem(["demo"])
        item.setData(0, Qt.ItemDataRole.UserRole, str(self.root / "library-demo"))
        item.setToolTip(0, "C:\\demo")
        item.setToolTip(1, "C:\\demo")
        item.setData(0, int(Qt.ItemDataRole.UserRole) + 1, "C:\\demo")
        panel.applications_list.addTopLevelItem(item)
        panel.set_application_load_state(key, ApplicationLoadState.QUEUED)
        self.assertIn("Loading status: Queued", item.toolTip(0))
        panel.set_application_load_state(key, ApplicationLoadState.LOADING)
        self.assertIn("Loading status: Loading", item.toolTip(0))
        panel.set_application_load_state(key, ApplicationLoadState.FAILED, "broken")
        self.assertIn("Failed", item.toolTip(0))
        self.assertIn("broken", item.toolTip(0))
        panel.set_application_load_state(key, ApplicationLoadState.READY)
        self.assertEqual(item.toolTip(0), "C:\\demo")
        panel.set_application_load_state(key, ApplicationLoadState.LOADING)
        panel.set_application_load_state(key, ApplicationLoadState.NOT_LOADED)
        self.assertEqual(item.toolTip(0), "C:\\demo")

    def test_library_scan_reuses_loaded_models_without_reparse(self):
        settings = self.make_settings()
        first = self.make_application("nda400001")
        second = self.make_application("nda400002")
        self.set_session(settings, [first, second])
        settings.setValue("library/root_folders", [str(self.root)])
        parse_calls = []
        original_load = desktop_app.load_submission
        started_states = []
        holder = {}
        original_start = ApplicationLibraryPanel.start_deferred_scan

        def counting_load(path, *args, **kwargs):
            parse_calls.append(str(path))
            return original_load(path, *args, **kwargs)

        def recording_start(panel, *args, **kwargs):
            window = holder.get("window")
            started_states.append(window is not None and not window._restoring_workspace)
            return original_start(panel, *args, **kwargs)

        with patch("desktop_app.load_submission", side_effect=counting_load), \
             patch.object(ApplicationLibraryPanel, "start_deferred_scan", recording_start):
            window = self.window(settings)
            holder["window"] = window
            window.show()
            self.wait_until(lambda: not window._restoring_workspace
                            and window._progressive_restore_dialog is None, timeout=120000)
            self.wait_until(
                lambda: "Found 2 application(s)" in window.library_panel.status_label.text(),
                timeout=60000,
            )
        first_key = window._document_key(first)
        second_key = window._document_key(second)
        parsed = {window._document_key(Path(path)) for path in parse_calls}
        self.assertEqual(parsed, {first_key, second_key})
        self.assertEqual(len(parse_calls), 2)
        self.assertEqual(started_states, [True])
        self.assertEqual(window.library_panel.applications_list.topLevelItemCount(), 2)
        self.assertEqual(len(window.library_panel._applications), 2)
        self.assertTrue(window.library_panel._scan_succeeded)

    def test_ui_timer_ticks_during_slow_parse(self):
        settings = self.make_settings()
        app_root = self.make_application("nda400003")
        self.set_session(settings, [app_root])
        window = self.window(settings)
        window.show()
        key = window._document_key(app_root)
        ticks = []
        timer = QTimer()
        timer.setInterval(20)
        timer.timeout.connect(lambda: ticks.append(time.monotonic()))
        timer.start()
        self.addCleanup(timer.stop)
        original_run = desktop_app.SubmissionParseTask.run

        def slow_run(task):
            time.sleep(0.3)
            original_run(task)

        with patch.object(desktop_app.SubmissionParseTask, "run", slow_run):
            self.wait_until(lambda: window._progressive_restore_dialog is not None
                            and window._progressive_load_queue.status(key).state
                            is ApplicationLoadState.LOADING)
            ticks.clear()
            QTest.qWait(300)
            observed = len(ticks)
            self.assertGreaterEqual(observed, 5)
            self.wait_until(lambda: not window._restoring_workspace
                            and window._progressive_restore_dialog is None, timeout=90000)
        self.assertIn(key, window._loaded_applications)
        self.assertGreaterEqual(observed, 5)

    def test_close_cancels_background_library_scan(self):
        settings = self.make_settings()
        library_root = self.root / "library-root"
        library_root.mkdir()
        settings.setValue("library/root_folders", [str(library_root)])
        window = self.window(settings)
        window.show()
        original_run = desktop_app.LibraryScanTask.run

        def slow_run(task):
            time.sleep(0.3)
            original_run(task)

        with patch.object(desktop_app.LibraryScanTask, "run", slow_run):
            self.wait_until(lambda: window.library_panel._background_scan_task is not None)
            window.close()
            self.assertFalse(window.isVisible())
            QThreadPool.globalInstance().waitForDone(5000)
            QTest.qWait(100)
        self.assertTrue(window.library_panel._background_scan_abandoned)
        self.assertFalse(window.library_panel._scan_succeeded)


if __name__ == "__main__":
    unittest.main()
