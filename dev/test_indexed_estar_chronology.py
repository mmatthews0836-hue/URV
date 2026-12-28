"""Focused R3 validation for indexed eSTAR chronology."""

import hashlib
import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import desktop_app as desktop_app_module
import metadata_cache
from metadata_cache import MetadataCache
from desktop_app import (
    ApplicationLibraryPanel, EctdWindow, EStarAttachmentSelection, EStarFormSelection,
    LifecycleTreeItem, SubmissionParseDialog,
)
from pdf_test_fixtures import text_pdf
from submission_model import load_submission
from test_document_lifecycle import leaf, write_sequence
from test_pdf_restoration import ESTAR_DATASETS, xfa_pdf
from user_data_manager import UserDataManager


def estar_pdf(title_suffix="", *, attachment=None):
    title = "electronic Submission Template And Resource" + title_suffix
    return xfa_pdf(ESTAR_DATASETS, title=title, attachment=attachment)


def write_regional(root, number, submission_date):
    folder = root / number / "m1" / "us"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "us-regional.xml").write_text(
        '<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda" '
        'xmlns:xlink="http://www.w3c.org/1999/xlink">'
        '<admin><application-set><application><application-information>'
        '<application-number application-type="nda">123456</application-number>'
        '</application-information><submission-information>'
        '<submission-id submission-type="original">1</submission-id>'
        '<sequence-number>{}</sequence-number>'
        '<submission-date>{}</submission-date>'
        '</submission-information></application></application-set></admin>'
        '<m1-regional><m1-2-cover-letters>'
        '<leaf ID="cover" operation="new" xlink:href="cover.pdf"><title>Cover Letter</title></leaf>'
        '</m1-2-cover-letters></m1-regional>'
        '</fda-regional:fda-regional>'.format(number, submission_date),
        encoding="utf-8",
    )
    (folder / "cover.pdf").write_bytes(text_pdf("Cover letter"))


def add_sequence(root, number, submission_date, m2):
    write_sequence(root, number, regional=leaf("cover", "new", "cover.pdf"), m2=m2)
    write_regional(root, number, submission_date)


class IndexedEStarChronologyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patch("user_data_manager._default_user_data_path",
              return_value=self.root / "store").start()
        patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_schedule_document_index").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        self.addCleanup(patch.stopall)
        self.manager = UserDataManager()
        self.application_root = self.root / "nda123456"
        self.window_count = 0

    def window(self):
        self.window_count += 1
        settings = QSettings(str(self.root / "settings_{}.ini".format(self.window_count)),
                             QSettings.Format.IniFormat)
        settings.setFallbacksEnabled(False)
        settings.setValue("license/tier", "professional")
        window = EctdWindow(settings=settings, user_data_manager=self.manager)
        self.addCleanup(self.close_window, window)
        return window

    def window_with_settings(self, settings_path):
        settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
        settings.setFallbacksEnabled(False)
        settings.setValue("license/tier", "professional")
        window = EctdWindow(settings=settings, user_data_manager=self.manager)
        self.addCleanup(self.close_window, window)
        return window

    @staticmethod
    def close_window(window):
        window.close()
        window.deleteLater()
        QTest.qWait(20)

    def model(self):
        return load_submission(self.application_root)

    @staticmethod
    def tree_items(item):
        yield item
        for index in range(item.childCount()):
            yield from IndexedEStarChronologyTests.tree_items(item.child(index))

    def events(self, window, model):
        state = window._loaded_applications[window._application_key(model)]
        found = []
        for item in self.tree_items(state.tree_item):
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, LifecycleTreeItem) and payload.event.estar is not None:
                found.append((item, payload))
        return found

    def state(self, window, model):
        return window._loaded_applications[window._application_key(model)]

    def top_level_texts(self, window, model):
        state = self.state(window, model)
        return [state.tree_item.child(i).text(0) for i in range(state.tree_item.childCount())]

    def build_single_estar_application(self, *, attachment=None):
        add_sequence(
            self.application_root, "0000", "2024-01-05",
            leaf("plain", "new", "plain.pdf", title="Plain PDF") +
            leaf("estar", "new", "2024-05-01_estar.pdf", title="eSTAR PDF"),
        )
        plain = self.application_root / "0000" / "plain.pdf"
        estar = self.application_root / "0000" / "2024-05-01_estar.pdf"
        plain.write_bytes(text_pdf("plain indexed pdf"))
        estar.write_bytes(estar_pdf(attachment=attachment))
        return plain, estar

    def test_single_estar_event_metadata_source_and_navigation(self):
        attachment_data = text_pdf("Embedded report")
        plain, estar = self.build_single_estar_application(attachment=attachment_data)
        originals = {plain: plain.read_bytes(), estar: estar.read_bytes()}
        window = self.window()
        model = self.model()
        window._load_library_application(model)
        state = self.state(window, model)
        events = self.events(window, model)
        self.assertEqual(len(events), 1)
        item, payload = events[0]
        event = payload.event

        self.assertEqual(event.event_type, "eSTAR Submission")
        self.assertEqual(event.source_type, "Other")
        self.assertEqual(event.event_title, "electronic Submission Template And Resource")
        self.assertEqual(event.source_document.resolve(), estar.resolve())
        self.assertEqual(event.associated_sequence, "0000")
        self.assertEqual(event.original_extracted_values["associated_sequence"], None)
        self.assertEqual(payload.sequence.number, "0000")
        self.assertEqual(payload.application_path, model.folder_path)
        self.assertEqual(event.event_date, date(2024, 5, 1))
        self.assertEqual(event.date_source, "filename")
        self.assertEqual(event.date_location, "Filename")
        self.assertEqual(event.date_context, "2024-05-01_estar.pdf")
        self.assertEqual(event.estar.template, "nIVD eSTAR")
        self.assertEqual(event.estar.version, "7.01")
        self.assertEqual(event.estar.completion, "Reported complete")
        self.assertEqual(event.estar.title, "Initial 510(k)")
        self.assertEqual(event.estar.application_id_texts, ("K123456",))
        self.assertEqual(len(event.estar.attachments), 1)
        self.assertEqual(event.estar.attachments[0].name, "report.pdf")
        self.assertEqual(event.estar.attachments[0].description, "fixture attachment")
        self.assertEqual(state.indexed_estar_errors, [])
        self.assertEqual(state.indexed_estar_sources, [(estar, model.sequences[0])])
        self.assertEqual(len(self.top_level_texts(window, model)), 2)
        texts = [node.text(0) for node in self.tree_items(state.tree_item)]
        self.assertIn("Plain PDF", texts)
        self.assertIn("eSTAR PDF", texts)
        self.assertEqual(item.text(0), "2024 MAY 01 \u26a0 electronic Submission Template And Resource")
        self.assertIn("eSTAR: nIVD eSTAR", item.toolTip(0))
        self.assertIn(str(estar), item.toolTip(0))
        self.assertEqual(item.childCount(), 2)
        form = item.child(0)
        attachment = item.child(1)
        self.assertEqual(form.text(0), "Completed eSTAR Form.pdf")
        form_payload = form.data(0, Qt.ItemDataRole.UserRole)
        self.assertIsInstance(form_payload, EStarFormSelection)
        self.assertIs(form_payload.event, event)
        self.assertEqual(attachment.text(0), "report.pdf")
        attachment_payload = attachment.data(0, Qt.ItemDataRole.UserRole)
        self.assertIsInstance(attachment_payload, EStarAttachmentSelection)
        self.assertIs(attachment_payload.event, event)
        self.assertEqual(attachment_payload.attachment.name, "report.pdf")

        item.setExpanded(False)
        with patch.object(window, "_open_correspondence_event") as opened:
            window._on_tree_item_clicked(item, 0)
            self.assertTrue(item.isExpanded())
            opened.assert_not_called()
            window._on_tree_item_clicked(form, 0)
            opened.assert_called_once_with(event)
        with patch.object(window, "_open_document_from_tree") as opened:
            window._open_correspondence_event(event)
            opened.assert_called_once_with(estar, event.event_title)
        with patch.object(window, "_open_estar_attachment") as opened:
            window._on_tree_item_clicked(attachment, 0)
            opened.assert_called_once_with(attachment_payload)
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)

    def test_multiple_estar_pdfs_multiple_sequences_association_and_order(self):
        add_sequence(
            self.application_root, "0000", "2024-01-05",
            leaf("plain0", "new", "2024-04-01_plain.pdf", title="Plain Zero") +
            leaf("estar_a", "new", "2024-05-01_estar_a.pdf", title="eSTAR A"),
        )
        add_sequence(
            self.application_root, "0001", "2024-02-10",
            leaf("plain1", "new", "plain1.pdf", title="Plain One") +
            leaf("estar_b", "new", "2024-03-15_estar_b.pdf", title="eSTAR B"),
        )
        seq0 = self.application_root / "0000"
        seq1 = self.application_root / "0001"
        (seq0 / "2024-04-01_plain.pdf").write_bytes(text_pdf("plain zero"))
        estar_a = seq0 / "2024-05-01_estar_a.pdf"
        estar_a.write_bytes(estar_pdf(" A"))
        (seq1 / "plain1.pdf").write_bytes(text_pdf("plain one"))
        estar_b = seq1 / "2024-03-15_estar_b.pdf"
        estar_b.write_bytes(estar_pdf(" B"))
        originals = {path: path.read_bytes() for path in (estar_a, estar_b)}
        window = self.window()
        model = self.model()
        window._load_library_application(model)
        events = self.events(window, model)
        self.assertEqual(len(events), 2)
        by_path = {payload.event.source_document.resolve(): (item, payload) for item, payload in events}
        item_a, payload_a = by_path[estar_a.resolve()]
        item_b, payload_b = by_path[estar_b.resolve()]
        self.assertEqual(payload_a.event.associated_sequence, "0000")
        self.assertEqual(payload_b.event.associated_sequence, "0001")
        self.assertEqual(payload_a.sequence.number, "0000")
        self.assertEqual(payload_b.sequence.number, "0001")
        self.assertEqual(payload_a.event.event_title, "electronic Submission Template And Resource A")
        self.assertEqual(payload_b.event.event_title, "electronic Submission Template And Resource B")
        self.assertEqual(payload_a.event.event_date, date(2024, 5, 1))
        self.assertEqual(payload_b.event.event_date, date(2024, 3, 15))
        self.assertEqual(item_a.text(0),
                         "2024 MAY 01 \u26a0 electronic Submission Template And Resource A")
        self.assertEqual(item_b.text(0),
                         "2024 MAR 15 \u26a0 electronic Submission Template And Resource B")
        top = self.top_level_texts(window, model)
        self.assertEqual(len(top), 4)
        self.assertTrue(top[0].startswith("2024 JAN 05"), top)
        self.assertIn("0000", top[0])
        self.assertTrue(top[1].startswith("2024 FEB 10"), top)
        self.assertIn("0001", top[1])
        self.assertTrue(top[2].startswith("2024 MAR 15"), top)
        self.assertIn(" B", top[2])
        self.assertTrue(top[3].startswith("2024 MAY 01"), top)
        self.assertIn(" A", top[3])
        state = self.state(window, model)
        self.assertEqual(state.indexed_estar_errors, [])
        self.assertEqual(len(state.indexed_estar_sources), 2)
        source_pairs = {(path.resolve(), sequence.number)
                        for path, sequence in state.indexed_estar_sources}
        self.assertEqual(source_pairs, {(estar_a.resolve(), "0000"), (estar_b.resolve(), "0001")})
        self.assertEqual(state.model.sequences[0].number, "0000")
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)

    def test_no_estar_pdfs_preserve_existing_chronology(self):
        add_sequence(
            self.application_root, "0000", "2024-01-05",
            leaf("plain", "new", "plain.pdf", title="Plain PDF"),
        )
        plain = self.application_root / "0000" / "plain.pdf"
        plain.write_bytes(text_pdf("plain indexed pdf"))
        original = plain.read_bytes()
        window = self.window()
        model = self.model()
        window._load_library_application(model)
        state = self.state(window, model)
        self.assertEqual(self.events(window, model), [])
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertEqual(state.indexed_estar_errors, [])
        self.assertEqual(len(self.top_level_texts(window, model)), 1)
        self.assertTrue(self.top_level_texts(window, model)[0].startswith("2024 JAN 05"))
        self.assertIn("Plain PDF", [item.text(0) for item in self.tree_items(state.tree_item)])
        self.assertIn((plain, ((plain.stat().st_mtime_ns, plain.stat().st_size), False)),
                      window._estar_index_cache.items())
        self.assertNotIn((self.application_root / "0000" / "m1" / "us" / "cover.pdf", True),
                         window._estar_index_cache.items())
        self.assertEqual(plain.read_bytes(), original)

    def test_repeated_chronology_construction_has_no_duplicate_events_and_reuses_cache(self):
        plain, estar = self.build_single_estar_application()
        window = self.window()
        model = self.model()
        window._load_library_application(model)
        self.assertEqual(len(self.events(window, model)), 1)
        cached = window._estar_index_cache[estar]
        self.assertEqual(cached, ((estar.stat().st_mtime_ns, estar.stat().st_size), True))
        with patch.object(desktop_app_module, "inspect_indexed_pdf_entries",
                          side_effect=AssertionError("must not inspect")) as inspect:
            for _ in range(2):
                window._refresh_lifecycle_tree(model)
                events = self.events(window, model)
                self.assertEqual(len(events), 1)
                self.assertEqual(events[0][1].event.source_document.resolve(), estar.resolve())
                self.assertEqual(events[0][1].event.associated_sequence, "0000")
                state = self.state(window, model)
                self.assertEqual(len(state.indexed_estar_sources), 1)
                self.assertEqual(state.indexed_estar_errors, [])
        self.assertEqual(inspect.call_count, 0)
        self.assertEqual(window._estar_index_cache[estar], cached)

    def test_cache_invalidation_updates_chronology_after_pdf_change(self):
        plain, estar = self.build_single_estar_application()
        window = self.window()
        model = self.model()
        window._load_library_application(model)
        self.assertEqual(len(self.events(window, model)), 1)
        old_stamp = estar.stat().st_mtime_ns
        plain_bytes = text_pdf("no longer eSTAR")
        estar.write_bytes(plain_bytes)
        os.utime(estar, ns=(estar.stat().st_atime_ns, old_stamp + 1_000_000))
        window._refresh_lifecycle_tree(model)
        self.assertEqual(self.events(window, model), [])
        state = self.state(window, model)
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertEqual(state.indexed_estar_errors, [])
        self.assertFalse(window._estar_index_cache[estar][1])
        self.assertEqual(window._estar_index_cache[estar][0],
                         (estar.stat().st_mtime_ns, estar.stat().st_size))
        self.assertIn("Plain PDF", [item.text(0) for item in self.tree_items(state.tree_item)])
        self.assertEqual(estar.read_bytes(), plain_bytes)

        new_estar = estar_pdf()
        estar.write_bytes(new_estar)
        os.utime(estar, ns=(estar.stat().st_atime_ns, old_stamp + 2_000_000))
        window._refresh_lifecycle_tree(model)
        events = self.events(window, model)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][1].event.associated_sequence, "0000")
        self.assertTrue(window._estar_index_cache[estar][1])
        self.assertEqual(estar.read_bytes(), new_estar)

    def test_negative_detection_creates_no_false_events(self):
        plain, estar = self.build_single_estar_application()
        def negative(entries):
            return [{"status": "checked",
                     "stamp": [Path(entry["path"]).stat().st_mtime_ns,
                               Path(entry["path"]).stat().st_size],
                     "detected": False} for entry in entries]
        window = self.window()
        model = self.model()
        with patch.object(desktop_app_module, "inspect_indexed_pdf_entries", side_effect=negative):
            window._load_library_application(model)
        state = self.state(window, model)
        self.assertEqual(self.events(window, model), [])
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertEqual(state.indexed_estar_errors, [])
        self.assertFalse(window._estar_index_cache[estar][1])
        self.assertFalse(window._estar_index_cache[plain][1])
        self.assertTrue(any(item.text(0).startswith("2024 JAN 05")
                            for item in self.tree_items(state.tree_item)))

    def test_missing_and_malformed_results_are_reported_without_blocking_chronology(self):
        plain, estar = self.build_single_estar_application()
        window = self.window()
        model = self.model()
        window._restoring_workspace = True
        with patch.object(desktop_app_module, "inspect_indexed_pdf_entries",
                          side_effect=lambda entries: [{"status": "missing"} for _ in entries]):
            window._load_library_application(model)
        state = self.state(window, model)
        self.assertEqual(self.events(window, model), [])
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertTrue(any("Indexed PDF is unavailable" in message
                            for message in state.indexed_estar_errors))
        self.assertTrue(any("Indexed PDF is unavailable" in message
                            for message in state.content_scan_errors))
        self.assertTrue(any(item.text(0).startswith("2024 JAN 05")
                            for item in self.tree_items(state.tree_item)))
        self.assertIn("Plain PDF", [item.text(0) for item in self.tree_items(state.tree_item)])
        window.close()

        window = self.window()
        model = self.model()
        def malformed(entries):
            results = []
            for entry in entries:
                path = Path(entry["path"])
                stamp = [path.stat().st_mtime_ns, path.stat().st_size]
                if "estar" in path.name:
                    results.append({"status": "checked", "stamp": stamp, "detected": "yes"})
                else:
                    results.append({"status": "checked", "stamp": stamp, "detected": False})
            return results
        with patch.object(desktop_app_module, "inspect_indexed_pdf_entries", side_effect=malformed):
            window._load_library_application(model)
        state = self.state(window, model)
        self.assertEqual(self.events(window, model), [])
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertTrue(any("Invalid PDF inspection classification" in message
                            for message in state.indexed_estar_errors))
        self.assertTrue(any("2024-05-01_estar.pdf" in message
                            for message in state.content_scan_errors))
        self.assertIn("Plain PDF", [item.text(0) for item in self.tree_items(state.tree_item)])
        self.assertEqual(estar.read_bytes(), estar_pdf())

    def test_worker_failure_and_invalid_result_list_preserve_chronology_and_report_errors(self):
        plain, estar = self.build_single_estar_application()
        window = self.window()
        model = self.model()
        with patch.object(desktop_app_module, "inspect_indexed_pdf_entries",
                          side_effect=RuntimeError("worker unavailable")):
            window._load_library_application(model)
        state = self.state(window, model)
        self.assertEqual(self.events(window, model), [])
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertTrue(any("worker unavailable" in message
                            for message in state.indexed_estar_errors))
        self.assertTrue(any("worker unavailable" in message
                            for message in state.content_scan_errors))
        texts = [item.text(0) for item in self.tree_items(state.tree_item)]
        self.assertIn("Plain PDF", texts)
        self.assertIn("eSTAR PDF", texts)
        self.assertTrue(any(text.startswith("2024 JAN 05") for text in texts))
        self.assertEqual(window._estar_index_cache, {})
        window.close()

        window = self.window()
        model = self.model()
        with patch.object(desktop_app_module, "inspect_indexed_pdf_entries", return_value=[]):
            window._load_library_application(model)
        state = self.state(window, model)
        self.assertEqual(self.events(window, model), [])
        self.assertEqual(state.indexed_estar_sources, [])
        self.assertTrue(any("invalid inspection results" in message
                            for message in state.indexed_estar_errors))
        self.assertIn("Plain PDF", [item.text(0) for item in self.tree_items(state.tree_item)])
        self.assertEqual(estar.read_bytes(), estar_pdf())

    def test_event_date_uses_documented_file_modified_fallback(self):
        add_sequence(
            self.application_root, "0000", "2024-01-05",
            leaf("estar", "new", "estar_undated.pdf", title="eSTAR PDF"),
        )
        estar = self.application_root / "0000" / "estar_undated.pdf"
        estar.write_bytes(estar_pdf())
        timestamp = datetime(2024, 6, 2, 12, 0).timestamp()
        os.utime(estar, (timestamp, timestamp))
        window = self.window()
        model = self.model()
        window._load_library_application(model)
        events = self.events(window, model)
        self.assertEqual(len(events), 1)
        event = events[0][1].event
        self.assertEqual(event.event_date, date(2024, 6, 2))
        self.assertEqual(event.date_source, "file_modified")
        self.assertEqual(event.date_location, "Filesystem metadata")
        self.assertEqual(event.date_context, "File modification time")
        self.assertNotEqual(event.event_date, date(2024, 1, 5))
        self.assertEqual(events[0][0].text(0),
                         "2024 JUN 02 \u26a0 electronic Submission Template And Resource")

    def test_background_worker_dialog_creates_indexed_estar_chronology(self):
        add_sequence(
            self.application_root, "0000", "2024-01-05",
            leaf("plain", "new", "plain.pdf", title="Plain PDF") +
            leaf("estar", "new", "2024-05-01_estar.pdf", title="eSTAR PDF"),
        )
        plain = self.application_root / "0000" / "plain.pdf"
        estar = self.application_root / "0000" / "2024-05-01_estar.pdf"
        plain.write_bytes(text_pdf("plain indexed pdf"))
        estar.write_bytes(estar_pdf())
        original = estar.read_bytes()
        window = self.window()
        dialog = SubmissionParseDialog(
            window, str(self.application_root), True,
            window._prepare_open_submission_discovery, window._finish_open_submission,
        )
        window._submission_parse_dialog = dialog
        try:
            dialog.start()
            for _ in range(1800):
                QTest.qWait(50)
                if dialog.completed:
                    break
            window._submission_parse_dialog = None
            self.assertTrue(dialog.completed, "loading did not finish")
            self.assertEqual(dialog.error, "")
            self.assertIsNotNone(dialog.application)
            events = self.events(window, dialog.application)
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0][1].event.associated_sequence, "0000")
            self.assertEqual(events[0][1].event.source_document.resolve(), estar.resolve())
            state = self.state(window, dialog.application)
            self.assertEqual(state.indexed_estar_errors, [])
            self.assertEqual(state.indexed_estar_sources,
                             [(estar, dialog.application.sequences[0])])
            self.assertTrue(window._estar_index_cache[estar][1])
            self.assertEqual(estar.read_bytes(), original)
        finally:
            if not dialog.completed:
                dialog.abandoned = True
            window._submission_parse_dialog = None
            dialog.deleteLater()

    def test_persistent_detection_cache_cold_warm_and_event_cache_without_locking_errors(self):
        plain, estar = self.build_single_estar_application()
        settings_path = self.root / "persistent.ini"
        warnings = []
        original_warning = metadata_cache.logger.warning

        def capture(message, *args, **kwargs):
            warnings.append(message % args if args else message)
            return original_warning(message, *args, **kwargs)

        window = self.window_with_settings(settings_path)
        model = self.model()
        with patch.object(metadata_cache.logger, "warning", side_effect=capture):
            window._load_library_application(model)
        self.assertEqual(len(self.events(window, model)), 1)
        self.assertEqual(self.state(window, model).indexed_estar_errors, [])
        self.assertEqual(warnings, [])
        event_key = hashlib.sha256(
            (str(estar.absolute()) + "\0full").encode("utf-8")
        ).hexdigest()
        with MetadataCache(window.settings, (self.application_root,)) as cache:
            rows = cache.connection.execute(
                "SELECT payload FROM events WHERE key=?", (event_key,)
            ).fetchall()
            detections = cache.connection.execute("SELECT detected FROM detections").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertIn("electronic Submission Template And Resource", rows[0][0])
        self.assertEqual(sorted(row[0] for row in detections), [0, 0, 1])
        window.close()
        QTest.qWait(20)

        with patch.object(desktop_app_module, "inspect_indexed_pdf_entries",
                          side_effect=AssertionError("must not inspect")) as inspect:
            second = self.window_with_settings(settings_path)
            second_model = self.model()
            with patch.object(metadata_cache.logger, "warning", side_effect=capture):
                second._load_library_application(second_model)
        self.assertEqual(inspect.call_count, 0)
        self.assertEqual(len(self.events(second, second_model)), 1)
        self.assertEqual(self.state(second, second_model).indexed_estar_errors, [])
        self.assertEqual(warnings, [])

    def test_partial_detection_cache_skips_cached_entry_and_caches_missing_entry(self):
        plain, estar = self.build_single_estar_application()
        settings_path = self.root / "partial.ini"
        settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
        settings.setFallbacksEnabled(False)
        with MetadataCache(settings, (self.application_root,)) as cache:
            _detected, fingerprint = cache.read_detection(estar)
            cache.write_detection(estar, True, fingerprint)
        window = self.window_with_settings(settings_path)
        model = self.model()
        captured = []
        warnings = []
        original = desktop_app_module.inspect_indexed_pdf_entries
        original_warning = metadata_cache.logger.warning

        def spy(entries):
            captured.append(entries)
            return original(entries)

        def capture(message, *args, **kwargs):
            warnings.append(message % args if args else message)
            return original_warning(message, *args, **kwargs)

        with patch.object(desktop_app_module, "inspect_indexed_pdf_entries", side_effect=spy), \
                patch.object(metadata_cache.logger, "warning", side_effect=capture):
            window._load_library_application(model)
        self.assertEqual(len(captured), 1)
        entries = {Path(entry["path"]).resolve(): entry["cached"] for entry in captured[0]}
        self.assertEqual(entries[estar.resolve()][1], True)
        self.assertIsNone(entries[plain.resolve()])
        self.assertEqual(len(self.events(window, model)), 1)
        self.assertEqual(self.state(window, model).indexed_estar_errors, [])
        self.assertEqual(warnings, [])
        with MetadataCache(window.settings, (self.application_root,)) as cache:
            detections = cache.connection.execute(
                "SELECT key, detected FROM detections"
            ).fetchall()
        self.assertEqual(len(detections), 3)


if __name__ == "__main__":
    unittest.main()
