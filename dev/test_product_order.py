import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from PySide6.QtCore import QSettings
from PySide6.QtTest import QAbstractItemModelTester, QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QTreeWidgetItem

from backup_snapshot import materialize_snapshot
from desktop_app import ApplicationLibraryPanel, EctdWindow, RenameProductDialog, _identity_path_key
from identity_registry import IdentityRegistry
from user_data_manager import UserDataManager
from user_data_report import build_user_data_report
from user_entity_data import EntityDataBridge
from workspace_applications import WorkspaceApplications


class ProductOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.root / "store")
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.manager = UserDataManager()
        self.registry = IdentityRegistry(self.manager)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.store = WorkspaceApplications(self.settings)
        with patch("workspace_applications.QStandardPaths.writableLocation", return_value=str(self.root)):
            self.products = [self.store.add_product(name, name, "") for name in ("A", "B", "C")]

    def window(self):
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
        self.addCleanup(self.close_window, window)
        window._navigator_refresh_timer.stop()
        window._refresh_navigator_projection()
        return window

    @staticmethod
    def close_window(window):
        window.close()
        window.deleteLater()
        QTest.qWait(20)

    @staticmethod
    def visible(window):
        model = window.navigator_model
        return [model.data(model.index(row, 0)) for row in range(model.rowCount())]

    def item(self, window, product):
        return window._loaded_applications[window._application_key(product)].tree_item

    def test_move_restart_refresh_add_remove_and_stable_uuids(self):
        window = self.window()
        tester = QAbstractItemModelTester(
            window.navigator_model, QAbstractItemModelTester.FailureReportingMode.Warning, window)
        original = [self.registry.lookup_product_id(_identity_path_key(product.folder_path))
                    for product in self.products]
        self.assertEqual(self.visible(window), ["A", "B", "C"])
        self.assertEqual(window.entity_data.product_order(), original)
        item = self.item(window, self.products[1])
        window.tree.setCurrentItem(item)
        menu = window._create_tree_context_menu(item)
        next(action for action in menu.actions() if action.text() == "Move Product Up").trigger()
        self.assertEqual(self.visible(window), ["B", "A", "C"])
        self.assertIs(window.tree.currentItem(), item)
        menu.deleteLater()
        window._move_product(item, 1)
        self.assertEqual(self.visible(window), ["A", "B", "C"])
        window._move_product(item, -1)
        with patch("desktop_app.QMessageBox.warning") as warning:
            window._refresh_application()
            warning.assert_not_called()
        window._navigator_refresh_timer.stop()
        window._refresh_navigator_projection()
        self.assertEqual(self.visible(window), ["B", "A", "C"])
        window.close()
        reopened = self.window()
        reopened_tester = QAbstractItemModelTester(
            reopened.navigator_model, QAbstractItemModelTester.FailureReportingMode.Warning, reopened)
        self.assertEqual(self.visible(reopened), ["B", "A", "C"])
        with patch("workspace_applications.QStandardPaths.writableLocation", return_value=str(self.root)):
            new = self.store.add_product("D", "D", "")
        reopened._load_library_application(new)
        reopened._navigator_refresh_timer.stop()
        reopened._refresh_navigator_projection()
        self.assertEqual(self.visible(reopened), ["B", "A", "C", "D"])
        new_id = self.registry.lookup_product_id(_identity_path_key(new.folder_path))
        self.assertEqual(reopened.entity_data.product_order(), [original[1], original[0], original[2], new_id])
        with patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            reopened._remove_workspace_application(self.products[0])
        reopened._navigator_refresh_timer.stop()
        reopened._refresh_navigator_projection()
        self.assertEqual(self.visible(reopened), ["B", "C", "D"])
        self.assertEqual(reopened.entity_data.product_order(), [original[1], original[2], new_id])
        self.assertEqual([self.registry.lookup_product_id(_identity_path_key(product.folder_path))
                          for product in self.products], original)
        self.assertIsNotNone(tester)
        self.assertIsNotNone(reopened_tester)

    def test_missing_products_are_preserved_and_removal_failure_rolls_back(self):
        window = self.window()
        order = window.entity_data.product_order()
        missing = str(uuid4())
        with window.entity_data.update_product_order(lambda values: [values[0], missing, *values[1:]]):
            pass
        window._refresh_navigator_projection()
        window._move_product(self.item(window, self.products[1]), -1)
        self.assertEqual(window.entity_data.product_order(), [order[1], missing, order[0], order[2]])
        before = window.entity_data.product_order()
        with patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch("desktop_app.QMessageBox.warning") as warning, \
             patch.object(window.library_panel.workspace_applications, "remove_from_workspace",
                          side_effect=OSError("Failed to save workspace")):
            window._remove_workspace_application(self.products[0])
            warning.assert_called_once()
        self.assertEqual(window.entity_data.product_order(), before)

    def test_invalid_order_is_not_overwritten(self):
        data = self.manager.load_json("products.json")
        data["product_order"] = ["not-a-uuid"]
        self.manager.save_json("products.json", data)
        before = (self.manager.get_user_data_path() / "products.json").read_bytes()
        bridge = EntityDataBridge(self.registry)
        with self.assertRaises(OSError):
            with bridge.update_product_order(lambda order: order):
                pass
        self.assertEqual((self.manager.get_user_data_path() / "products.json").read_bytes(), before)

    def test_unlisted_products_fallback_rename_and_snapshot(self):
        window = self.window()
        original = window.entity_data.product_order()
        with window.entity_data.update_product_order(lambda _order: [original[2]]):
            pass
        window._refresh_navigator_projection()
        self.assertEqual(self.visible(window), ["C", "A", "B"])
        first = self.item(window, self.products[2])
        menu = window._create_tree_context_menu(first)
        self.assertFalse(next(action for action in menu.actions() if action.text() == "Move Product Up").isEnabled())
        self.assertTrue(next(action for action in menu.actions() if action.text() == "Move Product Down").isEnabled())
        menu.deleteLater()
        with patch.object(RenameProductDialog, "exec", lambda dialog: (
                dialog.name_input.setText("Renamed") or QDialog.DialogCode.Accepted)):
            window._rename_product(window._loaded_applications[window._application_key(self.products[2])].model)
        window._refresh_navigator_projection()
        self.assertEqual(self.visible(window), ["Renamed", "A", "B"])
        self.assertEqual(self.registry.lookup_product_id(_identity_path_key(self.products[2].folder_path)), original[2])
        snapshot = materialize_snapshot(self.manager, self.settings)
        self.assertEqual(json.loads(snapshot["products.json"])["product_order"], [original[2]])
        report = build_user_data_report(self.manager, self.settings)
        self.assertIn(("products", "product_order", json.dumps([original[2]])), report["Preferences"])
        window.close()
        reopened = self.window()
        self.assertEqual(self.visible(reopened), ["Renamed", "A", "B"])
        self.assertEqual(reopened.entity_data.product_order(), [original[2], original[0], original[1]])

    def test_move_failure_does_not_change_display_or_saved_order(self):
        window = self.window()
        before = (self.manager.get_user_data_path() / "products.json").read_bytes()
        with patch.object(self.manager, "save_json", return_value=False), \
             patch("desktop_app.QMessageBox.warning") as warning:
            window._move_product(self.item(window, self.products[1]), -1)
            warning.assert_called_once()
        self.assertEqual(self.visible(window), ["A", "B", "C"])
        self.assertEqual((self.manager.get_user_data_path() / "products.json").read_bytes(), before)

    def test_children_keep_their_projected_parent_after_move(self):
        window = self.window()
        root = self.item(window, self.products[0])
        child = QTreeWidgetItem(["Child"])
        root.addChild(child)
        window._refresh_navigator_projection()
        window._move_product(self.item(window, self.products[1]), -1)
        root_index = window.navigator_model.mapFromSource(window.tree.indexFromItem(root))
        child_index = window.navigator_model.mapFromSource(window.tree.indexFromItem(child))
        self.assertEqual(root_index.row(), 1)
        self.assertEqual(window.navigator_model.parent(child_index), root_index)
        self.assertEqual(window.navigator_model.index(child_index.row(), 0, root_index), child_index)


if __name__ == "__main__":
    unittest.main()
