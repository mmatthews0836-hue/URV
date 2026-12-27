"""Focused R6.3 validation for Product Relevance Review."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from desktop_app import ApplicationLibraryPanel, EctdWindow
from hidden_records import new_hidden_record
from pdf_test_fixtures import text_pdf
from product_relevance import (
    RelevanceSettings, find_conflicts, finding_id, has_comparable_identity, scan_record,
)
from product_relevance_ui import ProductRelevanceDialog
from submission_model import (
    DocumentNode, NodeMetadata, SubmissionApplicationMetadata, SubmissionMetadata,
    SubmissionModel, SubmissionSequence,
)
from test_correspondence_scanning import docx_bytes, encrypted_pdf


def snapshot(paths):
    return {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}


class ProductRelevanceScanTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.sources = []

    def write(self, name: str, content: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self.sources.append(path)
        return path

    def write_bytes(self, name: str, content: bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        self.sources.append(path)
        return path

    def test_relevant_unrelated_ambiguous_and_incomplete_records(self):
        relevant = self.write("relevant.txt",
                              "Product Name: AeroFlow\nApplication Number: NDA 00123456\n")
        unrelated = self.write("unrelated.txt",
                               "Product Name: OtherDrug\nApplication Number: NDA 654321\n")
        ambiguous = self.write("ambiguous.txt", "A shared study without a product label.\n")
        incomplete = self.write("incomplete.txt",
                                "Product Name: Unknown\nApplication Number: Not provided\n")
        before = snapshot(self.sources)

        findings, warning = scan_record({"path": str(relevant)}, ["AeroFlow"], ["NDA 123456"])
        self.assertEqual((findings, warning), ([], ""))
        findings, warning = scan_record({"path": str(unrelated)}, ["AeroFlow"], ["NDA 123456"])
        self.assertEqual([(item["kind"], item["value"], item["location"]) for item in findings], [
            ("Product name", "OtherDrug", "Document text"),
            ("Application number", "NDA 654321", "Document text"),
        ])
        self.assertEqual(warning, "")
        findings, warning = scan_record({"path": str(ambiguous)}, ["AeroFlow"], ["NDA 123456"])
        self.assertEqual(findings, [])
        self.assertIn("Product relevance cannot be assessed", warning)
        self.assertIn("no explicit product name or application number", warning)
        findings, warning = scan_record({"path": str(incomplete)}, ["AeroFlow"], ["NDA 123456"])
        self.assertEqual(findings, [])
        self.assertIn("cannot be assessed", warning)
        self.assertNotIn("OtherDrug", str(findings))
        self.assertEqual(snapshot(self.sources), before)

    def test_multiple_products_identifiers_aliases_and_conflicts(self):
        names = ["AeroFlow", "AC-100"]
        numbers = ["NDA 123456"]
        text = (
            "Product Name: AEROFLOW\n"
            "Product Name: AC-100\n"
            "Product Name: OtherDrug\n"
            "Product Name: AeroFlow and OtherDrug\n"
            "Application Number: NDA 123456\n"
            "Application Number: 123-456\n"
            "FDA Application No.: NDA 654321\n"
            "Application #: 123457\n"
            "Product Name: Unknown\n"
        )
        findings = find_conflicts(text, names, numbers, "Document text")
        self.assertEqual([(item["kind"], item["value"]) for item in findings], [
            ("Product name", "OtherDrug"),
            ("Application number", "NDA 654321"),
            ("Application number", "123457"),
        ])
        self.assertEqual(find_conflicts(text, names, [], "Document text")[0]["value"], "OtherDrug")
        self.assertEqual(find_conflicts("Product Name: OtherDrug", [], numbers, "Page 1"), [])
        self.assertEqual(find_conflicts("Application Number: 654321", names, [], "Page 1"), [])
        self.assertTrue(has_comparable_identity("Product Name: AeroFlow", names, []))
        self.assertFalse(has_comparable_identity("Product Name: Unknown", names, []))
        self.assertFalse(has_comparable_identity("Product Name: AeroFlow", [], numbers))
        self.assertFalse(has_comparable_identity("Application Number: 12", names, numbers))
        self.assertTrue(has_comparable_identity(
            "Product Name: N/A\nApplication Number: 123456", names, numbers))

        first = {"kind": "Product name", "value": "OtherDrug", "location": "Page 2",
                 "excerpt": "Product Name: OtherDrug"}
        path = str(self.root / "record.pdf")
        self.assertEqual(finding_id(path, first, names, numbers),
                         finding_id(path, dict(first), names, numbers))
        self.assertNotEqual(finding_id(path, first, ["AeroFlow"], numbers),
                            finding_id(path, first, names, numbers))
        self.assertNotEqual(finding_id(path, first, names, ["NDA 999999"]),
                            finding_id(path, first, names, numbers))

    def test_pdf_pages_blank_encrypted_corrupt_missing_and_unsupported(self):
        multi = self.write_bytes("multi.pdf", text_pdf(
            "Product Name: AeroFlow",
            "Application Number: NDA 123456\nProduct Name: OtherDrug",
        ))
        blank = self.write_bytes("blank.pdf", text_pdf(""))
        encrypted = self.write_bytes("encrypted.pdf",
                                     encrypted_pdf(text_pdf("Product Name: OtherDrug"), "pw"))
        corrupt = self.write_bytes("corrupt.pdf", b"not a pdf")
        missing = self.root / "missing.pdf"
        unsupported = self.write_bytes("image.png", b"not an image")
        directory = self.root / "folder.pdf"
        directory.mkdir()
        before = snapshot(self.sources)

        findings, warning = scan_record({"path": str(multi)}, ["AeroFlow"], ["NDA 123456"])
        self.assertEqual([(item["kind"], item["value"], item["location"]) for item in findings], [
            ("Product name", "OtherDrug", "Page 2"),
        ])
        self.assertEqual(warning, "")
        for path, expected in (
            (blank, "cannot be assessed"),
            (encrypted, "Unable to assess product relevance"),
            (corrupt, "Unable to assess product relevance"),
            (missing, "Unable to assess product relevance"),
            (unsupported, "Unsupported file type"),
            (directory, "Unable to assess product relevance"),
        ):
            findings, warning = scan_record({"path": str(path)}, ["AeroFlow"], ["NDA 123456"])
            self.assertEqual(findings, [], path.name)
            self.assertIn(expected, warning, path.name)
        with patch("product_relevance.MAX_PDF_PAGES", 1):
            findings, warning = scan_record({"path": str(multi)}, ["AeroFlow"], ["NDA 123456"])
        self.assertEqual(findings, [])
        self.assertIn("Unable to assess product relevance", warning)
        self.assertIn("page-count limit", warning)
        self.assertEqual(snapshot(self.sources), before)

    def test_supported_non_pdf_formats_and_corrupt_documents(self):
        text = self.write("letter.txt", "Product Name: OtherDrug\n")
        xml = self.write("record.xml", "<record>\nProduct Name: OtherDrug\n</record>\n")
        markdown = self.write("note.md", "Product Name: OtherDrug\n")
        docx = self.write_bytes("letter.docx", docx_bytes("Product Name: OtherDrug"))
        message = EmailMessage()
        message["Subject"] = "Synthetic letter"
        message["From"] = "sponsor@example.com"
        message["To"] = "reviewer@example.com"
        message.set_content("Product Name: OtherDrug\nApplication Number: NDA 654321\n")
        eml = self.write_bytes("letter.eml", message.as_bytes())
        corrupt_docx = self.write_bytes("corrupt.docx", b"not a zip file")
        invalid_text = self.write_bytes("invalid.txt", b"\xff\xfe\x00bad")
        before = snapshot(self.sources)

        for path in (text, xml, markdown, docx, eml):
            with self.subTest(path=path.name):
                findings, warning = scan_record(
                    {"path": str(path)}, ["AeroFlow"], ["NDA 123456"])
                self.assertTrue(findings, path.name)
                self.assertIn("Product name", [item["kind"] for item in findings])
                self.assertTrue(all(item["value"] == "OtherDrug" for item in findings
                                    if item["kind"] == "Product name"))
                self.assertEqual(warning, "")
        findings, warning = scan_record({"path": str(corrupt_docx)}, ["AeroFlow"], [])
        self.assertEqual(findings, [])
        self.assertIn("Unable to assess product relevance", warning)
        findings, warning = scan_record({"path": str(invalid_text)}, ["AeroFlow"], [])
        self.assertEqual(findings, [])
        self.assertIn("Unable to assess product relevance", warning)
        self.assertEqual(snapshot(self.sources), before)


class ProductRelevanceWorkerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.valid = self.root / "valid.txt"
        self.valid.write_text("Product Name: OtherDrug\n", encoding="utf-8")
        self.pdf = self.root / "page.pdf"
        self.pdf.write_bytes(text_pdf("Product Name: AeroFlow",
                                      "Application Number: NDA 123456\nProduct Name: OtherDrug"))
        self.missing = self.root / "missing.pdf"
        self.corrupt = self.root / "corrupt.pdf"
        self.corrupt.write_bytes(b"not a pdf")
        self.relevant = self.root / "relevant.txt"
        self.relevant.write_text("Product Name: AeroFlow\n", encoding="utf-8")
        self.sources = [self.valid, self.pdf, self.corrupt, self.relevant]

    def worker(self, payload, raw: bool = False):
        data = payload if raw else json.dumps(payload)
        return subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")),
             "--product-relevance-worker"],
            input=data, capture_output=True, text=True, encoding="utf-8", timeout=60,
        )

    def test_worker_serialization_multiple_records_and_partial_failures(self):
        before = snapshot(self.sources)
        records = [
            {"path": str(self.valid), "title": "Valid", "metadata": "", "metadata_only": False},
            {"path": str(self.pdf), "title": "PDF", "metadata": "", "metadata_only": False},
            {"path": str(self.missing), "title": "Missing", "metadata": "", "metadata_only": False},
            {"path": str(self.corrupt), "title": "Corrupt", "metadata": "", "metadata_only": False},
            {"path": str(self.relevant), "title": "Relevant", "metadata": "", "metadata_only": False},
            {"path": str(self.root / "image.png"), "title": "Unsupported",
             "metadata": "", "metadata_only": False},
        ]
        result = self.worker({"records": records, "names": ["AeroFlow"],
                              "numbers": ["NDA 123456"]})
        self.assertEqual(result.returncode, 0, result.stderr)
        messages = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([message["type"] for message in messages],
                         ["record"] * len(records) + ["complete"])
        first = messages[0]
        self.assertEqual((first["index"], first["warning"], len(first["findings"])), (1, "", 1))
        self.assertEqual(first["findings"][0]["value"], "OtherDrug")
        self.assertTrue(first["findings"][0]["id"])
        pdf_message = messages[1]
        self.assertEqual(pdf_message["warning"], "")
        self.assertEqual([(item["kind"], item["value"], item["location"])
                          for item in pdf_message["findings"]],
                         [("Product name", "OtherDrug", "Page 2")])
        for index in (2, 3):
            self.assertEqual(messages[index]["findings"], [])
            self.assertIn("Unable to assess product relevance", messages[index]["warning"])
        self.assertEqual(messages[5]["findings"], [])
        self.assertEqual(messages[5]["warning"],
                         "Unsupported file type for product relevance review (.png).")
        self.assertEqual((messages[4]["findings"], messages[4]["warning"]), ([], ""))
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(snapshot(self.sources), before)

    def test_worker_invalid_requests_return_structured_error(self):
        cases = [
            ("{", True, None),
            (json.dumps([]), False, "Invalid product relevance request."),
            (json.dumps({}), False, "Invalid product relevance request."),
            (json.dumps({"records": [], "names": ["AeroFlow"]}), False,
             "Invalid product relevance request."),
            (json.dumps({"records": [], "names": "AeroFlow", "numbers": []}), False,
             "Invalid product relevance request."),
            (json.dumps({"records": [], "names": [], "numbers": "123456"}), False,
             "Invalid product relevance request."),
            (json.dumps({"records": "bad", "names": ["AeroFlow"], "numbers": []}), False,
             "Invalid product relevance request."),
            (json.dumps({"records": [1], "names": ["AeroFlow"], "numbers": []}), False,
             "Invalid product relevance request."),
            (json.dumps({"records": [{}], "names": ["AeroFlow"], "numbers": []}), False,
             "Invalid product relevance request."),
            (json.dumps({"records": [{"path": 4}], "names": ["AeroFlow"], "numbers": []}),
             False, "Invalid product relevance request."),
            (json.dumps({"records": [], "names": [1], "numbers": []}), False,
             "Invalid product relevance request."),
        ]
        for payload, raw, expected in cases:
            with self.subTest(payload=payload):
                result = self.worker(payload, raw=raw)
                self.assertEqual(result.returncode, 1, result.stdout)
                lines = result.stdout.splitlines()
                self.assertEqual(len(lines), 1, result.stdout)
                message = json.loads(lines[0])
                self.assertEqual(set(message), {"type", "error"})
                self.assertEqual(message["type"], "error")
                self.assertTrue(message["error"])
                if expected:
                    self.assertIn(expected, message["error"])
                self.assertNotIn("complete", result.stdout)
                self.assertNotIn("Traceback", result.stderr)


class ProductRelevanceUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.published = []
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            if dialog.process is not None:
                dialog.reject()
            dialog.close()
            dialog.deleteLater()
        QTest.qWait(30)
        for window in getattr(self, "windows", []):
            while window.document_tabs.count():
                window._close_document_tab(0)
            window.close()
            window.deleteLater()
        QTest.qWait(30)

    def dialog(self, records, names, numbers, *, saved_settings=None, changed=None,
               open_record=None):
        if saved_settings is None:
            saved_settings = RelevanceSettings(self.settings, "application")
        def publish(findings):
            self.published.append(findings)
            return True
        dialog = ProductRelevanceDialog(
            records, names, numbers, saved_settings,
            changed or publish, open_record or (lambda *_: None),
        )
        self.dialogs.append(dialog)
        return dialog

    def wait_for(self, predicate, message):
        for _ in range(2000):
            QTest.qWait(10)
            if predicate():
                return
        self.fail(message)

    def wait_scan(self, dialog):
        self.wait_for(lambda: dialog.process is None, "Scan did not finish")
        self.assertTrue(dialog.complete, dialog.status.text())

    def test_dialog_progress_findings_traceability_dismiss_restore_and_alias(self):
        text = self.root / "letter.txt"
        text.write_text("Product Name: OtherDrug\n", encoding="utf-8")
        pdf = self.root / "page.pdf"
        pdf.write_bytes(text_pdf("Product Name: AeroFlow",
                                 "Application Number: NDA 123456\nProduct Name: OtherDrug"))
        missing = self.root / "missing.pdf"
        before = snapshot([text, pdf])
        records = [
            {"path": str(text), "title": "Letter", "metadata": "", "metadata_only": False},
            {"path": str(pdf), "title": "PDF record", "metadata": "", "metadata_only": False},
            {"path": str(missing), "title": "Missing", "metadata": "", "metadata_only": False},
        ]
        store = RelevanceSettings(self.settings, "application")
        dialog = self.dialog(records, ["AeroFlow"], ["NDA 123456"], saved_settings=store)
        dialog.show()
        self.assertEqual(dialog.progress.maximum(), 3)
        self.assertIn("suggestions, not conclusions", dialog.layout().itemAt(0).widget().text())
        dialog.start_scan()
        self.wait_scan(dialog)
        self.assertEqual(dialog.progress.value(), 3)
        self.assertEqual(dialog.table.rowCount(), 2)
        rows = []
        for row in range(2):
            rows.append(tuple(dialog.table.item(row, column).text() for column in range(5)))
        self.assertEqual(rows[0][:3], ("Letter", "Product name", "Product Name: OtherDrug"))
        self.assertEqual(rows[0][3], "{} - Document text".format(text))
        self.assertEqual(rows[0][4], "Review suggested")
        self.assertEqual(rows[1][:1], ("PDF record",))
        self.assertEqual(rows[1][2], "Product Name: OtherDrug")
        self.assertEqual(rows[1][3], "{} - Page 2".format(pdf))
        self.assertIn(str(missing), dialog.warning_text.toPlainText())
        self.assertIn("2 possible conflict(s)", dialog.status.text())
        self.assertIn("1 record(s) could not be fully assessed", dialog.status.text())
        self.assertIn("A clear result does not establish relevance.", dialog.status.text())
        self.assertEqual(len(self.published[-1]), 2)
        self.assertEqual({item["path"] for item in self.published[-1]}, {str(text), str(pdf)})

        dialog.table.selectRow(0)
        dialog.set_dismissed(True)
        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(len(store.load()["dismissed"]), 1)
        self.assertEqual(len(self.published[-1]), 1)
        dialog.show_dismissed.setChecked(True)
        self.assertEqual(dialog.table.rowCount(), 2)
        self.assertIn("Dismissed", {dialog.table.item(row, 4).text() for row in range(2)})
        dialog.table.selectRow(0)
        dialog.set_dismissed(False)
        self.assertEqual(store.load()["dismissed"], [])
        self.assertEqual(len(self.published[-1]), 2)

        dialog.aliases.setPlainText("OtherDrug")
        dialog.start_scan()
        self.wait_scan(dialog)
        self.assertEqual(store.load()["aliases"], ["OtherDrug"])
        self.assertEqual(dialog.table.rowCount(), 0)
        self.assertEqual(self.published[-1], [])
        self.assertEqual(snapshot([text, pdf]), before)

    def test_findings_and_warnings_persist_consistently_across_reviews(self):
        text = self.root / "letter.txt"
        text.write_text("Product Name: OtherDrug\n", encoding="utf-8")
        records = [{"path": str(text), "title": "Letter", "metadata": "", "metadata_only": False}]
        store = RelevanceSettings(self.settings, "application")
        dialog = self.dialog(records, ["AeroFlow"], [], saved_settings=store)
        dialog.start_scan()
        self.wait_scan(dialog)
        first = dict(dialog.findings[0])
        dialog.start_scan()
        self.wait_scan(dialog)
        self.assertEqual(dialog.findings, [first])
        dialog.table.selectRow(0)
        dialog.set_dismissed(True)
        dismissed_id = store.load()["dismissed"][0]
        self.assertEqual(dismissed_id, first["id"])
        dialog.close()

        second = self.dialog(records, ["AeroFlow"], [],
                             saved_settings=RelevanceSettings(self.settings, "application"))
        second.show_dismissed.setChecked(True)
        second.start_scan()
        self.wait_scan(second)
        self.assertEqual(second.findings, [first])
        self.assertEqual(second.table.rowCount(), 1)
        self.assertEqual(second.table.item(0, 4).text(), "Dismissed")
        self.assertEqual(second.findings[0]["excerpt"], "Product Name: OtherDrug")
        self.assertEqual(text.read_text(encoding="utf-8"), "Product Name: OtherDrug\n")

    def test_worker_start_failure_and_invalid_response_are_visible_errors(self):
        text = self.root / "letter.txt"
        text.write_text("Product Name: OtherDrug\n", encoding="utf-8")
        records = [{"path": str(text), "title": "Letter", "metadata": "", "metadata_only": False}]

        dialog = self.dialog(records, ["AeroFlow"], [])
        with patch("product_relevance_ui.sys.executable",
                   str(self.root / "missing-python.exe")):
            dialog.start_scan()
            self.wait_for(lambda: dialog.process is None, "Start failure did not finish")
        self.assertFalse(dialog.complete)
        self.assertTrue(all(not findings for findings in self.published))
        self.assertEqual(dialog.findings, [])
        self.assertIn("Scan failed; no results applied.", dialog.status.text())
        self.assertIn("Unable to start scan", dialog.status.text())
        self.assertTrue(dialog.scan_button.isEnabled())
        self.assertTrue(dialog.aliases.isEnabled())

        dialog = self.dialog(records, ["AeroFlow"], [])
        with patch("product_relevance_ui.json.loads", side_effect=ValueError("bad response")):
            dialog.start_scan()
            self.wait_for(lambda: dialog.process is None, "Invalid response did not finish")
        self.assertFalse(dialog.complete)
        self.assertEqual(dialog.findings, [])
        self.assertIn("Scan failed; no results applied.", dialog.status.text())
        self.assertIn("Invalid worker response", dialog.status.text())
        self.assertTrue(dialog.scan_button.isEnabled())

    def test_closing_during_scan_cancels_worker_without_publishing(self):
        text = self.root / "letter.txt"
        text.write_text("Product Name: OtherDrug\n", encoding="utf-8")
        dialog = self.dialog(
            [{"path": str(text), "title": "Letter", "metadata": "", "metadata_only": False}],
            ["AeroFlow"], [],
        )
        dialog.show()
        dialog.start_scan()
        self.assertIsNotNone(dialog.process)
        dialog.reject()
        self.assertIsNone(dialog.process)
        self.assertEqual(dialog.result(), dialog.DialogCode.Rejected)
        self.assertTrue(all(not findings for findings in self.published))
        self.assertEqual(dialog.findings, [])
        self.assertEqual(text.read_text(encoding="utf-8"), "Product Name: OtherDrug\n")

    def test_window_action_identity_hidden_records_and_navigation(self):
        folder = self.root / "app"
        folder.mkdir()
        visible = folder / "visible.txt"
        hidden = folder / "hidden.txt"
        visible.write_text("Product Name: OtherDrug\n", encoding="utf-8")
        hidden.write_text("Product Name: OtherDrug\n", encoding="utf-8")
        nodes = [DocumentNode(path.stem, path, True, None, NodeMetadata())
                 for path in (visible, hidden)]
        metadata = SubmissionMetadata(
            applications=[SubmissionApplicationMetadata(application_number="123456")])
        sequence = SubmissionSequence("0000", folder / "0000", nodes, metadata)
        model = SubmissionModel(folder, "App", "App", [sequence], metadata,
                                product_id="AeroFlow")
        patches = (
            patch.object(ApplicationLibraryPanel, "scan"),
            patch.object(EctdWindow, "_start_summary_refresh"),
            patch.object(EctdWindow, "_schedule_document_index"),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        window = EctdWindow(settings=self.settings)
        self.windows = [window]
        window._load_library_application(model)
        reports_menu = next(action.menu() for action in window.menuBar().actions()
                            if action.text() == "&Reports")
        self.assertIn(window.product_relevance_action, reports_menu.actions())
        self.assertEqual(window.product_relevance_action.text(), "Product Relevance View")
        self.assertIn("possible product identity conflicts",
                      window.product_relevance_action.statusTip())
        window.hidden_records.hide(new_hidden_record(
            folder, "file", str(hidden.resolve()).casefold(), "hidden", "Text", hidden))
        window._hidden_records_changed()
        names, numbers = window._product_relevance_identity(model)
        self.assertIn("AeroFlow", names)
        self.assertTrue(any("123456" in number for number in numbers))

        opened = []
        def execute(dialog):
            self.assertEqual([row["path"] for row in dialog.records], [str(visible)])
            self.assertEqual(dialog.names, ["AeroFlow"])
            self.assertTrue(any("123456" in number for number in dialog.numbers))
            dialog.start_scan()
            self.wait_for(lambda: dialog.process is None, "Window scan did not finish")
            self.assertTrue(dialog.complete, dialog.status.text())
            self.assertEqual(dialog.table.rowCount(), 1)
            dialog.table.selectRow(0)
            title = dialog.table.item(0, 0).text()
            path = dialog.table.item(0, 3).text().split(" - ", 1)[0]
            dialog.accept()
            opened.append((Path(path), title))
            return 0

        def capture_exec(dialog):
            result = execute(dialog)
            dialog.open_record(Path(opened[-1][0]), opened[-1][1])
            return result

        with patch.object(ProductRelevanceDialog, "exec", capture_exec):
            window._review_product_relevance()
        self.assertEqual(opened, [(visible, "visible")])
        key = window._document_key(visible)
        self.wait_for(lambda: key in window._document_panes, "Source record did not open")
        pane = window._document_panes[key]
        self.assertEqual(pane.document_source.origin_path.resolve(), visible.resolve())
        item = window._find_document_tree_item(visible, model)
        self.assertIsNotNone(item)
        self.assertIn("Product relevance review suggested", item.toolTip(0))
        self.assertIn("not a determination of irrelevance", item.toolTip(0).casefold())
        self.assertFalse(window._hidden_path(model, visible, "0000"))
        self.assertTrue(window._hidden_path(model, hidden, "0000"))
        self.assertEqual(visible.read_text(encoding="utf-8"), "Product Name: OtherDrug\n")
        self.assertEqual(hidden.read_text(encoding="utf-8"), "Product Name: OtherDrug\n")
        self.assertEqual(model.product_id, "AeroFlow")
        self.assertEqual(model.metadata.applications[0].application_number, "123456")

        window.tree.setCurrentItem(None)
        window.application = None
        with patch.object(QMessageBox, "information") as information:
            window.product_relevance_action.trigger()
        information.assert_called_once()
        self.assertEqual(information.call_args.args[1], "Product Relevance Review")
        self.assertIn("Select an application first.", information.call_args.args[2])


if __name__ == "__main__":
    unittest.main()
