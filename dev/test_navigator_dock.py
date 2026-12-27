"""Focused tests for detaching the Navigator into a floating window."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDockWidget

from desktop_app import ApplicationLibraryPanel, EctdWindow
from submission_model import (
    DocumentNode, NodeMetadata, SubmissionModel, SubmissionNodeSelection, SubmissionSequence,
)


class NavigatorDockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)
        self.settings = QSettings(str(self.temp / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setValue("license/tier", "professional")
        patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_schedule_document_index").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        self.addCleanup(patch.stopall)
        self.root = self.temp / "nda123456"
        self.root.mkdir()
        self.document = self.root / "cover.txt"
        self.document.write_text("Cover letter", encoding="utf-8")
        node = DocumentNode("Cover Letter", self.document, True, None, NodeMetadata())
        self.model = SubmissionModel(
            self.root, "nda123456", "123456",
            [SubmissionSequence("0000", self.root, [node])],
        )
        self.windows = []

    def make_window(self):
        window = EctdWindow(settings=self.settings)
        self.windows.append(window)
        window.show()
        self.app.processEvents()
        self.app.processEvents()
        return window

    def tearDown(self):
        for window in reversed(self.windows):
            while window.document_tabs.count():
                window._close_document_tab(0)
            if window.navigator_dock.isFloating():
                window.navigator_dock.close()
            window.close()
        QTest.qWait(50)

    def load_document(self, window):
        window._load_library_application(self.model)
        state = window._loaded_applications[window._application_key(self.model)]
        item = next(
            item for item in self.walk(state.tree_item)
            if isinstance(item.data(0, Qt.ItemDataRole.UserRole), SubmissionNodeSelection)
            and getattr(item.data(0, Qt.ItemDataRole.UserRole).node, "document_path", None)
            == self.document.resolve()
        )
        return state, item

    @staticmethod
    def walk(item):
        yield item
        for index in range(item.childCount()):
            yield from NavigatorDockTests.walk(item.child(index))

    def window_menu_action(self, window):
        menu = next(
            action.menu() for action in window.menuBar().actions()
            if action.text() == "&Window"
        )
        return next(
            action for action in menu.actions()
            if action.objectName() == "undockNavigatorAction"
        )

    def test_navigator_starts_docked_with_float_features_and_command(self):
        window = self.make_window()
        dock = window.navigator_dock
        self.assertFalse(dock.isFloating())
        self.assertEqual(window.dockWidgetArea(dock), Qt.DockWidgetArea.LeftDockWidgetArea)
        self.assertTrue(dock.isVisible())
        self.assertTrue(dock.features() & QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.assertTrue(dock.features() & QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.assertEqual(dock.allowedAreas(), Qt.DockWidgetArea.AllDockWidgetAreas)
        action = self.window_menu_action(window)
        self.assertEqual(action.text(), "Undock Navigator")
        self.assertEqual(action.objectName(), "undockNavigatorAction")

    def test_menu_undocks_and_redocks_without_duplicates_or_losing_tabs(self):
        window = self.make_window()
        window._open_document_from_tree(self.document, "Cover Letter")
        pane = window.document_tabs.currentWidget()
        self.assertEqual(window.document_tabs.count(), 1)
        dock = window.navigator_dock
        panel = dock.widget()
        tree = window.tree
        navigator_tree = window.navigator_tree
        navigator_model = window.navigator_model
        action = self.window_menu_action(window)

        action.trigger()
        self.app.processEvents()
        self.assertTrue(dock.isFloating())
        self.assertEqual(action.text(), "Dock Navigator")
        self.assertIs(dock.widget(), panel)
        self.assertIs(window.tree, tree)
        self.assertIs(window.navigator_tree, navigator_tree)
        self.assertIs(window.navigator_tree.model(), navigator_model)
        self.assertIs(window.navigator_tree.window(), dock)
        self.assertEqual(window.document_tabs.count(), 1)
        self.assertIs(window.document_tabs.currentWidget(), pane)
        self.assertEqual(pane.document_path, self.document.resolve())
        self.assertEqual(len(window.findChildren(QDockWidget, "navigatorDock")), 1)

        action.trigger()
        self.app.processEvents()
        self.assertFalse(dock.isFloating())
        self.assertEqual(action.text(), "Undock Navigator")
        self.assertEqual(window.dockWidgetArea(dock), Qt.DockWidgetArea.LeftDockWidgetArea)
        self.assertTrue(dock.isVisible())
        self.assertIs(dock.widget(), panel)
        self.assertIs(window.navigator_tree, navigator_tree)
        self.assertEqual(window.document_tabs.count(), 1)
        self.assertIs(window.document_tabs.currentWidget(), pane)
        self.assertEqual(len(window.findChildren(QDockWidget, "navigatorDock")), 1)

    def test_floating_navigator_selection_opens_document_in_existing_viewer(self):
        window = self.make_window()
        state, item = self.load_document(window)
        dock = window.navigator_dock
        self.window_menu_action(window).trigger()
        self.app.processEvents()
        self.assertTrue(dock.isFloating())
        item.setExpanded(True)
        state.tree_item.setExpanded(True)
        self.app.processEvents()
        navigator_index = window.navigator_model.mapFromSource(window.tree.indexFromItem(item))
        self.assertTrue(navigator_index.isValid())
        window.navigator_tree.setCurrentIndex(navigator_index)
        self.app.processEvents()
        pane = window.document_tabs.currentWidget()
        self.assertEqual(pane.document_path, self.document.resolve())
        self.assertEqual(pane.text_preview.toPlainText(), "Cover letter")
        self.assertTrue(dock.isFloating())
        self.assertEqual(len(window.findChildren(QDockWidget, "navigatorDock")), 1)

    def test_floating_state_size_and_position_restore(self):
        window = self.make_window()
        window.navigator_dock.setFloating(True)
        self.app.processEvents()
        window.navigator_dock.setGeometry(110, 130, 480, 520)
        self.app.processEvents()
        saved = window.navigator_dock.geometry()
        window._save_window_state()
        self.settings.sync()
        window.close()
        self.app.processEvents()

        restored = self.make_window()
        self.app.processEvents()
        dock = restored.navigator_dock
        self.assertTrue(dock.isFloating())
        self.assertEqual(self.window_menu_action(restored).text(), "Dock Navigator")
        self.assertLessEqual(abs(dock.width() - saved.width()), 30)
        self.assertLessEqual(abs(dock.height() - saved.height()), 30)
        self.assertLessEqual(abs(dock.x() - saved.x()), 30)
        self.assertLessEqual(abs(dock.y() - saved.y()), 30)
        self.assertTrue(any(
            screen.availableGeometry().intersects(dock.frameGeometry())
            for screen in QApplication.screens()
        ))
        dock.setFloating(False)
        self.app.processEvents()
        self.assertFalse(dock.isFloating())

    def test_offscreen_floating_navigator_is_recovered_on_current_screen(self):
        window = self.make_window()
        window.navigator_dock.setFloating(True)
        window.navigator_dock.setGeometry(50000, 50000, 320, 420)
        self.app.processEvents()
        window._save_window_state()
        self.settings.sync()
        window.close()
        self.app.processEvents()

        restored = self.make_window()
        self.app.processEvents()
        dock = restored.navigator_dock
        self.assertTrue(dock.isFloating())
        screen = next(
            screen for screen in QApplication.screens()
            if screen.availableGeometry().intersects(dock.frameGeometry())
        )
        intersection = screen.availableGeometry().intersected(dock.frameGeometry())
        self.assertGreaterEqual(intersection.width(), 120)
        self.assertGreaterEqual(intersection.height(), 60)
        self.assertTrue(dock.isVisible())

        dock.setGeometry(50000, 50000, 320, 420)
        restored._on_screen_removed(None)
        QTest.qWait(20)
        self.app.processEvents()
        self.assertTrue(any(
            screen.availableGeometry().intersects(dock.frameGeometry())
            for screen in QApplication.screens()
        ))

    def test_dragging_and_view_modes_remain_available_while_floating(self):
        window = self.make_window()
        self.load_document(window)
        dock = window.navigator_dock
        dock.setFloating(True)
        self.app.processEvents()
        self.assertTrue(dock.isFloating())
        self.assertTrue(dock.features() & QDockWidget.DockWidgetFeature.DockWidgetMovable)
        for mode in ("Current View", "Chronology View"):
            window.navigator_view_mode.setCurrentText(mode)
            self.app.processEvents()
            self.assertEqual(window.navigator_view_mode.currentText(), mode)
            self.assertTrue(dock.isFloating())
            self.assertIs(dock.widget().findChild(type(window.tree)), window.tree)
        dock.setFloating(False)
        self.app.processEvents()
        self.assertFalse(dock.isFloating())


if __name__ == "__main__":
    unittest.main()
