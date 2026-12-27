"""Focused RXML-5 tests for indexed/unindexed folder classification."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop_app import (
    ApplicationLibraryPanel, EctdWindow, LifecycleTreeItem, NonEctdFolder,
)
from submission_model import load_submission
from test_regional_toc import mock_registry, mock_xml
from unindexed_classification import prune_unindexed_paths


def leaf(ident, href, title, operation="new"):
    return (
        '<leaf ID="{}" operation="{}" xlink:href="{}"><title>{}</title></leaf>'.format(
            ident, operation, href, title
        )
    )


def index_document(body, version="3.2"):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="{}">'
        '{}</ectd:ectd>'.format(version, body)
    )


US_SIMPLE_REGIONAL = (
    '<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda" '
    'xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="3.2.2">'
    '<m1-regional><m1-2-cover-letters>'
    '<leaf ID="cover" operation="new" xlink:href="docs/cover.txt">'
    '<title>Cover Letter</title></leaf>'
    '</m1-2-cover-letters></m1-regional></fda-regional:fda-regional>'
)


class UnindexedClassificationTests(unittest.TestCase):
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
            yield from UnindexedClassificationTests.walk(item.child(index))

    def load_window(self, root, regional_adapters=None, show_technical=False):
        window = self.make_window(regional_adapters)
        window.show_ectd_technical_files = show_technical
        model = load_submission(root)
        with patch.object(EctdWindow, "_start_summary_refresh"):
            window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        return window, model, state

    def unindexed_groups(self, state):
        return [
            item for item in self.walk(state.tree_item)
            if item.text(0).startswith("Unindexed Files and Folders")
        ]

    def group_items(self, group):
        folders = {}
        files = {}
        for item in self.walk(group):
            if item is group:
                continue
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, NonEctdFolder):
                folders[payload.path.resolve()] = item
            elif isinstance(payload, LifecycleTreeItem):
                files[payload.event.source_document.resolve()] = item
        return folders, files

    def group_for_root(self, state, root):
        target = root.resolve()
        for group in self.unindexed_groups(state):
            payload = group.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, NonEctdFolder) and payload.path.resolve() == target:
                return group
        return None

    @staticmethod
    def scan_paths(state):
        return {
            path.resolve()
            for paths in state.unindexed_content.values() for path in paths
        }

    def write_sequence(self, root, number, body, files=(), folders=()):
        sequence = root / number
        sequence.mkdir(parents=True, exist_ok=True)
        (sequence / "index.xml").write_text(index_document(body), encoding="utf-8")
        for folder in folders:
            (sequence / folder).mkdir(parents=True, exist_ok=True)
        for relative, text in files:
            path = sequence / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return sequence

    def test_prune_unindexed_paths_keeps_only_required_folders(self):
        root = Path("root")
        folders = {
            root / "keep" / "deep", root / "keep",
            root / "empty", root / "indexed_only" / "nested",
        }
        paths = folders | {root / "keep" / "deep" / "file.txt"}
        retained = prune_unindexed_paths(paths, is_folder=lambda path: path in folders)
        self.assertEqual(
            retained,
            {root / "keep" / "deep" / "file.txt", root / "keep" / "deep", root / "keep"},
        )

    def test_all_indexed_and_empty_folders_create_no_unindexed_group(self):
        root = self.temp / "all_indexed"
        root.mkdir()
        body = (
            '<m1-administrative-information-and-prescribing-information>'
            + leaf("cover", "m1/cover.txt", "Cover")
            + leaf("nested", "m1/indexed_only/deep/cover2.txt", "Indexed Nested")
            + '</m1-administrative-information-and-prescribing-information>'
            '<m2-common-technical-document-summaries><m2-2-introduction>'
            + leaf("summary", "m2/nested/summary.txt", "Summary")
            + '</m2-2-introduction></m2-common-technical-document-summaries>'
        )
        files = [
            ("m1/cover.txt", "Cover"),
            ("m1/indexed_only/deep/cover2.txt", "Inner"),
            ("m2/nested/summary.txt", "Summary"),
        ]
        folders = ["empty", "m1/empty_nested/deep", "m2/empty_top"]
        sequence = self.write_sequence(root, "0000", body, files, folders)
        originals = {
            path.relative_to(root): path.read_bytes()
            for path in root.rglob("*") if path.is_file()
        }
        window, model, state = self.load_window(root, show_technical=True)
        self.assertEqual(self.unindexed_groups(state), [])
        scanned = self.scan_paths(state)
        for folder in folders:
            self.assertNotIn((sequence / folder).resolve(), scanned)
            self.assertNotIn(
                (sequence / folder).resolve(), {path.parent for path in scanned}
            )
        self.assertNotIn((sequence / "m1/indexed_only/deep").resolve(), scanned)
        self.assertFalse(any(
            item.text(0).startswith("Unindexed Files and Folders")
            for item in self.walk(state.tree_item)
        ))
        self.assertEqual(originals, {
            path.relative_to(root): path.read_bytes()
            for path in root.rglob("*") if path.is_file()
        })

    def test_mixed_and_nested_unindexed_hierarchy_is_preserved(self):
        root = self.temp / "mixed"
        root.mkdir()
        body = (
            '<m2-common-technical-document-summaries><m2-2-introduction>'
            + leaf("indexed", "m2/indexed.txt", "Indexed")
            + leaf("only_indexed", "m2/indexed_sub/only_indexed.txt", "Only Indexed")
            + '</m2-2-introduction></m2-common-technical-document-summaries>'
        )
        files = [
            ("m2/indexed.txt", "Indexed"),
            ("m2/indexed_sub/only_indexed.txt", "Indexed"),
            ("m2/mixed_unindexed.txt", "Unindexed"),
            ("m2/nested/level2/deep_unindexed.txt", "Deep"),
        ]
        folders = ["m2/nested/empty_sibling", "m2/empty_top"]
        sequence = self.write_sequence(root, "0000", body, files, folders)
        window, model, state = self.load_window(root)
        group = self.group_for_root(state, sequence)
        self.assertIsNotNone(group)
        folders_found, files_found = self.group_items(group)
        self.assertEqual(
            set(folders_found),
            {
                (sequence / "m2").resolve(),
                (sequence / "m2/nested").resolve(),
                (sequence / "m2/nested/level2").resolve(),
            },
        )
        self.assertEqual(
            set(files_found),
            {
                (sequence / "m2/mixed_unindexed.txt").resolve(),
                (sequence / "m2/nested/level2/deep_unindexed.txt").resolve(),
            },
        )
        self.assertIs(
            folders_found[(sequence / "m2/nested/level2").resolve()].parent(),
            folders_found[(sequence / "m2/nested").resolve()],
        )
        self.assertIs(
            folders_found[(sequence / "m2/nested").resolve()].parent(),
            folders_found[(sequence / "m2").resolve()],
        )
        self.assertIs(
            folders_found[(sequence / "m2").resolve()].parent(), group
        )
        self.assertIs(
            files_found[(sequence / "m2/nested/level2/deep_unindexed.txt").resolve()].parent(),
            folders_found[(sequence / "m2/nested/level2").resolve()],
        )
        for item in folders_found.values():
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            self.assertIsNone(payload.event.event_date)
        scanned = self.scan_paths(state)
        self.assertNotIn((sequence / "m2/indexed.txt").resolve(), scanned)
        self.assertNotIn((sequence / "m2/indexed_sub").resolve(), scanned)
        self.assertNotIn((sequence / "m2/empty_top").resolve(), scanned)
        self.assertNotIn((sequence / "m2/nested/empty_sibling").resolve(), scanned)
        self.assertIn((sequence / "m2/nested/level2/deep_unindexed.txt").resolve(), scanned)

    def test_missing_and_duplicate_references_and_no_indexed_files(self):
        root = self.temp / "missing_duplicates"
        root.mkdir()
        body_zero = (
            '<m1-administrative-information-and-prescribing-information>'
            + leaf("dup1", "m1/dup/report.txt", "Report")
            + leaf("dup2", "m1/dup/report.txt", "Report Duplicate")
            + leaf("shared1", "m1/shared_mixed/report.txt", "Shared Report")
            + leaf("shared2", "m1/shared_mixed/report.txt", "Shared Report Duplicate")
            + leaf("missing", "m1/missing_folder/missing.pdf", "Missing")
            + '</m1-administrative-information-and-prescribing-information>'
        )
        seq0 = self.write_sequence(root, "0000", body_zero, [
            ("m1/dup/report.txt", "Report"),
            ("m1/shared_mixed/report.txt", "Shared"),
            ("m1/shared_mixed/extra.txt", "Extra"),
        ])
        (seq0 / "m1/missing_folder").mkdir(parents=True)
        body_one = (
            '<m2-common-technical-document-summaries><m2-2-introduction>'
            + leaf("missing", "missing/only.pdf", "Missing Only")
            + '</m2-2-introduction></m2-common-technical-document-summaries>'
        )
        seq1 = self.write_sequence(root, "0001", body_one, [
            ("raw/a.txt", "A"),
            ("raw/sub/b.txt", "B"),
            ("unindexed_root.txt", "Root Unindexed"),
        ])
        window, model, state = self.load_window(root)
        group_zero = self.group_for_root(state, seq0)
        self.assertIsNotNone(group_zero)
        folders_zero, files_zero = self.group_items(group_zero)
        self.assertEqual(
            set(folders_zero),
            {
                (seq0 / "m1").resolve(),
                (seq0 / "m1/shared_mixed").resolve(),
            },
        )
        self.assertEqual(set(files_zero), {(seq0 / "m1/shared_mixed/extra.txt").resolve()})
        group_one = self.group_for_root(state, seq1)
        self.assertIsNotNone(group_one)
        folders_one, files_one = self.group_items(group_one)
        self.assertEqual(
            set(folders_one),
            {(seq1 / "raw").resolve(), (seq1 / "raw/sub").resolve()},
        )
        self.assertEqual(
            set(files_one),
            {
                (seq1 / "raw/a.txt").resolve(),
                (seq1 / "raw/sub/b.txt").resolve(),
                (seq1 / "unindexed_root.txt").resolve(),
            },
        )
        scanned = self.scan_paths(state)
        self.assertNotIn((seq0 / "m1/dup").resolve(), scanned)
        self.assertNotIn((seq0 / "m1/missing_folder").resolve(), scanned)
        self.assertNotIn((seq1 / "missing").resolve(), scanned)

    def test_technical_file_visibility_preference_on_and_off(self):
        root = self.temp / "technical"
        root.mkdir()
        body = (
            '<m1-administrative-information-and-prescribing-information>'
            + leaf("regional", "m1/us/us-regional.xml", "US Regional")
            + '</m1-administrative-information-and-prescribing-information>'
        )
        sequence = self.write_sequence(root, "0000", body, [
            ("m1/us/us-regional.xml", US_SIMPLE_REGIONAL),
            ("m1/us/docs/cover.txt", "Cover"),
            ("util/index-md5.txt", "checksum"),
            ("m1/tech_only/schema.xsd", "<schema/>"),
            ("m1/us/defs/stylesheet.xsl", "<stylesheet/>"),
        ], folders=["util/empty_sub"])
        originals = {
            path.relative_to(root): path.read_bytes()
            for path in root.rglob("*") if path.is_file()
        }
        window, model, state = self.load_window(root, show_technical=False)
        self.assertEqual(self.unindexed_groups(state), [])

        window_on, model_on, state_on = self.load_window(root, show_technical=True)
        group = self.group_for_root(state_on, sequence)
        self.assertIsNotNone(group)
        folders, files = self.group_items(group)
        self.assertEqual(
            set(files),
            {
                (sequence / "util/index-md5.txt").resolve(),
                (sequence / "m1/tech_only/schema.xsd").resolve(),
                (sequence / "m1/us/defs/stylesheet.xsl").resolve(),
            },
        )
        self.assertEqual(
            set(folders),
            {
                (sequence / "util").resolve(),
                (sequence / "m1").resolve(),
                (sequence / "m1/tech_only").resolve(),
                (sequence / "m1/us").resolve(),
                (sequence / "m1/us/defs").resolve(),
            },
        )
        self.assertNotIn((sequence / "util/empty_sub").resolve(), folders)
        tooltips = "\n".join(
            item.toolTip(0) for item in self.walk(group)
        )
        self.assertNotIn("index.xml", tooltips)
        self.assertNotIn("us-regional.xml", tooltips)
        self.assertNotIn("cover.txt", tooltips)
        self.assertEqual(originals, {
            path.relative_to(root): path.read_bytes()
            for path in root.rglob("*") if path.is_file()
        })

    def test_case_differences_spaces_and_unicode_paths(self):
        root = self.temp / "unicode_case"
        root.mkdir()
        leaves = []
        files = []
        folders = []
        if os.name == "nt":
            leaves.append(leaf("case", "m2/CaseFolder/Report.TXT", "Case Document"))
            files.append(("m2/casefolder/report.txt", "Case"))
            files.append(("m2/casefolder/extra.txt", "Extra"))
        leaves.append(leaf(
            "unicode_indexed", "m2/Unicode%20Indexed/Caf%C3%A9.txt", "Indexed Unicode"
        ))
        files.append(("m2/Unicode Indexed/Café.txt", "Indexed Unicode"))
        files.append((
            "m2/日本語 Folder with spaces/Café résumé.txt", "Unindexed Unicode"
        ))
        body = (
            '<m2-common-technical-document-summaries><m2-2-introduction>'
            + "".join(leaves)
            + '</m2-2-introduction></m2-common-technical-document-summaries>'
        )
        sequence = self.write_sequence(root, "0000", body, files, folders)
        window, model, state = self.load_window(root)
        group = self.group_for_root(state, sequence)
        self.assertIsNotNone(group)
        folders_found, files_found = self.group_items(group)
        expected_files = {
            (sequence / "m2/日本語 Folder with spaces/Café résumé.txt").resolve(),
        }
        if os.name == "nt":
            expected_files.add((sequence / "m2/casefolder/extra.txt").resolve())
        self.assertEqual(set(files_found), expected_files)
        self.assertNotIn((sequence / "m2/Unicode Indexed").resolve(), folders_found)
        unicode_folder = (sequence / "m2/日本語 Folder with spaces").resolve()
        self.assertIn(unicode_folder, folders_found)
        self.assertIs(
            files_found[
                (sequence / "m2/日本語 Folder with spaces/Café résumé.txt").resolve()
            ].parent(),
            folders_found[unicode_folder],
        )
        if os.name == "nt":
            self.assertIn((sequence / "m2/casefolder").resolve(), folders_found)

    def test_multiple_regional_references_and_mock_non_us_adapter(self):
        root = self.temp / "mock_regional"
        root.mkdir()
        path_a = "m1/zz/sub/a/custom-regional.xml"
        path_b = "m5/zz/deep/nested/b/custom-regional.xml"
        body = (
            '<m1-administrative-information-and-prescribing-information>'
            + leaf("regional_a", path_a, "Mock Regional A")
            + leaf("regional_b", path_b, "Mock Regional B")
            + '</m1-administrative-information-and-prescribing-information>'
            '<m2-common-technical-document-summaries><m2-2-introduction>'
            + leaf("summary", "m2/summary.txt", "Summary")
            + '</m2-2-introduction></m2-common-technical-document-summaries>'
        )
        files = [
            (path_a, mock_xml(second=False)),
            ("m1/zz/sub/a/docs/cover.txt", "Mock Cover A"),
            ("m1/zz/sub/a/docs/admin.txt", "Admin A"),
            ("m1/zz/sub/a/docs/m1.txt", "M1 A"),
            ("m1/zz/sub/a/extra/keep.txt", "Keep A"),
            (path_b, mock_xml(second=True)),
            ("m5/zz/deep/nested/b/docs/cover.txt", "Mock Cover B"),
            ("m5/zz/deep/nested/b/docs/admin.txt", "Admin B"),
            ("m5/zz/deep/nested/b/docs/m1.txt", "M1 B"),
            ("m5/zz/deep/keep.txt", "Keep B"),
            ("m2/summary.txt", "Summary"),
        ]
        sequence = self.write_sequence(root, "0000", body, files)
        originals = {
            path.relative_to(root): path.read_bytes()
            for path in root.rglob("*") if path.is_file()
        }
        registry = mock_registry(with_adapter=True)
        window, model, state = self.load_window(root, regional_adapters=registry)
        toc_items = [
            item for item in self.walk(state.tree_item)
            if item.text(0).startswith("Regional Table of Contents")
        ]
        self.assertEqual(len(toc_items), 2)
        group = self.group_for_root(state, sequence)
        self.assertIsNotNone(group)
        folders, files_found = self.group_items(group)
        self.assertEqual(
            set(files_found),
            {
                (sequence / "m1/zz/sub/a/extra/keep.txt").resolve(),
                (sequence / "m5/zz/deep/keep.txt").resolve(),
            },
        )
        self.assertEqual(
            set(folders),
            {
                (sequence / "m1").resolve(),
                (sequence / "m1/zz").resolve(),
                (sequence / "m1/zz/sub").resolve(),
                (sequence / "m1/zz/sub/a").resolve(),
                (sequence / "m1/zz/sub/a/extra").resolve(),
                (sequence / "m5").resolve(),
                (sequence / "m5/zz").resolve(),
                (sequence / "m5/zz/deep").resolve(),
            },
        )
        self.assertNotIn((sequence / "m1/zz/sub/a/docs").resolve(), folders)
        self.assertNotIn((sequence / "m5/zz/deep/nested").resolve(), folders)
        self.assertNotIn((sequence / "m5/zz/deep/nested/b").resolve(), folders)
        scanned = self.scan_paths(state)
        for indexed_path in (
            "m1/zz/sub/a/custom-regional.xml",
            "m1/zz/sub/a/docs/cover.txt",
            "m5/zz/deep/nested/b/custom-regional.xml",
            "m5/zz/deep/nested/b/docs/cover.txt",
            "m2/summary.txt",
        ):
            self.assertNotIn((sequence / indexed_path).resolve(), scanned)
        self.assertEqual(originals, {
            path.relative_to(root): path.read_bytes()
            for path in root.rglob("*") if path.is_file()
        })

    def test_unsupported_and_unlinked_regional_xml_remain_discoverable(self):
        root = self.temp / "unsupported"
        root.mkdir()
        body = (
            '<m1-administrative-information-and-prescribing-information>'
            + leaf("eu", "m1/xx/eu-regional.xml", "EU Regional")
            + '</m1-administrative-information-and-prescribing-information>'
        )
        sequence = self.write_sequence(root, "0000", body, [
            ("m1/xx/eu-regional.xml", '<eu-regional xmlns="http://example.test/eu"/>'),
            ("m1/xx/docs/inside.txt", "Inside unsupported"),
            ("m1/yy/unlinked-regional.xml", '<other-regional xmlns="http://example.test/other"/>'),
            ("m1/yy/docs/inside2.txt", "Inside unlinked"),
        ])
        window, model, state = self.load_window(root, show_technical=False)
        self.assertFalse([
            item for item in self.walk(state.tree_item)
            if item.text(0).startswith("Regional Table of Contents")
        ])
        group = self.group_for_root(state, sequence)
        self.assertIsNotNone(group)
        folders, files = self.group_items(group)
        self.assertEqual(
            set(files),
            {
                (sequence / "m1/xx/docs/inside.txt").resolve(),
                (sequence / "m1/yy/docs/inside2.txt").resolve(),
            },
        )
        self.assertNotIn((sequence / "m1/xx/eu-regional.xml").resolve(), files)
        self.assertNotIn((sequence / "m1/yy/unlinked-regional.xml").resolve(), files)
        self.assertIn((sequence / "m1/yy").resolve(), folders)

        window_on, model_on, state_on = self.load_window(root, show_technical=True)
        group_on = self.group_for_root(state_on, sequence)
        self.assertIsNotNone(group_on)
        folders_on, files_on = self.group_items(group_on)
        self.assertEqual(
            set(files_on),
            {
                (sequence / "m1/xx/docs/inside.txt").resolve(),
                (sequence / "m1/yy/docs/inside2.txt").resolve(),
                (sequence / "m1/yy/unlinked-regional.xml").resolve(),
            },
        )
        self.assertNotIn((sequence / "m1/xx/eu-regional.xml").resolve(), files_on)
        self.assertIn((sequence / "m1/yy").resolve(), folders_on)
        window_on._open_document_from_tree(
            (sequence / "m1/xx/eu-regional.xml").resolve(), "EU Regional"
        )
        pane = window_on.document_tabs.currentWidget()
        self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
        self.assertFalse(pane.regional_toc.loaded_regional)


if __name__ == "__main__":
    unittest.main()
