import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape, quoteattr

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop_app import ApplicationLibraryPanel, EctdWindow
from document_lifecycle import build_current_view
from hidden_records import new_hidden_record, section_key
from submission_model import DocumentNode, SubmissionNodeSelection, load_submission


def leaf(ident, operation, href=None, modified=None, title=None):
    attributes = f"ID={quoteattr(ident)} operation={quoteattr(operation)}"
    if href is not None:
        attributes += f" xlink:href={quoteattr(href)}"
    if modified is not None:
        attributes += f" modified-file={quoteattr(modified)}"
    return f"<leaf {attributes}><title>{escape(title or ident)}</title></leaf>"


def write_sequence(root, number, m2="", regional=""):
    seq = root / number
    seq.mkdir(parents=True, exist_ok=True)
    m1 = ""
    if regional:
        folder = seq / "m1" / "us"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "us-regional.xml").write_text(
            '<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda" '
            'xmlns:xlink="http://www.w3c.org/1999/xlink">'
            '<m1-regional><m1-2-cover-letters>' + regional +
            '</m1-2-cover-letters></m1-regional></fda-regional:fda-regional>',
            encoding="utf-8",
        )
        m1 = ('<m1-administrative-information-and-prescribing-information>'
              + leaf("regional", "new", "m1/us/us-regional.xml")
              + '</m1-administrative-information-and-prescribing-information>')
    (seq / "index.xml").write_text(
        '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" '
        'xmlns:xlink="http://www.w3c.org/1999/xlink">'
        + m1 + '<m2-common-technical-document-summaries><m2-2-introduction>'
        + m2 + '</m2-2-introduction></m2-common-technical-document-summaries></ectd:ectd>',
        encoding="utf-8",
    )


class DocumentLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "nda123456"
        self.root.mkdir()
        self.addCleanup(self.temp.cleanup)
        write_sequence(self.root, "0000",
            leaf("a", "new", "a.xml", title="Protocol") +
            leaf("b", "new", "b.xml", title="Brochure") +
            leaf("c", "new", "c.xml", title="Same title") +
            leaf("d", "new", "d.xml", title="Same title"),
            leaf("cover", "new", "old.xml", title="Old cover"))
        write_sequence(self.root, "0003",
            leaf("a3", "replace", "new.xml", "../0000/index.xml#a", "Protocol updated") +
            leaf("app", "append", "append.xml", "../0000/index.xml#c", "Appendix"),
            leaf("cover3", "replace", "new.xml",
                 "../../../0000/m1/us/us-regional.xml#cover", "New cover"))
        write_sequence(self.root, "0005",
            leaf("a5", "replace", "final.xml", "../0003/index.xml#a3", "Protocol final") +
            leaf("b5", "delete", modified="../0000/index.xml#b") +
            leaf("cross", "new", "../0000/a.xml", title="Cross sequence href"))
        for path in [
            "0000/a.xml", "0000/b.xml", "0000/c.xml", "0000/d.xml",
            "0000/m1/us/old.xml", "0003/new.xml", "0003/append.xml",
            "0003/m1/us/new.xml", "0005/final.xml",
        ]:
            (self.root / path).write_text("<document/>", encoding="utf-8")
        self.model = load_submission(self.root)

    def test_reference_chains_append_delete_and_source_paths(self):
        result = build_current_view(self.model)
        self.assertEqual(result.warnings, [])
        status = {(r.sequence.number, r.leaf_id): r.status for r in result.records}
        self.assertEqual(status[("0000", "a")], "replaced")
        self.assertEqual(status[("0003", "a3")], "replaced")
        self.assertEqual(status[("0005", "a5")], "active")
        self.assertEqual(status[("0000", "b")], "deleted")
        self.assertEqual(status[("0005", "b5")], "delete")
        self.assertEqual(status[("0000", "c")], "active")
        self.assertEqual(status[("0003", "app")], "active")
        self.assertEqual(status[("0000", "d")], "active")
        self.assertEqual(status[("0000", "cover")], "replaced")
        self.assertEqual(status[("0003", "cover3")], "active")
        cross = next(r for r in result.records if r.leaf_id == "cross")
        self.assertEqual(cross.document.document_path, (self.root / "0000" / "a.xml").resolve())
        final = next(r for r in result.records if r.leaf_id == "a5")
        self.assertEqual(final.target.leaf_id, "a3")
        self.assertEqual(final.target.target.leaf_id, "a")

    def test_unresolved_operations_are_reported_without_guessing(self):
        write_sequence(self.root, "0006",
            leaf("missing", "replace", "bad.xml", "../0000/index.xml#absent") +
            leaf("old", "delete", modified="../0000/index.xml#a") +
            leaf("outside", "delete", modified="../../other/0000/index.xml#a") +
            leaf("no-ref", "replace", "bad.xml") +
            leaf("unexpected", "something", "bad.xml") +
            leaf("dup", "new", "x.xml") + leaf("dup", "new", "y.xml"))
        result = build_current_view(load_submission(self.root))
        self.assertGreaterEqual(len(result.warnings), 7)
        records = {r.leaf_id: r for r in result.records if r.leaf_id != "dup"}
        self.assertEqual(records["a5"].status, "active")
        for ident in ("missing", "old", "outside", "no-ref", "unexpected"):
            self.assertEqual(records[ident].status, "unresolved")
        self.assertEqual(sum(r.status == "active" for r in result.records if r.leaf_id == "dup"), 2)

    def test_same_id_in_different_backbones_and_invalid_document_paths(self):
        write_sequence(self.root, "0006",
            leaf("cover", "new", "../../outside.xml") +
            leaf("target", "delete", modified="../0000/index.xml#cover"))
        result = build_current_view(load_submission(self.root))
        invalid = next(r for r in result.records if r.sequence.number == "0006" and r.leaf_id == "cover")
        self.assertIn("outside the application", invalid.document.path_error)
        self.assertTrue(any("document path is invalid" in message for message in result.warnings))
        self.assertEqual(next(r for r in result.records if r.leaf_id == "cover3").status, "active")
        self.assertTrue(any("target leaf not found" in message for message in result.warnings))

    def test_append_and_target_have_independent_lifecycles(self):
        write_sequence(self.root, "0006",
            leaf("delete-append", "delete", modified="../0003/index.xml#app") +
            leaf("replace-target", "replace", "target.xml", "../0000/index.xml#c"))
        (self.root / "0006" / "target.xml").write_text("<document/>", encoding="utf-8")
        model = load_submission(self.root)
        model.sequences.reverse()
        result = build_current_view(model)
        self.assertEqual(result.warnings, [])
        status = {r.leaf_id: r.status for r in result.records}
        self.assertEqual(status["app"], "deleted")
        self.assertEqual(status["c"], "replaced")
        self.assertEqual(status["replace-target"], "active")
        self.assertEqual(status["d"], "active")

    def test_warning_button_surfaces_unresolved_references(self):
        write_sequence(self.root, "0006", leaf("invalid", "replace", "x.xml"))
        model = load_submission(self.root)
        settings = QSettings(str(Path(self.temp.name) / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            window.show()
            window._load_library_application(model)
            window.navigator_view_mode.setCurrentText("Current View")
            self.assertFalse(window.lifecycle_warnings_button.isHidden())
            with patch("desktop_app.QMessageBox.warning") as warning:
                window.lifecycle_warnings_button.click()
                self.assertIn("leaf invalid", warning.call_args.args[2])
            window.navigator_view_mode.setCurrentText("Chronology View")
            self.assertTrue(window.lifecycle_warnings_button.isHidden())
            window.close()
            while window.document_tabs.count():
                window._close_document_tab(0)
            QTest.qWait(250)

    def test_switch_views_preserves_source_documents_and_multiple_applications(self):
        settings = QSettings(str(Path(self.temp.name) / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            window.show()
            window._load_library_application(self.model)
            second = Path(self.temp.name) / "nda654321"
            second.mkdir()
            write_sequence(second, "0000", leaf("other", "new", "other.xml"))
            window._load_library_application(load_submission(second))
            root = window.tree.topLevelItem(0)
            self.assertEqual(root.childCount(), 3)
            window.navigator_view_mode.setCurrentText("Current View")

            def walk(item):
                yield item
                for i in range(item.childCount()):
                    yield from walk(item.child(i))

            items = list(walk(root))
            documents = [item for item in items if isinstance(
                item.data(0, Qt.ItemDataRole.UserRole), SubmissionNodeSelection
            ) and isinstance(item.data(0, Qt.ItemDataRole.UserRole).node, DocumentNode)]
            self.assertEqual(sorted(item.text(0) for item in documents), [
                "Appendix", "Cross sequence href", "New cover", "Protocol final",
                "Same title", "Same title",
            ])
            final = next(item for item in documents if item.text(0) == "Protocol final")
            payload = final.data(0, Qt.ItemDataRole.UserRole)
            self.assertEqual(payload.sequence_number, "0005")
            window.tree.setCurrentItem(final)
            self.assertEqual(window.document_tabs.currentWidget().document_path,
                             (self.root / "0005" / "final.xml").resolve())
            m1 = next(item for item in items if item.text(0).startswith("Module 1:"))
            window._on_tree_item_clicked(m1, 0)
            self.assertEqual(window.document_tabs.currentWidget().document_path,
                             (self.root / "0003" / "m1" / "us" / "new.xml").resolve())
            self.assertIs(window._module_tree_item(final), next(
                item for item in items if item.text(0).startswith("Module 2:")
            ))
            self.assertEqual(window.tree.topLevelItem(1).childCount(), 1)
            window.navigator_view_mode.setCurrentText("Chronology View")
            self.assertEqual(root.childCount(), 3)
            self.assertTrue(any("0000" in root.child(i).text(0) for i in range(root.childCount())))
            window.close()
            while window.document_tabs.count():
                window._close_document_tab(0)
            QTest.qWait(250)

    def test_fda_regional_navigation_flattens_without_losing_context_or_records(self):
        root = Path(self.temp.name) / "regional"
        write_sequence(root, "0000", regional=leaf("placeholder", "new", "unused.txt"))
        sequence = root / "0000"
        regional = sequence / "m1" / "us" / "us-regional.xml"
        regional.write_text(
            '<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<admin code="admin-meta"><application-set>'
            '<application ID="A"><submission-information>'
            '<m1-2-cover-letters>' + leaf("a", "new", "a.txt", title="Same cover") +
            leaf("a2", "new", "a2.txt", title="Same cover") +
            '</m1-2-cover-letters></submission-information></application>'
            '<application ID="B"><submission-information>'
            '<m1-2-cover-letters>' + leaf("b", "new", "b.txt", title="B cover") +
            '</m1-2-cover-letters></submission-information></application>'
            '</application-set><other-admin>' + leaf("other", "new", "other.txt") +
            '</other-admin></admin><m1-regional>' + leaf("unresolved", "new") +
            '<m1-3-information>' + leaf("regional", "new", "regional.txt") +
            '</m1-3-information></m1-regional></fda-regional:fda-regional>',
            encoding="utf-8",
        )
        index = sequence / "index.xml"
        index.write_text(
            index.read_text(encoding="utf-8").replace(
                "</ectd:ectd>",
                '<ema-regional><admin>' + leaf("ema", "new", "ema.txt") +
                '</admin></ema-regional></ectd:ectd>',
            ),
            encoding="utf-8",
        )
        for name in ("a.txt", "a2.txt", "b.txt", "other.txt", "regional.txt"):
            (regional.parent / name).write_text("review " + name, encoding="utf-8")
        (sequence / "ema.txt").write_text("review ema", encoding="utf-8")
        original_regional, original_index = regional.read_bytes(), index.read_bytes()
        model = load_submission(root)
        settings = QSettings(str(Path(self.temp.name) / "regional.ini"), QSettings.Format.IniFormat)

        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            self.addCleanup(window.deleteLater)
            self.addCleanup(window.close)
            window.show()
            window._load_library_application(model)
            paths = {name: regional.parent / (name + ".txt") for name in ("a", "a2", "b", "other", "regional")}
            for mode in ("Chronology View", "Current View"):
                window.navigator_view_mode.setCurrentText(mode)
                items = {
                    name: window._find_document_tree_item(path, model, sequence_number="0000")
                    for name, path in paths.items()
                }
                self.assertTrue(all(item is not None for item in items.values()))
                self.assertEqual(items["a"].text(0), items["a2"].text(0))
                self.assertIsNot(items["a"], items["a2"])
                for name, expected in (("a", "1.2 Cover Letters"), ("b", "1.2 Cover Letters"),
                                       ("regional", "1.3 Information")):
                    section = items[name].parent()
                    self.assertEqual(section.text(0), expected)
                    self.assertEqual(section.parent().text(0), "United States FDA")
                self.assertEqual(items["other"].parent().parent().text(0), "United States FDA")
                for name, app_id in (("a", "A"), ("b", "B")):
                    payload = items[name].data(0, Qt.ItemDataRole.UserRole)
                    application = next(attrs for label, attrs in payload.section_context if label == "application")
                    self.assertEqual(application["ID"], app_id)
                    self.assertIn("admin", [label for label, _ in payload.section_context])
                if mode == "Chronology View":
                    self.assertIsNot(items["a"].parent(), items["b"].parent())
                else:
                    self.assertIs(items["a"].parent(), items["b"].parent())
                ema = window._find_document_tree_item(sequence / "ema.txt", model, sequence_number="0000")
                self.assertEqual(ema.parent().text(0), "admin")
                self.assertEqual(ema.parent().parent().text(0), "ema-regional")

                payload = items["regional"].data(0, Qt.ItemDataRole.UserRole)
                regional_section = items["regional"].parent()
                unresolved = None
                if mode == "Chronology View":
                    agency = regional_section.parent()
                    unresolved = next(
                        agency.child(i) for i in range(agency.childCount())
                        if agency.child(i).text(0) == "unresolved"
                    )
                context = payload.section_context
                position = next(i for i, (name, _) in enumerate(context) if name == "m1-regional")
                record = new_hidden_record(root, "section", section_key("0000", context[:position + 1]),
                                           "Module 1", "eCTD section", index)
                window.hidden_records.hide(record)
                window._hidden_records_changed()
                self.assertTrue(regional_section.isHidden())
                if unresolved is not None:
                    self.assertTrue(unresolved.isHidden())
                self.assertFalse(items["a"].parent().isHidden())
                window.hidden_records.unhide({record.identity})
                window._hidden_records_changed()
                self.assertFalse(regional_section.isHidden())
                if unresolved is not None:
                    self.assertFalse(unresolved.isHidden())

                context = items["a"].data(0, Qt.ItemDataRole.UserRole).section_context
                position = next(i for i, (name, _) in enumerate(context) if name == "admin")
                record = new_hidden_record(root, "section", section_key("0000", context[:position + 1]),
                                           "Module 1", "eCTD section", index)
                window.hidden_records.hide(record)
                window._hidden_records_changed()
                self.assertTrue(items["a"].parent().isHidden())
                self.assertTrue(items["b"].parent().isHidden())
                self.assertFalse(regional_section.isHidden())
                window.hidden_records.unhide({record.identity})
                window._hidden_records_changed()
                self.assertFalse(items["a"].parent().isHidden())
                self.assertFalse(items["b"].parent().isHidden())

            self.assertEqual(regional.read_bytes(), original_regional)
            self.assertEqual(index.read_bytes(), original_index)


if __name__ == "__main__":
    unittest.main()
