import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QSettings, QSize, Qt
from PySide6.QtGui import QHelpEvent, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem, QToolTip

from desktop_app import ApplicationLibraryPanel, DmsNavigationDocument, DmsNavigationSource, EctdWindow
from dms_connector import DocumentIdentity
from dms_sources import DmsReference, DmsSource, DmsSourceStore, SourceDate
from node_classification import NavigatorNode, NodeType, classifyNode
from node_icons import getDmsDocumentIcon, getNodeIcon
from submission_model import (
    DocumentNode, NodeMetadata, SectionNode, SubmissionModel, SubmissionSequence,
)


class NodeClassificationTests(unittest.TestCase):
    def test_extensions_are_case_insensitive_and_use_the_actual_file_name(self):
        types = {
            NodeType.PDF: ("pdf",),
            NodeType.XML: ("xml",),
            NodeType.EMAIL: ("msg", "eml"),
            NodeType.WORD: ("doc", "docx"),
            NodeType.EXCEL: ("xls", "xlsx"),
            NodeType.POWERPOINT: ("ppt", "pptx"),
            NodeType.IMAGE: ("png", "jpg", "jpeg", "gif", "tif", "tiff"),
            NodeType.ZIP: ("zip",),
        }
        for expected, extensions in types.items():
            for extension in extensions:
                with self.subTest(extension=extension):
                    self.assertEqual(classifyNode(NavigatorNode(
                        r"C:\submission\folder.with.dots\record." + extension.upper(),
                    )), expected)
        for name in ("", "record", "report.pdf.backup", ".xml", "data.xpt"):
            with self.subTest(name=name):
                self.assertEqual(classifyNode(NavigatorNode(name)), NodeType.UNKNOWN)

    def test_only_parsed_ectd_context_marks_folders_yellow(self):
        for number in ("0000", "0001", "0002", "9999"):
            self.assertEqual(classifyNode(NavigatorNode(
                is_folder=True, sequence_number=number,
            )), NodeType.ECTD_FOLDER)
        for module in ("m1", "m2", "m3", "m4", "m5", "M1-REGIONAL", "m3-quality"):
            for context in ((module,), (module, "custom-study", "reports")):
                with self.subTest(context=context):
                    self.assertEqual(classifyNode(NavigatorNode(
                        is_folder=True, ectd_sections=context,
                    )), NodeType.ECTD_FOLDER)
        for name in ("0000", "m1", "m3-quality", "report.pdf", "Submissions Planning"):
            self.assertEqual(classifyNode(NavigatorNode(
                name, is_folder=True,
            )), NodeType.FOLDER)
        for number in ("000", "00000", "abcd"):
            self.assertEqual(classifyNode(NavigatorNode(
                is_folder=True, sequence_number=number,
            )), NodeType.FOLDER)
        for context in (("m6",), ("m10",), ("extra", "m3-quality")):
            self.assertEqual(classifyNode(NavigatorNode(
                is_folder=True, ectd_sections=context,
            )), NodeType.FOLDER)


class NodeIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_distinct_icons_render_at_consistent_sizes_and_are_cached(self):
        nodes = [
            NavigatorNode(is_folder=True, sequence_number="0000"),
            NavigatorNode(is_folder=True),
            NavigatorNode(is_folder=True, is_planned=True),
            *(NavigatorNode("file." + suffix) for suffix in (
                "pdf", "xml", "eml", "docx", "xlsx", "pptx", "png", "zip", "xpt",
            )),
        ]
        pixels = []
        for node in nodes:
            icon = getNodeIcon(node)
            self.assertFalse(icon.isNull())
            self.assertEqual(icon.cacheKey(), getNodeIcon(node).cacheKey())
            for size in (16, 20, 24, 32, 48):
                image = icon.pixmap(QSize(size, size)).toImage()
                self.assertEqual(image.size(), QSize(size, size))
                self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
            image = icon.pixmap(QSize(16, 16)).toImage()
            pixels.append(tuple(image.pixel(x, y) for y in range(16) for x in range(16)))
        self.assertEqual(len(set(pixels)), len(nodes))
        yellow = getNodeIcon(nodes[0]).pixmap(16, 16).toImage().pixelColor(8, 10)
        gray = getNodeIcon(nodes[1]).pixmap(16, 16).toImage().pixelColor(8, 10)
        blue = getNodeIcon(nodes[2]).pixmap(16, 16).toImage().pixelColor(8, 10)
        self.assertGreater(yellow.red(), yellow.blue() + 80)
        self.assertLess(abs(gray.red() - gray.blue()), 15)
        self.assertGreater(blue.blue(), blue.red() + 50)
        pdf = getNodeIcon(nodes[3]).pixmap(16, 16).toImage().pixelColor(2, 8)
        self.assertGreater(pdf.red(), pdf.green() + 80)

    def test_dms_icons_reuse_full_size_format_icons(self):
        for file_format in ("PDF", "Microsoft Word", "Microsoft Excel", "XML", "ZIP Archive", "Unknown"):
            node = NavigatorNode(file_format=file_format)
            icon = getDmsDocumentIcon(node)
            self.assertEqual(icon.cacheKey(), getDmsDocumentIcon(node).cacheKey())
            for size in (16, 20, 24):
                gap = max(1, round(size / 8))
                image = icon.pixmap(QSize(2 * size + gap, size)).toImage()
                original = getNodeIcon(node).pixmap(size, size).toImage()
                self.assertEqual(image.size(), QSize(2 * size + gap, size))
                self.assertEqual(image.pixelColor(size, size // 2).alpha(), 0)
                self.assertEqual(
                    [image.pixel(x + size + gap, y) for y in range(size) for x in range(size)],
                    [original.pixel(x, y) for y in range(size) for x in range(size)],
                )
                database = image.pixelColor(size // 2, size // 2)
                self.assertGreater(database.blue(), database.red())

    def test_dms_navigator_formats_tooltips_and_local_icons(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            product_path = root / "product"
            product_path.mkdir()
            product = SubmissionModel(product_path, "Product", "Not provided", [],
                                      workspace_product=True, product_name="Product")
            settings = QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)
            settings.setValue("license/tier", "professional")
            cases = (
                ("pdf", "Misleading.docx", {"mime_type": "application/pdf"}, "PDF"),
                ("word", "Misleading.pdf", {"mimeType": "application/octet-stream",
                                            "file_name": r"C:\remote\report.DOCM"}, "Microsoft Word"),
                ("excel", "Spreadsheet", {"file_format": "xlsx"}, "Microsoft Excel"),
                ("xml", "schema.XML", {}, "XML"),
                ("zip", "Archive", {"content_type": "application/zip; charset=binary"}, "ZIP Archive"),
                ("email", "Letter.eml", {}, "EML Email"),
                ("unknown", "Unidentified", {}, "Unknown"),
            )
            references = tuple(DmsReference(
                DocumentIdentity("profile", "system", "repository", identifier),
                title, metadata,
                (() if identifier == "unknown" else (
                    SourceDate("2020-01-01", "/date", "unspecified", "UNKNOWN", "source", "2020-01-01"),)),
            ) for identifier, title, metadata, _format in cases)
            source = DmsSource("profile", "system", "repository", "Remote DMS", references)
            other_reference = DmsReference(
                DocumentIdentity("other", "vendor", "repo2", "one"), "other.xlsx",
                {}, (SourceDate("2020-01-01", "/date", "unspecified", "UNKNOWN", "source", "2020-01-01"),),
            )
            other_source = DmsSource("other", "vendor", "repo2", "Other DMS", (other_reference,))
            DmsSourceStore(settings).save(product_path, [source, other_source], secrets=())
            with patch.object(ApplicationLibraryPanel, "scan"), \
                 patch.object(EctdWindow, "_schedule_document_index"), \
                 patch.object(EctdWindow, "_start_summary_refresh"):
                window = EctdWindow(settings=settings)
                try:
                    window._load_library_application(product)
                    window.resize(1100, 700)
                    window.show()
                    state = window._loaded_applications[window._application_key(product)]
                    source_item = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                                       if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                                                     DmsNavigationSource)
                                       and state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole).source == source)
                    other_item = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                                      if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                                                    DmsNavigationSource)
                                      and state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole).source == other_source)
                    self.assertEqual(other_item.child(0).icon(0).cacheKey(),
                                     getDmsDocumentIcon(NavigatorNode(file_format="Microsoft Excel")).cacheKey())
                    state.tree_item.setExpanded(True)
                    source_item.setExpanded(True)
                    window._refresh_navigator_projection()
                    QTest.qWait(30)
                    model, tree = window.navigator_model, window.navigator_tree
                    delegate = tree.itemDelegate()
                    for i, (_identifier, _title, _metadata, file_format) in enumerate(cases):
                        item = source_item.child(i)
                        icon_format = "Email" if file_format == "EML Email" else file_format
                        self.assertEqual(item.icon(0).cacheKey(),
                                         getDmsDocumentIcon(NavigatorNode(file_format=icon_format)).cacheKey())
                        index = model.mapFromSource(window.tree.indexFromItem(item))
                        self.assertTrue(index.isValid())
                        option = QStyleOptionViewItem()
                        option.rect = tree.visualRect(index)
                        option.decorationSize = tree.iconSize()
                        option.widget = tree
                        styled = QStyleOptionViewItem(option)
                        with patch.object(Path, "resolve", side_effect=AssertionError("filesystem access")), \
                             patch.object(Path, "stat", side_effect=AssertionError("filesystem access")), \
                             patch.object(Path, "open", side_effect=AssertionError("filesystem access")), \
                             patch("socket.socket.connect", side_effect=AssertionError("network access")):
                            delegate.initStyleOption(styled, index)
                            pixmap = QPixmap(option.rect.size())
                            pixmap.fill(Qt.GlobalColor.transparent)
                            painter = QPainter(pixmap)
                            delegate.paint(painter, option, index)
                            painter.end()
                        self.assertEqual(styled.decorationSize, QSize(34, 16))
                        decoration = tree.style().subElementRect(
                            QStyle.SubElement.SE_ItemViewItemDecoration, styled, tree)
                        text_rect = tree.style().subElementRect(
                            QStyle.SubElement.SE_ItemViewItemText, styled, tree)
                        self.assertLess(decoration.right(), text_rect.left())
                        if i == 0:
                            rendered = tree.viewport().grab().toImage()
                            blue = rendered.pixelColor(decoration.left() + 8, decoration.top() + 8)
                            self.assertGreater(blue.blue(), blue.red())
                        for offset, expected in ((8, ("Remote DMS", "repository")),
                                                 (26, ("Format:", file_format))):
                            position = QPoint(decoration.left() + offset, decoration.center().y())
                            event = QHelpEvent(QEvent.Type.ToolTip, position, tree.viewport().mapToGlobal(position))
                            with patch.object(QToolTip, "showText") as tooltip:
                                self.assertTrue(delegate.helpEvent(event, tree, option, index))
                            for value in expected:
                                self.assertIn(value, tooltip.call_args.args[1])
                    window.navigator_view_mode.setCurrentText("Chronology View")
                    window._refresh_navigator_projection()
                    chronology_count = 0
                    for row in model._records.values():
                        item = window.tree.itemFromIndex(row.tree_index)
                        if isinstance(item.data(0, Qt.ItemDataRole.UserRole), DmsNavigationDocument):
                            chronology_count += 1
                            index = model.mapFromSource(row.tree_index)
                            title_index = model.index(index.row(), model.columns.index("title"), index.parent())
                            self.assertEqual(model.data(title_index, Qt.ItemDataRole.DecorationRole).cacheKey(),
                                             item.icon(0).cacheKey())
                            option = QStyleOptionViewItem()
                            option.decorationSize = tree.iconSize()
                            delegate.initStyleOption(option, title_index)
                            self.assertEqual(option.decorationSize, QSize(34, 16))
                    self.assertEqual(chronology_count, len(cases))
                    undated = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                                   if state.tree_item.child(i).text(0) == "Undated DMS Documents")
                    self.assertEqual(undated.child(0).icon(0).cacheKey(),
                                     getDmsDocumentIcon(NavigatorNode(file_format="Unknown")).cacheKey())
                    with patch("desktop_app._dms_reference_format") as classify:
                        window._sync_dms_source_nodes(state, source)
                        classify.assert_not_called()
                    updated = replace(source, references=(
                        replace(references[0], metadata={"mime_type": "application/zip"}),
                        *references[1:],
                    ))
                    window._sync_dms_source_nodes(state, updated)
                    self.assertEqual(source_item.child(0).icon(0).cacheKey(),
                                     getDmsDocumentIcon(NavigatorNode(file_format="ZIP Archive")).cacheKey())
                finally:
                    window.close()
                    self.app.processEvents()

    def test_tree_uses_file_paths_and_origin_in_both_navigator_views(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            application_root = root / "nda123456"
            application_root.mkdir()
            sequence_root = application_root / "0000"
            sequence_root.mkdir()
            document = DocumentNode(
                "Misleading title.docx", sequence_root / "report.PDF",
                True, None, NodeMetadata(attributes={"ID": "report", "operation": "new"}),
            )
            missing = DocumentNode("Missing.xml", None, False, None, NodeMetadata())
            section = SectionNode(
                "m3-quality", NodeMetadata(), [
                    SectionNode("study-specific", NodeMetadata(), [document, missing]),
                ],
                xml_title="A display title unrelated to the module name",
            )
            model = SubmissionModel(application_root, "nda123456", "123456", [
                SubmissionSequence("0000", sequence_root, [section]),
            ])
            content_root = root / "external"
            folder = content_root / "m3-quality" / "0000"
            folder.mkdir(parents=True)
            xml_path = folder / "report.XML"
            xml_path.write_text("<document/>", encoding="utf-8")
            settings = QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)
            settings.setValue("license/tier", "professional")
            with patch.object(ApplicationLibraryPanel, "scan"), \
                 patch.object(EctdWindow, "_schedule_document_index"), \
                 patch.object(EctdWindow, "_start_summary_refresh"), \
                 patch("desktop_app.QMessageBox.warning"):
                window = EctdWindow(settings=settings)
                try:
                    window.non_ectd_folders.add(application_root, content_root)
                    window._load_library_application(model)
                    for view in ("Chronology View", "Current View"):
                        window.navigator_view_mode.setCurrentText(view)
                        application_item = window.tree.topLevelItem(0)
                        self.assertFalse(application_item.isExpanded())
                        self.assertEqual(application_item.icon(0).cacheKey(),
                                         getNodeIcon(NavigatorNode(is_folder=True)).cacheKey())
                        pdf_item = window._find_document_tree_item(document.document_path, model)
                        self.assertIsNotNone(pdf_item)
                        self.assertEqual(pdf_item.icon(0).cacheKey(),
                                         getNodeIcon(NavigatorNode("file.pdf")).cacheKey())
                        ancestor = pdf_item.parent()
                        while ancestor is not application_item:
                            self.assertFalse(ancestor.isExpanded())
                            self.assertEqual(ancestor.icon(0).cacheKey(), getNodeIcon(
                                NavigatorNode(is_folder=True, sequence_number="0000"),
                            ).cacheKey())
                            ancestor = ancestor.parent()
                        xml_item = window._find_document_tree_item(xml_path, model)
                        self.assertIsNotNone(xml_item)
                        self.assertEqual(xml_item.icon(0).cacheKey(),
                                         getNodeIcon(NavigatorNode("file.xml")).cacheKey())
                        ancestor = xml_item.parent()
                        while ancestor is not application_item:
                            self.assertEqual(ancestor.icon(0).cacheKey(), getNodeIcon(
                                NavigatorNode(is_folder=True),
                            ).cacheKey())
                            ancestor = ancestor.parent()
                        window.tree.setCurrentItem(pdf_item)
                        self.assertIs(window.tree.currentItem(), pdf_item)
                        self.assertIs(pdf_item.data(0, Qt.ItemDataRole.UserRole).node, document)
                finally:
                    window.close()
                    self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
