import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QPushButton, QWidget

from desktop_app import ApplicationLibraryPanel, EctdWindow
from licensing import LicenseFeature, LicenseManager, LicenseRequiredError, LicenseTier
from licensing_ui import show_license_required
from non_ectd_folders import NonEctdFolders
from record_link_ui import LinkDetailsDialog, LinkedRecordsDialog
from record_links import RecordAnchor, RecordLocation, RecordReference
from test_document_lifecycle import leaf, write_sequence
from workspace_applications import REGISTRY_KEY, WorkspaceApplications


class LicensingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.license = LicenseManager(self.settings)
        self.store = WorkspaceApplications(self.settings)
        with patch("workspace_applications.QStandardPaths.writableLocation", return_value=str(self.root)):
            self.product = self.store.add_product("Product", "", "")
        self.first = self.root / "first"
        self.second = self.root / "second"
        for folder in (self.first, self.second):
            write_sequence(folder, "0000", leaf("doc", "new", "doc.txt"))
        self.other = self.root / "other"
        self.other.mkdir()

    def window(self):
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        window._load_library_application(self.product)
        return window

    def test_free_first_submission_and_rejections_preserve_registry(self):
        self.license.set_license_tier(LicenseTier.FREE)
        self.assertEqual(self.license.get_license_tier(), LicenseTier.FREE)
        self.store.add_ectd_source(self.product, self.first)
        before = self.settings.value(REGISTRY_KEY)
        with self.assertRaises(LicenseRequiredError) as second:
            self.store.add_ectd_source(self.product, self.second)
        self.assertEqual(second.exception.feature, LicenseFeature.MULTIPLE_SUBMISSIONS)
        with self.assertRaises(LicenseRequiredError) as other:
            self.store.add_ectd_source(self.product, self.other)
        self.assertEqual(other.exception.feature, LicenseFeature.NON_ECTD_RECORDS)
        with self.assertRaises(LicenseRequiredError):
            NonEctdFolders(self.settings).add(self.product.folder_path, self.other)
        with self.assertRaises(LicenseRequiredError):
            NonEctdFolders(self.settings).set_planning_folder(self.product.folder_path, self.other)
        with self.assertRaises(LicenseRequiredError):
            self.store.add("Legacy", "", self.other)
        self.assertEqual(self.settings.value(REGISTRY_KEY), before)
        self.assertFalse(self.settings.contains(NonEctdFolders(self.settings)._key(self.product.folder_path)))

    def test_professional_allows_folders_and_persists_tier(self):
        self.license.set_license_tier(LicenseTier.PROFESSIONAL)
        self.store.add_ectd_source(self.product, self.first)
        self.store.add_ectd_source(self.product, self.second)
        NonEctdFolders(self.settings).add(self.product.folder_path, self.other)
        legacy = self.root / "legacy"
        legacy.mkdir()
        self.store.add("Legacy", "", legacy)
        self.assertEqual(self.store.get()[0].ectd_sources, (self.first, self.second))
        self.assertEqual(NonEctdFolders(self.settings).get(self.product.folder_path)[0].path, self.other)
        reopened = QSettings(self.settings.fileName(), QSettings.Format.IniFormat)
        self.assertEqual(LicenseManager(reopened).get_license_tier(), LicenseTier.PROFESSIONAL)
        self.license.set_license_tier(LicenseTier.FREE)
        self.assertEqual(len(self.store.get()[0].ectd_sources), 2)
        self.assertEqual(len(NonEctdFolders(self.settings).get(self.product.folder_path)), 1)

    def test_license_notifications_have_the_requested_messages_and_buttons(self):
        messages = {
            LicenseFeature.MULTIPLE_SUBMISSIONS:
                "The free edition allows one eCTD submission per product.\n\n"
                "Professional Edition enables multiple submissions and broader regulatory record review.",
            LicenseFeature.NON_ECTD_RECORDS:
                "This folder does not appear to be an eCTD submission.\n\n"
                "Professional Edition enables review of additional regulatory record collections.",
        }
        for feature, message in messages.items():
            with self.subTest(feature=feature):
                def inspect(dialog):
                    self.assertEqual(dialog.windowTitle(), "Professional License Required")
                    self.assertEqual(dialog.text(), message)
                    self.assertEqual({button.text() for button in dialog.buttons()}, {"Learn More", "Cancel"})
                    return 0
                with patch.object(QMessageBox, "exec", inspect):
                    show_license_required(QWidget(), LicenseRequiredError(feature))

    def test_both_folder_pickers_classify_before_mutation(self):
        self.license.set_license_tier(LicenseTier.FREE)
        window = self.window()
        with patch("desktop_app.QFileDialog.getExistingDirectory", return_value=str(self.first)):
            window._select_correspondence_folder(self.product)
        before = self.settings.value(REGISTRY_KEY)
        with patch("desktop_app.QFileDialog.getExistingDirectory", return_value=str(self.second)), \
             patch("desktop_app.show_license_required") as notice:
            window._select_product_ectd_folder(self.product)
        self.assertEqual(notice.call_args.args[1].feature, LicenseFeature.MULTIPLE_SUBMISSIONS)
        with patch("desktop_app.QFileDialog.getExistingDirectory", return_value=str(self.other)), \
             patch("desktop_app.show_license_required") as notice:
            window._select_product_ectd_folder(self.product)
        self.assertEqual(notice.call_args.args[1].feature, LicenseFeature.NON_ECTD_RECORDS)
        self.assertEqual(self.settings.value(REGISTRY_KEY), before)
        with patch("desktop_app.QFileDialog.getExistingDirectory", return_value=str(self.other)), \
             patch("desktop_app.show_license_required") as notice:
            window._select_correspondence_folder(self.product)
        self.assertEqual(notice.call_args.args[1].feature, LicenseFeature.NON_ECTD_RECORDS)
        self.assertEqual(self.settings.value(REGISTRY_KEY), before)

        self.license.set_license_tier(LicenseTier.PROFESSIONAL)
        self.assertEqual(self.license.get_license_tier(), LicenseTier.PROFESSIONAL)
        with patch("desktop_app.QFileDialog.getExistingDirectory", return_value=str(self.second)):
            window._select_correspondence_folder(self.product)
        with patch("desktop_app.QFileDialog.getExistingDirectory", return_value=str(self.other)):
            window._select_product_ectd_folder(self.product)
        self.assertEqual(self.store.get()[0].ectd_sources, (self.first, self.second))
        self.assertEqual(window.non_ectd_folders.get(self.product.folder_path)[0].path, self.other)

    def test_link_controls_and_guards_follow_tier_without_hiding_links(self):
        self.license.set_license_tier(LicenseTier.FREE)
        window = self.window()
        controller = window.link_controller
        record = RecordReference.for_path(self.first, self.first / "0000" / "doc.txt", "Document")
        anchor = RecordAnchor(record, RecordLocation())
        menu = QMenu(window)
        controller.add_menu(menu, anchor, [])
        create = next(action for action in menu.actions() if action.text().startswith("Create Link"))
        self.assertFalse(create.isEnabled())
        self.assertEqual(create.toolTip(), "Professional Edition feature")
        self.assertTrue(next(action for action in menu.actions() if action.text() == "View Linked Records").isEnabled())
        with self.assertRaises(LicenseRequiredError):
            controller.begin(anchor)
        with self.assertRaises(LicenseRequiredError):
            controller.complete(anchor)

        self.license.set_license_tier(LicenseTier.PROFESSIONAL)
        self.assertTrue(self.license.can_create_links())
        menu = QMenu(window)
        controller.add_menu(menu, anchor, [])
        self.assertTrue(next(action for action in menu.actions() if action.text().startswith("Create Link")).isEnabled())
        project = self.root / "project"
        project.mkdir()
        from record_links import LinkManager
        controller.manager = LinkManager(project, lambda: ())
        link = controller.manager.create(anchor, anchor)
        edit_dialog = LinkDetailsDialog(window, controller.manager, anchor, anchor, link)
        self.license.set_license_tier(LicenseTier.FREE)
        dialog = LinkedRecordsDialog(controller, [link])
        buttons = {button.text(): button for button in dialog.findChildren(QPushButton)}
        self.assertTrue(buttons["Open Source"].isEnabled())
        self.assertFalse(buttons["Edit Link - Professional Feature"].isEnabled())
        self.assertFalse(buttons["Delete Link - Professional Feature"].isEnabled())
        for operation in (lambda: controller.edit(link), lambda: controller.delete(link),
                          lambda: controller.reanchor(link, "source")):
            with self.assertRaises(LicenseRequiredError):
                operation()
        with patch("record_link_ui.show_license_required") as notice:
            edit_dialog._save()
        self.assertEqual(notice.call_args.args[1].feature, LicenseFeature.USER_LINKS)
        self.assertEqual(controller.manager.links(), [link])

    def test_open_with_ectd_display_disabled_cannot_add_non_ectd_product(self):
        self.license.set_license_tier(LicenseTier.FREE)
        window = self.window()
        enabled = window.display_preferences.enabled
        before = set(window._loaded_applications)
        with patch.object(window.display_preferences, "enabled",
                          side_effect=lambda area: False if area == "ectd" else enabled(area)), \
             patch("desktop_app.QFileDialog.getExistingDirectory", return_value=str(self.other)), \
             patch("desktop_app.show_license_required") as notice:
            window._open_submission()
        self.assertEqual(notice.call_args.args[1].feature, LicenseFeature.NON_ECTD_RECORDS)
        self.assertEqual(set(window._loaded_applications), before)

    def test_default_tier_is_professional_and_testing_menu_is_removed(self):
        self.assertEqual(self.license.get_license_tier(), LicenseTier.PROFESSIONAL)
        self.assertTrue(self.license.can_create_links())
        window = self.window()
        tools_menu = next(
            action.menu() for action in window.menuBar().actions()
            if action.text() == "&Tools"
        )
        self.assertNotIn(
            "License Tier (Testing)",
            [action.text() for action in tools_menu.actions()],
        )
        self.assertFalse(hasattr(window, "_license_actions"))
        self.assertFalse(hasattr(window, "_set_license_tier"))
        invalid = QSettings(str(self.root / "invalid.ini"), QSettings.Format.IniFormat)
        invalid.setValue("license/tier", "gold")
        with self.assertRaises(ValueError):
            LicenseManager(invalid).get_license_tier()

    def test_ectd_picker_respects_non_ectd_feature_flag(self):
        self.license.set_license_tier(LicenseTier.PROFESSIONAL)
        window = self.window()
        window.feature_flags = replace(window.feature_flags, enable_non_ectd=False)
        with patch("desktop_app.QFileDialog.getExistingDirectory", return_value=str(self.other)), \
             patch("desktop_app.QMessageBox.warning") as warning:
            window._select_product_ectd_folder(self.product)
        self.assertIn("disabled", warning.call_args.args[2])
        self.assertEqual(window.non_ectd_folders.get(self.product.folder_path), [])


if __name__ == "__main__":
    unittest.main()
