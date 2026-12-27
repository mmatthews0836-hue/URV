import os
import json
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from itertools import product
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QProcess, QSettings, Qt
from PySide6.QtGui import QAction
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from application_summary import build_request, extract_suggestions
from correspondence import CorrespondenceError, CorrespondenceService, RegulatoryMetadataStore
from desktop_app import ApplicationLibraryPanel, EctdWindow, LifecycleTreeItem, NonEctdFolder
from feature_flags import FeatureFlags
from leafy_assistant import ENABLED_KEY, FREQUENCY_KEY, POSITION_KEY, LeafyAssistant
from non_ectd_content import walk_content
from file_security import local_path
from submission_model import SubmissionModel, SubmissionSequence


class FeatureFlagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        app_root = self.root / "nda123456"
        sequence = app_root / "0000"
        sequence.mkdir(parents=True)
        self.model = SubmissionModel(app_root, "nda123456", "123456", [
            SubmissionSequence("0000", sequence, [], None),
        ])
        self.folders = {}
        for module, namespace in (("non_ectd", "correspondence"),
                                  ("correspondence", "correspondence_content")):
            folder = self.root / module
            folder.mkdir()
            (folder / "record.txt").write_text("Date: 2024-01-02\nneedle " + module, encoding="utf-8")
            CorrespondenceService(self.settings, namespace).set_folder(app_root, folder)
            self.folders[module] = folder
        self.windows = []
        self.addCleanup(self.close_windows)
        scan = patch.object(ApplicationLibraryPanel, "scan")
        scan.start()
        self.addCleanup(scan.stop)
        index = patch.object(EctdWindow, "_schedule_document_index")
        index.start()
        self.addCleanup(index.stop)

    def close_windows(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        QTest.qWait(250)

    def window(self, non_ectd=True, correspondence=True, planning=False):
        for name, enabled in (("non_ectd", non_ectd), ("correspondence", correspondence),
                              ("submissions_planning", planning)):
            self.settings.setValue("features/enable_" + name, enabled)
        window = EctdWindow(settings=self.settings)
        self.windows.append(window)
        return window

    def record_paths(self, window):
        paths = set()
        pending = [window.tree.topLevelItem(index) for index in range(window.tree.topLevelItemCount())]
        while pending:
            item = pending.pop()
            pending.extend(item.child(index) for index in range(item.childCount()))
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if (isinstance(payload, (LifecycleTreeItem, NonEctdFolder))
                    and payload.event.source_document not in self.folders.values()):
                paths.add(payload.event.source_document.resolve())
        return paths

    def test_defaults_and_internal_boolean_values(self):
        self.assertEqual(FeatureFlags.from_settings(self.settings), FeatureFlags())
        for value in (False, "false", "0", 0):
            self.settings.setValue("features/enable_non_ectd", value)
            self.assertFalse(FeatureFlags.from_settings(self.settings).enable_non_ectd)
        for value in (True, "true", "1", 1):
            self.settings.setValue("features/enable_non_ectd", value)
            self.assertTrue(FeatureFlags.from_settings(self.settings).enable_non_ectd)

    def test_invalid_configuration_is_an_explicit_error(self):
        self.settings.setValue("features/enable_non_ectd", "perhaps")
        with self.assertRaisesRegex(ValueError, "features/enable_non_ectd"):
            FeatureFlags.from_settings(self.settings)
        with patch("desktop_app.CorrespondenceService") as service:
            with self.assertRaises(ValueError):
                EctdWindow(settings=self.settings)
            service.assert_not_called()

    def test_flags_are_a_startup_snapshot(self):
        window = self.window(False, False)
        self.settings.setValue("features/enable_non_ectd", True)
        self.assertFalse(window.feature_flags.enable_non_ectd)
        with self.assertRaises(FrozenInstanceError):
            window.feature_flags.enable_non_ectd = True
        self.assertEqual(window._content_services, {})

    def test_leafy_is_hidden_and_saved_settings_survive_reenablement(self):
        self.settings.setValue(ENABLED_KEY, True)
        self.settings.setValue(FREQUENCY_KEY, "manual")
        self.settings.setValue(POSITION_KEY, QPoint(10, 20))
        saved = {key: self.settings.value(key) for key in (ENABLED_KEY, FREQUENCY_KEY, POSITION_KEY)}
        with patch("desktop_app.LeafyAssistant", wraps=LeafyAssistant) as constructor:
            window = self.window()
        window.show()
        self.app.processEvents()
        constructor.assert_not_called()
        self.assertFalse(window.feature_flags.enable_leafy)
        self.assertFalse(window.findChildren(LeafyAssistant))
        self.assertFalse(any("leafy" in action.text().casefold()
                             or "regulatory assistant" in action.text().casefold()
                             for action in window.findChildren(QAction)))
        window._queue_leafy_context()
        window.close()
        self.assertEqual({key: self.settings.value(key) for key in saved}, saved)

        self.settings.setValue("features/enable_leafy", True)
        restored = self.window()
        restored.show()
        self.app.processEvents()
        self.assertTrue(restored.leafy.active)
        self.assertTrue(restored.leafy.isVisible())
        self.assertTrue(restored.leafy_enable_action.isChecked())
        self.assertEqual(restored.leafy.frequency, "manual")
        self.assertEqual(restored.leafy._preferred_position, QPoint(10, 20))

    def test_disabled_leafy_does_not_read_invalid_saved_settings(self):
        self.settings.setValue(ENABLED_KEY, "invalid")
        self.settings.setValue(FREQUENCY_KEY, "invalid")
        with patch.object(LeafyAssistant, "load_settings") as load:
            window = self.window()
        load.assert_not_called()
        self.assertNotIn("leafy", window.statusBar().currentMessage().casefold())
        window.close()
        self.assertEqual(self.settings.value(ENABLED_KEY), "invalid")
        self.assertEqual(self.settings.value(FREQUENCY_KEY), "invalid")

    def test_all_combinations_gate_startup_services_scans_navigation_and_menus(self):
        for non_ectd, correspondence, planning in product((False, True), repeat=3):
            with self.subTest(non_ectd=non_ectd, correspondence=correspondence, planning=planning):
                self.settings.remove("non_ectd_folders")
                with patch("desktop_app.CorrespondenceService", wraps=CorrespondenceService) as constructor:
                    window = self.window(non_ectd, correspondence, planning)
                self.assertEqual(constructor.call_count, int(non_ectd))
                self.assertIsInstance(window.metadata_store, RegulatoryMetadataStore)
                self.assertFalse(hasattr(window.metadata_store, "correspondence_events"))
                with patch("correspondence.walk_content", wraps=walk_content) as record_walk, \
                     patch("desktop_app.walk_content", wraps=walk_content) as tree_walk:
                    window._load_library_application(self.model)
                enabled = ({"non_ectd"} | ({"correspondence"} if correspondence else set())) if non_ectd else set()
                self.assertEqual(set(window._content_services), {"non_ectd"} if non_ectd else set())
                expected_roots = {self.folders[name] for name in enabled}
                self.assertEqual({call.args[0] for call in record_walk.call_args_list}, expected_roots)
                self.assertEqual({call.args[0] for call in tree_walk.call_args_list},
                                 {local_path(self.model.folder_path),
                                  local_path(self.model.sequences[0].folder_path)})
                expected_paths = {(folder / "record.txt").resolve() for folder in expected_roots}
                self.assertEqual(self.record_paths(window), expected_paths)
                self.assertEqual({item.document_path.resolve() for item in window._search_event_candidates(self.model)},
                                 expected_paths)
                for name, folder in self.folders.items():
                    self.assertIs(window._application_for_path(folder / "record.txt"),
                                  self.model if name in enabled else None)
                menu = window._create_tree_context_menu(window.tree.topLevelItem(0))
                labels = [action.text() for action in menu.actions()]
                self.assertEqual("Add Folder..." in labels, non_ectd)
                self.assertFalse(any("Planning" in label or "enable_" in label for label in labels))
                menu.deleteLater()
                records, warnings = window._collect_regulatory_report_records([window._application_key(self.model)])
                self.assertEqual(len(records), 1 + len(enabled))
                self.assertEqual(warnings, [])
                window._load_library_application(self.model)
                self.assertEqual(self.record_paths(window), expected_paths)

    def test_ectd_cannot_be_disabled_and_sequence_overrides_survive(self):
        self.settings.setValue("features/enable_ectd", False)
        window = self.window(False, False)
        window.metadata_store.save_sequence_override(self.model.folder_path, "0000", "descriptor", "Saved")
        window._load_library_application(self.model)
        event = window._sequence_lifecycle_event(self.model.folder_path, self.model.sequences[0])
        self.assertEqual(event.record_format, "eCTD")
        self.assertEqual(event.description, "Saved")
        self.assertIs(window._application_for_path(self.model.sequences[0].folder_path), self.model)
        self.assertIsNone(window.correspondence_service)
        menu = window._create_tree_context_menu(window.tree.topLevelItem(0).child(0))
        self.assertTrue(any("Edit" in action.text() for action in menu.actions()))
        menu.deleteLater()

    def test_legacy_folders_are_consolidated_under_non_ectd(self):
        window = self.window(True, True)
        window._load_library_application(self.model)
        folders = window._enabled_content_folders(self.model)
        self.assertEqual([(name, folder) for name, _, folder in folders],
                         [("non_ectd", self.folders["non_ectd"]),
                          ("non_ectd", self.folders["correspondence"])])
        window._load_library_application(self.model)
        self.assertEqual(len(self.record_paths(window)), 2)

    def test_two_enabled_folders_have_separate_source_roots(self):
        (self.folders["correspondence"] / "record.txt").write_text(
            "Date: 2024-01-03\nneedle correspondence", encoding="utf-8",
        )
        window = self.window()
        window._load_library_application(self.model)
        application_item = window.tree.topLevelItem(0)
        paths = [application_item.child(index).data(0, Qt.ItemDataRole.UserRole).event.source_document
                 for index in range(application_item.childCount())
                 if isinstance(application_item.child(index).data(0, Qt.ItemDataRole.UserRole), LifecycleTreeItem)]
        self.assertEqual(paths, [
            self.folders["non_ectd"] / "record.txt", self.folders["correspondence"] / "record.txt",
        ])

    def test_disabled_missing_folder_is_never_checked_or_scanned(self):
        service = CorrespondenceService(self.settings)
        key = service._folder_key(self.model.folder_path) + "/folder"
        self.settings.setValue(key, str(self.root / "does-not-exist"))
        service.set_enabled(self.model.folder_path, False)
        window = self.window(True, True)
        with patch("correspondence.walk_content", wraps=walk_content) as scan:
            window._load_library_application(self.model)
        self.assertEqual([call.args[0] for call in scan.call_args_list],
                         [self.folders["correspondence"]])

    def test_overlapping_folders_report_configuration_error_without_scanning(self):
        service = CorrespondenceService(self.settings, "correspondence_content")
        service.set_folder(self.model.folder_path, self.folders["non_ectd"])
        window = self.window(True, False)
        with self.assertLogs("desktop_app", level="ERROR"), \
             patch("correspondence.walk_content") as scan, patch("desktop_app.walk_content") as tree_scan, \
             patch("desktop_app.QMessageBox.warning") as warning:
            window._load_library_application(self.model)
        scan.assert_not_called()
        self.assertEqual({call.args[0] for call in tree_scan.call_args_list},
                         {local_path(self.model.folder_path),
                          local_path(self.model.sequences[0].folder_path)})
        for call in tree_scan.call_args_list:
            self.assertIn(local_path(self.folders["non_ectd"]),
                          {local_path(path) for path in call.kwargs["excluded_roots"]})
        state = window._loaded_applications[window._application_key(self.model)]
        self.assertIn("must be separate", state.content_scan_errors[0])
        self.assertIn("must be separate", warning.call_args.args[2])
        self.assertEqual(self.record_paths(window), set())

    def test_disabled_module_folder_actions_cannot_be_invoked(self):
        window = self.window(False, False)
        with self.assertRaisesRegex(CorrespondenceError, "disabled"):
            window._select_correspondence_folder(self.model)
        with self.assertRaisesRegex(CorrespondenceError, "disabled"):
            window._remove_non_ectd_folder(self.model, self.folders["non_ectd"])
        with self.assertRaisesRegex(CorrespondenceError, "disabled"):
            window._set_non_ectd_folder_enabled(self.model, self.folders["non_ectd"], True)

    def test_all_disabled_ignores_stale_overlapping_folder_configuration(self):
        CorrespondenceService(self.settings, "correspondence_content").set_folder(
            self.model.folder_path, self.folders["non_ectd"],
        )
        window = self.window(False, False)
        with patch("desktop_app.QMessageBox.warning") as warning, \
             patch("correspondence.walk_content") as scan:
            window._load_library_application(self.model)
        warning.assert_not_called()
        scan.assert_not_called()
        self.assertEqual(window._content_configuration_errors, {})
        self.assertEqual(self.record_paths(window), set())
    def test_summary_empty_root_list_does_not_fall_back_to_legacy_folder(self):
        request = build_request(self.model, self.folders["non_ectd"])
        request["content_folders"] = []
        with patch("application_summary.walk_content") as scan:
            result = extract_suggestions(request, lambda path: {})
        scan.assert_not_called()
        self.assertEqual(result["errors"], [])

    def test_summary_scans_only_explicit_enabled_roots(self):
        request = build_request(self.model, self.folders["non_ectd"])
        request["content_folders"] = [str(self.folders["correspondence"])]
        with patch("application_summary.walk_content", wraps=walk_content) as scan:
            extract_suggestions(request, lambda path: {})
        self.assertEqual([call.args[0] for call in scan.call_args_list],
                         [self.folders["correspondence"]])

    def test_summary_worker_request_contains_only_enabled_roots(self):
        for non_ectd, correspondence in product((False, True), repeat=2):
            with self.subTest(non_ectd=non_ectd, correspondence=correspondence):
                self.settings.remove("non_ectd_folders")
                window = self.window(non_ectd, correspondence)
                window._load_library_application(self.model)
                with patch.object(QProcess, "start"):
                    window._start_summary_refresh(self.model)
                request_path = Path(window._summary_temp.name) / "request.json"
                request = json.loads(request_path.read_text(encoding="utf-8"))
                expected = [str(self.folders[name]) for name in
                            (("non_ectd", "correspondence") if correspondence else ("non_ectd",))] if non_ectd else []
                self.assertEqual(request["content_folders"], expected)
                self.assertEqual(request["correspondence"], "")
                window._cancel_summary_refresh()

    def test_search_worker_request_contains_only_enabled_roots(self):
        for non_ectd, correspondence in product((False, True), repeat=2):
            with self.subTest(non_ectd=non_ectd, correspondence=correspondence):
                self.settings.remove("non_ectd_folders")
                window = self.window(non_ectd, correspondence)
                window._load_library_application(self.model)
                pane = window.document_tabs.currentWidget()
                window._pending_search = (
                    pane, "Current Application", "needle", window._search_generation, None, None,
                )
                with patch.object(QProcess, "start"), patch.object(QProcess, "write") as write, \
                     patch.object(QProcess, "closeWriteChannel"):
                    window._start_pending_application_search()
                request = json.loads(write.call_args.args[0])
                expected = [str(self.folders[name]) for name in
                            (("non_ectd", "correspondence") if correspondence else ("non_ectd",))] if non_ectd else []
                self.assertEqual([folder["path"] for folder in request["correspondence"]], expected)
                self.assertEqual(len(request["sequence_roots"]), 1)
                for folder in request["correspondence"]:
                    self.assertEqual(len(folder["excluded_roots"]), 1)
                window._cancel_application_search()

    def test_traversal_hides_links_into_an_excluded_module_root(self):
        enabled = self.folders["non_ectd"]
        disabled = self.folders["correspondence"]
        original_resolve = local_path
        folders = ["disabled-link"]
        def resolve(path, *args, **kwargs):
            if path == enabled / "disabled-link":
                return disabled
            if path == enabled / "disabled-file.txt":
                return disabled / "record.txt"
            return original_resolve(path, *args, **kwargs)
        with patch("non_ectd_content.local_path", resolve), \
             patch("non_ectd_content.os.walk", return_value=iter([
                 (str(enabled), folders, ["record.txt", "disabled-file.txt"]),
             ])):
            entries = list(walk_content(enabled, onerror=self.fail, excluded_roots=(disabled,)))
        self.assertEqual(folders, [])
        self.assertEqual(entries, [(str(enabled), [], ["record.txt"])])


if __name__ == "__main__":
    unittest.main()
