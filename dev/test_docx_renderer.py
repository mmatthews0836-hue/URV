import base64
import io
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from pdf_test_fixtures import pdf_page_texts
from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import docx_renderer
from content_sources import DiskFileSource, zip_entries
from desktop_app import DocumentViewerPane, DocxRenderTask


def word_bytes(text):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '</Types>',
        )
        archive.writestr(
            "_rels/.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/></Relationships>',
        )
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>{}</w:t></w:r></w:p>'
            '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/>'
            '</w:sectPr></w:body></w:document>'.format(escape(text)),
        )
    return output.getvalue()


def formatted_word_bytes():
    output = io.BytesIO()
    word_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(io.BytesIO(word_bytes("placeholder"))) as source:
        with zipfile.ZipFile(output, "w") as archive:
            for name in ("[Content_Types].xml", "_rels/.rels"):
                archive.writestr(name, source.read(name))
            archive.writestr(
                "word/_rels/document.xml.rels",
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="header" Type="{rel_ns}/header" Target="header1.xml"/>'
                f'<Relationship Id="footer" Type="{rel_ns}/footer" Target="footer1.xml"/>'
                f'<Relationship Id="image" Type="{rel_ns}/image" Target="media/image1.png"/>'
                '</Relationships>',
            )
            for part, tag, text in (("header1.xml", "hdr", "Header smoke"),
                                    ("footer1.xml", "ftr", "Footer smoke")):
                archive.writestr(f"word/{part}",
                                 f'<w:{tag} xmlns:w="{word_ns}"><w:p><w:r><w:t>{text}'
                                 f'</w:t></w:r></w:p></w:{tag}>')
            archive.writestr(
                "word/media/image1.png",
                base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/Jx8AAAAASUVORK5CYII="),
            )
            archive.writestr(
                "word/document.xml",
                f'<w:document xmlns:w="{word_ns}" xmlns:r="{rel_ns}" '
                'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>'
                '<w:tbl><w:tblPr><w:tblW w:type="auto" w:w="0"/></w:tblPr>'
                '<w:tblGrid><w:gridCol w:w="4320"/><w:gridCol w:w="4320"/></w:tblGrid><w:tr>'
                '<w:tc><w:p><w:r><w:t>Table A</w:t></w:r></w:p></w:tc>'
                '<w:tc><w:p><w:r><w:t>Table B</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
                '<w:p><w:r><w:drawing><wp:inline><wp:extent cx="914400" cy="914400"/>'
                '<wp:docPr id="1" name="Picture 1"/><a:graphic>'
                '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                '<pic:pic><pic:nvPicPr><pic:cNvPr id="0" name="image.png"/>'
                '<pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="image"/><a:stretch><a:fillRect/>'
                '</a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/>'
                '<a:ext cx="914400" cy="914400"/></a:xfrm><a:prstGeom prst="rect"/>'
                '</pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
                '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
                '<w:p><w:r><w:t>Page two</w:t></w:r></w:p><w:sectPr>'
                '<w:headerReference w:type="default" r:id="header"/>'
                '<w:footerReference w:type="default" r:id="footer"/>'
                '<w:pgSz w:w="12240" w:h="15840"/>'
                '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
                'w:header="720" w:footer="720"/></w:sectPr></w:body></w:document>',
            )
    return output.getvalue()


class DocxRendererTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pane = DocumentViewerPane()
        self.addCleanup(self.close_pane)

    def close_pane(self):
        self.pane.set_document(None)
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()
        self.pane.close()

    def wait_loaded(self):
        for _ in range(1500):
            QTest.qWait(10)
            if self.pane._active_source_task is None and self.pane._active_docx_task is None:
                return
        self.fail("Word rendering did not finish")

    def test_real_renderer_displays_disk_and_contained_records_without_writes(self):
        data = word_bytes("Synthetic renderer record")
        path = self.root / "record.docx"
        path.write_bytes(data)
        archive = self.root / "archive.zip"
        with zipfile.ZipFile(archive, "w") as output:
            output.writestr("record.docx", data)
        original = archive.read_bytes()
        for source in (DiskFileSource(path), zip_entries(DiskFileSource(archive))[0]):
            self.pane.set_source(source)
            self.wait_loaded()
            self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.pdf_view)
            self.assertEqual(self.pane.pdf_document.pageCount(), 1)
            self.assertIn("may differ", self.pane.docx_notice.text())
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(archive.read_bytes(), original)
        self.assertEqual({item.name for item in self.root.iterdir()}, {"record.docx", "archive.zip"})

    def test_cache_uses_content_and_invalidates_changed_input(self):
        data = word_bytes("First cache record")
        with patch.object(docx_renderer.subprocess, "run", wraps=docx_renderer.subprocess.run) as run:
            first = docx_renderer.render_docx(data)
            self.assertEqual(docx_renderer.render_docx(data), first)
            second = docx_renderer.render_docx(word_bytes("Changed cache record"))
            self.assertEqual(run.call_count, 2)
        self.assertIn("Changed cache record", pdf_page_texts(second)[0])

    def test_renderer_preserves_basic_document_features(self):
        rendered = docx_renderer.render_docx(formatted_word_bytes())
        pages = pdf_page_texts(rendered)
        self.assertEqual(len(pages), 2)
        self.assertIn("Table A", pages[0])
        self.assertIn("Table B", pages[0])
        self.assertIn("Page two", pages[1])
        for text in pages:
            self.assertIn("Header smoke", text)
            self.assertIn("Footer smoke", text)
        document = pdfium.PdfDocument(rendered)
        try:
            page = document[0]
            try:
                self.assertTrue(list(page.get_objects(filter=(pdfium_raw.FPDF_PAGEOBJ_IMAGE,))))
            finally:
                page.close()
        finally:
            document.close()

    def test_failure_falls_back_to_text_and_notifies(self):
        path = self.root / "record.docx"
        path.write_bytes(word_bytes("Fallback record"))
        with patch("docx_renderer.render_docx", side_effect=ValueError("conversion failed")):
            self.pane.set_document(path)
            self.wait_loaded()
        self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.text_preview)
        self.assertIn("Fallback record", self.pane.text_preview.toPlainText())
        self.assertIn("showing extracted text", self.pane.docx_notice.text())

    def test_pdf_viewer_failure_falls_back_to_text(self):
        path = self.root / "record.docx"
        path.write_bytes(word_bytes("PDF load fallback"))
        with patch("docx_renderer.render_docx", return_value=b"not a PDF"):
            self.pane.set_document(path)
            self.wait_loaded()
        self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.text_preview)
        self.assertIn("PDF load fallback", self.pane.text_preview.toPlainText())
        self.assertIn("showing extracted text", self.pane.docx_notice.text())

    def test_missing_renderer_starts_and_falls_back_for_contained_documents(self):
        shadow = self.root / "dxpdf.py"
        shadow.write_text("raise ImportError('renderer unavailable')\n", encoding="utf-8")
        environment = dict(os.environ, PYTHONPATH=str(self.root))
        startup = subprocess.run(
            [sys.executable, "-c",
             "import sys; import desktop_app; "
             "assert 'docx_renderer' not in sys.modules; assert 'dxpdf' not in sys.modules"],
            cwd=Path(__file__).parent, env=environment, capture_output=True, text=True,
            timeout=30,
        )
        self.assertEqual(startup.returncode, 0, startup.stderr)
        document = self.root / "record.docx"
        document.write_bytes(word_bytes("Missing renderer fallback"))
        archive = self.root / "container.zip"
        with zipfile.ZipFile(archive, "w") as output:
            output.writestr("record.docx", document.read_bytes())
        with patch.dict(os.environ, {"PYTHONPATH": str(self.root)}):
            for source in (DiskFileSource(document), zip_entries(DiskFileSource(archive))[0]):
                self.pane.set_source(source)
                self.wait_loaded()
                self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.text_preview)
                self.assertIn("Missing renderer fallback", self.pane.text_preview.toPlainText())
                self.assertIn("Advanced Word rendering is unavailable", self.pane.docx_notice.text())

    def test_changed_source_is_rendered_again(self):
        path = self.root / "record.docx"
        path.write_bytes(word_bytes("Before update"))
        self.pane.set_document(path)
        self.wait_loaded()
        before = path.stat()
        path.write_bytes(word_bytes("After update!"))
        self.assertEqual(path.stat().st_size, before.st_size)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000_000))
        for _ in range(1500):
            QTest.qWait(10)
            if self.pane._active_docx_task is None:
                text = self.pane.pdf_document.getAllText(0).text()
                if "After update!" in text:
                    break
        self.assertIn("After update!", self.pane.pdf_document.getAllText(0).text())

    def test_save_notification_recovers_from_temporary_read_lock(self):
        path = self.root / "record.docx"
        path.write_bytes(word_bytes("Before locked save"))
        self.pane.set_document(path)
        self.wait_loaded()
        path.write_bytes(word_bytes("After locked save"))
        read = DiskFileSource.read
        attempts = []

        def read_during_save(source, limit):
            attempts.append(source)
            if len(attempts) == 1:
                raise PermissionError(13, "Permission denied", str(path))
            return read(source, limit)

        self.pane._document_watcher.blockSignals(True)
        self.addCleanup(self.pane._document_watcher.blockSignals, False)
        with patch.object(DiskFileSource, "read", read_during_save):
            self.pane._watch_document(str(path))
            self.wait_loaded()
        self.assertGreater(len(attempts), 1)
        self.assertIn("After locked save", self.pane.pdf_document.getAllText(0).text())

    def test_pdf_load_fallback_uses_already_read_document(self):
        path = self.root / "record.docx"
        path.write_bytes(word_bytes("Fallback snapshot"))
        read = DiskFileSource.read
        attempts = []

        def read_once(source, limit):
            attempts.append(source)
            if len(attempts) > 1:
                raise PermissionError(13, "Permission denied", str(path))
            return read(source, limit)

        with patch.object(DiskFileSource, "read", read_once), \
                patch("docx_renderer.render_docx", return_value=b"not a PDF"):
            self.pane.set_document(path)
            self.wait_loaded()
        self.assertEqual(len(attempts), 1)
        self.assertIn("Fallback snapshot", self.pane.text_preview.toPlainText())

    def test_persistent_read_lock_is_reported_and_later_preview_can_succeed(self):
        path = self.root / "record.docx"
        path.write_bytes(word_bytes("After unlocking"))
        task = DocxRenderTask(DiskFileSource(path))
        results = []
        task.signals.completed.connect(lambda *args: results.append(args))
        with patch.object(DiskFileSource, "read", side_effect=PermissionError(13, "Permission denied")) as read, \
                patch("desktop_app.time.sleep") as sleep:
            task.run()
        self.assertEqual(read.call_count, 10)
        self.assertEqual(sleep.call_count, 9)
        self.assertEqual(len(results), 1)
        self.assertIsNone(results[0][1])
        self.assertIsNone(results[0][2])
        self.assertIn("Permission denied", results[0][-1])
        self.pane.set_document(path)
        self.wait_loaded()
        self.assertIn("After unlocking", self.pane.pdf_document.getAllText(0).text())

    @unittest.skipUnless(sys.platform == "win32", "Requires Windows file sharing semantics")
    def test_disk_handles_are_released_before_rendering_and_replacement(self):
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = (
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        )
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.CloseHandle.restype = wintypes.BOOL
        path = self.root / "record.docx"
        path.write_bytes(word_bytes("Windows original preview"))

        def open_exclusive():
            handle = kernel.CreateFileW(str(path), 0xC0000000, 0, None, 3, 0, None)
            self.assertNotEqual(handle, ctypes.c_void_p(-1).value, ctypes.get_last_error())
            return handle

        def check_exclusive_access():
            handle = open_exclusive()
            self.assertTrue(kernel.CloseHandle(handle))

        render = docx_renderer.render_docx

        def render_after_close(data):
            check_exclusive_access()
            return render(data)

        with patch("docx_renderer.render_docx", side_effect=render_after_close):
            self.pane.set_document(path)
            self.wait_loaded()
            check_exclusive_access()
            path.write_bytes(word_bytes("Windows locked save preview"))
            held = [open_exclusive()]

            def release_save_lock():
                if held:
                    self.assertTrue(kernel.CloseHandle(held.pop()))

            self.addCleanup(release_save_lock)
            with self.assertRaises(PermissionError):
                DiskFileSource(path).read()
            self.pane._document_watcher.blockSignals(True)
            try:
                self.pane._watch_document(str(path))
                QTimer.singleShot(300, release_save_lock)
                self.wait_loaded()
            finally:
                self.pane._document_watcher.blockSignals(False)
            self.assertIn("Windows locked save preview", self.pane.pdf_document.getAllText(0).text())
            old_buffer = self.pane._pdf_buffer
            replacement = self.root / "replacement.docx"
            replacement.write_bytes(word_bytes("Windows replacement preview"))
            os.replace(replacement, path)
            for _ in range(1500):
                QTest.qWait(10)
                if (self.pane._active_docx_task is None
                        and self.pane.pdf_document.pageCount()
                        and "Windows replacement preview" in self.pane.pdf_document.getAllText(0).text()):
                    break
        self.assertIn("Windows replacement preview", self.pane.pdf_document.getAllText(0).text())
        self.assertIsNot(self.pane._pdf_buffer, old_buffer)
        check_exclusive_access()
        self.assertEqual({item.name for item in self.root.iterdir()}, {"record.docx"})

    def test_restored_source_is_rendered_again(self):
        path = self.root / "record.docx"
        path.write_bytes(word_bytes("Before removal"))
        self.pane.set_document(path)
        self.wait_loaded()
        path.unlink()
        for _ in range(100):
            QTest.qWait(20)
            if self.pane._document_stamp is None:
                break
        self.assertIsNone(self.pane._document_stamp)
        path.write_bytes(word_bytes("After restoration"))
        for _ in range(1500):
            QTest.qWait(10)
            if (self.pane._active_docx_task is None
                    and self.pane.pdf_document.pageCount()
                    and "After restoration" in self.pane.pdf_document.getAllText(0).text()):
                break
        self.assertTrue(self.pane.pdf_document.pageCount())
        self.assertIn("After restoration", self.pane.pdf_document.getAllText(0).text())


if __name__ == "__main__":
    unittest.main()
