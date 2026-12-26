import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdf_test_fixtures import text_pdf
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from desktop_app import ApplicationLibraryPanel, EctdWindow
from hidden_records import new_hidden_record
from product_relevance import RelevanceSettings, find_conflicts, finding_id, scan_record
from product_relevance_ui import ProductRelevanceDialog
from submission_model import (
    DocumentNode, NodeMetadata, SubmissionApplicationMetadata, SubmissionMetadata,
    SubmissionModel, SubmissionSequence,
)


class ProductRelevanceTests(unittest.TestCase):
    def test_explicit_conflicts_only_and_aliases(self):
        names, numbers = ["AeroFlow", "AC-100"], ["NDA 00123456"]
        text = ("Product Name: AeroFlow\nProduct Name: AC-100\n"
                "Product Name: OtherDrug\nApplication Number: NDA 123456\n"
                "Application No.: NDA 654321\nProduct Name: Unknown\n")
        findings = find_conflicts(text, names, numbers, "Page 1")
        self.assertEqual([(item["kind"], item["value"]) for item in findings], [
            ("Product name", "OtherDrug"), ("Application number", "NDA 654321"),
        ])
        self.assertEqual(find_conflicts("A shared study without a product label", names, numbers, "Page 1"), [])
        self.assertEqual(find_conflicts("Product Name: OtherDrug", [], numbers, "Page 1"), [])
        self.assertEqual(find_conflicts("Application Number: 654321", names, [], "Page 1"), [])
        self.assertEqual(find_conflicts("Product Name: AeroFlow and OtherDrug", names, numbers, "Page 1"), [])

    def test_pdf_page_evidence_and_unassessable_content(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "record.pdf"
            path.write_bytes(text_pdf("A shared study", "Product Name: OtherDrug"))
            original = path.read_bytes()
            findings, warning = scan_record({"path": str(path)}, ["AeroFlow"], [])
            self.assertEqual(findings[0]["location"], "Page 2")
            self.assertEqual(warning, "")
            self.assertEqual(path.read_bytes(), original)
            _, warning = scan_record({"path": str(path.with_suffix(".doc"))}, ["AeroFlow"], [])
            self.assertIn("Unsupported", warning)
            _, warning = scan_record({"path": str(path.with_name("missing.pdf"))}, ["AeroFlow"], [])
            self.assertIn("Unable to assess", warning)
            shared = Path(root) / "shared.txt"
            shared.write_text("A shared study without a product label", encoding="utf-8")
            _, warning = scan_record({"path": str(shared)}, ["AeroFlow"], [])
            self.assertIn("relevance cannot be assessed", warning)

    def test_dismissal_identity_changes_with_expected_identity(self):
        finding = {"kind": "Product name", "value": "Other", "location": "Page 1"}
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "file.pdf")
            self.assertNotEqual(finding_id(path, finding, ["One"], []),
                                finding_id(path, finding, ["Two"], []))
            settings = QSettings(str(Path(root) / "settings.ini"), QSettings.Format.IniFormat)
            store = RelevanceSettings(settings, "application")
            store.save({"aliases": ["Alias"], "dismissed": ["id"]})
            self.assertEqual(RelevanceSettings(settings, "application").load(),
                             {"aliases": ["Alias"], "dismissed": ["id"]})


class ProductRelevanceUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)

    def wait_scan(self, dialog):
        for _ in range(1000):
            QTest.qWait(20)
            if dialog.process is None:
                return
        self.fail("Product relevance worker did not finish")

    def test_source_metadata_is_displayed_as_plain_text(self):
        malicious = '<img src="file://attacker-host/share/image.png">'
        dialog = ProductRelevanceDialog(
            [], [malicious], [malicious], RelevanceSettings(self.settings, "application"),
            lambda _items: True, lambda *_: None,
        )
        baseline = dialog.layout().itemAt(1).widget()
        self.assertIsInstance(baseline, QLabel)
        self.assertEqual(baseline.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(baseline.text().count(malicious), 2)
        self.assertEqual(dialog.status.textFormat(), Qt.TextFormat.PlainText)
        dialog.close()

    def test_finding_tooltips_render_untrusted_values_as_text(self):
        malicious = '<img src="file://attacker-host/share/image.png"> & review\nnext line'
        dialog = ProductRelevanceDialog(
            [], [], [], RelevanceSettings(self.settings, "application"),
            lambda _items: True, lambda *_: None,
        )
        dialog.findings = [{
            "id": "finding", "title": malicious, "kind": malicious, "excerpt": malicious,
            "path": malicious, "location": malicious,
        }]
        dialog.render()
        for column in range(4):
            cell = dialog.table.item(0, column)
            document = QTextDocument()
            document.setHtml(cell.toolTip())
            self.assertEqual(document.toPlainText(), cell.text())
            self.assertNotIn("<img", document.toHtml().lower())
        dialog.close()

    def test_worker_dialog_dismiss_restore_and_alias(self):
        path = self.root / "letter.txt"
        path.write_text("Product Name: OtherDrug\n", encoding="utf-8")
        store = RelevanceSettings(self.settings, "application")
        published = []
        dialog = ProductRelevanceDialog(
            [{"path": str(path), "title": "Letter", "metadata": "", "metadata_only": False}],
            ["AeroFlow"], [], store, published.append, lambda *_: None,
        )
        dialog.start_scan()
        self.wait_scan(dialog)
        self.assertTrue(dialog.complete, dialog.status.text())
        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(published[-1][0]["excerpt"], "Product Name: OtherDrug")
        dialog.table.selectRow(0)
        dialog.set_dismissed(True)
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertEqual(published[-1], [])
        self.assertTrue(store.load()["dismissed"])
        dialog.close()
        dialog = ProductRelevanceDialog(
            [{"path": str(path), "title": "Letter", "metadata": "", "metadata_only": False}],
            ["AeroFlow"], [], RelevanceSettings(self.settings, "application"),
            published.append, lambda *_: None,
        )
        dialog.start_scan()
        self.wait_scan(dialog)
        self.assertTrue(dialog.complete, dialog.status.text())
        self.assertEqual(dialog.table.rowCount(), 0)
        dialog.show_dismissed.setChecked(True)
        self.assertEqual(dialog.table.rowCount(), 1)
        dialog.table.selectRow(0)
        dialog.set_dismissed(False)
        self.assertEqual(len(published[-1]), 1)
        dialog.aliases.setPlainText("OtherDrug")
        dialog.start_scan()
        self.wait_scan(dialog)
        self.assertTrue(dialog.complete, dialog.status.text())
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertEqual(store.load()["aliases"], ["OtherDrug"])
        self.assertEqual(path.read_text(encoding="utf-8"), "Product Name: OtherDrug\n")
        dialog.close()

    def test_identity_change_discards_scan_results(self):
        path = self.root / "letter.txt"
        path.write_text("Product Name: OtherDrug", encoding="utf-8")
        responses = iter([True, False])
        dialog = ProductRelevanceDialog(
            [{"path": str(path), "title": "Letter", "metadata": "", "metadata_only": False}],
            ["AeroFlow"], [], RelevanceSettings(self.settings, "application"),
            lambda _items: next(responses), lambda *_: None,
        )
        dialog.start_scan()
        self.wait_scan(dialog)
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertIn("identity changed", dialog.status.text())
        self.assertFalse(dialog.scan_button.isEnabled())
        dialog.close()

    def test_window_excludes_hidden_and_marks_visible_record(self):
        folder = self.root / "app"
        folder.mkdir()
        visible, hidden = folder / "visible.txt", folder / "hidden.txt"
        visible.write_text("Product Name: OtherDrug", encoding="utf-8")
        hidden.write_text("Product Name: OtherDrug", encoding="utf-8")
        nodes = [DocumentNode(path.stem, path, True, None, NodeMetadata()) for path in (visible, hidden)]
        metadata = SubmissionMetadata(applications=[SubmissionApplicationMetadata(application_number="123456")])
        sequence = SubmissionSequence("0000", folder / "0000", nodes, metadata)
        model = SubmissionModel(folder, "App", "App", [sequence], metadata, product_id="AeroFlow")
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=self.settings)
            self.addCleanup(window.close)
            window._load_library_application(model)
            window.hidden_records.hide(new_hidden_record(folder, "file", str(hidden.resolve()).casefold(),
                                                         "hidden", "Text", hidden))
            window._hidden_records_changed()
            def execute(dialog):
                self.assertEqual([row["path"] for row in dialog.records], [str(visible)])
                dialog.start_scan()
                self.wait_scan(dialog)
                self.assertTrue(dialog.complete, dialog.status.text())
                self.assertEqual(dialog.table.rowCount(), 1)
                return 0
            with patch.object(ProductRelevanceDialog, "exec", execute):
                window._review_product_relevance()
            item = window._find_document_tree_item(visible, model)
            self.assertIsNotNone(item)
            self.assertIn("Product relevance review suggested", item.toolTip(0))
            window.tree.setCurrentItem(item)
            labels = [window.properties.itemAt(i).widget().text()
                      for i in range(window.properties.count())
                      if window.properties.itemAt(i).widget() is not None
                      and hasattr(window.properties.itemAt(i).widget(), "text")]
            self.assertTrue(any("Product Name: OtherDrug" in text for text in labels))
            self.assertTrue(window._hidden_path(model, hidden, "0000"))
            self.assertFalse(window._hidden_path(model, visible, "0000"))
            window._set_product_relevance_flags(model, [])
            self.assertNotIn("Product relevance review suggested", item.toolTip(0))
            self.assertEqual(visible.read_text(encoding="utf-8"), "Product Name: OtherDrug")


if __name__ == "__main__":
    unittest.main()
