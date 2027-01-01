import os
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdf_test_fixtures import text_pdf
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QContextMenuEvent, QKeySequence, QTextDocument, QWheelEvent
from PySide6.QtGui import QAction
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QDockWidget, QLabel, QMenu, QMessageBox, QTabBar, QTabWidget, QToolBar, QToolButton, QTreeWidgetItem, QVBoxLayout, QWidget

from correspondence import LifecycleEvent
from report_ui import RegulatorySubmissionsReportDialog
from skins import DISPLAY_SKIN_SETTING
from desktop_app import (
    AUTO_SEARCH_COMMON_FOLDERS_SETTING,
    ApplicationLibraryPanel,
    EctdWindow,
    LifecycleTreeItem,
    LoadedApplicationState,
    SearchHit,
    StartupSplash,
    UI_ZOOM_LEVELS,
    UI_ZOOM_SETTING,
    _validate_startup_settings,
    _run_gui,
    format_sequence_display_name,
    main,
)
from submission_model import (
    DocumentNode,
    NodeMetadata,
    SectionNode,
    SubmissionApplicationMetadata,
    SubmissionMetadata,
    SubmissionModel,
    SubmissionNodeSelection,
    SubmissionSequence,
)


class DocumentViewerDockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.settings = QSettings(
            str(Path(self.directory.name) / "settings.ini"),
            QSettings.Format.IniFormat,
        )
        self.settings.setValue("license/tier", "professional")
        self.scan_patch = patch.object(ApplicationLibraryPanel, "scan")
        self.scan_patch.start()
        self.addCleanup(self.scan_patch.stop)
        self.index_patch = patch.object(EctdWindow, "_schedule_document_index")
        self.index_patch.start()
        self.addCleanup(self.index_patch.stop)
        self.windows = []
        self.addCleanup(self.close_windows)

    def make_window(self):
        window = EctdWindow(settings=self.settings)
        self.windows.append(window)
        window.show()
        self.app.processEvents()
        self.app.processEvents()
        return window

    def close_windows(self):
        for window in self.windows:
            window.close()
            while window.document_tabs.count():
                window._close_document_tab(0)
            if window.document_viewer_dock.isFloating():
                window.document_viewer_dock.close()
        QTest.qWait(250)

    def send_wheel(self, widget, delta, modifiers=Qt.KeyboardModifier.ControlModifier, pixels=0):
        event = QWheelEvent(
            QPointF(1, 1), QPointF(1, 1), QPoint(0, pixels), QPoint(0, delta),
            Qt.MouseButton.NoButton, modifiers, Qt.ScrollPhase.NoScrollPhase, False,
        )
        QApplication.sendEvent(widget, event)

    def test_health_check_controls_and_worker_are_removed(self):
        self.settings.setValue("healthCheck/legacy", "preserve")
        window = self.make_window()
        self.assertFalse(hasattr(window, "health_action"))
        self.assertFalse(hasattr(window, "_show_application_health"))
        self.assertFalse(any("health check" in action.text().casefold()
                             for action in window.findChildren(QAction)))
        self.assertEqual(self.settings.value("healthCheck/legacy"), "preserve")
        with self.assertRaises(SystemExit) as error:
            main(["--health-worker", "request.json", "report.json"])
        self.assertEqual(error.exception.code, 2)
        report = Path(self.directory.name) / "report.json"
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")),
             "--health-worker", str(Path(self.directory.name) / "request.json"), str(report)],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments", result.stderr)
        self.assertFalse(report.exists())

    def test_ui_zoom_scales_panels_dialogs_and_restores_settings(self):
        window = self.make_window()
        dialog = QDialog(window)
        layout = QVBoxLayout(dialog)
        label = QLabel("Dialog text")
        layout.addWidget(label)
        dialog.show()
        report = RegulatorySubmissionsReportDialog([], lambda *_args: ([], []), window)
        report.show()
        self.addCleanup(report.close)
        self.addCleanup(dialog.close)
        self.app.processEvents()
        pane = window.document_tabs.currentWidget()
        widgets = (window.tree, window.regulatory_summary, window.advanced_toggle,
                   window.dock_search_field, window.search_results, window.menuBar(),
                   pane.define_grid, label, report.table)
        baseline = [widget.font().pointSizeF() for widget in widgets]

        self.send_wheel(window.tree.viewport(), 120)
        self.send_wheel(label, 120)
        self.app.processEvents()
        self.assertEqual(window._ui_zoom.level, 125)
        self.assertEqual(self.settings.value(UI_ZOOM_SETTING, type=int), 125)
        self.assertEqual(window.statusBar().currentMessage(), "UI Zoom: 125%")
        for widget, initial in zip(widgets, baseline):
            self.assertAlmostEqual(widget.font().pointSizeF(), initial * 1.25, delta=0.15)

        self.send_wheel(report.table.viewport(), 120 * 10)
        self.assertEqual(window._ui_zoom.level, UI_ZOOM_LEVELS[-1])
        for widget, initial in zip(widgets, baseline):
            self.assertAlmostEqual(widget.font().pointSizeF(), initial * 2, delta=0.15)
        self.send_wheel(window.tree.viewport(), -120 * 10)
        self.assertEqual(window._ui_zoom.level, UI_ZOOM_LEVELS[0])
        for widget, initial in zip(widgets, baseline):
            self.assertAlmostEqual(widget.font().pointSizeF(), initial * 0.9, delta=0.15)
        self.send_wheel(window.tree.viewport(), 60)
        self.assertEqual(window._ui_zoom.level, 90)
        self.send_wheel(window.tree.viewport(), 60)
        self.assertEqual(window._ui_zoom.level, 100)
        self.send_wheel(window.tree.viewport(), 0, pixels=40)
        self.assertEqual(window._ui_zoom.level, 110)
        self.send_wheel(window.tree.viewport(), 120, Qt.KeyboardModifier.NoModifier)
        self.assertEqual(window._ui_zoom.level, 110)
        dialog.close()
        report.close()
        window.close()
        reopened = self.make_window()
        self.assertEqual(reopened._ui_zoom.level, 110)
        self.assertAlmostEqual(reopened.tree.font().pointSizeF(), baseline[0] * 1.10, delta=0.15)

    def test_ui_zoom_preserves_pdf_wheel(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        pane = window.document_tabs.currentWidget()
        pane.viewer_stack.setCurrentWidget(pane.pdf_view)
        self.send_wheel(pane.pdf_view.viewport(), 120)
        self.assertAlmostEqual(pane.zoom_factor, 1.1)
        self.assertEqual(window._ui_zoom.level, 100)
        self.send_wheel(window.tree.viewport(), 120)
        self.app.processEvents()
        self.assertEqual(window._ui_zoom.level, 110)
        self.assertAlmostEqual(pane.zoom_factor, 1.1)
        self.assertAlmostEqual(pane.pdf_view.zoomFactor(), 1.1)
        window._toggle_separate_document_window(pane)
        detached = window._separate_document_windows[pane]
        self.send_wheel(pane.pdf_view.viewport(), -120)
        self.assertAlmostEqual(pane.zoom_factor, 1.0)
        self.assertEqual(window._ui_zoom.level, 110)
        self.send_wheel(detached, 120)
        self.assertEqual(window._ui_zoom.level, 125)
        self.assertAlmostEqual(pane.pdf_view.zoomFactor(), 1.0)

    def test_ui_zoom_reports_settings_write_failure(self):
        window = self.make_window()
        with patch.object(self.settings, "status", return_value=QSettings.Status.AccessError):
            self.send_wheel(window.tree.viewport(), 120)
        self.assertEqual(window._ui_zoom.level, 100)
        self.assertFalse(self.settings.contains(UI_ZOOM_SETTING))
        self.assertIn("Unable to save UI zoom", window.statusBar().currentMessage())

    def test_invalid_ui_zoom_is_reported_as_invalid_startup_setting(self):
        self.settings.setValue(UI_ZOOM_SETTING, 123)
        with self.assertRaisesRegex(ValueError, "Invalid saved UI zoom"):
            _validate_startup_settings(self.settings)

    def test_float_preserves_document_and_restores_layout(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        document = Path(self.directory.name) / "cover-letter.txt"
        document.write_text("Cover letter", encoding="utf-8")
        window._open_document_from_tree(document, "Cover Letter")
        pane = window.document_tabs.currentWidget()

        window.document_viewer_dock.setFloating(True)
        self.app.processEvents()
        self.assertTrue(window.document_viewer_dock.isFloating())
        self.assertTrue(window.document_viewer_dock.isVisible())
        self.assertIs(window.document_tabs.currentWidget(), pane)
        self.assertEqual(pane.document_path, document)

        window.workspace.setCurrentWidget(window.viewer_page)
        self.app.processEvents()
        self.assertIs(window.document_tabs.currentWidget(), pane)
        self.assertTrue(window.document_viewer_dock.isFloating())

        window.close()
        self.app.processEvents()
        restored = self.make_window()
        restored.workspace.setCurrentWidget(restored.viewer_page)
        self.app.processEvents()
        self.assertTrue(restored.document_viewer_dock.isFloating())
        self.assertTrue(restored.document_viewer_dock.isVisible())
        restored.document_viewer_dock.setFloating(False)
        self.app.processEvents()
        self.assertFalse(restored.document_viewer_dock.isFloating())

    def test_old_layout_migrates_right_tabs_and_new_layout_restores(self):
        window = self.make_window()
        window.setTabPosition(Qt.DockWidgetArea.RightDockWidgetArea, QTabWidget.TabPosition.South)
        old_results = QDockWidget("Search Results", window)
        old_results.setObjectName("searchResultsDock")
        window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, old_results)
        old_controls = QDockWidget("Search Controls", window)
        old_controls.setObjectName("searchControlsDock")
        window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, old_controls)
        window.tabifyDockWidget(window.metadata_dock, old_controls)
        old_validation = QDockWidget("Validation Messages", window)
        old_validation.setObjectName("validationMessagesDock")
        window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, old_validation)
        window.tabifyDockWidget(old_results, old_validation)
        legacy_state = window.saveState(3)
        window.close()
        self.settings.setValue("window/state", legacy_state)
        self.settings.setValue("window/state_version", 3)
        migrated = self.make_window()
        self.assertEqual(migrated.tabPosition(Qt.DockWidgetArea.RightDockWidgetArea),
                         QTabWidget.TabPosition.North)
        self.assertEqual(set(migrated.tabifiedDockWidgets(migrated.search_results_dock)),
                         {migrated.regulatory_summary_dock, migrated.metadata_dock})
        expected = ["Search", "Record Details", "Metadata Panel"]
        self.assertTrue(any([bar.tabText(index) for index in range(bar.count())] == expected
                            for bar in migrated.findChildren(QTabBar)))
        self.assertEqual(migrated.dockWidgetArea(migrated.search_results_dock),
                         Qt.DockWidgetArea.RightDockWidgetArea)
        migrated.search_results_dock.hide()
        migrated._save_window_state()
        self.assertEqual(int(self.settings.value("window/state_version")), 5)
        migrated.close()
        restored = self.make_window()
        self.assertTrue(restored.search_results_dock.isHidden())
        self.assertEqual(restored.tabPosition(Qt.DockWidgetArea.RightDockWidgetArea),
                         QTabWidget.TabPosition.North)
        window_menu = next(action.menu() for action in restored.menuBar().actions()
                           if action.text() == "&Window")
        self.assertIn(restored.search_results_dock.toggleViewAction(), window_menu.actions())
        self.assertNotIn("Search Results", [action.text() for action in window_menu.actions()])
        self.assertNotIn("Search Controls", [action.text() for action in window_menu.actions()])
        self.assertNotIn("Validation Messages", [action.text() for action in window_menu.actions()])

    def test_validation_panel_is_absent_and_viewer_uses_reclaimed_space(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        self.app.processEvents()
        self.assertIsNone(window.findChild(QDockWidget, "validationMessagesDock"))
        self.assertIsNone(window.findChild(QWidget, "validationMessages"))
        self.assertNotIn(
            "Validation: Not validated",
            [label.text() for label in window.statusBar().findChildren(QLabel)],
        )
        self.assertLessEqual(abs(window.workspace.height() - window.navigator_dock.height()), 10)

    def test_legacy_validation_dock_is_removed_from_saved_layouts(self):
        for placement in ("bottom", "tabbed", "floating", "hidden"):
            with self.subTest(placement=placement):
                self.settings.clear()
                old = self.make_window()
                old.workspace.setCurrentWidget(old.viewer_page)
                legacy = QDockWidget("Validation Messages", old)
                legacy.setObjectName("validationMessagesDock")
                old.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, legacy)
                if placement == "tabbed":
                    old.tabifyDockWidget(old.metadata_dock, legacy)
                elif placement == "floating":
                    legacy.setFloating(True)
                elif placement == "hidden":
                    legacy.hide()
                old.document_viewer_dock.setFloating(True)
                old.navigator_dock.setFloating(True)
                old.metadata_dock.hide()
                self.app.processEvents()
                legacy_state = old.saveState(4)
                viewer_state = old.viewer_dock_host.saveState()
                old.close()
                self.settings.setValue("window/state", legacy_state)
                self.settings.setValue("window/state_version", 4)
                self.settings.setValue("window/document_viewer_state", viewer_state)

                migrated = self.make_window()
                self.assertIsNone(migrated.findChild(QDockWidget, "validationMessagesDock"))
                self.assertTrue(migrated.document_viewer_dock.isFloating())
                self.assertTrue(migrated.navigator_dock.isFloating())
                self.assertTrue(migrated.metadata_dock.isHidden())
                self.assertLessEqual(
                    migrated.statusBar().geometry().top() - migrated.workspace.geometry().bottom(),
                    10,
                )
                self.assertEqual(int(self.settings.value("window/state_version")), 5)
                self.assertNotIn(
                    "validationMessagesDock".encode("utf-16-be"),
                    bytes(self.settings.value("window/state")),
                )
                migrated.close()
                restored = self.make_window()
                self.assertTrue(restored.document_viewer_dock.isFloating())
                self.assertTrue(restored.navigator_dock.isFloating())
                self.assertTrue(restored.metadata_dock.isHidden())
                self.assertIsNone(restored.findChild(QDockWidget, "validationMessagesDock"))
                restored.close()

    def test_closed_viewer_can_be_reopened_from_library(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        self.app.processEvents()
        pane = window.document_tabs.currentWidget()
        self.assertEqual(window.document_viewer_dock.windowTitle(), "Viewer")
        self.assertEqual(window.document_viewer_dock.objectName(), "documentViewerDock")
        self.assertEqual(window.document_viewer_dock.toggleViewAction().text(), "Viewer")
        window.document_viewer_dock.close()
        window.document_viewer_dock.toggleViewAction().trigger()
        self.app.processEvents()
        self.assertIs(window.document_tabs.currentWidget(), pane)
        window.document_viewer_dock.close()
        window.close()
        self.app.processEvents()

        restored = self.make_window()
        self.assertTrue(restored.document_viewer_dock.isHidden())
        action = restored.document_viewer_dock.toggleViewAction()
        self.assertFalse(action.isChecked())
        action.trigger()
        self.app.processEvents()
        self.assertIs(restored.workspace.currentWidget(), restored.viewer_page)
        self.assertTrue(restored.document_viewer_dock.isVisible())
        self.assertTrue(action.isChecked())

    def test_reports_tools_and_view_actions_without_main_toolbar(self):
        window = self.make_window()
        menus = {action.text(): action.menu() for action in window.menuBar().actions()}
        self.assertIsNone(window.findChild(QToolBar, "mainToolbar"))
        self.assertNotIn("Main", [action.text() for action in menus["&View"].actions()])
        self.assertEqual(
            menus["&Reports"].actions(),
            [window.regulatory_report_action, window.study_inventory_action,
             window.product_relevance_action, window.user_data_report_action,
             window.record_date_report_action],
        )
        self.assertEqual(window.product_relevance_action.text(), "Product Relevance View")
        self.assertIn(window.refresh_action, menus["&View"].actions())
        self.assertIn(window.refresh_action, menus["&Tools"].actions())
        self.assertIn(window.combined_pdf_action, menus["&Tools"].actions())
        self.assertNotIn(
            "Enable Snapshot Startup (Experimental)",
            [action.text() for action in menus["&Tools"].actions()],
        )
        self.assertFalse(hasattr(window, "snapshot_startup_action"))
        self.assertFalse(hasattr(window, "_set_snapshot_startup_enabled"))
        for action in (window.regulatory_report_action, window.study_inventory_action,
                       window.product_relevance_action):
            self.assertNotIn(action, menus["&Tools"].actions())
        def all_actions(menu):
            for action in menu.actions():
                yield action
                if action.menu() is not None:
                    yield from all_actions(action.menu())
        for action in (action for menu in menus.values() for action in all_actions(menu)):
            label = action.text().replace("&", "").casefold()
            self.assertNotIn("application library", label)
            self.assertNotIn("scan computer", label)
        self.assertIn(window.open_action, menus["&File"].actions())
        for action in (
            window.back_action, window.forward_action, window.expand_all_action,
            window.collapse_all_action, window.search_action,
        ):
            self.assertIn(action, menus["&Navigate"].actions())
        self.assertEqual(window.open_action.shortcut(), QKeySequence(QKeySequence.StandardKey.Open))
        self.assertEqual(window.back_action.shortcut(), QKeySequence("Alt+Left"))
        self.assertEqual(window.forward_action.shortcut(), QKeySequence("Alt+Right"))
        self.assertEqual(window.search_action.shortcut(), QKeySequence(QKeySequence.StandardKey.Find))
        window.workspace.setCurrentWidget(window.viewer_page)
        self.app.processEvents()
        pane = window.document_tabs.currentWidget()
        self.assertTrue(pane.viewer_toolbar.isVisible())
        self.assertIn(pane.bookmarks_action, pane.viewer_toolbar.actions())

    def test_combined_pdf_is_available_from_ui_and_worker(self):
        window = self.make_window()
        self.assertEqual(window.combined_pdf_action.text(), "Create Combined PDF")
        with patch.object(window, "_create_combined_pdf_enabled") as generate:
            window.combined_pdf_action.trigger()
            window._create_combined_pdf([], search=True)
        self.assertEqual(generate.call_count, 2)
        self.assertIn("Create a read-only", window.combined_pdf_action.statusTip())
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")),
             "--combined-pdf-worker"],
            input="{}", capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn('"type": "error"', result.stderr)
        self.assertNotIn("temporarily unavailable", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_legacy_toolbar_layout_restores_without_toolbar(self):
        old = self.make_window()
        legacy = old.addToolBar("Main")
        legacy.setObjectName("mainToolbar")
        self.app.processEvents()
        state = old.saveState(5)
        old.close()
        self.settings.setValue("window/state", state)
        self.settings.setValue("window/state_version", 5)
        window = self.make_window()
        self.assertIsNone(window.findChild(QToolBar, "mainToolbar"))
        window._save_window_state()
        self.assertNotIn("mainToolbar".encode("utf-16-be"),
                         bytes(self.settings.value("window/state")))
        for width in (960, 1250):
            window.resize(width, 800)
            self.app.processEvents()
            top = window.navigator_dock.mapTo(window, QPoint(0, 0)).y()
            self.assertLessEqual(abs(top - window.menuBar().geometry().bottom() - 1), 5)

    def test_reports_menu_actions_remain_connected(self):
        with (
            patch.object(EctdWindow, "_show_regulatory_submissions_report") as regulatory,
            patch.object(EctdWindow, "_show_study_inventory_report") as study,
            patch.object(EctdWindow, "_review_product_relevance") as relevance,
        ):
            window = self.make_window()
            reports = next(action.menu() for action in window.menuBar().actions()
                           if action.text() == "&Reports")
            for action in reports.actions()[:3]:
                action.trigger()
            regulatory.assert_called_once()
            study.assert_called_once()
            relevance.assert_called_once()

    def test_startup_shows_main_window_without_requiring_library(self):
        self.settings.setValue(AUTO_SEARCH_COMMON_FOLDERS_SETTING, True)
        with (
            patch("desktop_app.QApplication") as application,
            patch("desktop_app.QSettings", return_value=self.settings) as settings_class,
            patch("desktop_app.QMessageBox") as message_box,
            patch("desktop_app.EctdWindow") as window_class,
            patch("desktop_app.StartupSplash") as splash_class,
        ):
            application.return_value.exec.return_value = 0
            settings_class.Status = QSettings.Status
            message_box.return_value.exec.return_value = int(message_box.StandardButton.Ok)
            self.assertEqual(main(["example"]), 0)
            args = message_box.call_args.args
            self.assertEqual(args[0], message_box.Icon.Information)
            self.assertEqual(args[1], "URV Beta 0.5")
            text = QTextDocument()
            text.setHtml(args[2])
            self.assertEqual(
                text.toPlainText(),
                "Welcome to URV Beta 0.5\n\n"
                "URV is beta software. Features and behavior may change.\n\n"
                "Verify important information against the original source documents.\n\n"
                "Built by a regulatory professional, for regulatory professionals.\n\n"
                "URV (Unified Regulatory Viewer) helps users review regulatory records while preserving the original source content.\n\n"
                "Key principles:\n\n"
                "• Read-only review and navigation\n"
                "• Local-first access to records\n"
                "• Preservation of source files\n"
                "• User-controlled analysis and search\n\n"
                "URV does not create, modify, or validate submission content.\n\n"
                '"URV - Where you are valued."\n\n'
                "Copyright © 2026 Michael Matthews",
            )
            self.assertIn("<small>Copyright © 2026 Michael Matthews</small>", args[2])
            self.assertEqual(args[3], message_box.StandardButton.Ok)
            message_box.return_value.setCheckBox.assert_not_called()
            message_box.return_value.exec.assert_called_once()
            self.assertTrue(self.settings.value(AUTO_SEARCH_COMMON_FOLDERS_SETTING, type=bool))
            window_class.return_value.show.assert_called_once()
            splash_class.return_value.close.assert_called()

    def test_startup_splash_uses_selected_skin_and_falls_back_to_classic(self):
        splash = StartupSplash()
        self.addCleanup(splash.close)
        self.assertEqual(splash.skin.key, "classic")
        self.assertIn("#d4d0c8", splash.styleSheet())
        self.assertEqual(splash.font().family(), "Tahoma")
        self.assertEqual(splash.font().pointSize(), 9)
        splash.set_skin("dark")
        self.assertEqual(splash.skin.key, "dark")
        self.assertIn("#1f2328", splash.styleSheet())
        self.assertEqual(splash.font().family(), "Segoe UI")
        self.assertIn("Segoe UI", splash.title.font().family())
        splash.set_skin("unknown")
        self.assertEqual(splash.skin.key, "classic")
        self.assertIn("#d4d0c8", splash.styleSheet())

    def test_run_gui_applies_saved_skin_to_splash(self):
        self.settings.setValue(DISPLAY_SKIN_SETTING, "dark")
        splash = StartupSplash()
        self.addCleanup(splash.close)
        window = MagicMock()
        with ExitStack() as temporary_files, \
             patch("desktop_app.EctdWindow", return_value=window), \
             patch("desktop_app.QMessageBox") as message_box, \
             patch.object(self.app, "exec", return_value=0):
            message_box.StandardButton.Ok = object()
            message_box.return_value.exec.return_value = 0
            result = _run_gui(
                self.app, self.settings, Namespace(library_roots=[], library_root=None),
                temporary_files, splash,
            )
        self.assertEqual(result, 0)
        self.assertEqual(splash.skin.key, "dark")
        self.assertIn("#1f2328", splash.styleSheet())
        self.assertEqual(splash.font().family(), "Segoe UI")

    def test_splash_tracks_window_initialization_and_closes_before_event_loop(self):
        splash = StartupSplash()
        splash.show()
        observed = []
        loop_state = []
        notice_state = []

        def accept_notice():
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, QMessageBox):
                notice_state.append((dialog.checkBox(), dialog.height(),
                                     dialog.layout().heightForWidth(dialog.width())))
                dialog.done(int(QMessageBox.StandardButton.Ok))

        def check_event_loop():
            windows = [
                widget for widget in self.app.topLevelWidgets()
                if isinstance(widget, EctdWindow) and widget.isVisible()
            ]
            self.windows.extend(windows)
            loop_state.append((splash.isVisible(), len(windows), splash.progress.value(), splash.status.text()))
            return 0

        QTimer.singleShot(0, accept_notice)
        with ExitStack() as temporary_files, \
             patch.object(splash, "update_progress", wraps=splash.update_progress) as progress, \
             patch.object(self.app, "exec", side_effect=check_event_loop):
            result = _run_gui(
                self.app, self.settings, Namespace(library_roots=[], library_root=None),
                temporary_files, splash,
            )
            observed = [call.args for call in progress.call_args_list]
        self.assertEqual(result, 0)
        self.assertEqual(len(notice_state), 1)
        checkbox, height, layout_height = notice_state[0]
        self.assertIsNone(checkbox)
        self.assertLessEqual(height, layout_height + 10)
        self.assertEqual([value for value, _ in observed], [25, 30, 40, 55, 70, 85, 95, 100])
        self.assertEqual(loop_state, [(False, 1, 100, "Main window shown.")])

    def test_startup_closes_splash_on_resource_failure(self):
        with (
            patch("desktop_app.QApplication"),
            patch("desktop_app.StartupSplash") as splash_class,
            patch("desktop_app._validate_runtime_resources", side_effect=OSError("missing")),
            patch("desktop_app.QMessageBox.critical") as error_dialog,
        ):
            self.assertEqual(main([]), 1)
            splash_class.return_value.hide.assert_called_once()
            splash_class.return_value.close.assert_called_once()
            error_dialog.assert_called_once()

    def test_startup_closes_splash_on_unexpected_error(self):
        with (
            patch("desktop_app.QApplication"),
            patch("desktop_app.StartupSplash") as splash_class,
            patch("desktop_app._validate_runtime_resources"),
            patch("desktop_app.QSettings", return_value=self.settings),
            patch("desktop_app._prepare_startup_settings", return_value=self.settings),
            patch("desktop_app._run_gui", side_effect=RuntimeError("startup failure")),
        ):
            with self.assertRaisesRegex(RuntimeError, "startup failure"):
                main([])
            splash_class.return_value.close.assert_called_once()

    def test_startup_closes_splash_when_settings_recovery_exits(self):
        with (
            patch("desktop_app.QApplication"),
            patch("desktop_app.StartupSplash") as splash_class,
            patch("desktop_app._validate_runtime_resources"),
            patch("desktop_app.QSettings", return_value=self.settings),
            patch("desktop_app._prepare_startup_settings", return_value=None),
            patch("desktop_app._run_gui") as run_gui,
        ):
            self.assertEqual(main([]), 1)
            splash_class.return_value.close.assert_called_once()
            run_gui.assert_not_called()

    def test_window_titles_and_about_use_urv_branding(self):
        window = self.make_window()
        self.assertEqual(window.windowTitle(), "URV")
        model = SubmissionModel(Path(self.directory.name), "NDA 123456", "nda123456", [])
        window._activate_application_context(model)
        self.assertTrue(window.windowTitle().startswith("URV - "))
        with patch("desktop_app.QMessageBox.about") as about:
            window._show_about()
        self.assertEqual(about.call_args.args[1], "About URV")
        self.assertEqual(
            about.call_args.args[2],
            "Unified Regulatory Viewer (URV)\nVersion Beta 0.5\n\n"
            "URV is beta software. Features and behavior may change. "
            "Verify important information against the original source documents.\n\n"
            "Copyright © 2026 Michael Matthews\n\n"
            "URV is free software under the GNU General Public License v3.0 or later. The full licence text is in LICENSE. A separate commercial licence may be available from the copyright holder.\n\n"
            "Qt/PySide6/shiboken6 are used under the GNU Lesser General Public License v3.0 (LGPL-3.0). Qt is Copyright (C) The Qt Company Ltd. and other contributors. Copies of the LGPL-3.0 and GPL-3.0 licence texts, the Qt third-party notices, the written Qt source offer, and rebuild/relinking instructions are in THIRD-PARTY-NOTICES\\licenses\\Qt.\n\n"
            "Third-party license notices: see THIRD-PARTY-NOTICES\\README.md "
            "and THIRD-PARTY-LICENSES.md beside URV.exe.",
        )
        document = Path(self.directory.name) / "record.txt"
        document.write_text("test", encoding="utf-8")
        window._open_document_from_tree(document, "Record")
        pane = window.document_tabs.currentWidget()
        window._toggle_separate_document_window(pane)
        self.assertEqual(window._separate_document_windows[pane].windowTitle(), "Record - URV")

    def test_status_bar_shows_beta_indicator_beside_temporary_messages(self):
        window = self.make_window()
        label = window.beta_status_label
        self.assertEqual(label.text(), "URV Beta 0.5")
        self.assertFalse(label.pixmap() is not None and not label.pixmap().isNull())
        self.assertTrue(label.isVisible())
        self.assertTrue(window.statusBar().currentMessage() == "")
        window.statusBar().showMessage("Temporary status", 50)
        self.app.processEvents()
        self.assertFalse(label.isVisible())
        for _ in range(50):
            QTest.qWait(20)
            if not window.statusBar().currentMessage():
                break
        self.app.processEvents()
        self.assertEqual(window.statusBar().currentMessage(), "")
        self.assertTrue(label.isVisible())

    def test_help_menu_opens_third_party_disclosure(self):
        window = self.make_window()
        help_menu = next(
            action.menu() for action in window.menuBar().actions()
            if action.text() == "&Help"
        )
        actions = help_menu.actions()
        self.assertEqual(actions[0].text(), "&About URV")
        self.assertEqual(actions[1].text(), "Third-Party Software")
        observed = []

        def close_dialog():
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, QMessageBox):
                observed.append((dialog.windowTitle(), dialog.text(), dialog.standardButtons()))
                close_button = dialog.button(QMessageBox.StandardButton.Close)
                if close_button is not None:
                    close_button.click()
                else:
                    dialog.close()
            elif dialog is not None:
                dialog.close()

        QTimer.singleShot(0, close_dialog)
        actions[1].trigger()
        self.assertEqual(len(observed), 1)
        title, text, buttons = observed[0]
        self.assertEqual(title, "Third-Party Software")
        self.assertEqual(
            text,
            "URV uses third-party open-source and commercial software components.\n\n"
            "Qt/PySide6/shiboken6 are used under the GNU Lesser General Public License v3.0 (LGPL-3.0). Qt is Copyright (C) The Qt Company Ltd. and other contributors. Copies of the LGPL-3.0 and GPL-3.0 licence texts, the Qt third-party notices, the written Qt source offer, and rebuild/relinking instructions are in THIRD-PARTY-NOTICES\\licenses\\Qt.\n\n"
            "See THIRD-PARTY-NOTICES\\README.md and THIRD-PARTY-LICENSES.md beside URV.exe "
            "(or the ThirdPartyLicenses folder) for license and attribution information.\n\n"
            "Component inventory:\n\n"
            "- Python\n- PyInstaller\n- PySide6 / Qt / shiboken6\n- OpenSSL\n"
            "- SQLite\n- pypdfium2 / PDFium\n- pypdf\n- cryptography\n- cffi\n- pycparser\n"
            "- openpyxl\n- et_xmlfile\n- defusedxml\n- olefile\n- mtdxpdf\n- Microsoft Visual C++ Runtime",
        )
        self.assertEqual(buttons, QMessageBox.StandardButton.Close)

    def test_viewer_action_toolbar_and_zoom_shortcuts_work(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        pane = window.document_tabs.currentWidget()
        self.assertEqual(pane.layout.count(), 4)
        self.assertIs(pane.layout.itemAt(0).widget(), pane.viewer_toolbar)
        self.assertIs(pane.layout.itemAt(1).widget(), pane.remote_provenance_notice)
        self.assertIs(pane.layout.itemAt(2).widget(), pane.docx_notice)
        self.assertEqual(len(pane.viewer_toolbar.actions()), 8)
        toolbar_actions = pane.viewer_toolbar.actions()
        self.assertIs(toolbar_actions[0], pane.bookmarks_action)
        self.assertEqual(toolbar_actions[1:6], [
            pane.reveal_action, pane.separate_window_action, pane.external_action,
            pane.user_links_action, pane.remote_provenance_action,
        ])
        self.assertIs(toolbar_actions[6], pane.extracted_form_action)
        self.assertIs(toolbar_actions[7], pane.original_pdf_action)
        self.assertFalse(toolbar_actions[5].isVisible())
        self.assertFalse(toolbar_actions[6].isVisible())
        self.assertFalse(toolbar_actions[7].isVisible())
        self.assertEqual([action.text() for action in toolbar_actions[1:5]], [
            "Reveal in Submission Tree", "Open in Separate Window",
            "Open in Default Application", "View Linked Records",
        ])
        self.assertEqual(pane.remote_provenance_action.text(), "View DMS Metadata & Provenance")
        self.assertFalse(hasattr(pane, "actions_button"))
        self.assertFalse(hasattr(pane, "actions_menu"))
        self.assertFalse(hasattr(pane, "_sync_document_actions_button"))
        self.assertTrue(pane.bookmarks_action.toolTip())
        self.assertTrue(all(action.toolTip() for action in toolbar_actions[1:5]))
        self.assertTrue(all(action.icon().isNull() for action in toolbar_actions[1:5]))
        self.assertIs(pane.layout.itemAt(3).widget(), pane.viewer_splitter)
        pane.viewer_toolbar.setFixedWidth(320)
        self.app.processEvents()
        extension = pane.viewer_toolbar.findChild(QToolButton, "qt_toolbar_ext_button")
        self.assertIsNotNone(extension)
        self.assertTrue(extension.isVisible())
        action_buttons = [
            pane.viewer_toolbar.widgetForAction(action)
            for action in toolbar_actions[:6]
        ]
        visible_buttons = [button for button in action_buttons if button.isVisible()]
        self.assertTrue(visible_buttons)
        self.assertLess(len(visible_buttons), len(action_buttons))
        self.assertTrue(all(button.geometry().right() < 320 for button in visible_buttons))
        self.assertEqual(len({button.geometry().center().y() for button in visible_buttons}), 1)
        self.assertEqual(visible_buttons[0].text(), "Bookmarks")

        pane.viewer_stack.setCurrentWidget(pane.pdf_view)
        pane.pdf_view.setFocus()
        self.app.processEvents()
        QTest.keyClick(
            pane.pdf_view, Qt.Key.Key_Plus, Qt.KeyboardModifier.ControlModifier
        )
        self.assertAlmostEqual(pane.zoom_factor, 1.1)
        QTest.keyClick(
            pane.pdf_view, Qt.Key.Key_Minus, Qt.KeyboardModifier.ControlModifier
        )
        self.assertAlmostEqual(pane.zoom_factor, 1.0)
        pane.set_zoom(1.8)
        QTest.keyClick(
            pane.pdf_view, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier
        )
        self.assertAlmostEqual(pane.zoom_factor, 1.0)

        event = QWheelEvent(
            QPointF(1, 1),
            QPointF(1, 1),
            QPoint(),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.ControlModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        self.assertTrue(pane.eventFilter(pane.pdf_view.viewport(), event))
        self.assertAlmostEqual(pane.zoom_factor, 1.1)
        zoom_out_event = QWheelEvent(
            QPointF(1, 1),
            QPointF(1, 1),
            QPoint(),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.ControlModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        self.assertTrue(
            pane.eventFilter(pane.pdf_view.viewport(), zoom_out_event)
        )
        self.assertAlmostEqual(pane.zoom_factor, 1.0)

    def test_multiple_documents_detach_and_return_without_reloading(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        first = Path(self.directory.name) / "first.xml"
        second = Path(self.directory.name) / "second.xml"
        first.write_text("<document>First</document>", encoding="utf-8")
        second.write_text("<document>Second</document>", encoding="utf-8")

        window._open_document_from_tree(first, "First")
        first_pane = window.document_tabs.currentWidget()
        first_pane.set_zoom(1.3)
        window._toggle_separate_document_window(first_pane)
        first_window = window._separate_document_windows[first_pane]
        self.app.processEvents()
        self.assertTrue(first_window.isVisible())
        self.assertTrue(first_pane.isVisible())
        self.assertTrue(first_pane.text_preview.isVisible())

        window._open_document_from_tree(second, "Second")
        second_pane = window.document_tabs.currentWidget()
        window._toggle_separate_document_window(second_pane)
        second_window = window._separate_document_windows[second_pane]
        self.app.processEvents()
        self.assertTrue(first_window.isVisible())
        self.assertTrue(second_window.isVisible())
        self.assertTrue(second_pane.isVisible())
        self.assertTrue(second_pane.text_preview.isVisible())
        self.assertNotEqual(first_window, second_window)
        self.assertEqual(first_pane.document_path, first)
        self.assertEqual(second_pane.document_path, second)

        window._open_document_from_tree(first, "First")
        self.assertIs(window._active_document_pane, first_pane)
        self.assertTrue(first_window.isVisible())
        with patch.object(first_pane, "navigate_to_destination") as navigate:
            window._open_remote_document(first, 2, second)
            navigate.assert_called_once_with(2, second)

        first_window.close()
        self.app.processEvents()
        self.assertNotIn(first_pane, window._separate_document_windows)
        self.assertIs(window.document_tabs.currentWidget(), first_pane)
        self.assertEqual(first_pane.zoom_factor, 1.3)
        self.assertTrue(second_window.isVisible())
        window._toggle_separate_document_window(second_pane)
        self.app.processEvents()
        self.assertEqual(window.document_tabs.count(), 2)
        self.assertEqual(window.document_tabs.tabText(
            window.document_tabs.indexOf(second_pane)
        ), "Second")

    def open_text_record(self, window, name):
        path = Path(self.directory.name) / name
        path.write_text("Review " + name, encoding="utf-8")
        window.workspace.setCurrentWidget(window.viewer_page)
        window._open_document_from_tree(path, name)
        return window.document_tabs.currentWidget()

    def tab_menu_actions(self, window, pane):
        menu = window._create_document_tab_menu(
            window.document_tabs.indexOf(pane)
        )
        return {action.text(): action for action in menu.actions()}

    def test_tab_context_menu_event_shows_expected_actions(self):
        window = self.make_window()
        first = self.open_text_record(window, "first.txt")
        second = self.open_text_record(window, "second.txt")
        tab_bar = window.document_tabs.tabBar()
        self.app.processEvents()
        position = tab_bar.tabRect(
            window.document_tabs.indexOf(first)
        ).center()
        observed = []

        def inspect_menu():
            popup = self.app.activePopupWidget()
            if isinstance(popup, QMenu):
                observed.extend(
                    "<separator>" if action.isSeparator() else action.text()
                    for action in popup.actions()
                )
                popup.close()

        QTimer.singleShot(0, inspect_menu)
        event = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse,
            position,
            tab_bar.mapToGlobal(position),
        )
        self.app.sendEvent(tab_bar, event)
        self.assertEqual(observed, ["Close", "Close All"])
        self.assertIs(window.document_tabs.currentWidget(), second)
        with patch.object(window, "_create_document_tab_menu") as create_menu:
            window._show_document_tab_menu(QPoint(-1, -1))
            create_menu.assert_not_called()

    def test_viewer_toolbar_detaches_active_records_and_preserves_other_windows(self):
        window = self.make_window()
        first = self.open_text_record(window, "first.txt")
        first.set_zoom(1.3)
        second = self.open_text_record(window, "second.txt")
        third = self.open_text_record(window, "third.txt")
        window.document_tabs.setCurrentWidget(first)
        first.separate_window_action.trigger()
        first_window = window._separate_document_windows[first]
        self.assertIs(first_window.centralWidget(), first)
        self.assertEqual(first.zoom_factor, 1.3)
        self.assertGreaterEqual(window.document_tabs.indexOf(third), 0)
        self.assertFalse(first.separate_window_action.isEnabled())
        self.assertTrue(first.external_action.isEnabled())
        window.document_tabs.setCurrentWidget(second)
        second.separate_window_action.trigger()
        second_window = window._separate_document_windows[second]
        self.assertTrue(first_window.isVisible())
        self.assertTrue(second_window.isVisible())
        first_window.activateWindow()
        first.text_preview.setFocus()
        QTest.qWait(50)
        QTest.keyClick(
            first.text_preview, Qt.Key.Key_Plus,
            Qt.KeyboardModifier.ControlModifier,
        )
        self.assertAlmostEqual(first.zoom_factor, 1.4)
        first_window.close()
        self.app.processEvents()
        self.assertTrue(window.isVisible())
        self.assertTrue(second_window.isVisible())
        self.assertGreaterEqual(window.document_tabs.indexOf(first), 0)
        self.assertGreaterEqual(window.document_tabs.indexOf(third), 0)
        self.assertAlmostEqual(first.zoom_factor, 1.4)
        self.assertTrue(first.separate_window_action.isEnabled())
        window.activateWindow()
        first.text_preview.setFocus()
        QTest.qWait(50)
        QTest.keyClick(
            first.text_preview, Qt.Key.Key_Plus,
            Qt.KeyboardModifier.ControlModifier,
        )
        self.assertAlmostEqual(first.zoom_factor, 1.5)

    def test_viewer_toolbar_opens_selected_document_action(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        pane = self.open_text_record(window, "dropdown.txt")
        button = pane.viewer_toolbar.widgetForAction(pane.external_action)
        self.assertIsNotNone(button)
        self.assertTrue(button.isEnabled())
        with patch("desktop_app.QDesktopServices.openUrl", return_value=True) as open_url, \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Open):
            button.click()
            QTest.qWait(50)
        open_url.assert_called_once_with(QUrl.fromLocalFile(str(pane.document_path.resolve())))

    def test_viewer_toolbar_launches_active_source_with_platform_association(self):
        window = self.make_window()
        first = self.open_text_record(window, "first.txt")
        second = self.open_text_record(window, "second.txt")
        window.document_tabs.setCurrentWidget(first)
        for suffix in (".pdf", ".docx", ".xlsx", ".xml", ".txt"):
            with self.subTest(suffix=suffix):
                path = Path(self.directory.name) / ("source file" + suffix)
                path.write_bytes(b"")
                first.set_document(path)
                with patch(
                    "desktop_app.QDesktopServices.openUrl", return_value=True
                ) as open_url, patch(
                    "desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Open
                ):
                    first.external_action.trigger()
                open_url.assert_called_once_with(
                    QUrl.fromLocalFile(str(path.resolve()))
                )
                self.assertIs(window.document_tabs.currentWidget(), first)

    def test_viewer_toolbar_disabled_actions_for_empty_missing_and_unmapped_records(self):
        window = self.make_window()
        pane = window.document_tabs.currentWidget()
        actions = self.tab_menu_actions(window, pane)
        self.assertFalse(pane.separate_window_action.isEnabled())
        self.assertFalse(pane.external_action.isEnabled())
        self.assertFalse(pane.reveal_action.isEnabled())
        self.assertFalse(pane.user_links_action.isEnabled())
        self.assertFalse(pane.remote_provenance_action.isEnabled())
        self.assertTrue(actions["Close"].isEnabled())
        self.assertTrue(actions["Close All"].isEnabled())
        pane = self.open_text_record(window, "unmapped.txt")
        self.assertFalse(pane.reveal_action.isEnabled())
        self.assertTrue(pane.external_action.isEnabled())
        self.assertTrue(pane.separate_window_action.isEnabled())
        pane.document_path.unlink()
        for _ in range(100):
            QTest.qWait(20)
            if not pane.external_action.isEnabled():
                break
        self.assertFalse(pane.external_action.isEnabled())
        self.assertFalse(pane.separate_window_action.isEnabled())
        self.assertFalse(pane.reveal_action.isEnabled())
        self.assertFalse(pane.user_links_action.isEnabled())
        self.assertFalse(pane.remote_provenance_action.isEnabled())
        pane.document_path.write_text("Restored", encoding="utf-8")
        for _ in range(100):
            QTest.qWait(20)
            if pane.external_action.isEnabled():
                break
        self.assertTrue(pane.external_action.isEnabled())
        self.assertTrue(pane.separate_window_action.isEnabled())
        self.assertFalse(pane.reveal_action.isEnabled())

    def test_viewer_watches_parent_when_opened_file_is_missing(self):
        window = self.make_window()
        pane = window.document_tabs.currentWidget()
        path = Path(self.directory.name) / "appears-later.txt"
        pane.set_document(path)
        self.assertFalse(pane.external_action.isEnabled())
        self.assertIn(path.parent.resolve(), {Path(item).resolve() for item in pane._document_watcher.directories()})
        path.write_text("Restored", encoding="utf-8")
        for _ in range(100):
            QTest.qWait(20)
            if pane.external_action.isEnabled():
                break
        self.assertTrue(pane.external_action.isEnabled())

    def test_viewer_toolbar_reveals_all_record_payloads_and_preserves_viewer_state(self):
        window = self.make_window()
        root = Path(self.directory.name)
        paths = [root / "ectd.txt", root / "correspondence.txt",
                 root / "non-ectd.txt", root / "icsr.xml"]
        for path in paths:
            path.write_text("<record/>" if path.suffix == ".xml" else "Record")
        node = DocumentNode("eCTD", paths[0], True, None, NodeMetadata())
        sequence = SubmissionSequence("0000", root, [node])
        model = SubmissionModel(root, "Application", "123", [sequence])
        window._load_library_application(model)
        application_item = window._loaded_applications[
            window._application_key(model)
        ].tree_item
        ectd_item = application_item.child(0).child(0)
        items = [ectd_item]
        for path in paths[1:]:
            parent = QTreeWidgetItem(application_item, ["Non-eCTD records"])
            item = QTreeWidgetItem(parent, [path.name])
            item.setData(
                0, Qt.ItemDataRole.UserRole,
                LifecycleTreeItem(root, LifecycleEvent(
                    None, "record", path.name, path, "Other",
                )),
            )
            items.append(item)
        panes = [
            self.open_text_record(window, path.name) for path in paths
        ]
        for pane, item in zip(panes, items):
            with self.subTest(path=pane.document_path):
                window.document_tabs.setCurrentWidget(pane)
                pane.text_preview.setPlainText("Record selected text")
                pane.text_preview.find("selected")
                pane.set_zoom(1.4)
                application_item.setExpanded(False)
                if item.parent() is not None:
                    item.parent().setExpanded(False)
                window.navigator_dock.hide()
                with patch.object(window.tree, "scrollToItem") as scroll:
                    pane.reveal_action.trigger()
                    scroll.assert_called_with(item)
                self.assertIs(window.tree.currentItem(), item)
                self.assertIs(window.document_tabs.currentWidget(), pane)
                self.assertTrue(item.isSelected())
                self.assertTrue(application_item.isExpanded())
                self.assertTrue(item.parent().isExpanded())
                self.assertTrue(window.navigator_dock.isVisible())
                self.assertEqual(pane.zoom_factor, 1.4)
                self.assertEqual(
                    pane.text_preview.textCursor().selectedText(), "selected"
                )
        window.document_tabs.setCurrentWidget(panes[0])
        self.assertIs(window.tree.currentItem(), items[0])
        window.document_tabs.setCurrentWidget(panes[1])
        self.assertIs(window.tree.currentItem(), items[1])

    def test_application_records_start_collapsed_for_small_large_and_mixed_submissions(self):
        self.settings.setValue("features/enable_submissions_planning", True)
        self.settings.setValue("display/submissions_planning", True)
        for label, sequence_count, view_mode in (
            ("small", 1, "Chronology View"),
            ("large", 150, "Chronology View"),
            ("current", 2, "Current View"),
        ):
            with self.subTest(submission=label):
                root = Path(self.directory.name) / label
                root.mkdir()
                sequences = []
                for number in range(sequence_count):
                    sequence_root = root / "{:04d}".format(number)
                    sections = [
                        SectionNode("m{}-section".format(section), NodeMetadata(), [
                            SectionNode("nested", NodeMetadata(), [
                                DocumentNode("Document", sequence_root / "document.pdf",
                                             True, None, NodeMetadata()),
                            ]),
                        ])
                        for section in range(1, 4)
                    ]
                    sequences.append(SubmissionSequence("{:04d}".format(number), sequence_root, sections))
                model = SubmissionModel(root, label, label, sequences)
                window = self.make_window()
                window.navigator_view_mode.setCurrentText(view_mode)
                for folder_name in ("Correspondence", "Meeting Minutes"):
                    folder = root.parent / (label + "-" + folder_name)
                    (folder / "Event" / "Nested").mkdir(parents=True)
                    (folder / "Event" / "Nested" / "record.txt").write_text("record", encoding="utf-8")
                    window.non_ectd_folders.add(root, folder)
                with patch.object(window, "_start_summary_refresh"):
                    window._load_library_application(model)
                item = window._loaded_applications[window._application_key(model)].tree_item
                self.assertIsNotNone(item)
                self.assertFalse(item.isHidden())
                self.assertGreater(item.childCount(), 0)
                pending = [item]
                while pending:
                    node = pending.pop()
                    self.assertFalse(node.isExpanded(), node.text(0))
                    pending.extend(node.child(index) for index in range(node.childCount()))
                self.assertEqual(window.tree.topLevelItemCount(), 1)
                item.setExpanded(True)
                self.assertTrue(item.isExpanded())
                self.assertTrue(all(not item.child(i).isExpanded() for i in range(item.childCount())))
                window._set_tree_scope_expanded(item, "application", True)
                self.assertTrue(all(item.child(i).isExpanded() for i in range(item.childCount())
                                    if item.child(i).childCount()))
                window._set_tree_scope_expanded(item, "application", False)
                self.assertFalse(item.isExpanded())
                item.setExpanded(True)
                window._load_library_application(model)
                self.assertTrue(item.isExpanded())
                if label == "small":
                    other_root = Path(self.directory.name) / "second"
                    other_root.mkdir()
                    other = SubmissionModel(other_root, "Second", "456", [
                        SubmissionSequence("0000", other_root, []),
                    ])
                    window._load_library_application(other)
                    other_item = window._loaded_applications[window._application_key(other)].tree_item
                    self.assertFalse(other_item.isExpanded())
                    self.assertTrue(item.isExpanded())

    def test_reveal_switches_from_current_view_for_historical_record(self):
        window = self.make_window()
        root = Path(self.directory.name)
        path = root / "historic.txt"
        path.write_text("Historical record", encoding="utf-8")
        node = DocumentNode("Historic", path, True, None, NodeMetadata(
            operation="delete",
        ))
        sequence = SubmissionSequence("0000", root, [node])
        model = SubmissionModel(root, "Application", "123", [sequence])
        window._load_library_application(model)
        window._open_document_from_tree(path, "Historic")
        pane = window.document_tabs.currentWidget()
        window.navigator_view_mode.setCurrentText("Current View")
        self.assertIsNone(window._find_document_tree_item(path, model))
        pane.reveal_action.trigger()
        self.assertEqual(window.navigator_view_mode.currentText(), "Chronology View")
        self.assertEqual(
            window.tree.currentItem().data(0, Qt.ItemDataRole.UserRole)
            .node.document_path, path,
        )
        self.assertIs(window.document_tabs.currentWidget(), pane)

    def test_tab_menu_closes_clicked_tab_not_active_tab(self):
        window = self.make_window()
        first = self.open_text_record(window, "first.txt")
        second = self.open_text_record(window, "second.txt")
        self.tab_menu_actions(window, first)["Close"].trigger()
        self.assertEqual(window.document_tabs.count(), 1)
        self.assertIs(window.document_tabs.currentWidget(), second)
        self.assertNotIn(
            window._document_key(Path(self.directory.name) / "first.txt"),
            window._document_panes,
        )

    def test_tab_menu_close_all_multiple_tabs_leaves_detached_window_open(self):
        window = self.make_window()
        detached = self.open_text_record(window, "detached.txt")
        window._toggle_separate_document_window(detached)
        first = self.open_text_record(window, "first.txt")
        self.open_text_record(window, "second.txt")
        with patch("desktop_app.QMessageBox.question") as question:
            self.tab_menu_actions(window, first)["Close All"].trigger()
            question.assert_not_called()
        self.assertEqual(window.document_tabs.count(), 0)
        self.assertIsNone(window._active_document_pane)
        self.assertEqual(list(window._document_panes.values()), [detached])
        self.assertTrue(window._separate_document_windows[detached].isVisible())
        self.assertTrue(window.isVisible())

    def test_tab_menu_close_all_one_tab_and_no_tabs(self):
        window = self.make_window()
        pane = self.open_text_record(window, "only.txt")
        self.tab_menu_actions(window, pane)["Close All"].trigger()
        self.assertEqual(window.document_tabs.count(), 0)
        self.assertEqual(window._document_panes, {})
        with patch("desktop_app.QMessageBox.question") as question:
            window._close_all_document_tabs()
            question.assert_not_called()
        menu = window._create_document_tab_menu(-1)
        self.assertTrue(all(
            not action.isEnabled() for action in menu.actions()
            if not action.isSeparator()
        ))
        reopened = self.open_text_record(window, "reopened.txt")
        self.assertIs(window.document_tabs.currentWidget(), reopened)

    def test_close_all_confirms_unsaved_changes_and_cancel_preserves_all_tabs(self):
        window = self.make_window()
        first = self.open_text_record(window, "first.txt")
        second = self.open_text_record(window, "second.txt")
        first.text_preview.setReadOnly(False)
        first.text_preview.insertPlainText("Unsaved edit")
        self.assertTrue(first.has_unsaved_changes())
        with patch(
            "desktop_app.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Cancel,
        ) as question:
            self.tab_menu_actions(window, second)["Close All"].trigger()
        question.assert_called_once()
        self.assertEqual(
            question.call_args.args[-1], QMessageBox.StandardButton.Cancel
        )
        self.assertEqual(window.document_tabs.count(), 2)
        self.assertIs(window.document_tabs.currentWidget(), second)
        self.assertTrue(first.has_unsaved_changes())
        with patch(
            "desktop_app.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Discard,
        ) as question:
            window._close_all_document_tabs()
        question.assert_called_once()
        self.assertEqual(window.document_tabs.count(), 0)
        self.assertEqual(window._document_panes, {})

    def test_close_all_does_not_prompt_for_readonly_content_updates(self):
        window = self.make_window()
        pane = self.open_text_record(window, "readonly.txt")
        pane.text_preview.document().setModified(True)
        self.assertFalse(pane.has_unsaved_changes())
        with patch("desktop_app.QMessageBox.question") as question:
            window._close_all_document_tabs()
            question.assert_not_called()
        self.assertEqual(window.document_tabs.count(), 0)

    def test_context_menu_opens_document_in_separate_window(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        path = Path(self.directory.name) / "document.xml"
        path.write_text("<document>Document</document>", encoding="utf-8")
        node = DocumentNode("Document", path, True, None, NodeMetadata())
        sequence = SubmissionSequence("0001", path.parent, [node])
        application = SubmissionModel(
            path.parent, "Application", "123", [sequence]
        )
        application_item = QTreeWidgetItem(window.tree)
        application_item.setData(0, Qt.ItemDataRole.UserRole, application)
        item = QTreeWidgetItem(application_item)
        item.setData(
            0, Qt.ItemDataRole.UserRole,
            SubmissionNodeSelection(node, sequence.number, [], None),
        )
        menu = window._create_tree_context_menu(item)
        action = next(
            action for action in menu.actions()
            if action.text() == "Open in Separate Window"
        )
        self.assertTrue(action.isEnabled())
        action.trigger()
        self.app.processEvents()
        pane = window._document_panes[window._document_key(path)]
        self.assertIn(pane, window._separate_document_windows)
        self.assertTrue(window._separate_document_windows[pane].isVisible())
        self.assertTrue(pane.isVisible())
        self.assertTrue(pane.text_preview.isVisible())
        window._open_document_in_separate_window(item)
        self.assertEqual(len(window._separate_document_windows), 1)

    def test_open_default_application_tracks_current_and_detached_document(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        pane = window.document_tabs.currentWidget()
        first = Path(self.directory.name) / "first document.pdf"
        first.write_bytes(text_pdf(""))
        second = Path(self.directory.name) / "second.xml"
        second.write_text("<document/>", encoding="utf-8")
        window._open_document_from_tree(first, "First")
        first_pane = window.document_tabs.currentWidget()
        with patch("desktop_app.QDesktopServices.openUrl", return_value=True) as open_url, \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Open):
            first_pane._open_document_externally()
            open_url.assert_called_once_with(QUrl.fromLocalFile(str(first.resolve())))
            self.assertEqual(first_pane.document_path, first)
            window._toggle_separate_document_window(first_pane)
            window._open_document_from_tree(second, "Second")
            second_pane = window.document_tabs.currentWidget()
            first_pane._open_document_externally()
            second_pane._open_document_externally()
            self.assertEqual(
                [call.args[0] for call in open_url.call_args_list],
                [
                    QUrl.fromLocalFile(str(first.resolve())),
                    QUrl.fromLocalFile(str(first.resolve())),
                    QUrl.fromLocalFile(str(second.resolve())),
                ],
            )
        first_pane.set_document(None)

    def test_open_default_application_reports_failure_and_missing_file(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        path = Path(self.directory.name) / "document.xml"
        path.write_text("<document/>", encoding="utf-8")
        window._open_document_from_tree(path, "Document")
        pane = window.document_tabs.currentWidget()
        with patch("desktop_app.QDesktopServices.openUrl", return_value=False) as open_url, \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Open), \
             patch("desktop_app.QMessageBox.warning") as warning:
            pane._open_document_externally()
            open_url.assert_called_once_with(QUrl.fromLocalFile(str(path.resolve())))
            warning.assert_called_once()
            self.assertEqual(pane.document_path, path)
        path.unlink()
        with patch("desktop_app.QDesktopServices.openUrl") as open_url, \
             patch("desktop_app.QMessageBox.warning") as warning:
            pane._open_document_externally()
            open_url.assert_not_called()
            warning.assert_called_once()
        pane.set_document(path)

    def test_external_open_requires_explicit_confirmation_and_keeps_source_unchanged(self):
        window = self.make_window()
        pane = self.open_text_record(window, "read-only-source.txt")
        original = pane.document_path.read_bytes()
        with patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel) as confirm, \
             patch("desktop_app.QDesktopServices.openUrl") as launch:
            pane.external_action.trigger()
        launch.assert_not_called()
        self.assertIn("original file", confirm.call_args.args[2])
        self.assertIn("may allow editing", confirm.call_args.args[2])
        self.assertEqual(confirm.call_args.args[4], QMessageBox.StandardButton.Cancel)
        with patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Open) as confirm, \
             patch("desktop_app.QDesktopServices.openUrl", return_value=True) as launch:
            pane.open_external_button.click()
        confirm.assert_called_once()
        launch.assert_called_once_with(QUrl.fromLocalFile(str(pane.document_path.resolve())))
        self.assertEqual(pane.document_path.read_bytes(), original)
        pane.set_document(None)

    def test_search_and_focus_follow_separate_viewer(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        first = Path(self.directory.name) / "first.txt"
        second = Path(self.directory.name) / "second.txt"
        first.write_text("First", encoding="utf-8")
        second.write_text("Second", encoding="utf-8")
        window._open_document_from_tree(first, "First")
        first_pane = window.document_tabs.currentWidget()
        window._toggle_separate_document_window(first_pane)
        window._open_document_from_tree(second, "Second")
        second_pane = window.document_tabs.currentWidget()
        self.assertIs(window._active_document_pane, second_pane)

        window._on_document_focus_changed(None, first_pane.pdf_view)
        self.assertIs(window._active_document_pane, first_pane)
        self.assertIn("first.txt", window.document_status.text())
        with patch.object(window.dock_search_field, "setFocus") as set_focus:
            window._focus_search()
            set_focus.assert_called_once()
        detached = window._separate_document_windows[first_pane]
        detached.activateWindow()
        first_pane.text_preview.setFocus()
        QTest.qWait(50)
        window.search_results_dock.hide()
        QTest.keyClick(first_pane.text_preview, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(window.search_results_dock.isVisible())
        self.assertIs(window._active_document_pane, first_pane)
        self.assertEqual(window.dock_search_scope.currentText(), "Current Document")
        window._on_document_focus_changed(None, window.document_tabs.tabBar())
        self.assertIs(window._active_document_pane, second_pane)

    def test_closing_duplicate_tab_keeps_detached_document_registered(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        path = Path(self.directory.name) / "document.txt"
        path.write_text("Document", encoding="utf-8")
        window._open_document_from_tree(path, "Document")
        original = window.document_tabs.currentWidget()
        window._toggle_separate_document_window(original)
        duplicate = window._add_document_tab(path)
        window._close_document_tab(window.document_tabs.indexOf(duplicate))
        self.assertIs(
            window._document_panes[window._document_key(path)], original
        )
        window._open_document_from_tree(path, "Document")
        self.assertIs(window._active_document_pane, original)

    def test_pdf_search_result_activates_detached_document(self):
        window = self.make_window()
        window.workspace.setCurrentWidget(window.viewer_page)
        path = Path(self.directory.name) / "document.pdf"
        path.write_bytes(text_pdf("Unique search phrase"))
        window._open_document_from_tree(path, "Document")
        pane = window.document_tabs.currentWidget()
        window._toggle_separate_document_window(pane)
        self.app.processEvents()
        self.assertTrue(pane.isVisible())
        self.assertTrue(pane.pdf_view.isVisible())
        rect = pane.pdf_view._page_rectangles()[0]
        size = pane.pdf_document.pagePointSize(0)
        start = QPoint(
            round(rect.left() + 72 * rect.width() / size.width()),
            round(rect.top() + 68 * rect.height() / size.height()),
        )
        end = QPoint(
            round(rect.left() + 240 * rect.width() / size.width()), start.y()
        )
        viewport = pane.pdf_view.viewport()
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(viewport, end, delay=20)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
        QTest.keyClick(
            pane.pdf_view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier
        )
        self.assertEqual(QApplication.clipboard().text(), "Unique search phrase")
        window.dock_search_field.setText("Unique")
        for _ in range(50):
            self.app.processEvents()
            if window._search_hits:
                break
            QTest.qWait(20)
        self.assertTrue(window._search_hits)
        self.assertEqual(window._search_hits[0].document_path, path)

        other_path = Path(self.directory.name) / "other.txt"
        other_path.write_text("Other", encoding="utf-8")
        window._open_document_from_tree(other_path, "Other")
        hit = SearchHit("0001", "Sequence", "Document", path, 1, "", 0)
        window._active_search_query = "Unique"
        window._open_search_hit(hit)
        self.assertIs(window._active_document_pane, pane)
        self.assertTrue(window._separate_document_windows[pane].isVisible())
        self.assertEqual(pane.document_path, path)

    def test_sequence_date_format_and_invalid_values(self):
        self.assertEqual(
            format_sequence_display_name("0001", "2026-03-02", " Amendment "),
            "2026 MAR 02  0001 Amendment",
        )
        self.assertEqual(format_sequence_display_name("0002"), "0002")
        with self.assertLogs("navigator_display", level="WARNING"):
            self.assertEqual(
                format_sequence_display_name("0003", "invalid", "Update"),
                "0003 Update",
            )
        self.assertEqual(
            EctdWindow._lifecycle_date_label(date(2026, 3, 2)),
            "2026 MAR 02",
        )
        self.assertEqual(
            EctdWindow._lifecycle_date_label(None), "Date unavailable"
        )

    def test_lifecycle_dates_overrides_sorting_and_summary(self):
        window = self.make_window()
        root = Path(self.directory.name)
        metadata = SubmissionMetadata(
            submission_description="Original",
            applications=[
                SubmissionApplicationMetadata(
                    sequence_number="0000", submission_date="2026-03-02"
                )
            ],
        )
        original = SubmissionSequence("0000", root / "0000", [], metadata)
        override = SubmissionSequence("0001", root / "0001", [], None)
        unknown = SubmissionSequence("0002", root / "0002", [], None)
        application = SubmissionModel(root, "dmf123456", "123456", [
            unknown, override, original
        ])
        window.correspondence_service.save_sequence_override(
            root, "0001", "date", "2026-01-09"
        )
        folder = root / "content"
        folder.mkdir()
        window.non_ectd_folders.add(root, folder)
        event = LifecycleEvent(
            event_date=date(2026, 2, 3),
            event_type="Letter",
            event_title="Acknowledgment",
            source_document=folder / "letter.pdf",
            source_type="Correspondence",
        )
        state = LoadedApplicationState(model=application)
        window._loaded_applications[window._application_key(application)] = state
        with patch.object(
            type(window.correspondence_service), "_correspondence_events",
            return_value=[event],
        ):
            window._populate_tree(application)
        item = state.tree_item
        self.assertIsNotNone(item)
        self.assertEqual(
            [item.child(i).text(0) for i in range(item.childCount())],
            [
                "2026 JAN 09  0001 Submission",
                "2026 FEB 03 Letter — Acknowledgment",
                "2026 MAR 02  0000 Original",
                "0002 Submission",
            ],
        )
        self.assertEqual(metadata.applications[0].submission_date, "2026-03-02")
        self.assertEqual(
            window.correspondence_service.get_sequence_overrides(root, "0001")["date"],
            "2026-01-09",
        )
if __name__ == "__main__":
    unittest.main()
