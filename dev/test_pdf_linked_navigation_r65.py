"""Focused R6.5 validation for PDF linked-record navigation."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject, BooleanObject, DictionaryObject, FloatObject, NameObject,
    NullObject, NumberObject, TextStringObject,
)
from PySide6.QtCore import QModelIndex, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtPdf import QPdfDocument, QPdfLinkModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from desktop_app import ApplicationLibraryPanel, DocumentViewerPane, EctdWindow
from pdf_test_fixtures import text_pdf
from submission_model import load_submission
from test_correspondence_scanning import encrypted_pdf
from test_document_lifecycle import leaf, write_sequence
from user_data_manager import UserDataManager


FIT = NameObject("/Fit")
MISSING = object()


def page_dest(refs, index):
    return ArrayObject([refs[index], NameObject("/Fit")])


def goto_action(refs, index):
    return DictionaryObject({
        NameObject("/S"): NameObject("/GoTo"),
        NameObject("/D"): page_dest(refs, index),
    })


def remote_action(filename, dest=MISSING):
    action = DictionaryObject({NameObject("/S"): NameObject("/GoToR")})
    if isinstance(filename, DictionaryObject):
        action[NameObject("/F")] = filename
    else:
        action[NameObject("/F")] = TextStringObject(filename)
    if dest is not MISSING:
        action[NameObject("/D")] = dest
    return action


def uri_action(url):
    return DictionaryObject({
        NameObject("/S"): NameObject("/URI"),
        NameObject("/URI"): TextStringObject(url),
    })


def launch_action(filename):
    return DictionaryObject({
        NameObject("/S"): NameObject("/Launch"),
        NameObject("/F"): TextStringObject(filename),
    })


def annotation(rect, *, dest=MISSING, action=MISSING):
    annot = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"),
        NameObject("/Subtype"): NameObject("/Link"),
        NameObject("/Rect"): ArrayObject([NumberObject(v) for v in rect]),
    })
    if dest is not MISSING:
        annot[NameObject("/Dest")] = dest
    if action is not MISSING:
        annot[NameObject("/A")] = action
    return annot


def write_link_pdf(path, pages, build, named_dests=None):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(text_pdf(*pages))))
    refs = [page.indirect_reference for page in writer.pages]
    links_by_page = build(refs, writer) if build is not None else {}
    for page_index, specs in links_by_page.items():
        annots = []
        for spec in specs:
            raw = spec if isinstance(spec, DictionaryObject) else annotation(**spec)
            annots.append(writer._add_object(raw))
        if annots:
            writer.pages[page_index][NameObject("/Annots")] = ArrayObject(annots)
    if named_dests is not None:
        entries = []
        for name, destination in named_dests(refs, writer).items():
            entries.extend((TextStringObject(name), destination))
        writer._root_object[NameObject("/Names")] = writer._add_object(
            DictionaryObject({
                NameObject("/Dests"): writer._add_object(DictionaryObject({
                    NameObject("/Names"): ArrayObject(entries),
                })),
            })
        )
    output = io.BytesIO()
    writer.write(output)
    path.write_bytes(output.getvalue())
    return path


def grid_rect(index):
    column, row = index % 5, index // 5
    x1 = 20 + column * 110
    y2 = 740 - row * 55
    return [x1, y2 - 25, x1 + 90, y2]


def top_left_center(page_height, rect):
    return QPointF((rect[0] + rect[2]) / 2, page_height - (rect[1] + rect[3]) / 2)


def snapshot_tree(root):
    return {
        path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*") if path.is_file()
    }


class PdfNavigationTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "repo"
        self.root.mkdir()
        self.settings = QSettings(str(self.base / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.settings.setValue("license/tier", "professional")
        self.panes = []
        self.windows = []

    def tearDown(self):
        for pane in self.panes:
            try:
                pane.set_document(None)
                pane.pdf_document.close()
                pane.close()
                pane.deleteLater()
            except RuntimeError:
                pass
        self.panes.clear()
        QTest.qWait(40)
        for window in self.windows:
            try:
                while window.document_tabs.count():
                    window._close_document_tab(0)
                window.close()
                window.deleteLater()
            except RuntimeError:
                pass
        self.windows.clear()
        QTest.qWait(60)

    def wait_until(self, predicate, message, timeout=6000):
        waited = 0
        while waited < timeout:
            self.app.processEvents()
            if predicate():
                return
            QTest.qWait(20)
            waited += 20
        self.fail(message)

    def wait_ready(self, pane, pages=None):
        self.wait_until(
            lambda: pane.pdf_document.status() != QPdfDocument.Status.Loading,
            "PDF did not finish loading",
        )
        self.assertEqual(pane.pdf_document.status(), QPdfDocument.Status.Ready,
                         pane.message_label.text())
        if pages is not None:
            self.assertEqual(pane.pdf_document.pageCount(), pages)

    def make_pane(self, sequences=None):
        pane = DocumentViewerPane(settings=self.settings)
        pane.repository_roots = (self.root,)
        pane.resize(1000, 900)
        pane.show()
        self.panes.append(pane)
        return pane

    def page_height(self, pane, page=0):
        return pane.pdf_document.pagePointSize(page).height()

    def click_pdf_rect(self, pane, page_index, rect):
        pane.pdf_view.pageNavigator().jump(page_index, QPointF(), 1.0)
        QTest.qWait(40)
        pane.link_model.setPage(page_index)
        QTest.qWait(20)
        widget_rect = pane.pdf_view._page_rectangles()[page_index]
        size = pane.pdf_document.pagePointSize(page_index)
        x = (rect[0] + rect[2]) / 2
        y = size.height() - (rect[1] + rect[3]) / 2
        point = QPoint(
            int(widget_rect.left() + x * widget_rect.width() / size.width()),
            int(widget_rect.top() + y * widget_rect.height() / size.height()),
        )
        QTest.mouseClick(pane.pdf_view.viewport(), Qt.MouseButton.LeftButton, pos=point)


class PdfDestinationResolutionTests(PdfNavigationTestCase):
    def test_numeric_destinations_bounds_missing_and_malformed_objects(self):
        target_a = self.root / "targetA.pdf"
        target_a.write_bytes(text_pdf("A1", "A2", "A3"))
        target_b = self.root / "sub" / "targetB.pdf"
        target_b.parent.mkdir()
        target_b.write_bytes(text_pdf("B1", "B2"))
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        encrypted = self.root / "encrypted.pdf"
        encrypted.write_bytes(encrypted_pdf(text_pdf("E1", "E2"), "pw"))
        encrypted_empty = self.root / "encrypted_empty.pdf"
        encrypted_empty.write_bytes(encrypted_pdf(text_pdf("F1", "F2"), ""))
        missing = self.root / "missing.pdf"

        names = [
            "page2", "page0", "page3_invalid", "page99", "missing_dest",
            "float", "string_page", "negative", "empty", "named",
            "dict_dest", "bool", "null_dest", "dict_filespec",
            "missing_target", "corrupt_target", "encrypted_target",
            "encrypted_empty_target",
        ]
        rects = {name: grid_rect(index) for index, name in enumerate(names)}
        destinations = {
            "missing_dest": MISSING,
            "float": ArrayObject([FloatObject(1.5), FIT]),
            "string_page": ArrayObject([TextStringObject("2"), FIT]),
            "negative": ArrayObject([NumberObject(-1), FIT]),
            "empty": ArrayObject([]),
            "named": TextStringObject("RemoteName"),
            "dict_dest": DictionaryObject({NameObject("/D"): NumberObject(1)}),
            "bool": ArrayObject([BooleanObject(True), FIT]),
            "null_dest": NullObject(),
            "missing_target": ArrayObject([NumberObject(1), FIT]),
            "corrupt_target": ArrayObject([NumberObject(0), FIT]),
            "encrypted_target": ArrayObject([NumberObject(0), FIT]),
            "encrypted_empty_target": ArrayObject([NumberObject(1), FIT]),
        }
        filenames = {
            "missing_target": "missing.pdf",
            "corrupt_target": "corrupt.pdf",
            "encrypted_target": "encrypted.pdf",
            "encrypted_empty_target": "encrypted_empty.pdf",
        }

        def build(refs, writer):
            specs = []
            for name in names:
                rect = rects[name]
                if name == "page2":
                    specs.append({"rect": rect, "action": remote_action(
                        "targetA.pdf", ArrayObject([NumberObject(2), FIT]))})
                elif name == "page0":
                    specs.append({"rect": rect, "action": remote_action(
                        "targetA.pdf", ArrayObject([NumberObject(0), FIT]))})
                elif name == "page3_invalid":
                    specs.append({"rect": rect, "action": remote_action(
                        "targetA.pdf", ArrayObject([NumberObject(3), FIT]))})
                elif name == "page99":
                    specs.append({"rect": rect, "action": remote_action(
                        "targetA.pdf", ArrayObject([NumberObject(99), FIT]))})
                elif name == "dict_filespec":
                    specs.append({"rect": rect, "action": DictionaryObject({
                        NameObject("/S"): NameObject("/GoToR"),
                        NameObject("/F"): DictionaryObject({
                            NameObject("/Type"): NameObject("/Filespec"),
                            NameObject("/F"): TextStringObject("alias.pdf"),
                            NameObject("/UF"): TextStringObject("targetB.pdf"),
                        }),
                        NameObject("/D"): ArrayObject([NumberObject(1), FIT]),
                    })})
                else:
                    specs.append({"rect": rect, "action": remote_action(
                        filenames.get(name, "targetA.pdf"), destinations[name])})
            return {0: specs}

        source = self.root / "source.pdf"
        write_link_pdf(source, ["Source"], build)
        before = snapshot_tree(self.root)

        def resolve(name, target):
            return DocumentViewerPane._remote_destination_page(
                source, target, 0, top_left_center(842, rects[name]))

        self.assertEqual(resolve("page2", target_a), 2)
        self.assertEqual(resolve("page0", target_a), 0)
        self.assertEqual(resolve("dict_filespec", target_b), 1)
        expected_errors = {
            "page3_invalid": "outside the target document",
            "page99": "outside the target document",
            "missing_dest": "destination is missing",
            "float": "not an integer",
            "string_page": "not an integer",
            "negative": "negative",
            "empty": "destination is empty",
            "named": "named or non-array",
            "dict_dest": "named or non-array",
            "bool": "not an integer",
            "null_dest": "named or non-array",
            "corrupt_target": "Unable to inspect the destination PDF",
            "encrypted_target": "Unable to inspect the destination PDF",
        }
        for name, message in expected_errors.items():
            target = target_b if name == "dict_filespec" else (
                corrupt if name == "corrupt_target" else
                encrypted if name == "encrypted_target" else target_a)
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, message):
                    resolve(name, target)
        self.assertEqual(resolve("missing_target", missing), 1)
        self.assertEqual(resolve("encrypted_empty_target", encrypted_empty), 1)

        with self.assertRaisesRegex(ValueError, "Unable to read the source PDF remote link"):
            DocumentViewerPane._remote_destination_page(
                corrupt, target_a, 0, QPointF(40, 40))
        self.assertEqual(snapshot_tree(self.root), before)

    def test_multiple_same_target_links_ambiguous_overlap_and_single_fallback(self):
        target = self.root / "target.pdf"
        target.write_bytes(text_pdf("T1", "T2", "T3"))
        source = self.root / "source.pdf"
        rect_a, rect_b = grid_rect(0), grid_rect(1)
        overlap = grid_rect(2)
        write_link_pdf(source, ["Source"], lambda refs, writer: {0: [
            {"rect": rect_a, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(2), FIT]))},
            {"rect": rect_b, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(0), FIT]))},
        ]})
        height = 842
        self.assertEqual(DocumentViewerPane._remote_destination_page(
            source, target, 0, top_left_center(height, rect_a)), 2)
        self.assertEqual(DocumentViewerPane._remote_destination_page(
            source, target, 0, top_left_center(height, rect_b)), 0)
        with self.assertRaisesRegex(ValueError, "could not be resolved"):
            DocumentViewerPane._remote_destination_page(
                source, target, 0, QPointF(580, 800))

        overlapping = self.root / "overlap.pdf"
        write_link_pdf(overlapping, ["Source"], lambda refs, writer: {0: [
            {"rect": overlap, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(2), FIT]))},
            {"rect": overlap, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(0), FIT]))},
        ]})
        with self.assertRaisesRegex(ValueError, "Multiple remote PDF links match"):
            DocumentViewerPane._remote_destination_page(
                overlapping, target, 0, top_left_center(height, overlap))

        single = self.root / "single.pdf"
        single_rect = grid_rect(0)
        write_link_pdf(single, ["Source"], lambda refs, writer: {0: [
            {"rect": single_rect, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(2), FIT]))},
        ]})
        self.assertEqual(DocumentViewerPane._remote_destination_page(
            single, target, 0, QPointF(580, 800)), 2)

    def test_remote_target_path_resolution_and_url_schemes(self):
        source = self.root / "source.pdf"
        target = self.root / "sub" / "target file.pdf"
        target.parent.mkdir()
        target.write_bytes(text_pdf("Target"))
        resolve = DocumentViewerPane._resolve_remote_target_path
        self.assertEqual(resolve(source, "target.pdf"), self.root / "target.pdf")
        self.assertEqual(resolve(source, "sub/target%20file.pdf"), target)
        self.assertEqual(resolve(source, "sub/../target.pdf"), self.root / "target.pdf")
        self.assertEqual(resolve(source, "file:sub/target.pdf"),
                         self.root / "sub" / "target.pdf")
        self.assertEqual(resolve(source, target.as_uri()), target)
        self.assertEqual(resolve(source, r"..\target.pdf"), self.root.parent / "target.pdf")
        self.assertEqual(resolve(source, "%2e%2e/target.pdf"), self.root.parent / "target.pdf")
        for url in ("", "https://example.com/a.pdf", "http://example.com/a.pdf",
                    "mailto:user@example.com", "file://server/share/a.pdf",
                    "//server/share/a.pdf", "ftp://example.com/a.pdf"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    resolve(source, url)


class PdfLinkViewerTests(PdfNavigationTestCase):
    def test_internal_first_last_named_and_goto_links_and_history(self):
        source = self.root / "internal.pdf"
        rects = [grid_rect(index) for index in range(5)]
        write_link_pdf(
            source, ["Page 1", "Page 2", "Page 3"],
            lambda refs, writer: {
                0: [
                    {"rect": rects[0], "dest": page_dest(refs, 2)},
                    {"rect": rects[1], "dest": page_dest(refs, 0)},
                    {"rect": rects[2], "action": goto_action(refs, 1)},
                    {"rect": rects[3], "dest": TextStringObject("named-target")},
                ],
                2: [
                    {"rect": rects[4], "dest": page_dest(refs, 0)},
                ],
            },
            named_dests=lambda refs, writer: {
                "named-target": page_dest(refs, 1),
            },
        )
        before = snapshot_tree(self.root)
        pane = self.make_pane()
        pane.set_document(source)
        self.wait_ready(pane, 3)
        QTest.qWait(50)
        pane.link_model.setPage(0)
        QTest.qWait(20)
        links = [pane.link_model.data(
            pane.link_model.index(row, 0), QPdfLinkModel.Role.Link.value)
            for row in range(pane.link_model.rowCount(QModelIndex()))]
        self.assertEqual([link.page() for link in links], [2, 0, 1, 1])
        self.assertTrue(all(link.url().isEmpty() for link in links))

        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(pane, 0, rects[0])
            self.wait_until(lambda: pane.pdf_view.pageNavigator().currentPage() == 2,
                            "Last-page internal link did not navigate")
            navigator = pane.pdf_view.pageNavigator()
            self.assertTrue(navigator.backAvailable())
            navigator.back()
            QTest.qWait(60)
            self.assertEqual(navigator.currentPage(), 0)
            self.assertTrue(navigator.forwardAvailable())
            navigator.forward()
            QTest.qWait(60)
            self.assertEqual(navigator.currentPage(), 2)

            self.click_pdf_rect(pane, 2, rects[4])
            self.wait_until(lambda: navigator.currentPage() == 0,
                            "First-page internal link did not navigate")
            self.click_pdf_rect(pane, 0, rects[3])
            self.wait_until(lambda: navigator.currentPage() == 1,
                            "Named internal destination did not navigate")
            self.click_pdf_rect(pane, 0, rects[2])
            self.wait_until(lambda: navigator.currentPage() == 1,
                            "GoTo action link did not navigate")
            self.click_pdf_rect(pane, 0, rects[1])
            self.wait_until(lambda: navigator.currentPage() == 0,
                            "Same/first-page link did not navigate")
            warning.assert_not_called()

            # Exercise the delayed fallback without Qt's own link click handling.
            navigator.jump(0, QPointF(), 1.0)
            QTest.qWait(50)
            pane.link_model.setPage(0)
            QTest.qWait(20)
            page_position = top_left_center(self.page_height(pane, 0), rects[0])
            pane._finish_link_at_click(0, page_position, QPoint(10, 10))
            self.wait_until(lambda: navigator.currentPage() == 2,
                            "Internal link fallback did not navigate")
            warning.assert_not_called()
        self.assertEqual(pane.viewer_stack.currentWidget(), pane.pdf_view)
        self.assertEqual(snapshot_tree(self.root), before)

        no_links = self.root / "no_links.pdf"
        no_links.write_bytes(text_pdf("No links page one", "No links page two"))
        pane.set_document(no_links)
        self.wait_ready(pane, 2)
        QTest.qWait(50)
        pane.pdf_view.pageNavigator().jump(0, QPointF(), 1.0)
        QTest.qWait(50)
        pane.link_model.setPage(0)
        QTest.qWait(20)
        self.assertEqual(pane.link_model.rowCount(QModelIndex()), 0)
        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(pane, 0, grid_rect(0))
            QTest.qWait(60)
            warning.assert_not_called()
        self.assertEqual(pane.pdf_view.pageNavigator().currentPage(), 0)
        self.assertEqual(pane.viewer_stack.currentWidget(), pane.pdf_view)

    def test_remote_link_click_errors_preserve_source_and_do_not_execute(self):
        target_a = self.root / "targetA.pdf"
        target_a.write_bytes(text_pdf("A1", "A2", "A3"))
        target_b = self.root / "sub" / "targetB.pdf"
        target_b.parent.mkdir()
        target_b.write_bytes(text_pdf("B1", "B2"))
        (self.root / "sub" / "target file.pdf").write_bytes(text_pdf("Space 1", "Space 2"))
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        encrypted = self.root / "encrypted.pdf"
        encrypted.write_bytes(encrypted_pdf(text_pdf("E1", "E2"), "pw"))
        encrypted_empty = self.root / "encrypted_empty.pdf"
        encrypted_empty.write_bytes(encrypted_pdf(text_pdf("F1", "F2"), ""))
        outside = self.base / "outside.pdf"
        outside.write_bytes(text_pdf("Outside"))
        executable = self.root / "evil.exe"
        executable.write_bytes(b"not executable")

        entries = [
            ("target_a_page2", "targetA.pdf", ArrayObject([NumberObject(2), FIT])),
            ("target_a_page0", "targetA.pdf", ArrayObject([NumberObject(0), FIT])),
            ("target_b", "sub/targetB.pdf", ArrayObject([NumberObject(1), FIT])),
            ("target_space", "sub/target file.pdf", ArrayObject([NumberObject(1), FIT])),
            ("missing", "missing.pdf", ArrayObject([NumberObject(1), FIT])),
            ("out_of_range", "targetA.pdf", ArrayObject([NumberObject(99), FIT])),
            ("corrupt", "corrupt.pdf", ArrayObject([NumberObject(0), FIT])),
            ("encrypted", "encrypted.pdf", ArrayObject([NumberObject(0), FIT])),
            ("encrypted_empty", "encrypted_empty.pdf", ArrayObject([NumberObject(1), FIT])),
            ("uri", "https://example.com/private", MISSING),
            ("launch", "evil.exe", MISSING),
            ("parent_escape", "../outside.pdf", ArrayObject([NumberObject(0), FIT])),
            ("sub_escape", "sub/../../outside.pdf", ArrayObject([NumberObject(0), FIT])),
            ("encoded_escape", "%2e%2e/outside.pdf", ArrayObject([NumberObject(0), FIT])),
            ("absolute_outside", str(outside), ArrayObject([NumberObject(0), FIT])),
            ("absolute_inside", str(target_a), ArrayObject([NumberObject(0), FIT])),
        ]
        rects = {name: grid_rect(index) for index, (name, _, _) in enumerate(entries)}
        specs = []
        for name, filename, dest in entries:
            if name == "uri":
                action = uri_action(filename)
            elif name == "launch":
                action = launch_action(filename)
            else:
                action = remote_action(filename, dest)
            specs.append({"rect": rects[name], "action": action})
        source = self.root / "source.pdf"
        write_link_pdf(source, ["Source"], lambda refs, writer: {0: specs})
        before = snapshot_tree(self.root)
        outside_before = (outside.read_bytes(), outside.stat().st_mtime_ns)

        pane = self.make_pane()
        received = []
        pane.remote_document_requested.connect(lambda *args: received.append(args))
        pane.set_document(source)
        self.wait_ready(pane, 1)
        QTest.qWait(50)

        def click(name, expect_signal=None, warning_text=None):
            received.clear()
            with patch.object(QMessageBox, "warning") as warning, \
                    patch.object(QDesktopServices, "openUrl") as open_url:
                self.click_pdf_rect(pane, 0, rects[name])
                if expect_signal is not None:
                    self.wait_until(lambda: received, "Remote link did not emit a request")
                    self.assertEqual(received[0][0].resolve(), expect_signal[0].resolve())
                    self.assertEqual(received[0][1], expect_signal[1])
                    self.assertEqual(received[0][2].resolve(), source.resolve())
                    warning.assert_not_called()
                else:
                    self.wait_until(lambda: warning.called,
                                    "Remote link error was not reported: " + name)
                    self.assertEqual(warning.call_args.args[1], "Unable to Follow PDF Link")
                    self.assertIn(warning_text, warning.call_args.args[2])
                    self.assertFalse(received)
                open_url.assert_not_called()
                self.assertEqual(pane.viewer_stack.currentWidget(), pane.pdf_view)
                self.assertEqual(pane.pdf_document.status(), QPdfDocument.Status.Ready)
                self.assertEqual(pane.pdf_view.pageNavigator().currentPage(), 0)
                self.assertEqual(pane.document_path, source)
                return warning.call_args

        click("target_a_page2", (target_a, 2))
        click("target_a_page0", (target_a, 0))
        click("target_b", (target_b, 1))
        click("target_space", (self.root / "sub" / "target file.pdf", 1))
        click("encrypted_empty", (encrypted_empty, 1))
        click("absolute_inside", (target_a, 0))
        missing_call = click("missing", warning_text="target document could not be found")
        self.assertIn(str(self.root / "missing.pdf"), missing_call.args[2])
        click("out_of_range", warning_text="destination is invalid")
        click("corrupt", warning_text="destination is invalid")
        click("encrypted", warning_text="destination is invalid")
        click("uri", warning_text="remote link action is not supported")
        click("launch", warning_text="remote link action is not supported")
        click("parent_escape", warning_text="remote link action is not supported")
        click("sub_escape", warning_text="remote link action is not supported")
        encoded_call = click("encoded_escape", warning_text="target document could not be found")
        self.assertIn("%2e%2e", encoded_call.args[2])
        click("absolute_outside", warning_text="remote link action is not supported")
        self.assertEqual(snapshot_tree(self.root), before)
        self.assertEqual((outside.read_bytes(), outside.stat().st_mtime_ns), outside_before)

    def test_empty_password_encrypted_target_opens_selected_page(self):
        source = self.root / "source.pdf"
        target = self.root / "encrypted_empty.pdf"
        target.write_bytes(encrypted_pdf(text_pdf("E1", "E2"), ""))
        rect = grid_rect(0)
        write_link_pdf(source, ["Source"], lambda refs, writer: {0: [
            {"rect": rect, "action": remote_action(
                "encrypted_empty.pdf", ArrayObject([NumberObject(1), FIT]))},
        ]})
        before = snapshot_tree(self.root)
        pane = self.make_pane()
        received = []
        pane.remote_document_requested.connect(lambda *args: received.append(args))
        pane.set_document(source)
        self.wait_ready(pane, 1)
        QTest.qWait(50)
        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(pane, 0, rect)
            self.wait_until(lambda: received, "Encrypted remote link did not emit a request")
            warning.assert_not_called()
        self.assertEqual(received[0][0], target)
        self.assertEqual(received[0][1], 1)
        pane.set_document(target, destination_page=received[0][1], remote_source_path=source)
        self.wait_ready(pane, 2)
        self.wait_until(lambda: pane.pdf_view.pageNavigator().currentPage() == 1,
                        "Encrypted target destination page was not selected")
        self.assertEqual(pane.viewer_stack.currentWidget(), pane.pdf_view)
        self.assertEqual(pane.document_path, target)
        self.assertEqual(snapshot_tree(self.root), before)

    def test_target_change_missing_target_and_source_reload(self):
        target = self.root / "target.pdf"
        target.write_bytes(text_pdf("T1", "T2", "T3"))
        rect = grid_rect(0)
        source = self.root / "source.pdf"
        write_link_pdf(source, ["Source"], lambda refs, writer: {0: [
            {"rect": rect, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(2), FIT]))},
        ]})
        source_bytes = source.read_bytes()
        pane = self.make_pane()
        received = []
        pane.remote_document_requested.connect(lambda *args: received.append(args))
        pane.set_document(source)
        self.wait_ready(pane, 1)
        QTest.qWait(50)
        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(pane, 0, rect)
            self.wait_until(lambda: received, "Initial remote link did not emit a request")
            warning.assert_not_called()
        self.assertEqual(received[0][1], 2)

        target.write_bytes(text_pdf("Short target"))
        received.clear()
        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(pane, 0, rect)
            self.wait_until(lambda: warning.called,
                            "Shrunk target destination error was not reported")
            self.assertIn("destination is invalid", warning.call_args.args[2])
        self.assertFalse(received)
        self.assertEqual(pane.viewer_stack.currentWidget(), pane.pdf_view)
        self.assertEqual(pane.pdf_document.status(), QPdfDocument.Status.Ready)
        self.assertEqual(pane.pdf_view.pageNavigator().currentPage(), 0)
        self.assertEqual(pane.document_path, source)
        self.assertEqual(source.read_bytes(), source_bytes)

        target.unlink()
        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(pane, 0, rect)
            self.wait_until(lambda: warning.called, "Missing target error was not reported")
            self.assertIn("target document could not be found", warning.call_args.args[2])
        self.assertFalse(received)
        self.assertEqual(pane.viewer_stack.currentWidget(), pane.pdf_view)
        self.assertEqual(pane.document_path, source)

        target.write_bytes(text_pdf("Reloaded target page one", "Reloaded target page two"))
        reloaded = self.root / "source_reloaded.pdf"
        write_link_pdf(reloaded, ["Reloaded source"], lambda refs, writer: {0: [
            {"rect": rect, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(1), FIT]))},
        ]})
        reloaded_bytes = reloaded.read_bytes()
        pane.set_document(reloaded)
        self.wait_ready(pane, 1)
        QTest.qWait(50)
        received.clear()
        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(pane, 0, rect)
            self.wait_until(lambda: received, "Reloaded source remote link did not emit a request")
            warning.assert_not_called()
        self.assertEqual(received[0][0], target)
        self.assertEqual(received[0][1], 1)
        self.assertEqual(received[0][2], reloaded)
        self.assertEqual(pane.document_path, reloaded)
        self.assertEqual(source.read_bytes(), source_bytes)
        self.assertEqual(reloaded.read_bytes(), reloaded_bytes)

    def test_symlink_escape_rejected_when_supported(self):
        outside = self.base / "outside.pdf"
        outside.write_bytes(text_pdf("Outside symlink target"))
        link = self.root / "link.pdf"
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError) as error:
            self.skipTest("Symbolic links are not available: {}".format(error))
        source = self.root / "source.pdf"
        rect = grid_rect(0)
        write_link_pdf(source, ["Source"], lambda refs, writer: {0: [
            {"rect": rect, "action": remote_action(
                "link.pdf", ArrayObject([NumberObject(0), FIT]))},
        ]})
        before = snapshot_tree(self.root)
        outside_before = (outside.read_bytes(), outside.stat().st_mtime_ns)
        pane = self.make_pane()
        received = []
        pane.remote_document_requested.connect(lambda *args: received.append(args))
        pane.set_document(source)
        self.wait_ready(pane, 1)
        QTest.qWait(50)
        with patch.object(QMessageBox, "warning") as warning, \
                patch.object(QDesktopServices, "openUrl") as open_url:
            self.click_pdf_rect(pane, 0, rect)
            self.wait_until(lambda: warning.called, "Symlink target was not rejected")
            self.assertIn("remote link action is not supported", warning.call_args.args[2])
            open_url.assert_not_called()
        self.assertFalse(received)
        self.assertEqual(pane.viewer_stack.currentWidget(), pane.pdf_view)
        self.assertEqual(pane.document_path, source)
        self.assertEqual(snapshot_tree(self.root), before)
        self.assertEqual((outside.read_bytes(), outside.stat().st_mtime_ns), outside_before)

    def test_reparse_point_escape_rejected_without_os_privilege(self):
        outside = self.base / "outside.pdf"
        outside.write_bytes(text_pdf("Outside reparse target"))
        link = self.root / "link.pdf"
        source = self.root / "source.pdf"
        rect = grid_rect(0)
        write_link_pdf(source, ["Source"], lambda refs, writer: {0: [
            {"rect": rect, "action": remote_action(
                "link.pdf", ArrayObject([NumberObject(0), FIT]))},
        ]})
        before = snapshot_tree(self.root)
        outside_before = (outside.read_bytes(), outside.stat().st_mtime_ns)
        pane = self.make_pane()
        received = []
        pane.remote_document_requested.connect(lambda *args: received.append(args))
        pane.set_document(source)
        self.wait_ready(pane, 1)
        QTest.qWait(50)
        with patch("file_security.os.path.isjunction",
                   side_effect=lambda path: Path(path) == link), \
                patch("file_security.os.readlink", return_value=str(outside)), \
                patch.object(QMessageBox, "warning") as warning, \
                patch.object(QDesktopServices, "openUrl") as open_url:
            self.click_pdf_rect(pane, 0, rect)
            self.wait_until(lambda: warning.called, "Reparse point target was not rejected")
            self.assertIn("remote link action is not supported", warning.call_args.args[2])
            open_url.assert_not_called()
        self.assertFalse(received)
        self.assertEqual(pane.viewer_stack.currentWidget(), pane.pdf_view)
        self.assertEqual(pane.document_path, source)
        self.assertEqual(snapshot_tree(self.root), before)
        self.assertEqual((outside.read_bytes(), outside.stat().st_mtime_ns), outside_before)


class PdfLinkWindowTests(PdfNavigationTestCase):
    def setUp(self):
        super().setUp()
        patch("user_data_manager._default_user_data_path",
              return_value=self.base / "store").start()
        patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        patch.object(EctdWindow, "_schedule_document_index").start()
        self.addCleanup(patch.stopall)
        self.manager = UserDataManager()

    def make_window(self):
        window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
        window.show()
        self.windows.append(window)
        QTest.qWait(40)
        return window

    def make_link_pair(self, folder, prefix, pages=(3, 3)):
        target = folder / (prefix + "_target.pdf")
        target.write_bytes(text_pdf(*["{} target page {}".format(prefix, index + 1)
                                     for index in range(pages[1])]))
        source = folder / (prefix + "_source.pdf")
        rect_a, rect_b = grid_rect(0), grid_rect(1)
        last_page = pages[1] - 1
        write_link_pdf(source, ["{} source page 1".format(prefix),
                                "{} source page 2".format(prefix)], lambda refs, writer: {0: [
            {"rect": rect_a, "action": remote_action(
                target.name, ArrayObject([NumberObject(last_page), FIT]))},
            {"rect": rect_b, "action": remote_action(
                target.name, ArrayObject([NumberObject(0), FIT]))},
        ]})
        return source, target, rect_a, rect_b

    def test_ectd_and_non_ectd_remote_navigation_tabs_history_and_reload(self):
        application = self.base / "nda123456"
        write_sequence(application, "0000",
                       m2=leaf("src", "new", "source.pdf", "Source") +
                          leaf("tgt", "new", "target.pdf", "Target"))
        sequence = application / "0000"
        ectd_source = sequence / "source.pdf"
        ectd_target = sequence / "target.pdf"
        ectd_target.write_bytes(text_pdf("Target 1", "Target 2", "Target 3"))
        rect_a, rect_b = grid_rect(0), grid_rect(1)
        write_link_pdf(ectd_source, ["Source 1", "Source 2"], lambda refs, writer: {0: [
            {"rect": rect_a, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(2), FIT]))},
            {"rect": rect_b, "action": remote_action(
                "target.pdf", ArrayObject([NumberObject(0), FIT]))},
        ]})
        content = self.base / "correspondence"
        content.mkdir()
        non_source, non_target, non_rect_a, _ = self.make_link_pair(content, "non", pages=(2, 2))

        model = load_submission(application)
        window = self.make_window()
        window.non_ectd_folders.add(model.folder_path, content)
        window._load_library_application(model)
        self.wait_until(
            lambda: window.document_tabs.count() >= 1,
            "Viewer tabs did not initialize",
        )
        before = snapshot_tree(self.base)

        window._open_document_from_tree(ectd_source, "Source")
        source_pane = window._active_document_pane
        self.assertIsInstance(source_pane, DocumentViewerPane)
        self.wait_ready(source_pane, 2)
        QTest.qWait(60)
        self.assertEqual(window._content_area_for_path(ectd_source), "ectd")

        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(source_pane, 0, rect_a)
            self.wait_until(
                lambda: window.document_tabs.count() == 2,
                "Remote eCTD target did not open in a new tab",
            )
        warning.assert_not_called()
        target_pane = window.document_tabs.currentWidget()
        self.assertIsInstance(target_pane, DocumentViewerPane)
        self.assertNotEqual(target_pane, source_pane)
        self.wait_ready(target_pane, 3)
        self.wait_until(lambda: target_pane.pdf_view.pageNavigator().currentPage() == 2,
                        "Remote target page 3 was not selected")
        self.assertEqual(target_pane.document_path, ectd_target)
        self.assertEqual(source_pane.pdf_view.pageNavigator().currentPage(), 0)
        self.assertEqual(source_pane.document_path, ectd_source)

        window.document_tabs.setCurrentWidget(source_pane)
        QTest.qWait(50)
        self.assertIs(window._active_document_pane, source_pane)
        self.assertEqual(source_pane.pdf_view.pageNavigator().currentPage(), 0)
        self.assertEqual(target_pane.pdf_view.pageNavigator().currentPage(), 2)

        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(source_pane, 0, rect_b)
            self.wait_until(
                lambda: window.document_tabs.count() == 2
                and window._active_document_pane is target_pane
                and target_pane.pdf_view.pageNavigator().currentPage() == 0,
                "Existing remote target tab did not navigate to page 1",
            )
        warning.assert_not_called()
        self.assertIs(window.document_tabs.currentWidget(), target_pane)
        self.assertTrue(target_pane.pdf_view.pageNavigator().backAvailable())
        window._navigate_back()
        self.wait_until(lambda: target_pane.pdf_view.pageNavigator().currentPage() == 2,
                        "Back navigation did not restore the target page")
        window._navigate_forward()
        self.wait_until(lambda: target_pane.pdf_view.pageNavigator().currentPage() == 0,
                        "Forward navigation did not restore the target page")

        target_pane.set_document(ectd_target)
        self.wait_ready(target_pane, 3)
        QTest.qWait(40)
        window.document_tabs.setCurrentWidget(source_pane)
        QTest.qWait(40)
        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(source_pane, 0, rect_a)
            self.wait_until(
                lambda: window.document_tabs.count() == 2
                and window._active_document_pane is target_pane
                and target_pane.pdf_view.pageNavigator().currentPage() == 2,
                "Navigation after target reload did not select the destination page",
            )
        warning.assert_not_called()
        self.assertEqual(window.document_tabs.count(), 2)

        window.document_tabs.setCurrentWidget(source_pane)
        QTest.qWait(40)
        self.assertEqual(source_pane.pdf_view.pageNavigator().currentPage(), 0)
        self.assertEqual(source_pane.document_path, ectd_source)
        self.assertIs(window._active_document_pane, source_pane)

        window._open_document_from_tree(non_source, "Non-eCTD Source")
        non_source_pane = window._active_document_pane
        self.assertIsInstance(non_source_pane, DocumentViewerPane)
        self.wait_ready(non_source_pane, 2)
        QTest.qWait(60)
        self.assertEqual(window._content_area_for_path(non_source), "non_ectd")
        tabs_before = window.document_tabs.count()
        with patch.object(QMessageBox, "warning") as warning:
            self.click_pdf_rect(non_source_pane, 0, non_rect_a)
            self.wait_until(
                lambda: window.document_tabs.count() == tabs_before + 1,
                "Remote non-eCTD target did not open in a new tab",
            )
        warning.assert_not_called()
        non_target_pane = window.document_tabs.currentWidget()
        self.assertIsInstance(non_target_pane, DocumentViewerPane)
        self.assertNotEqual(non_target_pane, non_source_pane)
        self.wait_ready(non_target_pane, 2)
        self.assertEqual(non_target_pane.document_path, non_target)
        self.assertEqual(non_target_pane.pdf_view.pageNavigator().currentPage(), 1)
        self.assertEqual(non_source_pane.pdf_view.pageNavigator().currentPage(), 0)
        window.document_tabs.setCurrentWidget(non_source_pane)
        QTest.qWait(40)
        self.assertIs(window._active_document_pane, non_source_pane)
        self.assertEqual(snapshot_tree(self.base), before)


if __name__ == "__main__":
    unittest.main()
