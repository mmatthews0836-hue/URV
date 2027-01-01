import os
import gc
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from pdf_test_fixtures import text_pdf
from PySide6.QtCore import QPoint, QSettings, Qt, QTimer
from PySide6.QtGui import QContextMenuEvent, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QMessageBox, QTableWidgetItem, QTreeWidgetItemIterator

from desktop_app import ApplicationLibraryPanel, EctdWindow
from identity_registry import IdentityRegistry
from record_links import (
    APPLICATION_ID, DATABASE_NAME, RELATIONSHIP_TYPES, SCHEMA, LinkManager, PdfLocation, RecordAnchor, RecordLocation,
    RecordReference, TableLocation, TextLocation, encode_anchor, preview_digest,
)
from record_link_ui import LinkDetailsDialog, PROJECT_SETTING, OVERLAY_ROLE
from submission_model import SubmissionModel, load_submission
from user_data_manager import UserDataManager


def save_link_dialog(dialog):
    dialog._save()
    return dialog.result()


class LinkStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()
        self.documents = []
        for name in ("request.xml", "response.pdf"):
            path = self.source / name
            path.write_bytes(b"Source content must stay unchanged")
            self.documents.append(path)
        self.before = {path: path.read_bytes() for path in self.documents}
        self.roots = [self.source]
        self.manager = LinkManager(self.project, lambda: self.roots)

    def anchor(self, path, planned=False):
        reference = (RecordReference.for_plan(self.source, str(uuid4()), "Planned")
                     if planned else RecordReference.for_path(self.source, path, path.name))
        return RecordAnchor(reference, RecordLocation())

    def test_restart_multiple_incoming_and_outgoing_and_no_source_writes(self):
        source, target = (self.anchor(path) for path in self.documents)
        first = self.manager.create(source, target, "References", "FDA question")
        second = self.manager.create(source, target, "Supports")
        third = self.manager.create(target, source, "Responds To")
        reopened = LinkManager(self.project, lambda: self.roots)
        self.assertEqual(set(link.id for link in reopened.links()), {first.id, second.id, third.id})
        self.assertEqual(len(reopened.links(source.record.record_id)), 3)
        self.assertEqual(reopened.links()[0].source, source)
        self.assertEqual({path: path.read_bytes() for path in self.documents}, self.before)
        self.assertEqual(sorted(path.name for path in self.source.iterdir()), ["request.xml", "response.pdf"])

    def test_existing_project_migrates_only_when_user_creates_a_link(self):
        project = self.root / "legacy-project"
        project.mkdir()
        database = project / DATABASE_NAME
        legacy_schema = SCHEMA.replace(
            ",\n    user_created INTEGER NOT NULL DEFAULT 1 CHECK(user_created = 1)", "")
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.executescript(legacy_schema)
            connection.executemany("INSERT INTO relationship_types(name) VALUES (?)",
                                   ((name,) for name in RELATIONSHIP_TYPES))
            connection.execute("PRAGMA application_id={}".format(APPLICATION_ID))
            connection.execute("PRAGMA user_version=1")
        manager = LinkManager(project, lambda: self.roots)
        with closing(sqlite3.connect(database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
        with self.assertRaises(sqlite3.IntegrityError):
            manager.create(self.anchor(self.documents[0]), self.anchor(self.documents[1]), "Invalid")
        with closing(sqlite3.connect(database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
        link = manager.create(self.anchor(self.documents[0]), self.anchor(self.documents[1]))
        self.assertTrue(link.user_created)
        with closing(sqlite3.connect(database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(connection.execute("SELECT user_created FROM record_links").fetchone()[0], 1)
        self.assertTrue(LinkManager(project, lambda: self.roots).links()[0].user_created)

    def test_edit_reanchor_delete_and_relationship_extension_are_transactional(self):
        source, target = (self.anchor(path) for path in self.documents)
        original = self.manager.create(source, target)
        self.manager.register_relationship("Explains")
        updated = self.manager.update(replace(original, relationship="Explains", label="Reviewed"))
        self.assertEqual(updated.id, original.id)
        self.assertEqual(updated.created_at, original.created_at)
        self.assertGreaterEqual(updated.modified_at, original.modified_at)
        with self.assertRaises(sqlite3.IntegrityError):
            self.manager.update(replace(updated, relationship="Not registered"))
        self.assertEqual(self.manager.links()[0], updated)
        plan = self.anchor(self.documents[0], planned=True)
        changed = self.manager.update(replace(updated, source=plan))
        self.assertIsNone(changed.source.record.document_id)
        self.assertEqual(self.manager.links(plan.record.record_id)[0].source, plan)
        self.manager.delete(changed.id)
        self.assertEqual(self.manager.links(), [])
        with self.assertRaisesRegex(ValueError, "no longer exists"):
            self.manager.delete(changed.id)
        self.assertEqual({path: path.read_bytes() for path in self.documents}, self.before)

    def test_source_boundary_is_checked_before_creation_and_each_later_access(self):
        with self.assertRaises(ValueError):
            LinkManager(self.source, lambda: self.roots)
        self.assertFalse((self.source / DATABASE_NAME).exists())
        before = self.manager.path.read_bytes()
        self.roots.append(self.project)
        with self.assertRaises(ValueError):
            self.manager.create(self.anchor(self.documents[0]), self.anchor(self.documents[1]))
        self.assertEqual(self.manager.path.read_bytes(), before)
        with self.assertRaises(ValueError):
            self.manager.links()

    def test_source_change_is_not_silently_relocated(self):
        reference = RecordReference.for_path(self.source, self.documents[0], "Source")
        stat = self.documents[0].stat()
        anchor = RecordAnchor(reference, TextLocation("text", 0, 3, preview_digest("abc")),
                              "abc", (stat.st_size, stat.st_mtime_ns))
        self.documents[0].write_bytes(b"Changed externally, not by URV")
        with self.assertRaisesRegex(ValueError, "source document has changed"):
            anchor.check_source()
        with self.assertRaises(ValueError):
            self.manager.create(anchor, self.anchor(self.documents[1]))
        self.assertEqual(self.manager.links(), [])

    def test_project_database_hard_links_cannot_write_into_source_content(self):
        alias = self.source / "linked-database.sqlite3"
        os.link(self.manager.path, alias)
        before = alias.read_bytes()
        with self.assertRaisesRegex(ValueError, "hard links"):
            self.manager.create(self.anchor(self.documents[0]), self.anchor(self.documents[1]))
        self.assertEqual(alias.read_bytes(), before)

    def test_foreign_database_and_corrupt_anchor_are_reported_without_replacement(self):
        other = self.root / "other"
        other.mkdir()
        path = other / DATABASE_NAME
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("CREATE TABLE unrelated(data TEXT)")
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "not a supported URV"):
            LinkManager(other, lambda: self.roots)
        self.assertEqual(path.read_bytes(), before)
        link = self.manager.create(self.anchor(self.documents[0]), self.anchor(self.documents[1]))
        with closing(sqlite3.connect(self.manager.path)) as connection, connection:
            connection.execute("UPDATE record_links SET source_anchor='{}' WHERE id=?", (link.id,))
        with self.assertRaisesRegex(ValueError, "Invalid saved link anchor"):
            self.manager.links()

    def test_restoring_saved_project_does_not_initialize_an_empty_database(self):
        project = self.root / "empty-project"
        project.mkdir()
        database = project / DATABASE_NAME
        database.touch()
        with self.assertRaisesRegex(ValueError, "not a supported URV"):
            LinkManager(project, lambda: self.roots, require_existing=True)
        self.assertEqual(database.read_bytes(), b"")


class LinkIdentityMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()
        self.documents = [self.source / "first.txt", self.source / "second.txt"]
        for document in self.documents:
            document.write_bytes(b"unchanged source content")
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.root / "user-data")
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.registry = IdentityRegistry(UserDataManager())
        self.legacy = LinkManager(self.project, lambda: [self.source])
        self.anchors = [
            RecordAnchor(RecordReference.for_path(self.source, path, path.name), RecordLocation())
            for path in self.documents
        ]

    def manager(self):
        return LinkManager(self.project, lambda: [self.source], identity_registry=self.registry)

    def test_existing_link_migrates_without_changing_legacy_data_or_sources(self):
        original = self.legacy.create(*self.anchors, relationship="References", label="Keep")
        with closing(sqlite3.connect(self.legacy.path)) as connection:
            before = connection.execute("SELECT * FROM record_links").fetchone()
        key = "record-path-sha256:" + self.anchors[0].record.record_id.removeprefix("record:")
        existing_uuid = self.registry.get_or_create_record_id(key)
        migrated = self.manager()
        link = migrated.links()[0]
        self.assertEqual(link.id, original.id)
        self.assertEqual(link.source, original.source)
        self.assertEqual(link.target, original.target)
        self.assertEqual(link.legacy_source_id, original.source.record.record_id)
        self.assertEqual(link.legacy_target_id, original.target.record.record_id)
        self.assertEqual(link.source_record_uuid, existing_uuid)
        self.assertIsNotNone(link.target_record_uuid)
        self.assertEqual(migrated.diagnostics(), {
            "total_links": 1, "links_with_uuid_endpoints": 1,
            "links_using_fallback_identifiers": 0, "unresolved_links": 0,
        })
        with closing(sqlite3.connect(self.legacy.path)) as connection:
            self.assertEqual(connection.execute("SELECT * FROM record_links").fetchone(), before)
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(LinkManager(self.project, lambda: [self.source]).links()[0].id, original.id)
        self.assertEqual(self.manager().links()[0], link)
        self.assertTrue(all(path.read_bytes() == b"unchanged source content" for path in self.documents))

    def test_version_one_link_migrates_without_upgrading_legacy_schema(self):
        original = self.legacy.create(*self.anchors)
        project = self.root / "v1"
        project.mkdir()
        schema = SCHEMA.replace(",\n    user_created INTEGER NOT NULL DEFAULT 1 CHECK(user_created = 1)", "")
        with closing(sqlite3.connect(project / DATABASE_NAME)) as connection, connection:
            connection.executescript(schema)
            connection.executemany("INSERT INTO relationship_types(name) VALUES (?)",
                                   ((name,) for name in RELATIONSHIP_TYPES))
            connection.execute("PRAGMA application_id={}".format(APPLICATION_ID))
            connection.execute("PRAGMA user_version=1")
            connection.execute("INSERT INTO record_links VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                original.id, original.legacy_source_id, original.source.record.document_id,
                encode_anchor(original.source), original.legacy_target_id, original.target.record.document_id,
                encode_anchor(original.target), original.relationship, original.label,
                original.created_at, original.modified_at,
            ))
        manager = LinkManager(project, lambda: [self.source], identity_registry=self.registry)
        self.assertEqual(manager.links()[0].id, original.id)
        self.assertIsNotNone(manager.links()[0].source_record_uuid)
        with closing(sqlite3.connect(project / DATABASE_NAME)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
        self.assertEqual(LinkManager(project, lambda: [self.source]).links()[0].id, original.id)

    def test_uuid_and_explicit_alias_lookup_preserve_anchors(self):
        self.legacy.create(*self.anchors)
        manager = self.manager()
        link = manager.links()[0]
        renamed = self.source / "renamed.txt"
        renamed.write_bytes(b"unchanged source content")
        new_reference = RecordReference.for_path(self.source, renamed, "Renamed")
        new_key = "record-path-sha256:" + new_reference.record_id.removeprefix("record:")
        self.registry.register_alias("records", link.source_record_uuid, new_key)
        self.assertEqual(manager.links(link.source_record_uuid)[0].id, link.id)
        self.assertEqual(manager.links(new_reference.record_id)[0].id, link.id)
        self.assertTrue(manager.endpoint_matches(link, "source", new_reference.record_id))
        self.assertEqual(manager.links()[0].source, self.anchors[0])

    def test_missing_record_is_retained_and_reported(self):
        missing = self.source / "missing.txt"
        target = RecordAnchor(RecordReference.for_path(self.source, missing, "Missing"), RecordLocation())
        original = self.legacy.create(self.anchors[0], target)
        manager = self.manager()
        self.assertEqual(manager.links()[0].id, original.id)
        self.assertEqual(manager.diagnostics(), {
            "total_links": 1, "links_with_uuid_endpoints": 1,
            "links_using_fallback_identifiers": 0, "unresolved_links": 1,
        })
        self.assertFalse(missing.exists())

    def test_sequence_waits_for_registry_evidence_and_reuses_sequence_uuid(self):
        sequence = self.source / "0001"
        sequence.mkdir()
        (sequence / "index.xml").write_text("<ectd/>", encoding="utf-8")
        anchor = RecordAnchor(RecordReference.for_path(self.source, sequence, "Sequence"), RecordLocation())
        original = self.legacy.create(anchor, self.anchors[0])
        manager = self.manager()
        link = manager.links()[0]
        self.assertIsNone(link.source_record_uuid)
        self.assertEqual(manager.links(anchor.record.record_id)[0].id, original.id)
        app_hash = anchor.record.record_id.split(":")[1]
        identifier = self.registry.get_or_create_record_id("sequence:{}:0001".format(app_hash))
        link = manager.links()[0]
        self.assertEqual(link.source_record_uuid, identifier)
        self.assertEqual(manager.links(identifier)[0].id, original.id)

    def test_new_and_updated_links_persist_endpoint_uuids(self):
        manager = self.manager()
        link = manager.create(*self.anchors)
        self.assertIsNotNone(link.source_record_uuid)
        self.assertIsNotNone(link.target_record_uuid)
        updated = manager.update(replace(link, label="Edited"))
        self.assertEqual(updated.source_record_uuid, link.source_record_uuid)
        self.assertEqual(updated.target_record_uuid, link.target_record_uuid)
        path = self.source / "third.txt"
        path.write_bytes(b"third")
        target = RecordAnchor(RecordReference.for_path(self.source, path, "Third"), RecordLocation())
        changed = manager.update(replace(updated, target=target))
        self.assertEqual(changed.id, link.id)
        self.assertEqual(changed.source_record_uuid, link.source_record_uuid)
        self.assertNotEqual(changed.target_record_uuid, link.target_record_uuid)
        self.assertEqual(self.manager().links()[0], changed)
        self.legacy.delete(changed.id)
        with closing(sqlite3.connect(self.legacy.path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM link_endpoint_identities").fetchone()[0], 0)

    def test_controller_loads_existing_project_with_user_identity_registry(self):
        original = self.legacy.create(*self.anchors)
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        settings.setValue(PROJECT_SETTING, str(self.project))
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=settings, user_data_manager=self.registry.manager)
            try:
                manager = window.link_controller.ensure_project(prompt=False)
                self.assertIsNotNone(manager)
                link = manager.links()[0]
                self.assertEqual(link.id, original.id)
                self.assertIsNotNone(link.source_record_uuid)
                self.assertIsNotNone(link.target_record_uuid)
            finally:
                window.close()
                window.deleteLater()

    def test_metadata_and_planned_endpoint_ids_remain_legacy_compatible(self):
        metadata = RecordAnchor(RecordReference.for_metadata(
            self.source, self.source / "index.xml", "leaf", "Metadata"), RecordLocation())
        planned = RecordAnchor(RecordReference.for_plan(self.source, str(uuid4()), "Planned"), RecordLocation())
        original = self.legacy.create(metadata, planned)
        manager = self.manager()
        link = manager.links()[0]
        self.assertEqual(link.id, original.id)
        self.assertEqual((link.source, link.target), (metadata, planned))
        self.assertIsNotNone(link.source_record_uuid)
        self.assertIsNotNone(link.target_record_uuid)
        self.assertEqual(manager.links(metadata.record.record_id)[0].id, original.id)

    def test_corrupt_registry_falls_back_without_modifying_link_or_registry(self):
        original = self.legacy.create(*self.anchors)
        path = self.registry.manager.get_user_data_path() / "identity_registry.json"
        path.write_bytes(b"{broken")
        before = self.legacy.path.read_bytes()
        manager = self.manager()
        self.assertEqual(manager.links(original.legacy_source_id)[0].id, original.id)
        self.assertEqual(manager.diagnostics(), {
            "total_links": 1, "links_with_uuid_endpoints": 0,
            "links_using_fallback_identifiers": 1, "unresolved_links": 0,
        })
        self.assertEqual(path.read_bytes(), b"{broken")
        self.assertEqual(self.legacy.path.read_bytes(), before)

    def test_conflicting_aliases_do_not_merge_or_replace_records(self):
        original = self.legacy.create(*self.anchors)
        reference = original.source.record
        canonical = "record-path-sha256:" + reference.record_id.removeprefix("record:")
        first = self.registry.get_or_create_record_id(canonical)
        second = self.registry.get_or_create_record_id("independent-record")
        self.registry.register_alias("records", second, LinkManager._alias(reference.record_id))
        manager = self.manager()
        link = manager.links()[0]
        self.assertIsNone(link.source_record_uuid)
        self.assertIsNotNone(link.target_record_uuid)
        self.assertEqual(manager.links(reference.record_id)[0].id, original.id)
        self.assertEqual(self.registry.lookup_record_id(canonical), first)
        self.assertEqual(self.registry.lookup_record_id(LinkManager._alias(reference.record_id)), second)
        self.assertEqual(manager.diagnostics()["links_using_fallback_identifiers"], 1)

    def test_legacy_endpoint_edits_do_not_reuse_stale_uuid(self):
        original = self.legacy.create(*self.anchors)
        manager = self.manager()
        before = manager.links()[0]
        replacement_path = self.source / "third.txt"
        replacement_path.write_bytes(b"third")
        replacement = RecordAnchor(RecordReference.for_path(self.source, replacement_path, "Third"),
                                   RecordLocation())
        with closing(sqlite3.connect(self.legacy.path)) as connection, connection:
            connection.execute(
                "UPDATE record_links SET source_record_id=?,source_document_id=?,source_anchor=? WHERE id=?",
                (replacement.record.record_id, replacement.record.document_id, encode_anchor(replacement), original.id),
            )
        after = manager.links()[0]
        self.assertEqual(after.id, before.id)
        self.assertEqual(after.source, replacement)
        self.assertNotEqual(after.source_record_uuid, before.source_record_uuid)
        self.assertEqual(after.target_record_uuid, before.target_record_uuid)

    def test_registry_replacement_never_reassigns_stored_link_uuids(self):
        self.legacy.create(*self.anchors)
        manager = self.manager()
        before = manager.links()[0]
        path = self.registry.manager.get_user_data_path() / "identity_registry.json"
        saved = path.read_bytes()
        self.assertTrue(self.registry.manager.save_json("identity_registry.json", {
            "products": {}, "applications": {}, "records": {},
        }))
        after = manager.links()[0]
        self.assertEqual(after.source_record_uuid, before.source_record_uuid)
        self.assertEqual(after.target_record_uuid, before.target_record_uuid)
        self.assertEqual(manager.diagnostics()["links_using_fallback_identifiers"], 1)
        path.write_bytes(saved)
        self.assertEqual(manager.links()[0], before)

    def test_failure_to_write_migration_keeps_legacy_links_readable(self):
        original = self.legacy.create(*self.anchors)
        self.legacy.identity_registry = self.registry
        connect = self.legacy._connect
        def guarded_connect(create=False, read_only=False):
            if not read_only:
                raise sqlite3.OperationalError("read-only")
            return connect(create=create, read_only=read_only)
        before = self.legacy.path.read_bytes()
        with patch.object(self.legacy, "_connect", side_effect=guarded_connect):
            link = self.legacy.links()[0]
        self.assertEqual(link.id, original.id)
        self.assertIsNone(link.source_record_uuid)
        self.assertEqual(self.legacy.path.read_bytes(), before)


class LinkWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.project = self.root / "project"
        self.project.mkdir()
        LinkManager(self.project, lambda: [self.source])
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setValue(PROJECT_SETTING, str(self.project))
        self.settings.setValue("license/tier", "professional")
        self.windows = []
        self.addCleanup(self.close_windows)
        self.scanner = patch.object(ApplicationLibraryPanel, "scan")
        self.scanner.start()
        self.addCleanup(self.scanner.stop)
        self.indexer = patch.object(EctdWindow, "_schedule_document_index")
        self.indexer.start()
        self.addCleanup(self.indexer.stop)
        self.window = self.make_window()

    def make_window(self):
        window = EctdWindow(settings=self.settings)
        self.windows.append(window)
        window.show()
        window.workspace.setCurrentWidget(window.viewer_page)
        self.drain()
        return window

    def close_windows(self):
        for window in self.windows:
            window.close()
            while window.document_tabs.count():
                window.document_tabs.widget(0).set_document(None)
                window._close_document_tab(0)
        self.drain()
        QTest.qWait(250)
        gc.collect()

    def drain(self):
        for _ in range(8):
            self.app.processEvents()
            time.sleep(.01)

    def open_text(self, name, text):
        path = self.source / name
        path.write_text(text, encoding="utf-8")
        self.window._open_document_from_tree(path, name)
        self.drain()
        pane = self.window._document_panes[self.window._document_key(path)]
        adapter = next(adapter for adapter in self.window.link_controller.adapters if adapter.pane is pane)
        return path, pane, adapter

    def select_text(self, widget, start, end):
        cursor = QTextCursor(widget.document())
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        widget.setTextCursor(cursor)

    def text_link(self):
        source_path, source_pane, source_adapter = self.open_text("request.txt", "FDA asks about stability.")
        self.select_text(source_pane.text_preview, 15, 24)
        source = source_adapter.capture("text", QPoint(5, 5))
        self.window.link_controller.begin(source)
        target_path, target_pane, target_adapter = self.open_text("response.xml", "<response>Stability data</response>")
        self.select_text(target_pane.text_preview, 10, 24)
        target = target_adapter.capture("text", QPoint(5, 5))
        with patch.object(LinkDetailsDialog, "exec", save_link_dialog):
            self.window.link_controller.complete(target)
        self.drain()
        return source_path, source_pane, source_adapter, target_path, target_pane, target_adapter, target

    def test_two_step_workflow_persists_text_and_navigates_after_restart(self):
        source_path, source_pane, source_adapter, target_path, target_pane, target_adapter, target = self.text_link()
        before = {path: path.read_bytes() for path in (source_path, target_path)}
        controller = self.window.link_controller
        self.assertIsNone(controller.pending)
        links = controller.manager.links()
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0].source.text, "stability")
        self.assertEqual(links[0].target.text, "Stability data")
        self.assertTrue(any(selection.format.property(OVERLAY_ROLE)
                            for selection in source_pane.text_preview.extraSelections()))
        self.assertFalse(source_pane.text_preview.document().isModified())
        reopened = self.make_window()
        reopened.link_controller.navigate(target)
        self.drain()
        reopened_pane = reopened._document_panes[reopened._document_key(target_path)]
        self.assertEqual(reopened_pane.text_preview.textCursor().selectedText(), target.text)
        reopened_adapter = next(adapter for adapter in reopened.link_controller.adapters if adapter.pane is reopened_pane)
        self.assertEqual(reopened_adapter.destination, target)
        self.assertTrue(any(selection.format.background().color().alpha() == 100
                            for selection in reopened_pane.text_preview.extraSelections()))
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_dataset_summary_lists_incoming_outgoing_links_and_navigates_exact_target(self):
        from test_xport import xpt_fixture
        path = self.source / "adsl.xpt"
        path.write_bytes(xpt_fixture())
        self.window._open_document_from_tree(path, path.name)
        pane = self.window._document_panes[self.window._document_key(path)]
        for _ in range(500):
            if pane.dataset_preview.source is not None:
                break
            QTest.qWait(10)
        self.assertIsNotNone(pane.dataset_preview.source)
        adapter = next(value for value in self.window.link_controller.adapters if value.pane is pane)
        source = adapter.capture("record", QPoint())
        self.assertIsInstance(source.location, RecordLocation)
        target_path, target_pane, target_adapter = self.open_text("guide.txt", "Important justification.")
        self.select_text(target_pane.text_preview, 0, 9)
        target = target_adapter.capture("text", QPoint())
        originals = {document: document.read_bytes() for document in (path, target_path)}
        manager = self.window.link_controller.manager
        link = manager.create(source, target, "Supports", "Dataset justification")
        manager.create(target, source, "References", "Source data")
        self.window.link_controller.changed.emit()
        self.drain()
        summary = pane.dataset_preview.summary
        self.assertEqual(summary.related_records.count(), 2)
        destination = next(summary.related_records.item(index) for index in range(2)
                           if summary.related_records.item(index).data(Qt.ItemDataRole.UserRole) == target)
        summary.related_records.itemClicked.emit(destination)
        self.drain()
        self.assertEqual(target_pane.text_preview.textCursor().selectedText(), "Important")
        manager.delete(link.id)
        self.window.link_controller.changed.emit()
        self.drain()
        self.assertEqual(summary.related_records.count(), 1)
        self.assertEqual({document: document.read_bytes() for document in originals}, originals)

    def test_context_menu_keeps_native_copy_and_exposes_required_actions(self):
        path, pane, adapter = self.open_text("source.txt", "Select this source anchor.")
        self.select_text(pane.text_preview, 0, 6)
        names = []
        def select_create():
            menu = self.app.activePopupWidget()
            if isinstance(menu, QMenu):
                try:
                    names.extend(action.text() for action in menu.actions())
                    for action in menu.actions():
                        if action.text() == "Create Link From Here":
                            action.trigger()
                finally:
                    menu.close()
        QTimer.singleShot(50, select_create)
        position = QPoint(20, 20)
        event = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, position, pane.text_preview.viewport().mapToGlobal(position))
        self.app.sendEvent(pane.text_preview.viewport(), event)
        self.assertTrue(any("Copy" in name for name in names))
        for name in ("Create Link From Here", "Complete Link Here", "View Linked Records", "Delete Link"):
            self.assertIn(name, names)
        self.assertEqual(self.window.link_controller.pending.text, "Select")
        self.assertEqual(path.read_text(), "Select this source anchor.")

    def test_cancel_save_retains_pending_source_and_database_errors_are_visible(self):
        path, pane, adapter = self.open_text("source.txt", "Source")
        anchor = adapter.capture("text", QPoint(5, 5))
        controller = self.window.link_controller
        controller.begin(anchor)
        with patch.object(LinkDetailsDialog, "exec", return_value=QDialog.DialogCode.Rejected):
            controller.complete(anchor)
        self.assertEqual(controller.pending, anchor)
        self.assertEqual(controller.manager.links(), [])
        with patch.object(controller.manager, "create", side_effect=sqlite3.OperationalError("Read-only database")), \
             patch.object(LinkDetailsDialog, "exec", save_link_dialog), \
             patch("record_link_ui.QMessageBox.warning") as warning:
            controller.run(lambda: controller.complete(anchor))
        warning.assert_called_once()
        self.assertEqual(controller.pending, anchor)
        self.assertEqual(controller.manager.links(), [])
        controller.cancel()
        self.assertIsNone(controller.pending)

    def test_click_follows_anchor_and_detached_viewer_keeps_workflow(self):
        _, source_pane, source_adapter, _, target_pane, _, target = self.text_link()
        self.window._activate_document_pane(source_pane)
        self.window._toggle_separate_document_window(source_pane)
        self.drain()
        cursor = QTextCursor(source_pane.text_preview.document())
        cursor.setPosition(18)
        position = source_pane.text_preview.cursorRect(cursor).center()
        hits = source_adapter.hits("text", position)
        self.assertEqual(len(hits), 1)
        source_adapter._follow(hits, position)
        self.drain()
        self.assertIs(self.window._active_document_pane, target_pane)
        self.assertEqual(target_pane.text_preview.textCursor().selectedText(), target.text)

    def test_pdf_page_point_and_text_bounds_survive_restart_zoom_and_selection(self):
        path = self.source / "stability.pdf"
        path.write_bytes(text_pdf("Cover", "Stability results on page two", y=100))
        before = path.read_bytes()
        self.window._open_document_from_tree(path, "Stability")
        self.drain()
        pane = self.window._document_panes[self.window._document_key(path)]
        adapter = next(adapter for adapter in self.window.link_controller.adapters if adapter.pane is pane)
        selection = pane.pdf_document.getAllText(1)
        pane.pdf_view._selection = [(1, selection)]
        anchor = adapter.capture("pdf", QPoint(20, 20))
        self.assertIsInstance(anchor.location, PdfLocation)
        link = self.window.link_controller.manager.create(anchor, anchor, "References")
        self.assertEqual(link.target.text, selection.text())
        restored = self.make_window()
        restored.link_controller.navigate(link.target)
        self.drain()
        viewer = restored._document_panes[restored._document_key(path)]
        self.assertEqual(viewer.pdf_view.pageNavigator().currentPage(), 1)
        self.assertTrue(any(highlighted for _, _, highlighted in viewer.pdf_view.user_link_regions))
        viewer.set_zoom(1.5)
        self.drain()
        restored_adapter = next(adapter for adapter in restored.link_controller.adapters if adapter.pane is viewer)
        rect = viewer.pdf_view._page_rectangles()[1]
        bounds = anchor.location.regions[0].rectangles[0]
        size = viewer.pdf_document.pagePointSize(1)
        position = QPoint(int(rect.left() + (bounds[0] + bounds[2] / 2) * rect.width() / size.width()),
                          int(rect.top() + (bounds[1] + bounds[3] / 2) * rect.height() / size.height()))
        self.assertTrue(restored_adapter.hits("pdf", position))
        viewer.pdf_view._selection = []
        point_anchor = restored_adapter.capture("pdf", position)
        self.assertIsNone(point_anchor.location.regions[0].start)
        self.assertEqual(path.read_bytes(), before)
        document = pdfium.PdfDocument(str(path))
        try:
            for index in range(len(document)):
                page = document[index]
                try:
                    self.assertEqual(pdfium_raw.FPDFPage_GetAnnotCount(page.raw), 0)
                finally:
                    page.close()
        finally:
            document.close()

    def test_table_anchor_uses_row_content_not_sort_order(self):
        path, pane, adapter = self.open_text("source.txt", "A source")
        table = pane.define_grid
        pane.viewer_stack.setCurrentWidget(pane.define_inventory_page)
        table.setSortingEnabled(False)
        table.setRowCount(2)
        for row, name in enumerate(("B", "A")):
            for column in range(table.columnCount()):
                table.setItem(row, column, QTableWidgetItem(name if column == 0 else "value"))
        position = table.visualItemRect(table.item(0, 0)).center()
        anchor = adapter.capture("define_grid", position)
        self.assertIsInstance(anchor.location, TableLocation)
        table.setSortingEnabled(True)
        table.sortItems(0, Qt.SortOrder.AscendingOrder)
        adapter.navigate(anchor)
        self.drain()
        self.assertEqual(table.currentItem().text(), "B")
        self.assertEqual(table.currentRow(), 1)

    def test_async_stf_xml_source_anchor_opens_correct_tab_after_restart(self):
        path = self.source / "stf-preview.xml"
        source = ('<study xmlns="http://www.ich.org/ectd"><study-identifier>'
                  '<study-id>STUDY-1</study-id><title>Safety</title>'
                  '</study-identifier></study>')
        path.write_text(source, encoding="utf-8")
        self.window._open_document_from_tree(path, "Safety study")
        pane = self.window._document_panes[self.window._document_key(path)]
        for _ in range(100):
            self.app.processEvents()
            time.sleep(.01)
            if pane.stf_preview._active_task is None:
                break
        self.assertEqual(pane.stf_preview.source.toPlainText(), source)
        pane.stf_preview.setCurrentIndex(1)
        widget = pane.stf_preview.source
        start = source.index("Safety")
        self.select_text(widget, start, start + 6)
        adapter = next(adapter for adapter in self.window.link_controller.adapters if adapter.pane is pane)
        anchor = adapter.capture("stf_source", QPoint(10, 10))
        self.window.link_controller.manager.create(anchor, anchor)
        reopened = self.make_window()
        reopened.link_controller.navigate(anchor)
        for _ in range(100):
            self.app.processEvents()
            time.sleep(.01)
            target = reopened._document_panes[reopened._document_key(path)]
            if target.stf_preview.source.textCursor().selectedText() == "Safety":
                break
        self.assertEqual(target.stf_preview.currentIndex(), 1)
        self.assertEqual(target.stf_preview.source.textCursor().selectedText(), "Safety")
        self.assertEqual(path.read_text(), source)

    def test_failed_dialog_save_keeps_fields_and_can_be_retried(self):
        _, pane, adapter = self.open_text("source.txt", "An anchor")
        anchor = adapter.capture("text", QPoint(5, 5))
        manager = self.window.link_controller.manager
        dialog = LinkDetailsDialog(self.window, manager, anchor, anchor)
        dialog.label.setText("Keep this draft")
        dialog.relationship.setCurrentText("Supports")
        with patch.object(manager, "create", side_effect=sqlite3.OperationalError("Cannot write")), \
             patch("record_link_ui.QMessageBox.warning") as warning:
            dialog._save()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
        self.assertEqual(dialog.label.text(), "Keep this draft")
        self.assertEqual(dialog.relationship.currentText(), "Supports")
        warning.assert_called_once()
        self.assertEqual(manager.links(), [])
        dialog._save()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(manager.links()[0].label, "Keep this draft")

    def test_reanchor_replaces_endpoint_and_preview_change_reports_error(self):
        _, _, _, _, pane, adapter, anchor = self.text_link()
        controller = self.window.link_controller
        link = controller.manager.links()[0]
        self.select_text(pane.text_preview, 10, 19)
        replacement = adapter.capture("text", QPoint(5, 5))
        controller.reanchor(link, "target")
        controller.complete(replacement)
        self.assertEqual(controller.manager.links()[0].target, replacement)
        self.assertIsNone(controller.replacement)
        pane.text_preview.setPlainText("Changed preview without touching the file")
        with patch("record_link_ui.QMessageBox.warning") as warning:
            adapter.navigate(anchor)
            self.drain()
        warning.assert_called_once()
        self.assertIsNone(adapter.pending_destination)

    def test_edit_delete_confirmation_and_visual_indicator_removal(self):
        _, pane, adapter, _, _, _, _ = self.text_link()
        controller = self.window.link_controller
        link = controller.manager.links()[0]
        def edit_dialog(dialog):
            dialog.label.setText("FDA question")
            dialog.relationship.setCurrentText("FDA Question")
            return save_link_dialog(dialog)
        with patch.object(LinkDetailsDialog, "exec", edit_dialog):
            controller.edit(link)
        updated = controller.manager.links()[0]
        self.assertEqual(updated.label, "FDA question")
        self.assertEqual(updated.relationship, "FDA Question")
        with patch("record_link_ui.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel):
            controller.delete(updated)
        self.assertEqual(controller.manager.links()[0], updated)
        with patch("record_link_ui.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            controller.delete(updated)
        self.drain()
        self.assertEqual(controller.manager.links(), [])
        self.assertFalse(any(selection.format.property(OVERLAY_ROLE)
                             for selection in pane.text_preview.extraSelections()))

    def test_project_picker_rejects_source_folders_and_remembers_allowed_choice(self):
        _, pane, adapter = self.open_text("source.txt", "An anchor")
        controller = self.window.link_controller
        original = controller.manager
        anchor = adapter.capture("text", QPoint(5, 5))
        controller.begin(anchor)
        with patch("record_link_ui.QFileDialog.getExistingDirectory", return_value=str(self.source)), \
             patch("record_link_ui.QMessageBox.warning") as warning:
            controller.run(controller.choose_project)
        warning.assert_called_once()
        self.assertFalse((self.source / DATABASE_NAME).exists())
        self.assertIs(controller.manager, original)
        self.assertEqual(controller.pending, anchor)
        with patch("record_link_ui.QFileDialog.getExistingDirectory", return_value=""):
            controller.choose_project()
        self.assertEqual(controller.pending, anchor)
        project = self.root / "second-project"
        project.mkdir()
        with patch("record_link_ui.QFileDialog.getExistingDirectory", return_value=str(project)):
            controller.choose_project()
        self.assertEqual(controller.manager.path, project / DATABASE_NAME)
        self.assertEqual(self.settings.value(PROJECT_SETTING), str(project))
        self.assertIsNone(controller.pending)
        controller.manager.create(anchor, anchor)
        reopened = self.make_window()
        self.assertEqual(reopened.link_controller.manager.links()[0].source, anchor)

    def test_missing_saved_project_cancel_preserves_setting(self):
        controller = self.window.link_controller
        controller.manager = None
        missing = self.root / "missing-project"
        self.settings.setValue(PROJECT_SETTING, str(missing))
        pending = RecordAnchor(RecordReference.for_plan(self.source, str(uuid4()), "Planned"), RecordLocation())
        controller.pending = pending
        observed = []
        def cancel():
            dialog = self.app.activeModalWidget()
            observed.append((dialog.text(), dialog.defaultButton().text()))
            next(button for button in dialog.buttons() if button.text() == "Cancel").click()
        QTimer.singleShot(0, cancel)
        self.assertIsNone(controller.ensure_project(prompt=False))
        self.assertIn(str(missing), observed[0][0])
        self.assertIn("previous links will not be transferred", observed[0][0])
        self.assertEqual(observed[0][1], "Cancel")
        self.assertEqual(self.settings.value(PROJECT_SETTING), str(missing))
        self.assertIs(controller.pending, pending)
        self.assertFalse(missing.exists())

    def test_startup_offers_recovery_for_missing_saved_project(self):
        missing = self.root / "missing-project"
        self.settings.setValue(PROJECT_SETTING, str(missing))
        observed = []
        def cancel():
            dialog = self.app.activeModalWidget()
            observed.append(dialog.text())
            next(button for button in dialog.buttons() if button.text() == "Cancel").click()
        QTimer.singleShot(100, cancel)
        reopened = self.make_window()
        self.assertEqual(len(observed), 1)
        self.assertIn(str(missing), observed[0])
        self.assertIsNone(reopened.link_controller.manager)
        self.assertEqual(self.settings.value(PROJECT_SETTING), str(missing))

    def test_missing_saved_project_can_choose_new_folder_or_cancel_picker(self):
        controller = self.window.link_controller
        controller.manager = None
        missing = self.root / "missing-project"
        self.settings.setValue(PROJECT_SETTING, str(missing))
        replacement = self.root / "replacement"
        replacement.mkdir()
        def choose():
            dialog = self.app.activeModalWidget()
            next(button for button in dialog.buttons() if button.text() == "Choose Another Folder").click()
        with patch("record_link_ui.QFileDialog.getExistingDirectory", side_effect=["", str(replacement)]):
            QTimer.singleShot(0, choose)
            self.assertIsNone(controller.ensure_project())
            self.assertEqual(self.settings.value(PROJECT_SETTING), str(missing))
            QTimer.singleShot(0, choose)
            manager = controller.ensure_project()
        self.assertEqual(manager.path, replacement / DATABASE_NAME)
        self.assertEqual(manager.links(), [])
        self.assertEqual(self.settings.value(PROJECT_SETTING), str(replacement))
        self.assertFalse(missing.exists())

    def test_retry_reopens_restored_project_with_existing_links(self):
        controller = self.window.link_controller
        document = self.source / "request.txt"
        document.write_text("Request", encoding="utf-8")
        anchor = RecordAnchor(RecordReference.for_path(self.source, document, "Request"), RecordLocation())
        link = controller.manager.create(anchor, anchor)
        controller.manager = None
        backup = self.root / "restored-project"
        self.project.rename(backup)
        def restore_and_retry():
            dialog = self.app.activeModalWidget()
            backup.rename(self.project)
            next(button for button in dialog.buttons() if button.text() == "Retry").click()
        QTimer.singleShot(0, restore_and_retry)
        manager = controller.ensure_project()
        self.assertEqual([item.id for item in manager.links()], [link.id])
        self.assertEqual(self.settings.value(PROJECT_SETTING), str(self.project))

    def test_retry_with_empty_restored_folder_does_not_create_database(self):
        controller = self.window.link_controller
        controller.manager = None
        backup = self.root / "original-project"
        self.project.rename(backup)
        observed = []
        def cancel_missing_database():
            dialog = self.app.activeModalWidget()
            observed.append(dialog.text())
            next(button for button in dialog.buttons() if button.text() == "Cancel").click()
        def retry_empty_folder():
            dialog = self.app.activeModalWidget()
            self.project.mkdir()
            QTimer.singleShot(0, cancel_missing_database)
            next(button for button in dialog.buttons() if button.text() == "Retry").click()
        QTimer.singleShot(0, retry_empty_folder)
        self.assertIsNone(controller.ensure_project())
        self.assertIn("database is missing", observed[0])
        self.assertFalse((self.project / DATABASE_NAME).exists())
        self.assertTrue((backup / DATABASE_NAME).is_file())
        self.assertEqual(self.settings.value(PROJECT_SETTING), str(self.project))

    def test_multiple_destinations_offer_choice_and_follow_selected_anchor(self):
        _, source_pane, source_adapter, _, _, _, _ = self.text_link()
        _, target_pane, target_adapter = self.open_text("additional.txt", "Other evidence")
        self.select_text(target_pane.text_preview, 0, 5)
        target = target_adapter.capture("text", QPoint(5, 5))
        controller = self.window.link_controller
        source = controller.manager.links()[0].source
        controller.manager.create(source, target, label="Additional evidence")
        controller.changed.emit()
        self.window._activate_document_pane(source_pane)
        self.drain()
        cursor = QTextCursor(source_pane.text_preview.document())
        cursor.setPosition(18)
        position = source_pane.text_preview.cursorRect(cursor).center()
        hits = source_adapter.hits("text", position)
        self.assertEqual(len(hits), 2)
        captions = []
        def choose_destination():
            menu = self.app.activePopupWidget()
            if isinstance(menu, QMenu):
                try:
                    captions.extend(action.text() for action in menu.actions())
                    for action in menu.actions():
                        if "Additional evidence" in action.text():
                            action.trigger()
                            break
                finally:
                    menu.close()
        QTimer.singleShot(50, choose_destination)
        source_adapter._follow(hits, source_pane.text_preview.viewport().mapToGlobal(position))
        self.drain()
        self.assertEqual(len(captions), 2)
        self.assertIs(self.window._active_document_pane, target_pane)
        self.assertEqual(target_pane.text_preview.textCursor().selectedText(), "Other")

    def ectd_anchor(self):
        sequence = self.source / "0000"
        (sequence / "m3").mkdir(parents=True)
        index = sequence / "index.xml"
        index.write_text(
            '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<m3-quality><leaf ID="stability" operation="new" xlink:href="m3/stability.txt">'
            '<title>Stability</title></leaf></m3-quality></ectd:ectd>', encoding="utf-8")
        path = sequence / "m3" / "stability.txt"
        path.write_text("Long term stability supports approval.", encoding="utf-8")
        self.window._load_library_application(load_submission(self.source))
        self.window._open_document_from_tree(path, "Stability")
        self.drain()
        pane = self.window._document_panes[self.window._document_key(path)]
        self.select_text(pane.text_preview, 10, 19)
        adapter = next(adapter for adapter in self.window.link_controller.adapters if adapter.pane is pane)
        anchor = adapter.capture("text", QPoint(5, 5))
        self.window.link_controller.manager.create(anchor, anchor)
        return path, index, anchor

    def test_saved_ectd_link_loads_application_and_reveals_exact_target_record(self):
        path, index, anchor = self.ectd_anchor()
        before = {file: file.read_bytes() for file in (path, index)}
        reopened = self.make_window()
        self.assertEqual(reopened._loaded_applications, {})
        reopened.link_controller.navigate(anchor)
        self.drain()
        self.assertEqual(len(reopened._loaded_applications), 1)
        self.assertEqual(reopened.tree.currentItem().text(0), "Stability")
        ancestor = reopened.tree.currentItem().parent()
        while ancestor is not None:
            self.assertTrue(ancestor.isExpanded())
            ancestor = ancestor.parent()
        pane = reopened._document_panes[reopened._document_key(path)]
        self.assertEqual(pane.text_preview.textCursor().selectedText(), "stability")
        self.assertEqual({file: file.read_bytes() for file in before}, before)

    def test_unreadable_target_application_reports_failure_without_losing_links(self):
        _, index, anchor = self.ectd_anchor()
        index.write_text("<broken", encoding="utf-8")
        reopened = self.make_window()
        with patch("record_link_ui.QMessageBox.warning") as warning:
            reopened.link_controller.run(lambda: reopened.link_controller.navigate(anchor))
        warning.assert_called_once()
        self.assertEqual(len(reopened.link_controller.manager.links()), 1)
        self.assertEqual(index.read_text(), "<broken")

    def test_missing_attachment_can_be_linked_as_a_whole_metadata_record(self):
        path, index, _ = self.ectd_anchor()
        item = self.window._find_document_tree_item(path, self.window.application)
        reference = self.window._link_record_for_item(item)
        path.unlink()
        anchor = RecordAnchor(reference, RecordLocation())
        self.window.link_controller.manager.create(anchor, anchor)
        reopened = self.make_window()
        reopened.link_controller.navigate(anchor)
        self.drain()
        self.assertEqual(reopened.tree.currentItem().text(0), "Stability")
        self.assertFalse(path.exists())
        self.assertTrue(index.is_file())

    def test_unresolved_leaf_uses_native_metadata_identity_without_opening_unsafe_reference(self):
        sequence = self.source / "0000"
        sequence.mkdir()
        index = sequence / "index.xml"
        index.write_text(
            '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<m3-quality><leaf ID="unresolved" operation="new" xlink:href="https://example.invalid/file.pdf">'
            '<title>Unresolved record</title></leaf></m3-quality></ectd:ectd>', encoding="utf-8")
        before = index.read_bytes()
        self.window._load_library_application(load_submission(self.source))
        state = self.window._loaded_applications[self.window._application_key(self.window.application)]
        iterator = QTreeWidgetItemIterator(state.tree_item)
        item = None
        while iterator.value() is not None:
            if iterator.value().text(0) == "Unresolved record":
                item = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(item)
        reference = self.window._link_record_for_item(item)
        self.assertIsNotNone(reference)
        self.assertIsNone(reference.document_path)
        anchor = RecordAnchor(reference, RecordLocation())
        self.window.link_controller.manager.create(anchor, anchor)
        reopened = self.make_window()
        with patch("desktop_app.DocumentViewerPane.set_document") as open_file:
            reopened.link_controller.navigate(anchor)
        self.assertEqual(reopened.tree.currentItem().text(0), "Unresolved record")
        open_file.assert_not_called()
        self.assertEqual(index.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
