import os
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from openpyxl import Workbook
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QAbstractItemView

from desktop_app import DocumentViewerPane
from excel_viewer import WorkbookTask, read_workbook


class ExcelViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def workbook(self, suffix):
        path = self.root / ("book" + suffix)
        book = Workbook()
        sheet = book.active
        sheet.title = "First"
        sheet["A1"] = "Text"
        sheet["C3"] = "=1+2"
        second = book.create_sheet("Second")
        second["B2"] = 42
        book.save(path)
        book.close()
        if suffix == ".xlsm":
            output = io.BytesIO()
            with zipfile.ZipFile(path) as original, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as result:
                for entry in original.infolist():
                    data = original.read(entry.filename)
                    if entry.filename == "[Content_Types].xml":
                        data = data.replace(
                            b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
                            b"application/vnd.ms-excel.sheet.macroEnabled.main+xml",
                        ).replace(b"</Types>", b'<Override PartName="/xl/vbaProject.bin" '
                                  b'ContentType="application/vnd.ms-office.vbaProject"/></Types>')
                    elif entry.filename == "xl/_rels/workbook.xml.rels":
                        data = data.replace(b"</Relationships>", b'<Relationship Id="rIdVba" '
                                            b'Type="http://schemas.microsoft.com/office/2006/relationships/vbaProject" '
                                            b'Target="vbaProject.bin"/></Relationships>')
                    result.writestr(entry.filename, data)
                result.writestr("xl/vbaProject.bin", b"inert macro test data")
            path.write_bytes(output.getvalue())
        return path

    def test_xlsx_and_xlsm_show_sheets_without_writing(self):
        for suffix in (".xlsx", ".xlsm"):
            with self.subTest(suffix=suffix):
                path = self.workbook(suffix)
                before = path.read_bytes()
                pane = DocumentViewerPane()
                pane.set_document(path)
                viewer = pane.excel_preview
                self.assertIs(pane.viewer_stack.currentWidget(), viewer)
                for _ in range(500):
                    if viewer._active_task is None:
                        break
                    QTest.qWait(10)
                self.assertIsNone(viewer._active_task)
                self.assertEqual(viewer.sheet_selector.count(), 2)
                model = viewer.table.model()
                self.assertEqual((model.rowCount(), model.columnCount()), (3, 3))
                self.assertEqual(model.data(model.index(0, 0)), "Text")
                self.assertEqual(model.data(model.index(2, 2)), "=1+2")
                self.assertFalse(model.flags(model.index(0, 0)) & Qt.ItemFlag.ItemIsEditable)
                self.assertEqual(viewer.table.editTriggers(), QAbstractItemView.EditTrigger.NoEditTriggers)
                viewer.sheet_selector.setCurrentIndex(1)
                model = viewer.table.model()
                self.assertEqual(model.data(model.index(1, 1)), "42")
                pane.set_document(None)
                pane.deleteLater()
                QTest.qWait(20)
                self.assertEqual(path.read_bytes(), before)

    def test_invalid_workbook_and_size_limit_are_explicit(self):
        path = self.root / "bad.xlsx"
        path.write_bytes(b"not a workbook")
        pane = DocumentViewerPane()
        pane.set_document(path)
        for _ in range(500):
            if pane.excel_preview._active_task is None:
                break
            QTest.qWait(10)
        self.assertIn("Unable to preview workbook", pane.excel_preview.status.text())
        pane.set_document(None)
        pane.deleteLater()
        path = self.workbook(".xlsx")
        with patch("excel_viewer.MAX_PREVIEW_CELLS", 2):
            with self.assertRaisesRegex(ValueError, "cell limit"):
                read_workbook(path)

    def test_stale_load_does_not_replace_current_preview(self):
        pane = DocumentViewerPane()
        viewer = pane.excel_preview
        old = WorkbookTask(self.root / "old.xlsx")
        viewer._tasks.add(old)
        viewer.clear_preview()
        viewer._loaded(old, (), "old error")
        self.assertEqual(viewer.status.text(), "")
        pane.deleteLater()
