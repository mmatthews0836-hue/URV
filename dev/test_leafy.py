import os
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, QThreadPool, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from desktop_app import ApplicationLibraryPanel, EctdWindow
from leafy_assistant import (
    ENABLED_KEY, FREQUENCY_KEY, POSITION_KEY, LeafyAssistant, LeafyContext,
    observations_for, suggestions_for,
)
from record_links import LinkManager, RecordAnchor, RecordLocation, RecordReference, TextLocation
from submission_model import SubmissionSequence, load_submission
from test_document_lifecycle import leaf, write_sequence
from test_spl import SPL
from test_xport import xpt_fixture
from workspace_applications import WorkspaceApplications


class ObservationTests(unittest.TestCase):
    def test_rules_are_deterministic_and_do_not_guess_counts(self):
        context = LeafyContext(kind="application", sequence_numbers=("0000", "0002"))
        messages = observations_for(context)
        self.assertEqual(messages, observations_for(context))
        self.assertIn("0001", messages[1])
        self.assertIn("do not necessarily mean missing", messages[1])
        self.assertNotIn("0 indexed documents", observations_for(
            LeafyContext(kind="sequence", sequence_number="0001"))[0])
        self.assertIn("0 indexed documents", observations_for(
            LeafyContext(kind="sequence", sequence_number="0001", document_count=0))[0])
        self.assertIn("Dataset Summary", observations_for(
            LeafyContext(kind="dataset", dataset_variables=2, dataset_min_records=1))[0])
        self.assertIn("1-10 possible records", observations_for(
            LeafyContext(kind="dataset", dataset_variables=1, dataset_min_records=1,
                         dataset_max_records=10))[0])
        self.assertIn("3 sections, 1 tables, and 2 NDCs", observations_for(
            LeafyContext(kind="spl", spl_sections=3, spl_tables=1, spl_ndcs=2))[0])

    def test_richer_loaded_facts_and_actions(self):
        context = LeafyContext(kind="dataset", dataset_variables=2, dataset_min_records=3,
                               dataset_max_records=3, dataset_variable_names=("USUBJID", "AGE"),
                               dataset_type="SDTM", dataset_has_define=True, dataset_related_documents=2,
                               related_links=2, related_labeling_links=1, related_dataset_links=1)
        messages = " ".join(observations_for(context))
        for value in ("USUBJID", "AGE", "SDTM", "Define-XML", "2 related documents",
                      "2 saved user links", "labeling location", "dataset file"):
            self.assertIn(value, messages)
        self.assertIn("open_related", [item.action for item in suggestions_for(context)])
        self.assertIn("metadata was loaded", " ".join(observations_for(
            LeafyContext(kind="dataset", dataset_has_define=False))))
        self.assertIn("Sample Product", " ".join(observations_for(
            LeafyContext(kind="spl", spl_product="Sample Product", spl_ndc_examples=("123-45",),
                         spl_section_titles=("Warnings",), spl_packages=2))))


class LeafyWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = QSettings(str(Path(self.temp.name) / "settings.ini"), QSettings.Format.IniFormat)
        self.parent = QWidget()
        self.parent.resize(800, 600)
        self.parent.show()
        self.leafy = LeafyAssistant(self.parent, self.settings)
        self.leafy.load_settings()
        self.addCleanup(self.close_parent)

    def close_parent(self):
        self.leafy.shutdown()
        self.parent.close()
        self.parent.deleteLater()
        self.app.processEvents()

    def test_enable_hide_close_and_restore(self):
        self.assertFalse(self.leafy.active)
        self.leafy.set_enabled(True)
        self.assertTrue(self.leafy.isVisible())
        self.leafy.close_button.click()
        self.assertFalse(self.leafy.active)
        self.assertTrue(self.settings.value(ENABLED_KEY, type=bool))
        self.leafy.show_for_session()
        self.assertTrue(self.leafy.isVisible())
        self.leafy.hide_for_session()
        reopened = LeafyAssistant(self.parent, self.settings)
        reopened.load_settings()
        self.assertTrue(reopened.active)
        reopened.set_enabled(False)
        self.assertFalse(self.settings.value(ENABLED_KEY, type=bool))
        reopened.shutdown()

    def test_incremental_drag_persists_and_resize_clamps(self):
        self.leafy.set_enabled(True)
        start = self.leafy.mapToGlobal(QPoint(45, 50))

        def send(kind, pos, button, buttons):
            local = QPointF(self.leafy.mapFromGlobal(pos))
            event = QMouseEvent(kind, local, QPointF(pos), button, buttons, Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(self.leafy, event)

        send(QEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        for offset in range(1, 21):
            send(QEvent.Type.MouseMove, start + QPoint(-offset, -offset),
                 Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        send(QEvent.Type.MouseButtonRelease, start + QPoint(-20, -20),
             Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
        position = self.leafy.pos()
        self.assertEqual(self.settings.value(POSITION_KEY), position)
        reopened = LeafyAssistant(self.parent, self.settings)
        reopened.load_settings()
        self.assertEqual(reopened.pos(), position)
        self.parent.resize(250, 200)
        self.app.processEvents()
        self.assertLessEqual(reopened.x() + reopened.width(), self.parent.width())
        self.assertLessEqual(reopened.y() + reopened.height(), self.parent.height())
        reopened.shutdown()

    def test_animations_and_click_through_bubble(self):
        self.leafy.set_enabled(True)
        self.assertTrue(self.leafy.bubble.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
        seen = []
        for _ in range(4):
            self.leafy._start_idle()
            seen.append(self.leafy._animation)
            for _ in range(9):
                self.leafy._advance_animation()
            self.assertFalse(self.leafy.animation_timer.isActive())
        self.assertEqual(seen, ["blink", "bounce", "eyebrow", "hop"])
        self.leafy.hide_for_session()
        self.assertFalse(self.leafy.idle_timer.isActive())

    def test_setting_save_errors_are_reported(self):
        class FailingSettings(QSettings):
            def status(self):
                return QSettings.Status.AccessError

        settings = FailingSettings(str(Path(self.temp.name) / "fail.ini"), QSettings.Format.IniFormat)
        assistant = LeafyAssistant(self.parent, settings)
        notices = []
        assistant.notice.connect(notices.append)
        with self.assertLogs("leafy_assistant", level="ERROR"):
            assistant.set_enabled(True)
        self.assertFalse(assistant.enabled)
        self.assertIn("Unable to save", notices[-1])
        with self.assertLogs("leafy_assistant", level="ERROR"):
            assistant.set_frequency("low")
        self.assertEqual(assistant.frequency, "normal")
        assistant.shutdown()

    def test_position_survives_initial_small_window_before_geometry_restore(self):
        self.settings.setValue(ENABLED_KEY, True)
        self.settings.setValue(POSITION_KEY, QPoint(900, 600))
        self.parent.resize(500, 300)
        assistant = LeafyAssistant(self.parent, self.settings)
        assistant.load_settings()
        self.assertEqual(assistant.pos(), QPoint(400, 190))
        self.parent.resize(1200, 900)
        self.app.processEvents()
        self.assertEqual(assistant.pos(), QPoint(900, 600))
        assistant.shutdown()

    def test_frequency_persistence_manual_mode_and_recent_rotation(self):
        self.leafy.set_enabled(True)
        self.leafy.set_frequency("manual")
        self.leafy.set_context(LeafyContext(kind="record", sequence_number="0001"))
        QTest.qWait(20)
        self.assertFalse(self.leafy.bubble.isVisible())
        self.assertFalse(self.leafy.observation_timer.isActive())
        messages = []
        for _ in range(3):
            QTest.mouseClick(self.leafy, Qt.MouseButton.LeftButton, pos=QPoint(45, 50))
            messages.append(self.leafy.bubble.text())
        self.assertEqual(len(set(messages)), 3)
        self.assertEqual(self.settings.value(FREQUENCY_KEY), "manual")
        reopened = LeafyAssistant(self.parent, self.settings)
        reopened.load_settings()
        self.assertEqual(reopened.frequency, "manual")
        reopened.set_frequency("low")
        with patch("leafy_assistant.time.monotonic", return_value=100.0):
            reopened._automatic_observation()
            reopened.set_context(LeafyContext(kind="record"))
            self.assertGreater(reopened.observation_timer.remainingTime(), 110000)
        reopened.set_frequency("normal")
        self.assertEqual(self.settings.value(FREQUENCY_KEY), "normal")
        reopened.shutdown()

    def test_action_button_only_activates_when_clicked_and_hides_with_message(self):
        self.leafy.set_enabled(True)
        self.leafy.set_frequency("manual")
        self.leafy.set_context(LeafyContext(kind="record"))
        self.leafy._show_observation()
        actions = []
        self.leafy.action_requested.connect(actions.append)
        self.assertTrue(self.leafy.action_button.isVisible())
        self.assertEqual(actions, [])
        self.leafy.action_button.click()
        self.assertEqual(actions, ["show_details"])
        self.assertFalse(self.leafy.bubble.isVisible())
        self.assertFalse(self.leafy.action_button.isVisible())

    def test_automatic_frequency_repeats_and_manual_stops_it(self):
        self.leafy.set_enabled(True)
        with patch.dict("leafy_assistant.FREQUENCIES", {"normal": 0.05}):
            self.leafy.set_context(LeafyContext(kind="record"))
            QTest.qWait(170)
            self.assertGreaterEqual(len(self.leafy._recent), 2)
            self.assertNotEqual(self.leafy._recent[-1], self.leafy._recent[-2])
            self.leafy.set_frequency("manual")
            self.assertFalse(self.leafy.observation_timer.isActive())


class LeafyIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.location = self.root / "application"
        self.location.mkdir()
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setValue("license/tier", "professional")
        self.settings.setValue("features/enable_leafy", True)
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            self.window = EctdWindow(settings=self.settings)
        self.window.show()
        self.addCleanup(self.close_window)

    def close_window(self):
        QThreadPool.globalInstance().waitForDone(10000)
        self.window.close()
        while self.window.document_tabs.count():
            self.window._close_document_tab(0)
        self.window.deleteLater()
        QTest.qWait(250)

    def wait(self, condition):
        for _ in range(500):
            if condition():
                return
            QTest.qWait(10)
        self.fail("Timed out waiting for Leafy context")

    def test_menu_selection_and_async_previews(self):
        label = self.location / "label.xml"
        label.write_text(SPL.format(image=""), encoding="utf-8")
        dataset = self.location / "data.xpt"
        first = xpt_fixture(variables=[("SEX", "", 2, 8)], rows=[(b"M",)])
        second = xpt_fixture(name="ADAE")
        dataset.write_bytes(first + second[240:])
        other = self.location / "other.txt"
        other.write_text("ordinary record", encoding="utf-8")
        before = {path: path.read_bytes() for path in (label, dataset, other)}
        model = WorkspaceApplications(self.settings).add("Test Application", "", self.location)
        self.window.non_ectd_folders.add_files(self.location, [label, dataset, other])
        with patch.object(EctdWindow, "_start_summary_refresh"):
            self.window._load_library_application(model)
        self.window.leafy_enable_action.trigger()
        self.assertTrue(self.window.leafy.active)
        self.assertTrue(self.window.leafy_hide_action.isEnabled())
        self.window.leafy_hide_action.trigger()
        self.assertTrue(self.window.leafy_show_action.isEnabled())
        self.window.leafy_show_action.trigger()
        self.window._leafy_frequency_actions["manual"].trigger()
        self.assertEqual(self.window.leafy.frequency, "manual")
        self.assertTrue(self.window._leafy_frequency_actions["manual"].isChecked())
        self.window._leafy_frequency_actions["normal"].trigger()
        self.assertEqual(self.settings.value(FREQUENCY_KEY), "normal")

        def open_item(path):
            item = self.window._find_document_tree_item(path, model)
            self.assertIsNotNone(item)
            self.window.tree.setCurrentItem(item)
            self.window._on_tree_item_clicked(item, 0)

        open_item(label)
        self.wait(lambda: self.window.leafy._context.spl_sections == 3)
        self.assertEqual((self.window.leafy._context.spl_tables, self.window.leafy._context.spl_ndcs), (1, 2))
        self.assertEqual(self.window.leafy._context.spl_product, "Example Brand")
        self.assertIn("12345-001", self.window.leafy._context.spl_ndc_examples)
        self.assertIn("Warnings", self.window.leafy._context.spl_section_titles)
        open_item(dataset)
        self.wait(lambda: self.window.leafy._context.dataset_max_records == 10)
        pane = self.window._active_document_pane
        self.assertEqual(self.window.leafy._context.dataset_min_records, 1)
        self.assertEqual(self.window.leafy._context.dataset_variable_names, ("SEX",))
        self.assertFalse(self.window.leafy._context.dataset_has_define)
        pane.dataset_preview.members.setCurrentIndex(1)
        self.wait(lambda: self.window.leafy._context.dataset_variables == 3)
        item = self.window._find_document_tree_item(other, model)
        self.window.tree.setCurrentItem(item)
        self.wait(lambda: self.window.leafy._context.kind == "record")
        self.assertIsNone(self.window.leafy._context.dataset_variables)
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_sequence_and_chronology_selection_updates_context(self):
        for number in ("0000", "0002"):
            write_sequence(self.location, number, leaf("doc", "new", "file.txt"))
            (self.location / number / "file.txt").write_text("content", encoding="utf-8")
        model = load_submission(self.location)
        with patch.object(EctdWindow, "_start_summary_refresh"):
            self.window._load_library_application(model)
        self.window.leafy_enable_action.trigger()
        state = self.window._loaded_applications[self.window._application_key(model)]
        self.window.tree.setCurrentItem(state.tree_item)
        self.wait(lambda: self.window.leafy._context.kind == "application")
        self.assertIn("0001", " ".join(self.window.leafy._messages))
        sequence_item = next(
            state.tree_item.child(i) for i in range(state.tree_item.childCount())
            if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole), SubmissionSequence)
        )
        self.window.tree.setCurrentItem(sequence_item)
        self.wait(lambda: self.window.leafy._context.kind == "sequence")
        self.assertEqual(self.window.leafy._context.document_count, 1)
        self.window.navigator_view_mode.setCurrentText("Current View")
        self.wait(lambda: self.window.leafy._context.view == "Current View")

    def test_planning_dates_clusters_and_navigation_action(self):
        today = date.today()
        planning = self.root / "planning"
        nested = planning / "nested"
        nested.mkdir(parents=True)
        files = {
            "today.txt": today, "boundary.txt": today + timedelta(days=15),
            "later.txt": today + timedelta(days=16), "past.txt": today - timedelta(days=1),
            "completed.txt": today + timedelta(days=1),
        }
        for name, value in files.items():
            path = nested / name if name == "boundary.txt" else planning / name
            path.write_text("Date: {}\n".format(value.isoformat()), encoding="utf-8")
        modified = planning / "file-modified-only.txt"
        modified.write_text("No record date", encoding="utf-8")
        model = WorkspaceApplications(self.settings).add("Test Application", "", self.location)
        self.window.non_ectd_folders.set_planning_folder(self.location, planning)
        self.window.metadata_store.save_status(self.location, "Completed", planning / "completed.txt")
        with patch.object(EctdWindow, "_start_summary_refresh"):
            self.window._load_library_application(model)
        self.window.leafy_enable_action.trigger()
        state = self.window._loaded_applications[self.window._application_key(model)]
        self.window.tree.setCurrentItem(state.tree_item)
        self.wait(lambda: self.window.leafy._context.kind == "application")
        context = self.window.leafy._context
        self.assertEqual((context.upcoming_date, context.upcoming_count), (today, 2))
        self.assertGreaterEqual(context.cluster_count, 2)
        self.assertIn("not necessarily deadlines", " ".join(self.window.leafy._messages))
        self.window.navigator_view_mode.setCurrentText("Current View")
        self.wait(lambda: self.window.leafy._context.view == "Current View")
        self.window._leafy_action("show_chronology")
        self.assertEqual(self.window.navigator_view_mode.currentText(), "Chronology View")
        item = self.window._find_document_tree_item(planning / "today.txt", model)
        self.window.tree.setCurrentItem(item)
        self.wait(lambda: self.window.leafy._context.planned_date == today)
        item = self.window._find_document_tree_item(modified, model)
        self.window.tree.setCurrentItem(item)
        self.wait(lambda: self.window.leafy._context.planned_date is None)

    def test_cached_link_observation_and_explicit_related_action(self):
        dataset = self.location / "data.xpt"
        dataset.write_bytes(xpt_fixture())
        label = self.location / "label.xml"
        label.write_text(SPL.format(image=""), encoding="utf-8")
        originals = {path: path.read_bytes() for path in (dataset, label)}
        model = WorkspaceApplications(self.settings).add("Test Application", "", self.location)
        self.window.non_ectd_folders.add_files(self.location, [dataset, label])
        project = self.root / "link-project"
        project.mkdir()
        manager = LinkManager(project, self.window.link_controller.protected_roots)
        self.window.link_controller.manager = manager
        source = RecordReference.for_path(self.location, dataset, "Dataset")
        target = RecordReference.for_path(self.location, label, "Label")
        stat = label.stat()
        manager.create(RecordAnchor(source, RecordLocation()),
                       RecordAnchor(target, TextLocation("spl_report", 0, 0, "0" * 64),
                                    file_stamp=(stat.st_size, stat.st_mtime_ns)))
        with patch.object(EctdWindow, "_start_summary_refresh"):
            self.window._load_library_application(model)
        self.window.leafy_enable_action.trigger()
        item = self.window._find_document_tree_item(dataset, model)
        self.window.tree.setCurrentItem(item)
        self.window._on_tree_item_clicked(item, 0)
        self.window.link_controller.changed.emit()
        self.wait(lambda: self.window.leafy._context.related_links == 1)
        self.assertEqual(self.window.leafy._context.related_labeling_links, 1)
        with patch.object(self.window.link_controller, "browse") as browse:
            index = next(index for index, value in enumerate(self.window.leafy._observations)
                         if value.action == "open_related")
            self.window.leafy._recent.clear()
            self.window.leafy._message_index = index
            self.window.leafy._show_observation()
            browse.assert_not_called()
            self.window.leafy.action_button.click()
            self.assertEqual(browse.call_count, 1)
            self.assertEqual(browse.call_args.args[0].record_id, source.record_id)
        self.assertEqual({path: path.read_bytes() for path in originals}, originals)
