import io
import os
import struct
from pathlib import Path
import tempfile
import unittest
import zipfile
import zlib
from email.message import EmailMessage

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdf_test_fixtures import text_pdf
from openpyxl import Workbook
from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QThreadPool, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from content_sources import DiskFileSource, EmailAttachmentSource, source_from_data, source_to_data, zip_entries, zip_index
from desktop_app import DocumentViewerPane
from email_records import read_email
from test_email_records import _msg_fixture
from spl_reader import parse_spl
from test_spl import SPL
from test_xport import xpt_fixture


class ContentSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.archive = self.root / "records.zip"
        self.addCleanup(self.wait_workers)

    def wait_workers(self):
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()

    def wait_for(self, condition):
        for _ in range(500):
            if condition():
                return
            QTest.qWait(10)
        self.fail("Timed out waiting for record preview")

    def test_zip_entry_identity_and_changed_archive(self):
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("a/record.txt", b"first")
            archive.writestr("b/record.txt", b"second")
        original = self.archive.read_bytes()
        entries = zip_entries(DiskFileSource(self.archive))
        self.assertNotEqual(entries[0].identity, entries[1].identity)
        self.assertEqual([entry.read() for entry in entries], [b"first", b"second"])
        self.assertEqual(self.archive.read_bytes(), original)
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("a/record.txt", b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            entries[0].read()

    def test_zip_index_preserves_archive_metadata_and_entry_date(self):
        info = zipfile.ZipInfo("nested.zip", (2025, 5, 12, 14, 30, 0))
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr(info, b"nested")
        index = zip_index(DiskFileSource(self.archive))
        entry = index.children[""][0]
        self.assertEqual(index.archive_size, self.archive.stat().st_size)
        self.assertEqual(entry.modified, info.date_time)
        self.assertEqual(source_from_data(source_to_data(entry)), entry)

    def test_zip_index_rejects_unsafe_paths_and_distinguishes_duplicate_entries(self):
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("../outside.txt", b"unsafe")
        with self.assertRaisesRegex(ValueError, "unsafe"):
            zip_index(DiskFileSource(self.archive))
        with self.assertWarns(UserWarning):
            with zipfile.ZipFile(self.archive, "w") as archive:
                archive.writestr("same.txt", b"first")
                archive.writestr("same.txt", b"second")
        entries = zip_entries(DiskFileSource(self.archive))
        self.assertNotEqual(entries[0].identity, entries[1].identity)
        self.assertEqual([entry.read() for entry in entries], [b"first", b"second"])
        self.assertFalse((self.root / "outside.txt").exists())

    def test_disk_and_zip_images_open_without_extraction(self):
        image = QImage(4, 3, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.red)
        encoded = QByteArray()
        buffer = QBuffer(encoded)
        self.assertTrue(buffer.open(QIODevice.OpenModeFlag.WriteOnly))
        self.assertTrue(image.save(buffer, "PNG"))
        buffer.close()
        image_path = self.root / "image.png"
        image_path.write_bytes(bytes(encoded))
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("image.png", bytes(encoded))
            archive.writestr("bad.png", b"not an image")
            oversized = bytearray(encoded)
            oversized[16:24] = struct.pack(">II", 5000, 5000)
            oversized[29:33] = struct.pack(">I", zlib.crc32(oversized[12:29]))
            archive.writestr("large.png", oversized)
        original = self.archive.read_bytes()
        entries = zip_entries(DiskFileSource(self.archive))
        pane = DocumentViewerPane()
        self.addCleanup(pane.close)
        for source in (DiskFileSource(image_path), entries[0]):
            pane.set_source(source)
            self.wait_for(lambda: pane._active_source_task is None and pane._active_image_task is None)
            self.assertIs(pane.viewer_stack.currentWidget(), pane.image_scroll)
            self.assertEqual(pane.image_preview.pixmap().size(), image.size())
        pane.set_source(entries[1])
        self.wait_for(lambda: pane._active_source_task is None and pane._active_image_task is None)
        self.assertIn("Unable to preview this image", pane.message_label.text())
        pane.set_source(entries[2])
        self.wait_for(lambda: pane._active_source_task is None and pane._active_image_task is None)
        self.assertIn("dimensions", pane.message_label.text())
        self.assertEqual(self.archive.read_bytes(), original)
        self.assertEqual({path.name for path in self.root.iterdir()}, {"image.png", "records.zip"})

    def test_large_zip_index_does_not_read_entry_payloads(self):
        with zipfile.ZipFile(self.archive, "w") as archive:
            for index in range(3000):
                archive.writestr("folder/record_{:04}.txt".format(index), b"content")
        from unittest.mock import patch
        with patch.object(zipfile.ZipFile, "open", side_effect=AssertionError("payload read during indexing")):
            index = zip_index(DiskFileSource(self.archive))
        self.assertEqual(index.file_count, 3000)
        self.assertEqual(len(index.children["folder"]), 3000)

    def test_email_inside_zip_preserves_parent_chain(self):
        message = EmailMessage()
        message["Subject"] = "Inside archive"
        message.set_content("Body")
        message.add_attachment(b"contained text", maintype="text", subtype="plain", filename="note.txt")
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("messages/mail.eml", message.as_bytes())
        email_source = zip_entries(DiskFileSource(self.archive))[0]
        email = read_email(email_source)
        attachment = EmailAttachmentSource(email.children[0])
        self.assertEqual(email.subject, "Inside archive")
        self.assertEqual(attachment.read(), b"contained text")
        self.assertEqual(email.children[0].parent, email_source)

    def test_zip_relative_reference_is_bounded_and_stays_in_archive(self):
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("labels/label.xml", b"label")
            archive.writestr("images/picture.png", b"image")
        entry = zip_entries(DiskFileSource(self.archive))[0]
        self.assertEqual(entry.read_relative("../images/picture.png"), b"image")
        with self.assertRaisesRegex(ValueError, "escapes"):
            entry.read_relative("../../outside.txt")
        with self.assertRaises(ValueError):
            entry.read_relative("https://example.test/image.png")
        with self.assertRaisesRegex(ValueError, "limit"):
            entry.read_relative("../images/picture.png", 2)

    def test_spl_reads_relative_image_from_container(self):
        label = SPL.format(image="").replace(
            '<value mediaType="image/png" representation="B64"></value>',
            '<value mediaType="image/png"><reference value="../images/picture.png"/></value>',
        ).encode()
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("labels/label.xml", label)
            archive.writestr("images/picture.png", b"image bytes")
        entry = zip_entries(DiskFileSource(self.archive))[0]
        document = parse_spl(entry.read(), read_reference=entry.read_relative)
        self.assertEqual(document.images[0][1], b"image bytes")

    def test_msg_attachment_opens_pdf_from_memory(self):
        pdf_data = text_pdf("MSG attachment")
        self.assertLessEqual(len(pdf_data), 4096)
        message = bytearray(_msg_fixture())
        offset = message.index(b"%PDF-1.4")
        message[offset:offset + 4096] = pdf_data.ljust(4096, b"\0")
        path = self.root / "message.msg"
        path.write_bytes(message)
        source = EmailAttachmentSource(read_email(path).children[0])
        pane = DocumentViewerPane()
        self.addCleanup(pane.close)
        pane.set_source(source)
        self.wait_for(lambda: pane._active_source_task is None)
        self.assertIs(pane.viewer_stack.currentWidget(), pane.pdf_view)
        self.assertEqual(pane.pdf_document.pageCount(), 1)
        self.assertEqual(path.read_bytes(), bytes(message))
        pane.set_document(None)

    def test_zip_entries_open_in_existing_viewers_without_extraction(self):
        pdf_data = text_pdf("PDF attachment")
        workbook = Workbook()
        workbook.active["A1"] = "workbook attachment"
        spreadsheet = io.BytesIO()
        workbook.save(spreadsheet)
        word = io.BytesIO()
        with zipfile.ZipFile(word, "w") as archive:
            archive.writestr("word/document.xml",
                             '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                             '<w:p><w:r><w:t>Word attachment</w:t></w:r></w:p></w:document>')
        content = {
            "note.txt": b"text attachment",
            "document.pdf": pdf_data,
            "word.docx": word.getvalue(),
            "book.xlsx": spreadsheet.getvalue(),
            "label.xml": SPL.format(image="").encode(),
            "data.xpt": xpt_fixture(),
        }
        email = EmailMessage()
        email["Subject"] = "Message in ZIP"
        email.set_content("Email body")
        content["mail.eml"] = email.as_bytes()
        with zipfile.ZipFile(self.archive, "w") as archive:
            for name, data in content.items():
                archive.writestr(name, data)
        original = self.archive.read_bytes()
        pane = DocumentViewerPane()
        self.addCleanup(pane.close)
        for entry in zip_entries(DiskFileSource(self.archive)):
            with self.subTest(entry=entry.name):
                pane.set_source(entry)
                self.wait_for(lambda: pane._active_source_task is None)
                self.assertEqual(pane.document_source, entry)
                if entry.name == "note.txt":
                    self.assertIn("text attachment", pane.text_preview.toPlainText())
                elif entry.name == "document.pdf":
                    self.assertIs(pane.viewer_stack.currentWidget(), pane.pdf_view)
                    self.assertEqual(pane.pdf_document.pageCount(), 1)
                elif entry.name == "word.docx":
                    self.wait_for(lambda: pane._active_docx_task is None)
                    self.assertIn("Word attachment", pane.text_preview.toPlainText())
                elif entry.name == "book.xlsx":
                    self.wait_for(lambda: pane.excel_preview._active_task is None)
                    self.assertEqual(pane.excel_preview.sheets[0].rows[0][0], "workbook attachment")
                elif entry.name == "label.xml":
                    self.wait_for(lambda: pane.spl_preview._active_task is None)
                    self.assertIsNotNone(pane.spl_preview.document)
                elif entry.name == "data.xpt":
                    self.wait_for(lambda: pane.dataset_preview._active_task is None)
                    self.assertEqual(pane.dataset_preview.source.datasets[0].name, "ADSL")
                elif entry.name == "mail.eml":
                    self.assertIn("Message in ZIP", pane.text_preview.toPlainText())
        pane.set_document(None)
        self.assertEqual(self.archive.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [self.archive])


if __name__ == "__main__":
    unittest.main()
