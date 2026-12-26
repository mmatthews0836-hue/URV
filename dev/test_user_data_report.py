import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from PySide6.QtCore import QSettings
from PySide6.QtCore import QByteArray

from correspondence import RegulatoryMetadataStore
from hidden_records import HiddenRecordStore, new_hidden_record
from identity_registry import IdentityRegistry
from record_links import LinkManager, RecordAnchor, RecordLocation, RecordReference
from user_data_manager import UserDataManager
from user_data_report import build_user_data_report, export_user_data_report


class UserDataReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store_path = self.root / "store"
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.store_path)
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.manager = UserDataManager()
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.registry = IdentityRegistry(self.manager)

    def test_empty_report_and_exports(self):
        report = build_user_data_report(self.manager, self.settings)
        self.assertTrue(all(value == "0" for _, value in report["Summary"]))
        self.assertTrue(all(not report[name] for name in ("Products", "Applications", "Records", "Links")))
        for kind in ("csv", "xlsx"):
            path = self.root / ("empty." + kind)
            export_user_data_report(report, path, kind, protected_roots=(self.store_path,))
            self.assertTrue(path.is_file())
        book = load_workbook(self.root / "empty.xlsx", read_only=True)
        self.addCleanup(book.close)
        self.assertEqual(book.sheetnames, ["Summary", "Scope", "Products", "Applications", "Records", "Links",
                                           "Preferences", "Record Overrides"])

    def test_counts_legacy_authority_links_and_read_only_exports(self):
        source = self.root / "source"
        source.mkdir()
        document = source / "first.txt"
        document.write_bytes(b"private source contents")
        second = source / "second.txt"
        second.write_bytes(b"more source contents")
        app_hash = RegulatoryMetadataStore._identity(source)
        doc_hash = RegulatoryMetadataStore._identity(document)
        product_id = self.registry.get_or_create_product_id("path-sha256:" + app_hash)
        app_id = self.registry.get_or_create_application_id("path-sha256:" + app_hash)
        record_id = self.registry.get_or_create_record_id("record-path-sha256:" + app_hash + ":" + doc_hash)
        self.manager.save_json("products.json", {"products": {product_id: {
            "name": "=Drug", "product_id": "P-1", "type": "Drug", "aliases": ["A", "B"], "notes": "private"}}})
        self.manager.save_json("applications.json", {"applications": {app_id: {
            "display_name": "App", "display_application_id": "Custom", "status": "Review"}}})
        legacy = RegulatoryMetadataStore(self.settings)
        legacy.save_user_notes(source, document, "private note")
        legacy.save_status(source, "In Review", document)
        override_key = "correspondence/applications/{}/events/{}/author".format(app_hash, doc_hash)
        self.settings.setValue(override_key, "User author")
        self.settings.setValue("search/scope", "Current Document")
        hidden = new_hidden_record(source, "file", str(document), "Record", "File", document)
        HiddenRecordStore(self.settings).hide(hidden)
        project = self.root / "links"
        project.mkdir()
        links = LinkManager(project, lambda: (source,))
        first = RecordAnchor(RecordReference.for_path(source, document, "First"), RecordLocation())
        other = RecordAnchor(RecordReference.for_path(source, second, "Second"), RecordLocation())
        link = links.create(first, other, "References")
        self.settings.sync()
        before = {path.name: path.read_bytes() for path in self.store_path.glob("*.json")}
        report = build_user_data_report(self.manager, self.settings, links)
        self.assertEqual(dict(report["Summary"]), {
            "Product count": "1", "Application count": "1", "Record note count": "1",
            "Status count": "1", "Hidden record count": "1", "Link count": "1"})
        self.assertEqual(report["Products"][0], (product_id, "=Drug", "P-1", "Drug", "Yes", "2"))
        self.assertEqual(report["Applications"][0][0:3], (app_id, "App", "Custom"))
        self.assertEqual(report["Records"][0][0:5], (record_id, "Record", "In Review", "Yes", "Yes"))
        self.assertEqual(report["Links"][0], (link.id, "References", "First", "Second"))
        self.assertIn(("search", "scope", '"Current Document"'), report["Preferences"])
        self.assertEqual(report["Record Overrides"][0][1:], ("author", "User author"))
        self.assertEqual(before, {path.name: path.read_bytes() for path in self.store_path.glob("*.json")})
        self.assertEqual(document.read_bytes(), b"private source contents")
        self.assertNotIn("private note", repr(report))
        csv_path = self.root / "report.csv"
        xlsx_path = self.root / "report.xlsx"
        export_user_data_report(report, csv_path, "csv", protected_roots=(source, self.store_path))
        export_user_data_report(report, xlsx_path, "xlsx", protected_roots=(source, self.store_path))
        with csv_path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertTrue(any("'=Drug" in row for row in rows))
        self.assertTrue(all(len(row) == len(rows[0]) for row in rows))
        self.assertNotIn("private source contents", csv_path.read_text(encoding="utf-8-sig"))
        book = load_workbook(xlsx_path, read_only=True)
        self.addCleanup(book.close)
        self.assertEqual(book["Products"]["B2"].value, "=Drug")
        self.assertEqual(book["Products"]["B2"].data_type, "s")
        with self.assertRaises(ValueError):
            export_user_data_report(report, source / "forbidden.csv", "csv", protected_roots=(source,))
        self.manager.restore_authority.enable_restore_authority(["notes", "records", "settings"])
        restored = build_user_data_report(self.manager, self.settings, links)
        self.assertEqual(dict(restored["Summary"])["Record note count"], "0")
        self.assertEqual(dict(restored["Summary"])["Status count"], "0")
        self.assertEqual(dict(restored["Summary"])["Hidden record count"], "0")
        self.assertEqual(restored["Preferences"], [])

    def test_legacy_orphan_is_not_given_a_fabricated_uuid_and_corruption_fails(self):
        source = self.root / "missing"
        document = source / "missing.txt"
        RegulatoryMetadataStore(self.settings).save_user_notes(source, document, "note")
        report = build_user_data_report(self.manager, self.settings)
        self.assertEqual(report["Records"][0][0:4], ("Unavailable", "Unavailable", "", "Yes"))
        path = self.store_path / "records.json"
        path.write_text("{broken", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "records_status"):
            build_user_data_report(self.manager, self.settings)
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")

    def test_primary_window_layout_wins_over_different_legacy_layout(self):
        stored = self.manager.load_json("settings.json")
        stored["window"] = {"state": "c3RvcmVk", "state_version": 1}
        self.manager.save_json("settings.json", stored)
        self.settings.setValue("window/state", QByteArray(b"older"))
        self.settings.setValue("window/state_version", 1)
        report = build_user_data_report(self.manager, self.settings)
        self.assertIn(("window", "state", '"c3RvcmVk"'), report["Preferences"])


if __name__ == "__main__":
    unittest.main()
