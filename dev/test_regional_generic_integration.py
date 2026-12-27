"""Focused RXML-6C tests for generic regional XML viewer/Navigator integration.

All non-US fixtures are synthetic structural examples, not real authority
validation or real-world regulatory format claims.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QUrl, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from desktop_app import ApplicationLibraryPanel, EctdWindow, LifecycleTreeItem, NonEctdFolder
from ectd_toc import ECTD_INDEX_DOCUMENT_LABEL
from regional_toc_view import RegionalTocPreview
from submission_model import (
    DocumentNode, SectionNode, SubmissionNodeSelection, SubmissionSequence, load_submission,
)
from test_regional_toc import leaf, write_us_sequence


def index_xml(regional_hrefs=(), normal_m1=True):
    regional = "".join(
        leaf("reg{}".format(index), href, title, operation="new")
        for index, (href, title) in enumerate(regional_hrefs)
    )
    normal = (
        leaf("m1-admin", "m1/administrative.txt", "Administrative Note")
        if normal_m1 else ""
    )
    m1 = (
        "<m1-administrative-information-and-prescribing-information>"
        "{}{}</m1-administrative-information-and-prescribing-information>".format(
            normal, regional,
        )
    )
    m2 = (
        "<m2-common-technical-document-summaries><m2-2-introduction>"
        + leaf("summary", "m2/summary.txt", "Summary")
        + "</m2-2-introduction></m2-common-technical-document-summaries>"
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="3.2">'
        "{}{}</ectd:ectd>".format(m1, m2)
    )


def write_sequence(root, number="0000", index_text=None, files=()):
    sequence = root / number
    for folder in ("m1", "m2", "m3", "m4", "m5"):
        (sequence / folder).mkdir(parents=True, exist_ok=True)
    (sequence / "index.xml").write_text(
        index_text if index_text is not None else index_xml(), encoding="utf-8"
    )
    (sequence / "m1/administrative.txt").write_text("Admin note", encoding="utf-8")
    (sequence / "m2/summary.txt").write_text("Summary text", encoding="utf-8")
    for relative, text in files:
        path = sequence / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return sequence


def eu_xml(extra=""):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<eu-regional xmlns="http://example.test/synthetic/eu" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="3.2">'
        "<submission-metadata><company-name>Synthetic European Applicant"
        "</company-name><sequence-number>0000</sequence-number>"
        "</submission-metadata>"
        '<m1-regional><regional-section title="Synthetic EU Cover Letters">'
        '<document xlink:href="docs/eu-cover.pdf"><title>EU Cover Letter</title>'
        "</document>"
        '<document xlink:href="docs/eu-application.pdf"><title>EU Application Form</title>'
        "</document>"
        "</regional-section></m1-regional>{}</eu-regional>".format(extra)
    )


def canada_xml():
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<canada-regional xmlns="http://example.test/synthetic/ca" '
        'xmlns:xlink="http://www.w3.org/1999/xlink">'
        "<envelope><product-name>Synthetic Maple Product</product-name></envelope>"
        '<module-one><regional-group title="Synthetic CA Administrative">'
        '<document xlink:href="docs/ca-cover.txt"><title>CA Cover</title></document>'
        '<document xlink:href="docs/ca-form.txt"><title>CA Application Form</title>'
        "</document></regional-group></module-one></canada-regional>"
    )


def unfamiliar_xml():
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<zephyr-index xmlns="urn:example:synthetic:zephyr" '
        'xmlns:link="http://www.w3.org/1999/xlink">'
        "<header><sponsor>Synthetic Unfamiliar Sponsor</sponsor></header>"
        "<m1-organization>"
        '<unknown-section title="Zephyr Administrative Area">'
        '<entry link:href="docs/zephyr-cover.txt"><title>Zephyr Cover</title></entry>'
        '<entry link:href="docs/zephyr-note.txt"><title>Zephyr Note</title></entry>'
        "</unknown-section>"
        '<mystery-block title="Unfamiliar Notes">'
        '<entry link:href="docs/zephyr-extra.txt"><title>Zephyr Extra</title></entry>'
        "</mystery-block>"
        "</m1-organization></zephyr-index>"
    )


def simple_generic_xml(label, documents):
    entries = "".join(
        '<entry xlink:href="docs/{}.txt"><title>{} Document</title></entry>'.format(
            name, name,
        )
        for name in documents
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<custom-backbone xmlns="urn:example:synthetic:multi" '
        'xmlns:xlink="http://www.w3.org/1999/xlink">'
        "<meta><owner>Synthetic Multi Sponsor</owner></meta>"
        '<m1-custom><group title="{}">{}</group></m1-custom>'
        "</custom-backbone>".format(label, entries)
    )


def safety_xml():
    def doc(attribute, value, title):
        return '<document {}="{}"><title>{}</title></document>'.format(
            attribute, value, title,
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<unknown-safety-backbone xmlns="urn:example:synthetic:safety" '
        'xmlns:xlink="http://www.w3.org/1999/xlink">'
        '<m1-safety title="Synthetic Link Safety">'
        + doc("xlink:href", "docs/ok.txt", "Safe Document")
        + doc("xlink:href", "docs/missing.pdf", "Missing Document")
        + doc("xlink:href", "https://example.test/remote.pdf", "Remote Document")
        + doc("xlink:href", "/absolute/secret.pdf", "Absolute Document")
        + doc("xlink:href", "../../../outside.pdf", "Escaping Document")
        + doc("xlink:href", "../../../0000/m2/summary.txt", "Cross Sequence Document")
        + doc("ref", "docs/ambiguous.pdf", "Ambiguous Reference")
        + "</m1-safety></unknown-safety-backbone>"
    )


class GenericRegionalIntegrationTests(unittest.TestCase):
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

    def make_window(self):
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings)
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
            yield from GenericRegionalIntegrationTests.walk(item.child(index))

    def load_window(self, root, show_technical=False):
        window = self.make_window()
        window.show_ectd_technical_files = show_technical
        model = load_submission(root)
        with patch.object(EctdWindow, "_start_summary_refresh"):
            window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        return window, model, state

    @staticmethod
    def sequence_item(state, number="0000"):
        return next(
            item for item in GenericRegionalIntegrationTests.walk(state.tree_item)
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
        items = []
        for item in self.walk(state.tree_item):
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if (isinstance(payload, SubmissionNodeSelection)
                    and isinstance(payload.node, DocumentNode)
                    and (payload.node.metadata.attributes or {}).get("ID")
                    == "regional-toc"):
                items.append(item)
        return items

    def tree_document_paths(self, state):
        paths = []
        for item in self.walk(state.tree_item):
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if (isinstance(payload, SubmissionNodeSelection)
                    and isinstance(payload.node, DocumentNode)
                    and payload.node.document_path is not None):
                paths.append(Path(payload.node.document_path).resolve())
        return paths

    def unindexed_text(self, state, *, tooltips=True):
        chunks = []
        for group in self.walk(state.tree_item):
            if group.text(0).startswith("Unindexed Files and Folders"):
                for item in self.walk(group):
                    chunks.append(item.text(0))
                    if tooltips:
                        chunks.append(item.toolTip(0))
        return "\n".join(chunks)

    def assert_neutral_toc_title(self, html):
        self.assertIn("Regional Table of Contents", html)
        for forbidden in ("(US)", "(EU)", "(Canada)", "(CA)", "(Japan)", "(ZZ)"):
            self.assertNotIn("Regional Table of Contents " + forbidden, html)

    def assert_toc_placement(self, sequence_item):
        module_one = self.module_one_item(sequence_item)
        self.assertIsNotNone(module_one)
        self.assertEqual(
            module_one.child(0).data(0, Qt.ItemDataRole.UserRole).node.metadata.attributes.get("ID"),
            "regional-toc",
        )
        sequence_children = [
            sequence_item.child(i).text(0)
            for i in range(sequence_item.childCount())
        ]
        module_one_index = sequence_children.index("Module 1: Administrative Information")
        toc_index = sequence_children.index(ECTD_INDEX_DOCUMENT_LABEL)
        self.assertEqual(toc_index, module_one_index + 1)

    def test_eu_style_synthetic_xml_generic_viewer_metadata_and_links(self):
        root = self.temp / "synthetic_eu"
        root.mkdir()
        regional = "m1/eu/eu-regional.xml"
        sequence = write_sequence(
            root,
            index_text=index_xml(((regional, "Synthetic EU Backbone"),)),
            files=(
                (regional, eu_xml()),
                ("m1/eu/docs/eu-cover.pdf", "EU cover text"),
                ("m1/eu/docs/eu-application.pdf", "EU application text"),
            ),
        )
        regional_path = (sequence / regional).resolve()
        original_bytes = regional_path.read_bytes()
        window, _model, state = self.load_window(root)
        sequence_item = self.sequence_item(state)
        toc_items = self.regional_tree_items(state)
        self.assertEqual(len(toc_items), 1)
        self.assertEqual(toc_items[0].text(0), "Regional Table of Contents")
        payload = toc_items[0].data(0, Qt.ItemDataRole.UserRole)
        self.assertEqual(Path(payload.node.document_path).resolve(), regional_path)
        self.assertEqual(payload.sequence_number, "0000")
        self.assert_toc_placement(sequence_item)
        module_one = self.module_one_item(sequence_item)
        self.assertTrue(any(
            module_one.child(i).text(0) == "Administrative Note"
            for i in range(module_one.childCount())
        ))
        self.assertEqual(
            self.tree_document_paths(state).count(regional_path), 1
        )

        window._open_document_from_tree(regional_path, "Regional Table of Contents")
        pane = window.document_tabs.currentWidget()
        self.assertIs(pane.viewer_stack.currentWidget(), pane.regional_toc)
        self.assertTrue(pane.regional_toc.loaded_generic)
        self.assertTrue(pane.regional_toc.loaded_regional)
        self.assertEqual(pane.regional_toc.tabText(0), "Table of Contents")
        self.assertEqual(pane.regional_toc.tabText(1), "View Source")
        html = pane.regional_toc.overview.toHtml()
        self.assert_neutral_toc_title(html)
        for expected in ("Synthetic EU Cover Letters", "EU Cover Letter",
                         "EU Application Form", "Company Name",
                         "Synthetic European Applicant"):
            self.assertIn(expected, html)
        self.assertNotIn("Food and Drug Administration", html)
        self.assertNotIn("Regulatory validation", html)
        self.assertIn("EU Cover Letter", [title for title, _t, _e in pane.regional_toc._links])
        self.assertEqual(
            pane.regional_toc.source.toPlainText().strip(),
            regional_path.read_text(encoding="utf-8").strip(),
        )
        self.assertEqual(regional_path.read_bytes(), original_bytes)

    def test_canadian_style_synthetic_xml_different_filename_namespace_layout(self):
        root = self.temp / "synthetic_ca"
        root.mkdir()
        regional = "m1/canada-nested/deep/custom-envelope.xml"
        sequence = write_sequence(
            root,
            index_text=index_xml(((regional, "Synthetic CA Backbone"),)),
            files=(
                (regional, canada_xml()),
                ("m1/canada-nested/deep/docs/ca-cover.txt", "CA cover"),
                ("m1/canada-nested/deep/docs/ca-form.txt", "CA form"),
            ),
        )
        regional_path = (sequence / regional).resolve()
        window, _model, state = self.load_window(root)
        toc_items = self.regional_tree_items(state)
        self.assertEqual(len(toc_items), 1)
        self.assertEqual(toc_items[0].text(0), "Regional Table of Contents")
        window._open_document_from_tree(regional_path, "Regional Table of Contents")
        pane = window.document_tabs.currentWidget()
        html = pane.regional_toc.overview.toHtml()
        self.assert_neutral_toc_title(html)
        for expected in ("Synthetic CA Administrative", "CA Cover",
                         "CA Application Form", "Product Name",
                         "Synthetic Maple Product"):
            self.assertIn(expected, html)
        self.assertTrue(pane.regional_toc.loaded_generic)

    def test_unfamiliar_synthetic_xml_unknown_elements_and_neutral_label(self):
        root = self.temp / "synthetic_unknown"
        root.mkdir()
        regional = "m1/unknown/backbone-entry.xml"
        sequence = write_sequence(
            root,
            index_text=index_xml(((regional, "Unfamiliar Structure"),)),
            files=(
                (regional, unfamiliar_xml()),
                ("m1/unknown/docs/zephyr-cover.txt", "Zephyr cover"),
                ("m1/unknown/docs/zephyr-note.txt", "Zephyr note"),
                ("m1/unknown/docs/zephyr-extra.txt", "Zephyr extra"),
            ),
        )
        regional_path = (sequence / regional).resolve()
        window, _model, state = self.load_window(root)
        toc_items = self.regional_tree_items(state)
        self.assertEqual(len(toc_items), 1)
        self.assertEqual(toc_items[0].text(0), "Regional Table of Contents")
        window._open_document_from_tree(regional_path, "Regional Table of Contents")
        pane = window.document_tabs.currentWidget()
        html = pane.regional_toc.overview.toHtml()
        self.assert_neutral_toc_title(html)
        for expected in ("Zephyr Administrative Area", "Unfamiliar Notes",
                         "Zephyr Cover", "Zephyr Note", "Zephyr Extra",
                         "Sponsor", "Synthetic Unfamiliar Sponsor"):
            self.assertIn(expected, html)
        self.assertNotIn("Food and Drug Administration", html)

    def test_multiple_candidates_duplicate_suppression_and_placement(self):
        root = self.temp / "synthetic_multi"
        root.mkdir()
        first = "m1/a/one-backbone.xml"
        second = "m1/b/two-backbone.xml"
        sequence = write_sequence(
            root,
            index_text=index_xml((
                (first, "First Backbone"),
                (second, "Second Backbone"),
            )),
            files=(
                (first, simple_generic_xml("First Group", ("one-a", "one-b"))),
                (second, simple_generic_xml("Second Group", ("two-a", "two-b"))),
                ("m1/a/docs/one-a.txt", "One A"),
                ("m1/a/docs/one-b.txt", "One B"),
                ("m1/b/docs/two-a.txt", "Two A"),
                ("m1/b/docs/two-b.txt", "Two B"),
            ),
        )
        window, _model, state = self.load_window(root)
        sequence_item = self.sequence_item(state)
        toc_items = self.regional_tree_items(state)
        self.assertEqual(len(toc_items), 2)
        labels = [item.text(0) for item in toc_items]
        self.assertEqual(labels, [
            "Regional Table of Contents - m1/a/one-backbone.xml",
            "Regional Table of Contents - m1/b/two-backbone.xml",
        ])
        self.assertEqual(
            [Path(item.data(0, Qt.ItemDataRole.UserRole).node.document_path).resolve()
             for item in toc_items],
            [(sequence / first).resolve(), (sequence / second).resolve()],
        )
        self.assert_toc_placement(sequence_item)
        module_one = self.module_one_item(sequence_item)
        self.assertEqual(module_one.child(0).text(0), labels[0])
        self.assertEqual(module_one.child(1).text(0), labels[1])
        candidate_paths = {(sequence / first).resolve(), (sequence / second).resolve()}
        occurrences = [
            path for path in self.tree_document_paths(state)
            if path in candidate_paths
        ]
        self.assertEqual(sorted(occurrences), sorted(candidate_paths))
        self.assertTrue(any(
            item.text(0) == "Administrative Note" for item in self.walk(sequence_item)
        ))
        self.assertEqual(len(self.regional_tree_items(state)), 2)

    def test_link_security_missing_ambiguous_and_cross_sequence_warnings(self):
        root = self.temp / "synthetic_safety"
        root.mkdir()
        # A real file exists in another sequence, but it must remain unsupported.
        write_sequence(root, "0000", files=())
        regional = "m1/safety/safety-backbone.xml"
        sequence = write_sequence(
            root,
            "0001",
            index_text=index_xml(((regional, "Safety Backbone"),)),
            files=(
                (regional, safety_xml()),
                ("m1/safety/docs/ok.txt", "Safe document text"),
            ),
        )
        regional_path = (sequence / regional).resolve()
        window, _model, state = self.load_window(root)
        self.assertEqual(len(self.regional_tree_items(state)), 1)
        window._open_document_from_tree(regional_path, "Regional Table of Contents")
        pane = window.document_tabs.currentWidget()
        html = pane.regional_toc.overview.toHtml()
        self.assertIn("Cross-sequence references are not supported", html)
        self.assertIn("not clickable", html)
        self.assertIn("ambiguous", html.casefold())
        titles = [title for title, _target, _error in pane.regional_toc._links]
        self.assertIn("Safe Document", titles)
        self.assertIn("Missing Document", titles)
        for blocked in ("Remote Document", "Absolute Document",
                        "Escaping Document", "Cross Sequence Document",
                        "Ambiguous Reference"):
            self.assertNotIn(blocked, titles)
        html = pane.regional_toc.overview.toHtml()
        for preserved in ("Remote Document", "Absolute Document",
                          "Escaping Document", "Ambiguous Reference",
                          "https://example.test/remote.pdf",
                          "/absolute/secret.pdf"):
            self.assertIn(preserved, html)

        safe_index = titles.index("Safe Document")
        pane.regional_toc._open_link(QUrl("toc-doc:{}".format(safe_index)))
        expected_safe = (sequence / "m1/safety/docs/ok.txt").resolve()
        self.assertIn(window._document_key(expected_safe), window._document_panes)
        safe_pane = window._document_panes[window._document_key(expected_safe)]
        self.assertEqual(safe_pane.text_preview.toPlainText(), "Safe document text")

        missing_index = titles.index("Missing Document")
        with patch.object(QMessageBox, "warning") as warning:
            pane.regional_toc._open_link(QUrl("toc-doc:{}".format(missing_index)))
        warning.assert_called_once()
        self.assertEqual(warning.call_args.args[1], "Document Not Found")
        self.assertIn("missing.pdf", warning.call_args.args[2])

    def test_unrelated_technical_xml_retains_existing_viewer(self):
        root = self.temp / "synthetic_unrelated"
        root.mkdir()
        unrelated = "m1/unrelated.xml"
        form = "m1/form.xml"
        sequence = write_sequence(
            root,
            index_text=index_xml(normal_m1=True),
            files=(
                (unrelated, "<config><value>42</value></config>"),
                (form, '<form xmlns:xlink="http://www.w3.org/1999/xlink">'
                       '<field xlink:href="docs/form.pdf"/></form>'),
                ("m1/docs/form.pdf", "form data"),
                ("m1/define.xml", "<ODM/>"),
                ("m1/util/helper.xml", "<config><x>1</x></config>"),
                ("m1/schema/test.xsd", "<xs:schema/>"),
                ("m1/styles/test.xsl", "<xsl:stylesheet/>"),
            ),
        )
        window, _model, state = self.load_window(root, show_technical=True)
        self.assertEqual(self.regional_tree_items(state), [])
        for relative in (unrelated, form, "m1/define.xml", "m1/util/helper.xml"):
            path = (sequence / relative).resolve()
            window._open_document_from_tree(path, path.name)
            pane = window.document_tabs.currentWidget()
            self.assertFalse(pane.regional_toc.loaded_generic)
            self.assertIsNot(pane.viewer_stack.currentWidget(), pane.regional_toc)
            window._close_document_tab(window.document_tabs.indexOf(pane))

    def test_physical_modulen_one_candidate_unindexed_docs_not_promoted(self):
        root = self.temp / "synthetic_physical"
        root.mkdir()
        regional = "M1/Nested/Deep/regionless-backbone.xml"
        sequence = write_sequence(
            root,
            index_text=index_xml(normal_m1=True),
            files=(
                (regional, simple_generic_xml("Physical Group", ("phys-a", "phys-b"))),
                ("M1/Nested/Deep/docs/phys-a.txt", "Physical A"),
                ("M1/Nested/Deep/docs/phys-b.txt", "Physical B"),
            ),
        )
        regional_path = (sequence / regional).resolve()
        window, _model, state = self.load_window(root, show_technical=True)
        toc_items = self.regional_tree_items(state)
        self.assertEqual(len(toc_items), 1)
        self.assertEqual(toc_items[0].text(0), "Regional Table of Contents")
        self.assertEqual(
            Path(toc_items[0].data(0, Qt.ItemDataRole.UserRole).node.document_path).resolve(),
            regional_path,
        )
        window._open_document_from_tree(regional_path, "Regional Table of Contents")
        pane = window.document_tabs.currentWidget()
        self.assertTrue(pane.regional_toc.loaded_generic)
        html = pane.regional_toc.overview.toHtml()
        self.assertIn("Physical Group", html)
        unindexed = self.unindexed_text(state)
        self.assertNotIn("regionless-backbone.xml", unindexed)
        self.assertIn("phys-a.txt", unindexed)
        self.assertIn("phys-b.txt", unindexed)

    def test_technical_file_preference_and_dedicated_toc_not_unindexed(self):
        root = self.temp / "synthetic_technical"
        root.mkdir()
        regional = "m1/region/eu-regional.xml"
        sequence = write_sequence(
            root,
            index_text=index_xml(((regional, "Synthetic Regional"),)),
            files=(
                (regional, eu_xml()),
                ("m1/region/docs/eu-cover.pdf", "EU cover"),
                ("m1/region/docs/eu-application.pdf", "EU application"),
                ("m1/region/notes.txt", "Unindexed notes"),
                ("util/helper.txt", "Technical helper"),
            ),
        )
        for show_technical in (False, True):
            window, _model, state = self.load_window(root, show_technical=show_technical)
            self.assertEqual(len(self.regional_tree_items(state)), 1)
            unindexed = self.unindexed_text(state)
            self.assertNotIn("eu-regional.xml", unindexed)
            self.assertIn("notes.txt", unindexed)
            if show_technical:
                self.assertIn("helper.txt", unindexed)
                self.assertIn("eu-cover.pdf", unindexed)
            else:
                self.assertNotIn("helper.txt", unindexed)

    def test_us_behavior_model_and_source_xml_unchanged_with_generic_sequence(self):
        root = self.temp / "synthetic_coexist"
        root.mkdir()
        us_sequence = write_us_sequence(root, "0000")
        generic_rel = "m1/custom/generic-backbone.xml"
        generic_sequence = write_sequence(
            root,
            "0001",
            index_text=index_xml(((generic_rel, "Generic Backbone"),)),
            files=(
                (generic_rel, simple_generic_xml("Generic Group", ("g-a", "g-b"))),
                ("m1/custom/docs/g-a.txt", "G A"),
                ("m1/custom/docs/g-b.txt", "G B"),
            ),
        )
        index_before = (generic_sequence / "index.xml").read_bytes()
        regional_before = (generic_sequence / generic_rel).read_bytes()
        us_index_before = (us_sequence / "index.xml").read_bytes()
        window, model, state = self.load_window(root, show_technical=True)
        us_item = self.sequence_item(state, "0000")
        generic_item = self.sequence_item(state, "0001")
        us_module_one = self.module_one_item(us_item)
        self.assertEqual(
            us_module_one.child(0).text(0), "Regional Table of Contents (US)"
        )
        generic_module_one = self.module_one_item(generic_item)
        self.assertEqual(
            generic_module_one.child(0).text(0), "Regional Table of Contents"
        )
        us_sequence = next(
            sequence for sequence in model.sequences if sequence.number == "0000"
        )
        generic_model_sequence = next(
            sequence for sequence in model.sequences if sequence.number == "0001"
        )
        us_expanded_titles = [
            node.title for node in self.walk_model(us_sequence.nodes)
            if isinstance(node, DocumentNode)
        ]
        self.assertIn("Cover Letter", us_expanded_titles)
        generic_model_docs = [
            Path(node.document_path).resolve() for node in self.walk_model(generic_model_sequence.nodes)
            if isinstance(node, DocumentNode) and node.document_path is not None
        ]
        self.assertIn((generic_sequence / generic_rel).resolve(), generic_model_docs)
        window._open_document_from_tree(
            (generic_sequence / generic_rel).resolve(), "Regional Table of Contents"
        )
        pane = window.document_tabs.currentWidget()
        self.assertTrue(pane.regional_toc.loaded_generic)
        self.assertEqual((generic_sequence / "index.xml").read_bytes(), index_before)
        self.assertEqual((generic_sequence / generic_rel).read_bytes(), regional_before)
        self.assertEqual((us_sequence.folder_path / "index.xml").read_bytes(), us_index_before)

    @staticmethod
    def walk_model(nodes):
        for node in nodes:
            yield node
            if isinstance(node, SectionNode):
                yield from GenericRegionalIntegrationTests.walk_model(node.children)


if __name__ == "__main__":
    unittest.main()
