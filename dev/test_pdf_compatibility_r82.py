"""Focused R8.2.1/R8.2.2 PDF compatibility regressions (synthetic fixtures only)."""

import io
import math
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject, DecodedStreamObject, DictionaryObject, NameObject,
    NumberObject, TextStringObject,
)
from PySide6.QtCore import (
    QByteArray, QBuffer, QCoreApplication, QEvent, QIODevice, QPoint, QPointF,
    QSettings, QTimer,
)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from input_limits import InputLimitError
from pdf_search import _PDFIUM_LOCK, inspect_pdf_structure, search_pdf
from pdf_test_fixtures import pdf_page_texts, text_pdf

app = QApplication.instance() or QApplication([])

import desktop_app as desktop_app_module
import pdf_search as pdf_search_module
from correspondence import CorrespondenceService
from desktop_app import (
    DocumentViewerPane, QPdfDocument, RecordMetadataTask, SearchCandidate,
    SearchTask, SelectablePdfView,
)


def wait_until(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        QTest.qWait(5)
    QApplication.processEvents()
    return bool(predicate())


def snapshot(path):
    return path.read_bytes(), path.stat().st_mtime_ns


def dispose_pane(pane):
    pane.set_document(None)
    pane.pdf_view.setDocument(None)
    pane.close()
    pane.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    QTest.qWait(20)


class LockHolder:
    """Hold the process-wide PDFium lock in a background thread."""

    def __init__(self, hold_seconds=5.0):
        self.entered = threading.Event()
        self.release_event = threading.Event()
        self.hold_seconds = hold_seconds
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        with _PDFIUM_LOCK:
            self.entered.set()
            self.release_event.wait(self.hold_seconds)

    def start(self):
        self.thread.start()
        if not self.entered.wait(2.0):
            self.finish()
            raise AssertionError("Background lock holder did not acquire PDFium lock")

    def finish(self):
        self.release_event.set()
        if self.thread.is_alive():
            self.thread.join(3.0)


def encrypted_pdf(data, password="secret"):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    writer.encrypt(password, algorithm="AES-256")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def acroform_pdf(*pages):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(text_pdf(*pages))))
    page = writer.pages[0]
    field = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"),
        NameObject("/Subtype"): NameObject("/Widget"),
        NameObject("/FT"): NameObject("/Tx"),
        NameObject("/T"): TextStringObject("Field"),
        NameObject("/V"): TextStringObject("Value"),
        NameObject("/Rect"): ArrayObject([
            NumberObject(0), NumberObject(0), NumberObject(20), NumberObject(20)]),
        NameObject("/P"): page.indirect_reference,
    })
    field_ref = writer._add_object(field)
    writer._root_object[NameObject("/AcroForm")] = writer._add_object(
        DictionaryObject({NameObject("/Fields"): ArrayObject([field_ref])})
    )
    page[NameObject("/Annots")] = ArrayObject([field_ref])
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def blank_pdf():
    buffer = io.BytesIO()
    with pdfium.PdfDocument.new() as document:
        page = document.new_page(595, 842)
        page.close()
        document.save(buffer)
    return buffer.getvalue()


def layout_pdf(items, *, width=595, height=842):
    """Build a PDF with independently positioned lines: (text, x, top, size, angle)."""
    buffer = io.BytesIO()
    with pdfium.PdfDocument.new() as document:
        page = document.new_page(width, height)
        try:
            for text, x, top, size, angle in items:
                obj = pdfium_raw.FPDFPageObj_NewTextObj(
                    document.raw, b"Helvetica", size
                )
                if not obj:
                    raise RuntimeError("Unable to create fixture text object")
                encoded = text.encode("utf-16-le") + b"\0\0"
                raw = (pdfium_raw.c_ushort * (len(text) + 1)).from_buffer_copy(encoded)
                if not pdfium_raw.FPDFText_SetText(obj, raw):
                    pdfium_raw.FPDFPageObj_Destroy(obj)
                    raise RuntimeError("Unable to set fixture text")
                radians = math.radians(angle)
                cos, sin = math.cos(radians), math.sin(radians)
                pdfium_raw.FPDFPageObj_Transform(
                    obj, cos, sin, -sin, cos, x, height - top
                )
                if not pdfium_raw.FPDFPage_InsertObject(page.raw, obj):
                    pdfium_raw.FPDFPageObj_Destroy(obj)
                    raise RuntimeError("Unable to insert fixture text")
            if not pdfium_raw.FPDFPage_GenerateContent(page.raw):
                raise RuntimeError("Unable to generate fixture page")
        finally:
            page.close()
        document.save(buffer)
    return buffer.getvalue()


def rotate_pdf(data, angle=90):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    for page in writer.pages:
        page[NameObject("/Rotate")] = NumberObject(angle)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def embedded_font_pdf(text="Embedded font needle"):
    font_path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"
    if not font_path.is_file():
        raise unittest.SkipTest("Arial is not available for an embedded-font fixture")
    font_data = font_path.read_bytes()
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    stream = DecodedStreamObject()
    stream.set_data(font_data)
    stream[NameObject("/Length1")] = NumberObject(len(font_data))
    descriptor = DictionaryObject({
        NameObject("/Type"): NameObject("/FontDescriptor"),
        NameObject("/FontName"): NameObject("/Arial"),
        NameObject("/Flags"): NumberObject(32),
        NameObject("/FontBBox"): ArrayObject([
            NumberObject(-665), NumberObject(-325), NumberObject(2000), NumberObject(1006)]),
        NameObject("/ItalicAngle"): NumberObject(0),
        NameObject("/Ascent"): NumberObject(905),
        NameObject("/Descent"): NumberObject(-212),
        NameObject("/CapHeight"): NumberObject(716),
        NameObject("/StemV"): NumberObject(80),
        NameObject("/FontFile2"): writer._add_object(stream),
    })
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/TrueType"),
        NameObject("/BaseFont"): NameObject("/Arial"),
        NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        NameObject("/FirstChar"): NumberObject(32),
        NameObject("/LastChar"): NumberObject(126),
        NameObject("/Widths"): ArrayObject([NumberObject(600) for _ in range(95)]),
        NameObject("/FontDescriptor"): writer._add_object(descriptor),
    })
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})
    })
    content = DecodedStreamObject()
    content.set_data(
        ("BT /F1 12 Tf 72 720 Td ({}) Tj ET".format(text)).encode("ascii")
    )
    page[NameObject("/Contents")] = writer._add_object(content)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def mixed_visibility_pdf():
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})
    })
    content = DecodedStreamObject()
    content.set_data(
        b"BT /F1 18 Tf 72 700 Td (Visible heading) Tj ET\n"
        b"BT 3 Tr /F1 12 Tf 72 620 Td (Invisible text layer needle) Tj ET"
    )
    page[NameObject("/Contents")] = writer._add_object(content)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


class PdfPreviewCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.settings = QSettings(
            str(self.root / "settings.ini"), QSettings.Format.IniFormat
        )
        self.pdf = self.root / "valid.pdf"
        self.pdf.write_bytes(text_pdf("Preview page one", "Preview page two"))
        self.pane = DocumentViewerPane(settings=self.settings)
        self.addCleanup(self.close_pane, self.pane)

    def close_pane(self, pane):
        dispose_pane(pane)

    def assert_pdf_ready(self, pane, path, pages=2):
        pane.set_document(path)
        self.assertTrue(
            wait_until(
                lambda: pane.document_path == path
                and pane.pdf_document.status() == QPdfDocument.Status.Ready
                and pane.viewer_stack.currentWidget() is pane.pdf_view,
                timeout=4.0,
            ),
            "PDF preview did not become ready: {}".format(pane.message_label.text()),
        )
        self.assertEqual(pane.pdf_document.pageCount(), pages)

    def test_valid_pdf_loads_when_lock_available_and_source_is_unchanged(self):
        before = snapshot(self.pdf)
        self.assert_pdf_ready(self.pane, self.pdf)
        self.assertEqual(snapshot(self.pdf), before)

    def test_preview_waits_for_metadata_task_holding_pdfium_lock(self):
        entered = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        original = CorrespondenceService._read_source_event

        def slow_metadata(path, *, metadata_only=False):
            with _PDFIUM_LOCK:
                entered.set()
                release.wait(5.0)
            return original(path, metadata_only=metadata_only)

        task = RecordMetadataTask(self.pdf, self.root, (1, 1))
        metadata_errors = []
        task.signals.completed.connect(
            lambda _task, _event, error: metadata_errors.append(error)
        )
        before = snapshot(self.pdf)
        with patch.object(
            CorrespondenceService, "_read_source_event",
            new=staticmethod(slow_metadata),
        ):
            thread = threading.Thread(target=task.run, daemon=True)
            thread.start()
            self.assertTrue(entered.wait(2.0))
            self.pane.set_document(self.pdf)
            QApplication.processEvents()
            self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.message_page)
            self.assertIn("Waiting for another PDF task", self.pane.message_label.text())
            self.assertNotIn("Unable to determine", self.pane.message_label.text())
            release.set()
            thread.join(5.0)
            self.assertFalse(thread.is_alive())
            self.assertTrue(
                wait_until(
                    lambda: self.pane.pdf_document.status() == QPdfDocument.Status.Ready
                    and self.pane.viewer_stack.currentWidget() is self.pane.pdf_view,
                    timeout=4.0,
                )
            )
            self.assertTrue(wait_until(lambda: len(metadata_errors) == 1))
        self.assertEqual(self.pane.pdf_document.pageCount(), 2)
        self.assertEqual(metadata_errors, [""])
        self.assertEqual(snapshot(self.pdf), before)

    def test_cached_and_uncached_metadata_preview_paths(self):
        before = snapshot(self.pdf)
        self.assert_pdf_ready(self.pane, self.pdf)
        self.pane.set_document(None)
        holder = LockHolder()
        self.addCleanup(holder.finish)
        holder.start()
        self.pane.set_document(self.pdf)
        self.assertIn("Waiting for another PDF task", self.pane.message_label.text())
        holder.finish()
        self.assertTrue(
            wait_until(
                lambda: self.pane.pdf_document.status() == QPdfDocument.Status.Ready,
                timeout=4.0,
            )
        )
        self.assertEqual(snapshot(self.pdf), before)

    def test_repeated_rapid_pdf_selection_cancels_stale_retry(self):
        first = self.root / "first.pdf"
        second = self.root / "second.pdf"
        first.write_bytes(text_pdf("First document"))
        second.write_bytes(text_pdf("Second one", "Second two", "Second three"))
        before = snapshot(first), snapshot(second)
        holder = LockHolder()
        self.addCleanup(holder.finish)
        holder.start()
        self.pane.set_document(first)
        QApplication.processEvents()
        self.pane.set_document(second)
        QApplication.processEvents()
        self.assertIs(self.pane.document_path, second)
        holder.finish()
        self.assertTrue(
            wait_until(
                lambda: self.pane.pdf_document.status() == QPdfDocument.Status.Ready,
                timeout=4.0,
            )
        )
        QTest.qWait(150)
        self.assertEqual(self.pane.document_path, second)
        self.assertEqual(self.pane.pdf_document.pageCount(), 3)
        self.assertEqual((snapshot(first), snapshot(second)), before)

    def test_multiple_background_pdf_tasks_do_not_block_preview(self):
        app_pdfs = []
        for index in range(3):
            path = self.root / "task-{}.pdf".format(index)
            path.write_bytes(text_pdf("Background PDF {}".format(index)))
            app_pdfs.append(path)
        before = [snapshot(path) for path in app_pdfs]
        barrier = threading.Barrier(2)
        original = CorrespondenceService._read_source_event

        def delayed_metadata(path, *, metadata_only=False):
            barrier.wait(3.0)
            with _PDFIUM_LOCK:
                time.sleep(0.12)
            return original(path, metadata_only=metadata_only)

        tasks = [
            RecordMetadataTask(app_pdfs[0], self.root, (1, 1)),
            RecordMetadataTask(app_pdfs[1], self.root, (1, 2)),
        ]
        metadata_errors = []
        for task in tasks:
            task.signals.completed.connect(
                lambda _task, _event, error: metadata_errors.append(error)
            )
        with patch.object(
            CorrespondenceService, "_read_source_event",
            new=staticmethod(delayed_metadata),
        ):
            threads = [threading.Thread(target=task.run, daemon=True) for task in tasks]
            for thread in threads:
                thread.start()
            self.assertTrue(wait_until(lambda: _PDFIUM_LOCK.locked(), timeout=2.0))
            self.pane.set_document(app_pdfs[2])
            QApplication.processEvents()
            self.assertIn("Waiting for another PDF task", self.pane.message_label.text())
            for thread in threads:
                thread.join(5.0)
                self.assertFalse(thread.is_alive())
            self.assertTrue(
                wait_until(
                    lambda: self.pane.pdf_document.status() == QPdfDocument.Status.Ready,
                    timeout=4.0,
                )
            )
            self.assertTrue(wait_until(lambda: len(metadata_errors) == 2))
        self.assertEqual(metadata_errors, ["", ""])
        self.assertEqual([snapshot(path) for path in app_pdfs], before)

    def test_busy_retry_is_bounded_and_reports_busy_not_invalid(self):
        holder = LockHolder()
        self.addCleanup(holder.finish)
        holder.start()
        before = snapshot(self.pdf)
        with patch.object(DocumentViewerPane, "PDF_PREVIEW_BUSY_TIMEOUT_SECONDS", 0.15), \
                patch.object(DocumentViewerPane, "PDF_PREVIEW_BUSY_RETRY_MS", 20):
            started = time.monotonic()
            self.pane.set_document(self.pdf)
            self.assertTrue(
                wait_until(
                    lambda: "temporarily unavailable" in self.pane.message_label.text(),
                    timeout=1.5,
                ),
                self.pane.message_label.text(),
            )
            elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 0.1)
        self.assertLess(elapsed, 1.5)
        self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.message_page)
        text = self.pane.message_label.text()
        self.assertIn("PDF inspection is temporarily unavailable", text)
        self.assertNotIn("Unable to determine", text)
        self.assertNotIn("damaged", text)
        self.assertNotIn("unsupported", text.lower())
        self.assertEqual(snapshot(self.pdf), before)
        holder.finish()
        self.assert_pdf_ready(self.pane, self.pdf)

    def test_viewer_remains_responsive_while_waiting_for_lock(self):
        holder = LockHolder()
        self.addCleanup(holder.finish)
        holder.start()
        self.pane.set_document(self.pdf)
        self.assertIn("Waiting for another PDF task", self.pane.message_label.text())
        responsive = []
        QTimer.singleShot(10, lambda: responsive.append(True))
        self.assertTrue(wait_until(lambda: bool(responsive), timeout=0.5))
        self.assertNotEqual(self.pane.pdf_document.status(), QPdfDocument.Status.Ready)
        holder.finish()
        self.assertTrue(
            wait_until(
                lambda: self.pane.pdf_document.status() == QPdfDocument.Status.Ready,
                timeout=4.0,
            )
        )

    def test_contained_pdf_preview_waits_for_metadata_task_holding_lock(self):
        payload = text_pdf("Contained page one", "Contained page two")
        holder = LockHolder()
        self.addCleanup(holder.finish)
        holder.start()
        self.pane.set_document(None)
        self.pane._start_contained_pdf_preview(
            payload, self.pane._contained_pdf_retry_token
        )
        QApplication.processEvents()
        self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.message_page)
        self.assertIn("Waiting for another PDF task", self.pane.message_label.text())
        holder.finish()
        self.assertTrue(wait_until(
            lambda: self.pane.pdf_document.status() == QPdfDocument.Status.Ready,
            timeout=4.0,
        ))
        self.assertEqual(self.pane.pdf_document.pageCount(), 2)

    def test_corrupted_pdf_classified_without_unsupported_claim(self):
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a valid pdf")
        before = snapshot(corrupt)
        self.pane.set_document(corrupt)
        QApplication.processEvents()
        text = self.pane.message_label.text()
        self.assertIn("structure is invalid or damaged", text)
        self.assertNotIn("Unable to determine", text)
        self.assertNotIn("unsupported", text.lower())
        self.assertEqual(snapshot(corrupt), before)

    def test_password_protected_pdf_classified(self):
        encrypted = self.root / "encrypted.pdf"
        encrypted.write_bytes(encrypted_pdf(text_pdf("Protected preview"), "secret"))
        before = snapshot(encrypted)
        self.pane.set_document(encrypted)
        QApplication.processEvents()
        text = self.pane.message_label.text()
        self.assertIn("password-protected and cannot be previewed without a password", text)
        self.assertNotIn("Unable to determine", text)
        self.assertEqual(snapshot(encrypted), before)

    def test_missing_pdf_classified(self):
        missing = self.root / "missing.pdf"
        self.pane.set_document(missing)
        QApplication.processEvents()
        text = self.pane.message_label.text()
        self.assertTrue(text)
        self.assertNotIn("Unable to determine", text)
        self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.message_page)

    def test_existing_page_count_and_file_size_limits_preserved(self):
        before = snapshot(self.pdf)
        with patch.object(pdf_search_module, "MAX_PDF_PAGES", 1):
            self.pane.set_document(self.pdf)
            QApplication.processEvents()
            text = self.pane.message_label.text()
        self.assertIn("maximum supported page count of 10,000 pages", text)
        self.assertNotIn("Unable to determine", text)
        self.assertEqual(snapshot(self.pdf), before)
        with patch.object(
            desktop_app_module, "checked_file",
            side_effect=InputLimitError("File exceeds the safe processing size limit."),
        ):
            self.pane.set_document(self.pdf)
            QApplication.processEvents()
            text = self.pane.message_label.text()
        self.assertIn("maximum supported file size of 512 MiB", text)
        self.assertNotIn("Unable to determine", text)
        self.assertEqual(snapshot(self.pdf), before)


class PdfSearchCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def candidate(self, path, title=None, metadata="", metadata_only=False):
        return SearchCandidate(
            "Example Application", self.root, "0000", "Sequence 0000",
            title or path.stem, path, metadata_text=metadata,
            metadata_only=metadata_only,
        )

    def run_search(self, query, candidates, cache=None, mode="Application"):
        hits = []
        cache_updates = {}
        errors = []
        task = SearchTask(
            1, mode, query, list(candidates), cache if cache is not None else {},
            pdf_backend="pdfium",
        )
        task.signals.completed.connect(
            lambda generation, search_mode, result_hits, updates, found_errors: (
                hits.extend(result_hits),
                cache_updates.update(updates),
                errors.extend(found_errors),
            )
        )
        task.run()
        return hits, cache_updates, errors

    def test_searchable_multipage_pdf_matches_and_locations(self):
        path = self.root / "multi.pdf"
        path.write_bytes(text_pdf("alpha needle omega", "second needle here"))
        before = snapshot(path)
        result = search_pdf(path, "needle")
        self.assertFalse(result.extracted_form)
        self.assertEqual([(page.page_number, len(page.match_locations))
                          for page in result.pages], [(1, 1), (2, 1)])
        hits, _cache, errors = self.run_search("needle", [self.candidate(path)])
        self.assertEqual(errors, [])
        self.assertEqual([(hit.document_path, hit.page_number) for hit in hits],
                         [(path, 1), (path, 2)])
        for hit in hits:
            self.assertEqual(hit.match_source, "content")
            self.assertIn("needle", hit.snippet.casefold())
            self.assertIsNotNone(hit.location)
            self.assertTrue(0 <= hit.location[0] <= 595)
            self.assertTrue(0 <= hit.location[1] <= 842)
        self.assertEqual(snapshot(path), before)

    def test_acroform_pdf_searchable_with_other_documents(self):
        plain = self.root / "plain.pdf"
        plain.write_bytes(text_pdf("Plain searchable needle"))
        acro = self.root / "acro.pdf"
        acro.write_bytes(acroform_pdf("AcroForm needle page one", "AcroForm needle page two"))
        other = self.root / "other.pdf"
        other.write_bytes(text_pdf("No matching term here"))
        self.assertEqual(inspect_pdf_structure(acro).form_type.value, "acro_form")
        before = snapshot(acro)
        hits, _cache, errors = self.run_search(
            "needle", [self.candidate(plain), self.candidate(acro), self.candidate(other)]
        )
        self.assertEqual(errors, [])
        by_path = {}
        for hit in hits:
            by_path.setdefault(hit.document_path, []).append(hit)
        self.assertEqual(set(by_path), {plain, acro})
        self.assertEqual([hit.page_number for hit in by_path[plain]], [1])
        self.assertEqual([hit.page_number for hit in by_path[acro]], [1, 2])
        self.assertTrue(all(hit.match_source == "content" for hit in hits))
        self.assertTrue(all(hit.location is not None for hit in by_path[acro]))
        self.assertEqual(snapshot(acro), before)

    def test_no_match_and_image_only_pdf_are_not_unsearchable(self):
        no_match = self.root / "nomatch.pdf"
        no_match.write_bytes(text_pdf("alpha beta gamma"))
        image_only = self.root / "image-only.pdf"
        image_only.write_bytes(blank_pdf())
        result = search_pdf(image_only, "needle")
        self.assertTrue(result.pages)
        self.assertTrue(all(not page.match_locations for page in result.pages))
        hits, _cache, errors = self.run_search(
            "needle", [self.candidate(no_match), self.candidate(image_only)]
        )
        self.assertEqual(hits, [])
        self.assertEqual(errors, [])

    def test_corrupt_encrypted_and_missing_pdfs_remain_visible_errors(self):
        valid = self.root / "valid-no-match.pdf"
        valid.write_bytes(text_pdf("alpha beta gamma"))
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        encrypted = self.root / "encrypted.pdf"
        encrypted.write_bytes(encrypted_pdf(text_pdf("Secret needle"), "secret"))
        missing = self.root / "missing.pdf"
        hits, _cache, errors = self.run_search(
            "needle",
            [self.candidate(valid), self.candidate(corrupt),
             self.candidate(encrypted), self.candidate(missing)],
        )
        self.assertEqual(hits, [])
        error_paths = [Path(path) for path, _message in errors]
        self.assertEqual(len(errors), 3)
        self.assertEqual(set(error_paths), {corrupt, encrypted, missing})
        self.assertNotIn(valid, error_paths)
        self.assertTrue(all(message for _path, message in errors))

    def test_search_waits_for_temporary_pdfium_lock(self):
        path = self.root / "contended.pdf"
        path.write_bytes(acroform_pdf("AcroForm needle under contention"))
        holder = LockHolder()
        self.addCleanup(holder.finish)
        holder.start()
        result = {}
        errors = []

        def search_worker():
            try:
                hits, _cache, found_errors = self.run_search(
                    "needle", [self.candidate(path)]
                )
                result["hits"] = hits
                errors.extend(found_errors)
            except BaseException as error:
                result["exception"] = error

        thread = threading.Thread(target=search_worker, daemon=True)
        thread.start()
        QTest.qWait(150)
        self.assertTrue(thread.is_alive())
        self.assertNotIn("exception", result)
        holder.finish()
        thread.join(5.0)
        self.assertFalse(thread.is_alive())
        self.assertNotIn("exception", result)
        self.assertEqual(errors, [])
        self.assertEqual([(hit.page_number, hit.match_source) for hit in result["hits"]],
                         [(1, "content")])

    def test_search_while_metadata_extraction_holds_lock(self):
        path = self.root / "metadata-contention.pdf"
        path.write_bytes(text_pdf("Needle while metadata extracts"))
        entered = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        original = CorrespondenceService._read_source_event

        def slow_metadata(source, *, metadata_only=False):
            with _PDFIUM_LOCK:
                entered.set()
                release.wait(5.0)
            return original(source, metadata_only=metadata_only)

        metadata_errors = []
        with patch.object(
            CorrespondenceService, "_read_source_event",
            new=staticmethod(slow_metadata),
        ):
            metadata_thread = threading.Thread(
                target=lambda: (CorrespondenceService._read_source_event(
                    path, metadata_only=True)), daemon=True
            )
            metadata_thread.start()
            self.assertTrue(entered.wait(2.0))
            result = {}

            def search_worker():
                hits, _cache, found_errors = self.run_search(
                    "needle", [self.candidate(path)]
                )
                result["hits"] = hits
                result["errors"] = found_errors

            search_thread = threading.Thread(target=search_worker, daemon=True)
            search_thread.start()
            QTest.qWait(120)
            self.assertTrue(search_thread.is_alive())
            release.set()
            metadata_thread.join(5.0)
            search_thread.join(5.0)
            self.assertFalse(metadata_thread.is_alive())
            self.assertFalse(search_thread.is_alive())
        self.assertEqual(result["errors"], [])
        self.assertEqual([hit.page_number for hit in result["hits"]], [1])
        self.assertTrue(metadata_errors == [])

    def test_search_while_another_pdf_is_opening(self):
        opening = self.root / "opening.pdf"
        opening.write_bytes(text_pdf("Opening PDF", "Second opening page"))
        searched = self.root / "searched.pdf"
        searched.write_bytes(acroform_pdf("Needle while another PDF opens"))
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        pane = DocumentViewerPane(settings=settings)
        holder = LockHolder()
        self.addCleanup(holder.finish)
        self.addCleanup(dispose_pane, pane)
        holder.start()
        pane.set_document(opening)
        QApplication.processEvents()
        self.assertIn("Waiting for another PDF task", pane.message_label.text())
        result = {}
        thread = threading.Thread(
            target=lambda: result.update(zip(
                ("hits", "cache", "errors"),
                self.run_search("needle", [self.candidate(searched)]),
            )),
            daemon=True,
        )
        thread.start()
        QTest.qWait(100)
        holder.finish()
        thread.join(5.0)
        self.assertTrue(wait_until(
            lambda: pane.pdf_document.status() == QPdfDocument.Status.Ready, timeout=4.0
        ))
        self.assertEqual(result["errors"], [])
        self.assertEqual([(hit.page_number, hit.match_source)
                          for hit in result["hits"]], [(1, "content")])
        self.assertEqual(pane.pdf_document.pageCount(), 2)

    def test_metadata_and_content_search_overlap(self):
        no_content_match = self.root / "metadata.pdf"
        no_content_match.write_bytes(text_pdf("No content term here"))
        content_and_metadata = self.root / "both.pdf"
        content_and_metadata.write_bytes(text_pdf("Needle content"))
        acro_metadata = self.root / "acro-metadata.pdf"
        acro_metadata.write_bytes(acroform_pdf("Unrelated body"))
        hits, _cache, errors = self.run_search("needle", [
            self.candidate(no_content_match, metadata="needle metadata"),
            self.candidate(content_and_metadata, metadata="needle metadata too"),
            self.candidate(acro_metadata, metadata="needle metadata", metadata_only=True),
        ])
        self.assertEqual(errors, [])
        sources = [(hit.document_path, hit.page_number, hit.match_source) for hit in hits]
        self.assertIn((no_content_match, 0, "metadata"), sources)
        self.assertIn((acro_metadata, 0, "metadata"), sources)
        self.assertEqual(
            [item for item in sources if item[0] == content_and_metadata],
            [(content_and_metadata, 1, "content")],
        )

    def test_repeated_searches_and_index_refresh(self):
        acro = self.root / "acro.pdf"
        acro.write_bytes(acroform_pdf("AcroForm needle one", "AcroForm needle two"))
        plain = self.root / "plain.pdf"
        plain.write_bytes(text_pdf("Plain needle here"))
        cache = {}
        hits, updates, errors = self.run_search(
            "", [self.candidate(acro), self.candidate(plain)], cache
        )
        self.assertEqual((hits, errors), ([], []))
        self.assertEqual(len(updates), 2)
        self.assertTrue(any("needle" in " ".join(pages).casefold()
                            for pages in updates.values()))
        cache.update(updates)
        first_hits, updates, errors = self.run_search(
            "needle", [self.candidate(acro), self.candidate(plain)], cache
        )
        self.assertEqual(errors, [])
        self.assertEqual(len(first_hits), 3)
        self.assertEqual(len(updates), 2)
        cache.update(updates)
        repeated_hits, _updates, errors = self.run_search(
            "needle", [self.candidate(acro), self.candidate(plain)], cache
        )
        self.assertEqual(errors, [])
        self.assertEqual(
            [(hit.document_path, hit.page_number) for hit in repeated_hits],
            [(hit.document_path, hit.page_number) for hit in first_hits],
        )
        no_match_hits, _updates, errors = self.run_search(
            "absent", [self.candidate(acro), self.candidate(plain)], cache
        )
        self.assertEqual((no_match_hits, errors), ([], []))
        refreshed_hits, _updates, errors = self.run_search(
            "needle", [self.candidate(acro), self.candidate(plain)], {}
        )
        self.assertEqual(errors, [])
        self.assertEqual(
            [(hit.document_path, hit.page_number) for hit in refreshed_hits],
            [(hit.document_path, hit.page_number) for hit in first_hits],
        )

    def test_search_result_navigation_and_unsearchable_count(self):
        acro = self.root / "acro.pdf"
        acro.write_bytes(acroform_pdf("Page one needle", "Page two needle"))
        clean = self.root / "clean.pdf"
        clean.write_bytes(text_pdf("No matching words"))
        blank = self.root / "blank.pdf"
        blank.write_bytes(blank_pdf())
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        before = snapshot(acro)
        hits, _cache, errors = self.run_search(
            "needle", [self.candidate(acro), self.candidate(clean), self.candidate(blank),
                       self.candidate(corrupt)],
        )
        self.assertEqual(len(errors), 1)
        self.assertEqual(Path(errors[0][0]), corrupt)
        self.assertEqual(len(hits), 2)
        self.assertEqual([hit.page_number for hit in hits], [1, 2])
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        pane = DocumentViewerPane(settings=settings)
        self.addCleanup(dispose_pane, pane)
        pane.set_document(hits[1].document_path)
        self.assertTrue(wait_until(
            lambda: pane.pdf_document.status() == QPdfDocument.Status.Ready, timeout=4.0
        ))
        pane.pdf_view.pageNavigator().jump(hits[1].page_number - 1, QPointF(), 0)
        QTest.qWait(20)
        self.assertEqual(pane.pdf_view.pageNavigator().currentPage(), 1)
        self.assertEqual(snapshot(acro), before)


class PdfSelectionCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def make_view(self, path):
        document = QPdfDocument()
        document.load(str(path))
        self.assertTrue(wait_until(
            lambda: document.status() == QPdfDocument.Status.Ready, timeout=3.0
        ), document.error())
        view = SelectablePdfView()
        view.resize(1000, 1200)
        view.setDocument(document)
        view.show()
        QApplication.processEvents()
        view.setZoomFactor(1.0)
        QApplication.processEvents()

        def cleanup():
            view.setDocument(None)
            view.clear_document_text()
            view.close()
            view.deleteLater()
            document.close()
            document.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            QApplication.processEvents()
            QTest.qWait(20)

        self.addCleanup(cleanup)
        return document, view

    @staticmethod
    def viewport_point(view, page, point):
        rect = view._page_rectangles()[page]
        size = view.document().pagePointSize(page)
        return QPoint(
            round(rect.left() + point.x() * rect.width() / size.width()),
            round(rect.top() + point.y() * rect.height() / size.height()),
        )

    def select_points(self, view, page, start, end):
        view.clear_text_selection()
        anchored = view.pdf_position(self.viewport_point(view, page, start), nearest=True)
        self.assertIsNotNone(anchored)
        view._selection_anchor = anchored
        view._update_selection(self.viewport_point(view, page, end))
        QApplication.processEvents()
        return [
            (selected_page, selection.text(), [
                polygon.boundingRect() for polygon in selection.bounds()
            ])
            for selected_page, selection in view._selection
        ]

    @staticmethod
    def line_bounds(document, page=0):
        return [polygon.boundingRect() for polygon in document.getAllText(page).bounds()]

    def test_ordinary_text_forward_backward_multiline_and_zoom(self):
        path = self.root / "text.pdf"
        path.write_bytes(text_pdf(
            "First line alpha beta gamma\nSecond line one two three\nThird line four five six"
        ))
        before = snapshot(path)
        document, view = self.make_view(path)
        lines = self.line_bounds(document)
        self.assertEqual(len(lines), 3)
        first, second, third = lines
        forward = self.select_points(
            view, 0,
            QPointF(first.left() + 2, first.center().y()),
            QPointF(first.right() - 2, first.center().y()),
        )
        backward = self.select_points(
            view, 0,
            QPointF(first.right() - 2, first.center().y()),
            QPointF(first.left() + 2, first.center().y()),
        )
        self.assertEqual(forward[0][0], 0)
        self.assertEqual(forward[0][1].strip(), "First line alpha beta gamma")
        self.assertEqual(backward[0][1], forward[0][1])
        self.assertEqual(len(forward[0][2]), 1)
        self.assertLessEqual(forward[0][2][0].width(), first.width() + 2)
        self.assertLessEqual(forward[0][2][0].height(), first.height() + 2)
        multiline = self.select_points(
            view, 0,
            QPointF(first.left() + 2, first.center().y()),
            QPointF(third.right() - 2, third.center().y()),
        )
        self.assertEqual(multiline[0][0], 0)
        selected = multiline[0][1]
        self.assertTrue(selected.startswith("First line"))
        self.assertTrue(selected.endswith("five six"))
        self.assertEqual(len(multiline[0][2]), 3)
        for rect, line in zip(multiline[0][2], (first, second, third)):
            self.assertLessEqual(rect.width(), line.width() + 2)
            self.assertLessEqual(rect.height(), line.height() + 2)
        for zoom in (0.75, 1.5, 1.0):
            view.setZoomFactor(zoom)
            QApplication.processEvents()
            zoomed = self.select_points(
                view, 0,
                QPointF(first.left() + 2, first.center().y()),
                QPointF(first.right() - 2, first.center().y()),
            )
            self.assertEqual(zoomed[0][1].strip(), "First line alpha beta gamma")
            self.assertEqual(len(zoomed[0][2]), 1)
            self.assertLessEqual(zoomed[0][2][0].width(), first.width() + 2)
            self.assertLessEqual(zoomed[0][2][0].height(), first.height() + 2)
        self.assertEqual(snapshot(path), before)

    def test_selection_end_beyond_short_line_does_not_jump_to_next_line(self):
        path = self.root / "short-line.pdf"
        path.write_bytes(text_pdf(
            "Alpha\nBeta gamma delta epsilon zeta eta theta iota kappa lambda"
        ))
        before = snapshot(path)
        document, view = self.make_view(path)
        lines = self.line_bounds(document)
        short, long_line = lines[0], lines[1]
        self.assertLess(short.width(), long_line.width())
        selections = self.select_points(
            view, 0,
            QPointF(short.left() + 1, short.center().y()),
            QPointF(short.right() + 20, short.center().y()),
        )
        self.assertTrue(selections)
        text = selections[0][1].strip()
        self.assertTrue(text.startswith("Alpha"))
        self.assertNotIn("Beta", text)
        self.assertEqual(len(selections[0][2]), 1)
        rect = selections[0][2][0]
        self.assertLessEqual(rect.top(), short.bottom() + 1)
        self.assertGreaterEqual(rect.bottom(), short.top() - 1)
        self.assertLessEqual(rect.width(), short.width() + 2)
        self.assertEqual(snapshot(path), before)

    def test_email_layout_columns_font_sizes_and_unusual_positions(self):
        path = self.root / "email-layout.pdf"
        path.write_bytes(layout_pdf([
            ("From: sender@example.test", 72, 60, 10, 0),
            ("To: reviewer@example.test", 72, 74, 10, 0),
            ("Subject: Example exported email", 72, 88, 10, 0),
            ("Date: 2024 Feb 01", 72, 102, 10, 0),
            ("Field", 72, 140, 10, 0),
            ("Value", 300, 140, 10, 0),
            ("Application", 72, 154, 10, 0),
            ("IND 123456", 300, 154, 10, 0),
            ("Note", 72, 168, 10, 0),
            ("Review copy only", 300, 168, 10, 0),
            ("Large text", 72, 230, 24, 0),
            ("Small text", 72, 275, 8, 0),
            ("Rotated label", 450, 160, 10, 90),
        ]))
        before = snapshot(path)
        document, view = self.make_view(path)
        lines = self.line_bounds(document)
        self.assertGreaterEqual(len(lines), 10)
        header = lines[0]
        selected = self.select_points(
            view, 0,
            QPointF(header.left() + 1, header.center().y()),
            QPointF(header.right() - 1, header.center().y()),
        )
        self.assertEqual(selected[0][1].strip(), "From: sender@example.test")
        self.assertLessEqual(selected[0][2][0].width(), header.width() + 2)
        field = next(rect for rect in lines if 126 <= rect.top() <= 140 and rect.left() < 100)
        value = next(rect for rect in lines if 126 <= rect.top() <= 140 and rect.left() > 250)
        columns = self.select_points(
            view, 0,
            QPointF(field.left() + 1, field.center().y()),
            QPointF(value.right() - 1, value.center().y()),
        )
        self.assertEqual(len(columns), 1)
        for rect in columns[0][2]:
            self.assertLessEqual(rect.height(), field.height() + 2)
            self.assertLess(rect.width(), field.width() + value.width() + 20)
        large = next(rect for rect in lines if 205 <= rect.top() <= 230 and rect.left() < 100)
        small = next(rect for rect in lines if 260 <= rect.top() <= 280 and rect.left() < 100)
        for line in (large, small):
            sel = self.select_points(
                view, 0,
                QPointF(line.left() + 1, line.center().y()),
                QPointF(line.right() - 1, line.center().y()),
            )
            self.assertTrue(sel[0][1].strip())
            self.assertLessEqual(sel[0][2][0].height(), line.height() + 2)
        self.assertGreater(large.height(), small.height() * 1.5)
        rotated = next(rect for rect in lines if rect.height() > rect.width() * 2)
        self.assertGreater(rotated.height(), rotated.width())
        rotated_sel = self.select_points(
            view, 0,
            QPointF(rotated.center().x(), rotated.top() + 2),
            QPointF(rotated.center().x(), rotated.bottom() - 2),
        )
        self.assertTrue(rotated_sel)
        self.assertTrue(rotated_sel[0][1].strip())
        self.assertEqual(snapshot(path), before)

    def test_rotated_page_and_embedded_font_selection(self):
        rotated_path = self.root / "rotated.pdf"
        rotated_path.write_bytes(rotate_pdf(
            text_pdf("Rotated page first line\nRotated page second line"), 90
        ))
        before = snapshot(rotated_path)
        document, view = self.make_view(rotated_path)
        page_size = document.pagePointSize(0)
        self.assertAlmostEqual(page_size.width(), 842, delta=1)
        self.assertAlmostEqual(page_size.height(), 595, delta=1)
        lines = self.line_bounds(document)
        self.assertTrue(lines)
        selected = self.select_points(
            view, 0,
            QPointF(lines[0].left() + 1, lines[0].center().y()),
            QPointF(lines[0].right() - 1, lines[0].center().y()),
        )
        self.assertTrue(selected[0][1].strip())
        self.assertLessEqual(selected[0][2][0].width(), lines[0].width() + 2)
        self.assertLessEqual(selected[0][2][0].height(), lines[0].height() + 2)
        self.assertEqual(snapshot(rotated_path), before)

        embedded_path = self.root / "embedded.pdf"
        embedded_path.write_bytes(embedded_font_pdf("Embedded font needle"))
        before_embedded = snapshot(embedded_path)
        embedded_doc, embedded_view = self.make_view(embedded_path)
        all_text = embedded_doc.getAllText(0)
        self.assertIn("Embedded font needle", all_text.text())
        rect = all_text.bounds()[0].boundingRect()
        selected = self.select_points(
            embedded_view, 0,
            QPointF(rect.left() + rect.width() * 0.2, rect.center().y()),
            QPointF(rect.left() + rect.width() * 0.7, rect.center().y()),
        )
        self.assertTrue(selected[0][1].strip())
        self.assertLess(selected[0][2][0].width(), rect.width())
        self.assertLessEqual(selected[0][2][0].height(), rect.height() + 2)
        self.assertEqual(snapshot(embedded_path), before_embedded)

    def test_imperfect_invisible_text_layer_follows_text_layer_bounds(self):
        path = self.root / "invisible-layer.pdf"
        path.write_bytes(mixed_visibility_pdf())
        before = snapshot(path)
        document, view = self.make_view(path)
        all_text = document.getAllText(0)
        self.assertIn("Visible heading", all_text.text())
        self.assertIn("Invisible text layer needle", all_text.text())
        bounds = [polygon.boundingRect() for polygon in all_text.bounds()]
        self.assertGreaterEqual(len(bounds), 2)
        visible = next(rect for rect in bounds if rect.top() < 140)
        hidden = next(rect for rect in bounds if rect.top() > 180)
        selected = self.select_points(
            view, 0,
            QPointF(hidden.left() + 1, hidden.center().y()),
            QPointF(hidden.right() - 1, hidden.center().y()),
        )
        self.assertIn("Invisible text layer needle", selected[0][1])
        highlight = selected[0][2][0]
        self.assertLessEqual(highlight.top(), hidden.bottom() + 2)
        self.assertGreaterEqual(highlight.top(), hidden.top() - 2)
        self.assertGreater(highlight.top(), visible.bottom())
        self.assertEqual(snapshot(path), before)


if __name__ == "__main__":
    unittest.main()
