"""Focused tests for the shared regional XML TOC viewer and adapters."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QUrl, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from desktop_app import ApplicationLibraryPanel, EctdWindow
from ectd_toc import ECTD_INDEX_DOCUMENT_LABEL
from regional_adapters import RegionalAdapterRegistry, RegionalXmlAdapter
from regional_detection import RegionalFormatRegistry, RegionalFormatSpec
from regional_toc_view import RegionalTocPreview
from submission_model import (
    DocumentNode, SectionNode, SubmissionNodeSelection, SubmissionSequence, load_submission,
)


def leaf(ident, href, title, operation="new"):
    return (
        '<leaf ID="{}" operation="{}" xlink:href="{}"><title>{}</title></leaf>'.format(
            ident, operation, href, title
        )
    )


def us_regional_xml(
    title="Cover Letter", href="docs/cover-letter.txt",
    include_metadata=True, dtd_version="3.2.2",
    namespace="http://www.ich.org/fda", prefix="fda-regional",
):
    ns_attr = 'xmlns:{}="{}"'.format(prefix, namespace)
    tag = "{}:fda-regional".format(prefix)
    version_attr = ' dtd-version="{}"'.format(dtd_version) if dtd_version else ""
    admin = ""
    if include_metadata:
        admin = (
            '<admin><applicant-info><company-name>Example Product</company-name>'
            '<applicant-id>123</applicant-id><application-set><application>'
            '<application-information><application-number application-type="nda">'
            '123456</application-number></application-information>'
            '<submission-information><submission-id submission-type="original">1'
            '</submission-id><sequence-number>0000</sequence-number>'
            '<submission-date>2024-01-05</submission-date>'
            '</submission-information></application></application-set></applicant-info></admin>'
        )
    return (
        '<{tag} {ns} xmlns:xlink="http://www.w3.org/1999/xlink"{version}>'
        '{admin}<m1-regional><m1-2-cover-letters>'
        '{cover}'
        '<leaf ID="missing" operation="new" xlink:href="docs/missing.pdf">'
        '<title>Missing Document</title></leaf>'
        '<leaf ID="outside" operation="new" xlink:href="../../../outside.txt">'
        '<title>Outside Document</title></leaf>'
        '</m1-2-cover-letters></m1-regional></{tag}>'
    ).format(
        tag=tag, ns=ns_attr, version=version_attr, admin=admin,
        cover=leaf("cover", href, title),
    )


def index_xml(regional_hrefs=(), m2=True):
    regional = "".join(
        leaf("reg{}".format(index), href, title, operation="new")
        for index, (href, title) in enumerate(regional_hrefs)
    )
    m1 = (
        '<m1-administrative-information-and-prescribing-information>'
        '{}</m1-administrative-information-and-prescribing-information>'.format(regional)
    ) if regional_hrefs else ""
    m2_xml = ""
    if m2:
        m2_xml = (
            '<m2-common-technical-document-summaries><m2-2-introduction>'
            + leaf("summary", "m2/summary.txt", "Summary")
            + '</m2-2-introduction></m2-common-technical-document-summaries>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="3.2">'
        '{m1}{m2}</ectd:ectd>'.format(m1=m1, m2=m2_xml)
    )


def write_us_sequence(root, number="0000", title="Cover Letter",
                      href="docs/cover-letter.txt", **regional_kwargs):
    sequence = root / number
    for folder in ("m1/us/docs", "m2", "m3", "m4", "m5"):
        (sequence / folder).mkdir(parents=True, exist_ok=True)
    (sequence / "index.xml").write_text(
        index_xml((("m1/us/us-regional.xml", "US Regional"),)), encoding="utf-8"
    )
    (sequence / "m1/us/us-regional.xml").write_text(
        us_regional_xml(title=title, href=href, **regional_kwargs), encoding="utf-8"
    )
    (sequence / "m1/us/docs/cover-letter.txt").write_text("Cover text", encoding="utf-8")
    (sequence / "m2/summary.txt").write_text("Summary text", encoding="utf-8")
    return sequence


class MockRegionalAdapter(RegionalXmlAdapter):
    adapter_id = "mock-zz-adapter"
    format_id = "zz-regional"
    region = "ZZ"
    region_name = "Test Region"
    root_local_name = "zz-regional"
    namespace = "http://example.test/zz"
    wrapper_paths = (("zz-regional", "wrapper"),)

    def format_section_label(self, name, title=None):
        return "Z: " + ((title or "").strip() or name)


def mock_registry(with_adapter=True):
    formats = RegionalFormatRegistry()
    formats.register_format(RegionalFormatSpec(
        format_id="zz-regional",
        region="ZZ",
        display_name="Test Region",
        root_local_name="zz-regional",
        namespace="http://example.test/zz",
        filename_hints=("zz-regional.xml",),
    ))
    registry = RegionalAdapterRegistry(formats)
    if with_adapter:
        registry.register(MockRegionalAdapter(), validated=True)
    return registry


def mock_xml(second=False):
    cover_title = "Mock Cover B" if second else "Mock Cover A"
    return (
        '<zz-regional xmlns="http://example.test/zz" '
        'xmlns:xlink="http://www.w3.org/1999/xlink">'
        '<wrapper><section-cover><title>Mock Section One</title>'
        + leaf("c", "docs/cover.txt", cover_title)
        + '</section-cover></wrapper>'
        '<admin><title>Admin Area</title>'
        + leaf("a", "docs/admin.txt", "Admin Doc")
        + '</admin><m1-regional><title>Mock M1</title>'
        + leaf("m", "docs/m1.txt", "M1 Doc")
        + '</m1-regional></zz-regional>'
    )


class RegionalTocTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)
        self.settings = QSettings(
            str(self.temp / "settings.ini"), QSettings.Format.IniFormat
        )

    def make_window(self, regional_adapters=None):
        kwargs = {"settings": self.settings}
        if regional_adapters is not None:
            kwargs["regional_adapters"] = regional_adapters
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(**kwargs)
        self.addCleanup(self.close_window, window)
        return window

    @staticmethod
    def close_window(window):
        while window.document_tabs.count():
            window._close_document_tab(0)
        window.close()
        window.deleteLater()
        QTest.qWait(50)

    @staticmethod
    def walk(item):
        yield item
        for index in range(item.childCount()):
            yield from RegionalTocTests.walk(item.child(index))

    def load_window(self, root, regional_adapters=None, show_technical=False):
        window = self.make_window(regional_adapters)
        window.show_ectd_technical_files = show_technical
        model = load_submission(root)
        with patch.object(EctdWindow, "_start_summary_refresh"):
            window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        return window, model, state

    @staticmethod
    def sequence_item(state, number):
        return next(
            item for item in RegionalTocTests.walk(state.tree_item)
            if isinstance(item.data(0, Qt.ItemDataRole.UserRole), SubmissionSequence)
            and item.data(0, Qt.ItemDataRole.UserRole).number == number
        )

    @staticmethod
    def module_one_item(sequence_item):
        for index in range(sequence_item.childCount()):
            item = sequence_item.child(index)
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if (isinstance(payload, SubmissionNodeSelection)
                    and isinstance(payload.node, SectionNode)
                    and payload.node.label.casefold().startswith("m1")):
                return item
        return None

    def regional_tree_items(self, state):
        return [
            item for item in self.walk(state.tree_item)
            if item.text(0).startswith("Regional Table of Contents")
        ]

    def test_us_regional_toc_rendering_navigation_links_and_source(self):
        root = self.temp / "nda123456"
        root.mkdir()
        (root / "outside.txt").write_text("outside", encoding="utf-8")
        sequence = write_us_sequence(root)
        regional_path = (sequence / "m1/us/us-regional.xml").resolve()
        index_path = (sequence / "index.xml").resolve()
        original_regional = regional_path.read_bytes()
        original_index = index_path.read_bytes()

        window, model, state = self.load_window(root)
        sequence_item = self.sequence_item(state, "0000")
        module_one = self.module_one_item(sequence_item)
        self.assertIsNotNone(module_one)
        first_child = module_one.child(0)
        self.assertEqual(first_child.text(0), "Regional Table of Contents (US)")
        payload = first_child.data(0, Qt.ItemDataRole.UserRole)
        self.assertIsInstance(payload, SubmissionNodeSelection)
        self.assertIsInstance(payload.node, DocumentNode)
        self.assertEqual(payload.sequence_number, "0000")
        self.assertEqual(Path(payload.node.document_path).resolve(), regional_path)
        self.assertEqual(len(self.regional_tree_items(state)), 1)

        sequence_children = [
            sequence_item.child(i).text(0) for i in range(sequence_item.childCount())
        ]
        module_one_index = sequence_children.index("Module 1: Administrative Information")
        toc_index = sequence_children.index(ECTD_INDEX_DOCUMENT_LABEL)
        self.assertEqual(toc_index, module_one_index + 1)

        unindexed_text = "\n".join(
            item.text(0) + "\n" + item.toolTip(0)
            for group in self.walk(state.tree_item)
            if group.text(0).startswith("Unindexed Files and Folders")
            for item in self.walk(group)
        )
        self.assertNotIn("us-regional.xml", unindexed_text)

        window._open_document_from_tree(regional_path, first_child.text(0))
        pane = window.document_tabs.currentWidget()
        self.assertIsInstance(pane.regional_toc, RegionalTocPreview)
        self.assertIs(pane.viewer_stack.currentWidget(), pane.regional_toc)
        self.assertTrue(pane.regional_toc.loaded_regional)
        self.assertEqual(pane.regional_toc.tabText(0), "Table of Contents")
        self.assertEqual(pane.regional_toc.tabText(1), "View Source")
        html = pane.regional_toc.overview.toHtml()
        for expected in ("Regional Table of Contents (US)", "United States FDA",
                         "1.2 Cover Letters", "Cover Letter", "Missing Document",
                         "Example Product", "Applicant"):
            self.assertIn(expected, html)
        self.assertEqual(
            pane.regional_toc.source.toPlainText().strip(),
            regional_path.read_text(encoding="utf-8").strip(),
        )
        titles = [title for title, _target, _error in pane.regional_toc._links]
        self.assertIn("Cover Letter", titles)
        cover_index = titles.index("Cover Letter")
        pane.regional_toc._open_link(QUrl("toc-doc:{}".format(cover_index)))
        expected_cover = (sequence / "m1/us/docs/cover-letter.txt").resolve()
        self.assertIn(window._document_key(expected_cover), window._document_panes)
        cover_pane = window._document_panes[window._document_key(expected_cover)]
        self.assertEqual(cover_pane.document_path, expected_cover)
        self.assertEqual(cover_pane.text_preview.toPlainText(), "Cover text")

        missing_index = titles.index("Missing Document")
        with patch.object(QMessageBox, "warning") as warning:
            pane.regional_toc._open_link(QUrl("toc-doc:{}".format(missing_index)))
        warning.assert_called_once()
        self.assertEqual(warning.call_args.args[1], "Document Not Found")
        self.assertIn("missing.pdf", warning.call_args.args[2])

        outside_index = titles.index("Outside Document")
        with patch.object(QMessageBox, "warning") as warning:
            pane.regional_toc._open_link(QUrl("toc-doc:{}".format(outside_index)))
        warning.assert_called_once()
        self.assertEqual(warning.call_args.args[1], "Unable to Open Document")

        self.assertEqual(regional_path.read_bytes(), original_regional)
        self.assertEqual(index_path.read_bytes(), original_index)

    def test_us_regional_toc_per_sequence_and_no_duplicate_entries(self):
        root = self.temp / "nda123456"
        root.mkdir()
        seq0 = write_us_sequence(root, "0000", title="Cover Zero")
        seq1 = write_us_sequence(root, "0001", title="Cover One")
        window, model, state = self.load_window(root, show_technical=True)
        for number, sequence in (("0000", seq0), ("0001", seq1)):
            sequence_item = self.sequence_item(state, number)
            module_one = self.module_one_item(sequence_item)
            first_child = module_one.child(0)
            self.assertEqual(first_child.text(0), "Regional Table of Contents (US)")
            payload = first_child.data(0, Qt.ItemDataRole.UserRole)
            self.assertEqual(payload.sequence_number, number)
            self.assertEqual(
                Path(payload.node.document_path).resolve(),
                (sequence / "m1/us/us-regional.xml").resolve(),
            )
            sequence_children = [
                sequence_item.child(i).text(0)
                for i in range(sequence_item.childCount())
            ]
            self.assertEqual(
                sequence_children.index(ECTD_INDEX_DOCUMENT_LABEL),
                sequence_children.index("Module 1: Administrative Information") + 1,
            )
        self.assertEqual(len(self.regional_tree_items(state)), 2)
        unindexed_text = "\n".join(
            item.text(0) + "\n" + item.toolTip(0)
            for group in self.walk(state.tree_item)
            if group.text(0).startswith("Unindexed Files and Folders")
            for item in self.walk(group)
        )
        self.assertNotIn("us-regional.xml", unindexed_text)

    def test_us_regional_namespace_and_version_handling(self):
        root = self.temp / "namespace_case"
        root.mkdir()
        sequence = write_us_sequence(root, "0000")
        regional = sequence / "m1/us/us-regional.xml"
        regional.write_text(
            us_regional_xml(namespace="http://www.ich.org/fda", prefix="fda-regional",
                            dtd_version="3.2.2"),
            encoding="utf-8",
        )
        window, model, state = self.load_window(root)
        self.assertEqual(
            self.module_one_item(self.sequence_item(state, "0000")).child(0).text(0),
            "Regional Table of Contents (US)",
        )
        window._open_document_from_tree(regional.resolve(), "Regional")
        pane = window.document_tabs.currentWidget()
        self.assertTrue(pane.regional_toc.loaded_regional)

        unsupported_root = self.temp / "unsupported_version"
        unsupported_root.mkdir()
        seq = write_us_sequence(unsupported_root, "0000", dtd_version="4.0")
        window2, model2, state2 = self.load_window(unsupported_root)
        module_one = self.module_one_item(self.sequence_item(state2, "0000"))
        self.assertNotEqual(module_one.child(0).text(0), "Regional Table of Contents (US)")
        self.assertFalse(self.regional_tree_items(state2))
        window2._open_document_from_tree(
            (seq / "m1/us/us-regional.xml").resolve(), "US Regional"
        )
        pane2 = window2.document_tabs.currentWidget()
        self.assertIs(pane2.viewer_stack.currentWidget(), pane2.text_preview)
        self.assertFalse(pane2.regional_toc.loaded_regional)

    def test_malformed_conflicting_and_unknown_xml_dispatch(self):
        root = self.temp / "dispatch_case"
        (root / "0000/m1/us").mkdir(parents=True)
        (root / "0000/m1/eu").mkdir(parents=True)
        (root / "0000/m1/xx").mkdir(parents=True)
        (root / "0000/index.xml").write_text(index_xml(), encoding="utf-8")

        malformed = root / "0000/m1/us/us-regional.xml"
        malformed.write_text("<fda-regional:fda-regional><broken>", encoding="utf-8")
        conflict = root / "0000/m1/eu/eu-regional.xml"
        conflict.write_text(us_regional_xml(), encoding="utf-8")
        unknown = root / "0000/m1/xx/other-regional.xml"
        unknown.write_text(
            '<other-regional xmlns="http://example.test/other"/>', encoding="utf-8"
        )
        window, model, state = self.load_window(root)
        self.assertFalse(self.regional_tree_items(state))

        unknown = unknown.resolve()
        window._open_document_from_tree(unknown, "Other Regional")
        pane = window.document_tabs.currentWidget()
        self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
        self.assertIn("other-regional", pane.text_preview.toPlainText())
        self.assertFalse(pane.regional_toc.loaded_regional)

        conflict = conflict.resolve()
        window._open_document_from_tree(conflict, "EU Regional")
        pane = window.document_tabs.currentWidget()
        self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
        self.assertFalse(pane.regional_toc.loaded_regional)
        self.assertIn("recognition conflict", window.statusBar().currentMessage())

        malformed = malformed.resolve()
        window._open_document_from_tree(malformed, "US Regional")
        pane = window.document_tabs.currentWidget()
        self.assertIs(pane.viewer_stack.currentWidget(), pane.message_page)
        self.assertIn(
            "Unable to display the regional XML table of contents",
            pane.message_label.text(),
        )

    def test_mock_non_us_adapter_is_region_agnostic(self):
        root = self.temp / "mock_app"
        sequence = root / "0000"
        for folder in ("m1/zz/sub/a/docs", "m1/zz/sub/b/docs", "m2"):
            (sequence / folder).mkdir(parents=True, exist_ok=True)
        (sequence / "index.xml").write_text(
            index_xml((
                ("m1/zz/sub/a/custom-regional.xml", "Mock Regional A"),
                ("m1/zz/sub/b/custom-regional.xml", "Mock Regional B"),
            )),
            encoding="utf-8",
        )
        path_a = sequence / "m1/zz/sub/a/custom-regional.xml"
        path_b = sequence / "m1/zz/sub/b/custom-regional.xml"
        path_a.write_text(mock_xml(second=False), encoding="utf-8")
        path_b.write_text(mock_xml(second=True), encoding="utf-8")
        for base in (path_a.parent, path_b.parent):
            (base / "docs/cover.txt").write_text("Mock cover text", encoding="utf-8")
            (base / "docs/admin.txt").write_text("Admin text", encoding="utf-8")
            (base / "docs/m1.txt").write_text("M1 text", encoding="utf-8")
        (sequence / "m2/summary.txt").write_text("Summary", encoding="utf-8")
        original_a = path_a.read_bytes()

        registry = mock_registry(with_adapter=True)
        window, model, state = self.load_window(root, regional_adapters=registry)
        module_one = self.module_one_item(self.sequence_item(state, "0000"))
        toc_items = [
            module_one.child(i) for i in range(module_one.childCount())
            if module_one.child(i).text(0).startswith("Regional Table of Contents")
        ]
        self.assertEqual(len(toc_items), 2)
        labels = [item.text(0) for item in toc_items]
        self.assertIn(
            "Regional Table of Contents (ZZ) - m1/zz/sub/a/custom-regional.xml", labels
        )
        self.assertIn(
            "Regional Table of Contents (ZZ) - m1/zz/sub/b/custom-regional.xml", labels
        )
        for item in toc_items:
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            self.assertEqual(payload.sequence_number, "0000")
            self.assertIsInstance(payload.node, DocumentNode)
        self.assertEqual(
            {Path(item.data(0, Qt.ItemDataRole.UserRole).node.document_path).resolve()
             for item in toc_items},
            {path_a.resolve(), path_b.resolve()},
        )

        window._open_document_from_tree(path_a.resolve(), toc_items[0].text(0))
        pane = window.document_tabs.currentWidget()
        self.assertIs(pane.viewer_stack.currentWidget(), pane.regional_toc)
        self.assertTrue(pane.regional_toc.loaded_regional)
        html = pane.regional_toc.overview.toHtml()
        self.assertIn("Regional Table of Contents (ZZ)", html)
        self.assertIn("Z: Mock Section One", html)
        self.assertIn("Mock Cover A", html)
        self.assertIn("Z: Admin Area", html)
        self.assertIn("Z: Mock M1", html)
        self.assertIn("M1 Doc", html)
        self.assertNotIn("Z: wrapper", html)
        self.assertNotIn("Applicant", html)
        titles = [title for title, _target, _error in pane.regional_toc._links]
        cover_index = titles.index("Mock Cover A")
        pane.regional_toc._open_link(QUrl("toc-doc:{}".format(cover_index)))
        expected = (path_a.parent / "docs/cover.txt").resolve()
        self.assertIn(window._document_key(expected), window._document_panes)
        cover_pane = window._document_panes[window._document_key(expected)]
        self.assertEqual(cover_pane.text_preview.toPlainText(), "Mock cover text")
        self.assertEqual(path_a.read_bytes(), original_a)

    def test_recognized_format_without_adapter_uses_generic_fallback(self):
        root = self.temp / "no_adapter"
        sequence = root / "0000"
        for folder in ("m1/zz", "m2"):
            (sequence / folder).mkdir(parents=True, exist_ok=True)
        (sequence / "index.xml").write_text(
            index_xml((("m1/zz/custom-regional.xml", "Mock Regional"),)),
            encoding="utf-8",
        )
        path = sequence / "m1/zz/custom-regional.xml"
        path.write_text(mock_xml(), encoding="utf-8")
        (sequence / "m1/zz/docs").mkdir()
        (sequence / "m1/zz/docs/cover.txt").write_text("cover", encoding="utf-8")
        (sequence / "m2/summary.txt").write_text("Summary", encoding="utf-8")

        registry = mock_registry(with_adapter=False)
        window, model, state = self.load_window(root, regional_adapters=registry)
        toc_items = self.regional_tree_items(state)
        self.assertEqual(len(toc_items), 1)
        self.assertEqual(toc_items[0].text(0), "Regional Table of Contents")
        payload = toc_items[0].data(0, Qt.ItemDataRole.UserRole)
        self.assertIsInstance(payload.node, DocumentNode)
        self.assertEqual(Path(payload.node.document_path).resolve(), path.resolve())
        window._open_document_from_tree(path.resolve(), "Mock Regional")
        pane = window.document_tabs.currentWidget()
        self.assertIs(pane.viewer_stack.currentWidget(), pane.regional_toc)
        self.assertTrue(pane.regional_toc.loaded_regional)
        self.assertTrue(pane.regional_toc.loaded_generic)
        html = pane.regional_toc.overview.toHtml()
        self.assertIn("Regional Table of Contents", html)
        self.assertIn("Mock Cover A", html)
        self.assertNotIn("zz-regional", pane.text_preview.toPlainText())


if __name__ == "__main__":
    unittest.main()
