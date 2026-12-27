"""Focused R1 validation for product initialization and product name detection."""

import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from pdf_test_fixtures import text_pdf
from product_identity import ProductIdentityStore, detected_product_name
from submission_model import (
    DocumentNode, NodeMetadata, SectionNode, SubmissionApplicationMetadata,
    SubmissionMetadata, SubmissionModel, SubmissionSequence,
)
from user_data_manager import UserDataManager
from workspace_applications import WorkspaceApplications


def cover_doc(path, title="cover"):
    return DocumentNode(title, path, True, None, NodeMetadata(operation="new"))


def cover_section(label, children, code=None):
    attributes = {"code": code} if code else {}
    return SectionNode(label, NodeMetadata(attributes=attributes), children)


def model_with(nodes, root):
    return SubmissionModel(root, "x", "", [
        SubmissionSequence("0000", root / "0000", nodes)
    ])


def docx_bytes(paragraphs):
    import io
    body = "".join(
        "<w:p><w:r><w:t>{}</w:t></w:r></w:p>".format(paragraph)
        for paragraph in paragraphs
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>' + body + '</w:body></w:document>'
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return output.getvalue()


class DetectedProductNameTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_pdf_text_docx_and_normalization(self):
        pdf = self.root / "cover.pdf"
        pdf.write_bytes(text_pdf("Product Name: N/A", "Product Name:   Alpha   Drug  "))
        model = model_with([cover_section("m1-2-cover-letters", [cover_doc(pdf)])], self.root)
        self.assertEqual(detected_product_name(model), "Alpha Drug")

        text = self.root / "cover.txt"
        text.write_bytes(b"product name : Beta\tDrug\r\n")
        model = model_with([cover_section("m1-3", [cover_doc(text)], code="us_1.2")], self.root)
        self.assertEqual(detected_product_name(model), "Beta Drug")

        docx = self.root / "cover.docx"
        docx.write_bytes(docx_bytes(["Cover Letter", "PRODUCT NAME : Gamma Drug"]))
        model = model_with([cover_section("m1-2-cover-letter", [cover_doc(docx)])], self.root)
        self.assertEqual(detected_product_name(model), "Gamma Drug")

    def test_pdf_reads_only_first_five_pages(self):
        pdf = self.root / "cover.pdf"
        pdf.write_bytes(text_pdf(
            "page 1", "page 2", "page 3", "page 4", "page 5",
            "Product Name: Sixth Page",
        ))
        model = model_with([cover_section("m1-2-cover-letters", [cover_doc(pdf)])], self.root)
        self.assertEqual(detected_product_name(model), "")

        pdf.write_bytes(text_pdf(
            "page 1", "page 2", "page 3", "page 4", "Product Name: Fifth Page", "page 6",
        ))
        self.assertEqual(detected_product_name(model), "Fifth Page")

    def test_missing_unreferenced_placeholder_and_unsupported_cases(self):
        empty = self.root / "empty"
        empty.mkdir()
        other = self.root / "other.txt"
        other.write_text("Product Name: Wrong Section\n", encoding="utf-8")
        model = model_with([cover_section("m1-1", [cover_doc(other)])], self.root)
        self.assertEqual(detected_product_name(model), "")

        placeholder = self.root / "placeholder.txt"
        placeholder.write_text("Product Name: Unknown Product\n", encoding="utf-8")
        model = model_with([cover_section("m1-2-cover-letters", [cover_doc(placeholder)])], self.root)
        self.assertEqual(detected_product_name(model), "")

        model = model_with([cover_section("m1-2-cover-letters", [
            DocumentNode("unreferenced", None, False, None, NodeMetadata()),
        ])], self.root)
        self.assertEqual(detected_product_name(model), "")

        unsupported = self.root / "cover.bin"
        unsupported.write_bytes(b"Product Name: Unsupported")
        model = model_with([cover_section("m1-2-cover-letters", [cover_doc(unsupported)])], self.root)
        with self.assertRaises(ValueError):
            detected_product_name(model)
        self.assertEqual((empty, other.exists(), unsupported.exists()), (empty, True, True))

    def test_only_first_sequence_cover_letter_is_used(self):
        first = self.root / "0000"
        second = self.root / "0001"
        first.mkdir()
        second.mkdir()
        first_cover = first / "cover.txt"
        first_cover.write_text("No product name here\n", encoding="utf-8")
        second_cover = second / "cover.txt"
        second_cover.write_text("Product Name: Later Product\n", encoding="utf-8")
        model = SubmissionModel(self.root, "x", "", [
            SubmissionSequence("0000", first, [cover_section("m1-2-cover-letters", [cover_doc(first_cover)])]),
            SubmissionSequence("0001", second, [cover_section("m1-2-cover-letters", [cover_doc(second_cover)])]),
        ])
        self.assertEqual(detected_product_name(model), "")

    def test_cover_letter_is_not_modified(self):
        pdf = self.root / "cover.pdf"
        pdf.write_bytes(text_pdf("Product Name: Read Only"))
        original = pdf.read_bytes()
        model = model_with([cover_section("m1-2-cover-letters", [cover_doc(pdf)])], self.root)
        self.assertEqual(detected_product_name(model), "Read Only")
        self.assertEqual(pdf.read_bytes(), original)


class ProductInitializationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patch("user_data_manager._default_user_data_path", return_value=self.root / "store").start()
        self.addCleanup(patch.stopall)
        self.manager = UserDataManager()
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.settings.setValue("license/tier", "professional")

    def test_new_product_creation_and_existing_product_loading(self):
        with patch("workspace_applications.QStandardPaths.writableLocation", return_value=str(self.root)):
            product = WorkspaceApplications(self.settings).add_product("New Drug", "", "Biologic")
        self.assertEqual((product.product_id, product.product_name, product.product_type),
                         ("New Drug", "New Drug", "Biologic"))
        self.assertTrue(product.workspace_product)
        self.assertFalse(product.folder_path.exists())

        reloaded = QSettings(self.settings.fileName(), QSettings.Format.IniFormat)
        reloaded.setFallbacksEnabled(False)
        restored = WorkspaceApplications(reloaded).get()
        self.assertEqual(len(restored), 1)
        store = ProductIdentityStore(reloaded)
        store.initialize(restored[0])
        self.assertEqual(restored[0].product_id, "New Drug")
        self.assertEqual(store.display_name(restored[0]), "New Drug")
        self.assertFalse(restored[0].product_identity_pending)
        self.assertEqual(restored[0].product_identity_error, "")

    def test_existing_saved_product_id_and_legacy_product_name_are_preserved(self):
        model = SubmissionModel(self.root / "source", "source", "", [])
        (self.root / "source").mkdir()
        store = ProductIdentityStore(self.settings)
        prefix = store.prefix(model)
        self.settings.setValue(prefix + "/overrides/product_id", "Saved Product ID")
        store.initialize(model)
        self.assertEqual(model.product_id, "Saved Product ID")

        legacy = self.root / "legacy"
        legacy.mkdir()
        legacy_model = SubmissionModel(legacy, "legacy", "", [])
        self.settings.setValue(store.prefix(legacy_model) + "/overrides/product_name", "Legacy Drug")
        store.initialize(legacy_model)
        self.assertEqual(legacy_model.product_id, "Legacy Drug")

    def test_unreadable_cover_letter_falls_back_to_application_number(self):
        source = self.root / "source"
        sequence = source / "0000"
        cover = sequence / "m1" / "us" / "cover.pdf"
        cover.parent.mkdir(parents=True)
        cover.write_bytes(b"not a pdf")
        model = SubmissionModel(
            source, "source", "", [
                SubmissionSequence("0000", sequence, [
                    cover_section("m1-2-cover-letters", [cover_doc(cover)])
                ])
            ],
            metadata=SubmissionMetadata(applications=[
                SubmissionApplicationMetadata(application_number="123456")
            ]),
        )
        settings = QSettings(str(self.root / "other.ini"), QSettings.Format.IniFormat)
        ProductIdentityStore(settings).initialize(model)
        self.assertEqual(model.product_id, "123456")
        self.assertIn("Unable to read first cover letter", model.product_identity_error)
        self.assertEqual(cover.read_bytes(), b"not a pdf")

    def test_metadata_initialization_waits_until_records_are_loaded(self):
        model = SubmissionModel(self.root, "folder", "Not provided", [], records_loaded=False)
        settings = QSettings(str(self.root / "waiting.ini"), QSettings.Format.IniFormat)
        store = ProductIdentityStore(settings)
        store.initialize(model)
        self.assertEqual(model.product_id, "Unknown Product")
        self.assertTrue(model.product_identity_pending)
        self.assertFalse(settings.contains(store.prefix(model) + "/product_id"))


if __name__ == "__main__":
    unittest.main()
