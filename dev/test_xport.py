import os
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from desktop_app import DocumentViewerPane, SearchCandidate, SearchTask
from dataset_summary import DatasetContext, read_dataset_contexts
from dataset_ui import DatasetTableModel
from xport_reader import decode_number, read_xport


def xpt_fixture(version=5, variables=None, rows=None, name="ADSL", descriptor_size=140, long_v9=False):
    """Synthetic transport records following the public SAS TS-140 layouts."""
    variables = variables or [("USUBJID", "Transport subject label", 2, 80),
                              ("AGE", "Transport age", 1, 8), ("WT", "", 1, 8)]
    if rows is None:
        rows = [(b"SUBJECT-1", bytes.fromhex("4120000000000000"), bytes.fromhex("C220000000000000")),
                (b"SUBJECT-2", bytes.fromhex("0000000000000000"), bytes.fromhex("2E00000000000000")),
                (b"SUBJECT-3", bytes.fromhex("4118000000000000"), bytes.fromhex("4100000000000000"))]

    def header(kind, payload=b"0" * 30):
        return b"HEADER RECORD*******" + kind.encode().ljust(8) + b"HEADER RECORD!!!!!!!" + payload.ljust(32, b" ")

    def pad(raw):
        return raw + b" " * ((-len(raw)) % 80)

    member = bytearray(b" " * 80)
    member[:8] = b"SAS     "
    stop = 16 if version == 5 else 40
    member[8:stop] = name.encode().ljust(stop - 8)
    member[stop:stop + 8] = b"SASDATA "
    descriptors = []
    extensions = []
    offset = 0
    for index, (variable, label, kind, length) in enumerate(variables):
        encoded_name, encoded_label = variable.encode("cp1252"), label.encode("cp1252")
        descriptor = bytearray(140)
        struct.pack_into(">4H", descriptor, 0, kind, 0, length, index + 1)
        descriptor[8:16] = encoded_name[:8].ljust(8)
        descriptor[16:56] = encoded_label[:40].ljust(40)
        struct.pack_into(">I", descriptor, 84, offset)
        if version == 8:
            descriptor[88:120] = encoded_name.ljust(32)
            struct.pack_into(">H", descriptor, 120, len(encoded_label))
            if len(encoded_label) > 40 or long_v9:
                if long_v9:
                    format_name = b"longformat8."
                    extensions.append(struct.pack(">5H", index + 1, len(encoded_name), len(encoded_label),
                                                  len(format_name), 0) + encoded_name + encoded_label + format_name)
                else:
                    extensions.append(struct.pack(">3H", index + 1, len(encoded_name), len(encoded_label))
                                      + encoded_name + encoded_label)
        descriptors.append(bytes(descriptor[:descriptor_size]))
        offset += length
    transport = (
        header("LIBRARY" if version == 5 else "LIBV8")
        + b"SAS     SAS     SASLIB  " + b" " * 56 + b" " * 80
        + header("MEMBER" if version == 5 else "MEMBV8", b"0" * 26 + str(descriptor_size).encode().zfill(4))
        + header("DSCRPTR" if version == 5 else "DSCPTV8") + bytes(member) + b" " * 80
        + header("NAMESTR" if version == 5 else "NAMSTV8",
                 b"000000" + str(len(variables)).encode().zfill(4 if version == 5 else 6)
                 + b"0" * (20 if version == 5 else 18))
        + pad(b"".join(descriptors))
    )
    if extensions:
        transport += header("LABELV9" if long_v9 else "LABELV8", str(len(extensions)).encode().zfill(5)) + pad(b"".join(extensions))
    transport += header("OBS" if version == 5 else "OBSV8")
    data = b"".join(b"".join(value.ljust(variable[3]) if variable[2] == 2 else value
                            for value, variable in zip(row, variables)) for row in rows)
    return transport + pad(data)


class XportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "dm.xpt"
        self.path.write_bytes(b"MOCK PLACEHOLDER ONLY - NOT A VALID SAS XPORT FILE\nprivate dataset text")
        self.addCleanup(self.wait_workers)

    def wait_workers(self):
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()

    def close_pane(self, pane):
        self.wait_workers()
        pane.set_document(None)
        pane.close()
        pane.deleteLater()
        QTest.qWait(20)

    def wait_for(self, condition):
        for _ in range(500):
            if condition():
                return
            QTest.qWait(10)
        self.fail("Timed out waiting for dataset loading")

    def test_invalid_xport_shows_error_and_can_be_opened_externally(self):
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        pane.set_document(self.path)
        self.wait_for(lambda: pane.dataset_preview._active_task is None)
        self.assertIs(pane.viewer_stack.currentWidget(), pane.dataset_preview)
        self.assertIn("Unable to preview SAS dataset", pane.dataset_preview.status.text())
        self.assertIsNone(pane.dataset_preview.table.model())
        self.assertTrue(pane.external_action.isEnabled())
        with patch("desktop_app.QDesktopServices.openUrl", return_value=True) as open_url, \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Open):
            pane.external_action.trigger()
        self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()), self.path.resolve())

    def test_versions_counts_values_labels_and_legacy_descriptors(self):
        for version, descriptor_size in ((5, 140), (5, 136), (8, 140)):
            with self.subTest(version=version, size=descriptor_size):
                self.path.write_bytes(xpt_fixture(version, descriptor_size=descriptor_size))
                source = read_xport(self.path)
                dataset = source.datasets[0]
                self.assertEqual((source.version, dataset.name, dataset.record_count), (version, "ADSL", 3))
                self.assertEqual(len(dataset.variables), 3)
                self.assertEqual(sum(variable.numeric for variable in dataset.variables), 2)
                self.assertEqual(dataset.value(source.content, 0, 0), "SUBJECT-1")
                self.assertEqual(dataset.value(source.content, 0, 1), 2.0)
                self.assertEqual(dataset.value(source.content, 0, 2), -32.0)
                self.assertIsNone(dataset.value(source.content, 1, 2))
                self.assertEqual(dataset.value(source.content, 2, 1), 1.5)
                self.assertEqual(dataset.value(source.content, 2, 2), ".A")

    def test_v8_long_labels_names_and_v9_formats(self):
        name, label = "LONG_SUBJECT_ID", "Long subject identifier label " * 3
        for long_v9 in (False, True):
            self.path.write_bytes(xpt_fixture(8, [(name, label, 2, 80)], [(b"123",)], long_v9=long_v9))
            dataset = read_xport(self.path).datasets[0]
            self.assertEqual((dataset.variables[0].name, dataset.variables[0].label), (name, label.rstrip()))
            self.assertEqual(dataset.record_count, 1)

    def test_physical_variable_order_and_v8_four_digit_writer_layout(self):
        original = xpt_fixture(8)
        self.path.write_bytes(original)
        start = read_xport(self.path).datasets[0].data_offset
        raw = bytearray(original)
        # Some writers keep logical columns in their original order but pack
        # numeric values before character values in each observation.
        for index, offset in enumerate((16, 0, 8)):
            struct.pack_into(">I", raw, 640 + index * 140 + 84, offset)
        for row in range(3):
            position = start + row * 96
            observation = original[position:position + 96]
            raw[position:position + 96] = observation[80:] + observation[:80]
        raw[560 + 48:560 + 80] = b"000000000300000000000000000000  "
        self.path.write_bytes(raw)
        source = read_xport(self.path)
        dataset = source.datasets[0]
        self.assertEqual(dataset.value(source.content, 0, 0), "SUBJECT-1")
        self.assertEqual(dataset.value(source.content, 0, 1), 2.0)
        self.assertEqual(dataset.value(source.content, 0, 2), -32.0)
        self.assertEqual(dataset.record_count, 3)

    def test_missing_numbers_and_short_ibm_values(self):
        self.assertEqual(decode_number(bytes.fromhex("4110")), 1.0)
        self.assertEqual(decode_number(bytes.fromhex("C11000")), -1.0)
        self.assertEqual(decode_number(bytes.fromhex("4010000000000000")), 0.0625)
        for missing in ("_", "A", "Z"):
            self.assertEqual(decode_number(missing.encode() + b"\0" * 7), "." + missing)
        self.assertIsNone(decode_number(b".\0"))

    def test_padding_range_retains_possible_blank_observations(self):
        self.path.write_bytes(xpt_fixture(5, [("SEX", "", 2, 8)], [(b"M",), (b"",)]))
        source = read_xport(self.path)
        dataset = source.datasets[0]
        self.assertEqual((dataset.minimum_records, dataset.maximum_records, dataset.record_count), (1, 10, None))
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        pane.set_document(self.path)
        self.wait_for(lambda: pane.dataset_preview.source is not None)
        model = pane.dataset_preview.table_model
        self.assertEqual(model.rowCount(), 10)
        self.assertEqual(model.data(model.index(1, 0)), "")
        self.assertTrue(model.data(model.index(1, 0), Qt.ItemDataRole.FontRole).italic())
        self.assertIn("padding", model.data(model.index(1, 0), Qt.ItemDataRole.ToolTipRole))
        self.assertIn("1-10", pane.dataset_preview.summary.fields["Records"].text())
        self.assertIn("not confirmed", pane.dataset_preview.status.text())

    def test_zero_rows_and_wide_blank_rows_are_exact(self):
        for rows, count in (([], 0), ([(b"",)], 1), ([(b"",), (b"",)], 2)):
            self.path.write_bytes(xpt_fixture(5, [("BLANK", "", 2, 80)], rows))
            self.assertEqual(read_xport(self.path).datasets[0].record_count, count)

    def test_multiple_members_and_summary_switching(self):
        first, second = xpt_fixture(name="ADSL"), xpt_fixture(name="ADAE")
        self.path.write_bytes(first + second[240:])
        source = read_xport(self.path)
        self.assertEqual([dataset.name for dataset in source.datasets], ["ADSL", "ADAE"])
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        pane.set_document(self.path)
        self.wait_for(lambda: pane.dataset_preview.source is not None)
        pane.dataset_preview.members.setCurrentIndex(1)
        self.assertEqual(pane.dataset_preview.summary.fields["Title"].text(), "ADAE")
        self.assertEqual(pane.dataset_preview.table_model.dataset.name, "ADAE")

    def test_summary_without_metadata_and_source_preservation(self):
        self.path.write_bytes(xpt_fixture())
        before = hashlib.sha256(self.path.read_bytes()).digest()
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        pane.set_document(self.path)
        self.wait_for(lambda: pane.dataset_preview.source is not None)
        fields = pane.dataset_preview.summary.fields
        self.assertEqual(fields["Description"].text(), "Description not available")
        self.assertEqual(fields["Dataset Type"].text(), "Unknown")
        self.assertEqual(fields["Metadata Status"].text(), "Metadata not found")
        self.assertEqual([fields[key].text() for key in ("Records", "Variables", "Character Variables", "Numeric Variables")],
                         ["3", "3", "1", "2"])
        self.assertTrue(fields["File Size"].text().endswith("KB"))
        self.assertEqual(fields["File Format"].text(), "XPT")
        self.assertIn("AGE - Transport age", pane.dataset_preview.summary.key_variables.toPlainText())
        model = pane.dataset_preview.table_model
        self.assertFalse(model.flags(model.index(0, 0)) & Qt.ItemFlag.ItemIsEditable)
        self.assertFalse(model.setData(model.index(0, 0), "changed"))
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).digest(), before)

    def test_summary_define_labels_type_guides_and_related_navigation(self):
        from test_define_metadata import VALID
        self.path.write_bytes(xpt_fixture(name="DM"))
        define = self.path.parent / "define.xml"
        define.write_text(VALID.replace('d:DefineVersion="2.1.0"', 'd:DefineVersion="2.0.0" d:StandardName="SDTM-IG"')
                          .replace('Name="USUBJID"/>', 'Name="USUBJID"><Description><TranslatedText>Unique Subject Identifier</TranslatedText></Description></ItemDef>'),
                          encoding="utf-8")
        guide = self.path.parent / "sdrg.txt"
        guide.write_text("Reviewer guide", encoding="utf-8")
        originals = {path: path.read_bytes() for path in (self.path, define, guide)}
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        pane.set_document(self.path)
        self.wait_for(lambda: pane.dataset_preview.source is not None)
        summary = pane.dataset_preview.summary
        self.assertEqual(summary.fields["Description"].text(), "Demographics")
        self.assertEqual(summary.fields["Dataset Type"].text(), "SDTM")
        self.assertEqual(summary.fields["Metadata Status"].text(), "Linked to define.xml")
        self.assertIn("USUBJID - Unique Subject Identifier", summary.key_variables.toPlainText())
        opened = []
        pane.define_document_requested.connect(lambda *args: opened.append(args))
        index = next(index for index in range(summary.related_records.count())
                     if summary.related_records.item(index).text() == "define.xml")
        summary.related_records.itemClicked.emit(summary.related_records.item(index))
        self.assertEqual(opened, [(define.resolve(), None)])
        self.assertTrue(any(item.path == guide for item in summary.documents))
        self.assertEqual({path: path.read_bytes() for path in originals}, originals)

    def test_bad_and_ambiguous_metadata_does_not_replace_dataset_values(self):
        from test_define_metadata import VALID
        self.path.write_bytes(xpt_fixture(name="DM"))
        define = self.path.parent / "define.xml"
        define.write_text(VALID.replace('dm.xpt', 'other.xpt'), encoding="utf-8")
        source = read_xport(self.path)
        context = read_dataset_contexts(source, self.path.parent)[0]
        self.assertIsNone(context.metadata)
        self.assertIn("no matching", context.warnings[0])
        define.write_text("<bad>", encoding="utf-8")
        context = read_dataset_contexts(source, self.path.parent)[0]
        self.assertIn("Unable to read define.xml", context.warnings[0])
        self.assertEqual(source.datasets[0].record_count, 3)
        define.write_text(VALID.replace('d:ArchiveLocationID="LF.DM"', '').replace(
            '<ItemGroupDef OID="two" Name="AE">', '<ItemGroupDef OID="two" Name="DM">'), encoding="utf-8")
        # Remove the explicit archive reference before testing ambiguous name-only matching.
        define.write_text(define.read_text().replace('xlink:href="dm.xpt"', 'xlink:href="other.xpt"'), encoding="utf-8")
        context = read_dataset_contexts(source, self.path.parent)[0]
        self.assertIsNone(context.metadata)
        self.assertIn("Multiple matching", context.warnings[0])

    def test_unsafe_metadata_references_are_reported_and_not_opened(self):
        from test_define_metadata import VALID
        self.path.write_bytes(xpt_fixture(name="DM"))
        define = self.path.parent / "define.xml"
        define.write_text(VALID.replace('dm.xpt', '../dm.xpt'), encoding="utf-8")
        source = read_xport(self.path)
        context = read_dataset_contexts(source, self.path.parent)[0]
        self.assertIsNone(context.metadata)
        self.assertIn("Invalid dataset archive reference", context.warnings[0])
        self.assertEqual(context.documents, ())

    def test_character_decoding_is_explicit_and_preserves_undefined_bytes(self):
        self.path.write_bytes(xpt_fixture(5, [("TEXT", "", 2, 80)], [(b"Caf\xe9 \x81",)]))
        source = read_xport(self.path)
        self.assertEqual(source.datasets[0].value(source.content, 0, 0), "Caf\u00e9 \\x81")

    def test_table_is_lazy_and_key_variables_are_limited(self):
        variables = [("V" + str(index), "Label " + str(index), 2, 80) for index in range(20)]
        self.path.write_bytes(xpt_fixture(8, variables, [(b"x",) * 20] * 1000))
        source = read_xport(self.path)
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        with patch("xport_reader.XportDataset.value", side_effect=AssertionError("Eager cell loading")):
            model = DatasetTableModel(source, source.datasets[0], DatasetContext(), pane)
            self.assertEqual(model.rowCount(), 1000)
            self.assertEqual(model.columnCount(), 20)
        pane.dataset_preview.summary.show_dataset(source, source.datasets[0], DatasetContext())
        self.assertEqual(len(pane.dataset_preview.summary.key_variables.toPlainText().splitlines()), 12)

    def test_file_size_units_limits_and_narrow_summary_layout(self):
        from dataset_summary import human_size
        self.assertEqual([human_size(value) for value in (1023, 1024, 1024 ** 2, 1024 ** 3)],
                         ["1023 bytes", "1.0 KB", "1.0 MB", "1.0 GB"])
        self.path.write_bytes(xpt_fixture())
        with patch("xport_reader.MAX_FILE_BYTES", 100):
            with self.assertRaisesRegex(ValueError, "size limit"):
                read_xport(self.path)
        with patch("xport_reader.MAX_VARIABLES", 2):
            with self.assertRaisesRegex(ValueError, "variable limit"):
                read_xport(self.path)
        from dataset_ui import DatasetSummary
        summary = DatasetSummary()
        self.addCleanup(summary.close)
        summary.show()
        summary.resize(450, 650)
        self.app.processEvents()
        self.assertTrue(summary._compact)
        self.assertEqual(summary.grid.getItemPosition(summary.grid.indexOf(summary.side_widget))[:2], (1, 0))
        summary.resize(900, 400)
        self.app.processEvents()
        self.assertFalse(summary._compact)

    def test_invalid_descriptors_padding_and_truncation_are_rejected(self):
        valid = xpt_fixture()
        for data in (valid[:-1], valid[:240], valid[:-80] + b"x" * 80):
            self.path.write_bytes(data)
            with self.assertRaises(ValueError):
                read_xport(self.path)
        damaged = bytearray(valid)
        struct.pack_into(">I", damaged, 640 + 84, 5)
        self.path.write_bytes(damaged)
        with self.assertRaisesRegex(ValueError, "variable"):
            read_xport(self.path)

    def test_stale_worker_does_not_replace_new_document(self):
        first = self.path.parent / "first.xpt"
        first.write_bytes(xpt_fixture())
        self.path.write_bytes(xpt_fixture(name="ADAE"))
        source = read_xport(first)
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        with patch("dataset_ui.QThreadPool.globalInstance"):
            pane.set_document(first)
            old_task = pane.dataset_preview._active_task
            pane.set_document(self.path)
            pane.dataset_preview._loaded(old_task, source, (DatasetContext(),), "")
            self.assertIsNone(pane.dataset_preview.source)
            self.assertEqual(pane.document_path, self.path)

    def test_xport_contents_are_not_searched_but_metadata_is(self):
        with self.assertRaisesRegex(ValueError, "Text search is not supported"):
            SearchTask._read_document(self.path)
        candidate = SearchCandidate(
            "App", self.path.parent, "0000", "Sequence 0000", "Dataset",
            self.path, metadata_text="Dataset metadata", metadata_only=True,
        )
        for query, expected in (("metadata", 1), ("private dataset text", 0)):
            task = SearchTask(1, "Current Application", query, [candidate], {})
            results = []
            task.signals.completed.connect(lambda *args: results.append(args))
            task.run()
            self.assertEqual(len(results[0][2]), expected)
            self.assertEqual(results[0][4], [])

    def test_main_import_does_not_require_readstat(self):
        code = (
            "import builtins; original = builtins.__import__; "
            "exec(\"def guarded(name, *args, **kwargs):\\n"
            " if name.startswith(('pyreadstat', '_readstat')): raise ImportError(name)\\n"
            " return original(name, *args, **kwargs)\\n\"); "
            "builtins.__import__ = guarded; import desktop_app"
        )
        subprocess.run([sys.executable, "-B", "-c", code], check=True)


if __name__ == "__main__":
    unittest.main()
