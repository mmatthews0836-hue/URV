import io
import logging
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from types import SimpleNamespace
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QProcess, QSettings, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFormLayout, QWidget

from application_summary import extract_suggestions
from desktop_app import (
    ApplicationLibraryPanel, DocumentViewerPane, EctdWindow, QLabel,
    _limit_worker_lifetime, _plain_tooltip,
)
from file_security import (
    atomic_export, export_destination, local_path, private_temporary_directory, relative_reference,
)
from input_limits import fromstring_xml, parse_xml, read_bytes
from non_ectd_content import walk_content
from privacy_logging import (
    PrivacyFormatter, collect_profile, configure_logging, profile_iterator, profile_step, profiled, timing,
)
from report_export import export_report
from reports import Report
from datetime import date


class SecurityBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repository = self.root / "repository"
        self.repository.mkdir()

    def test_encoded_unc_and_device_references_rejected_before_io(self):
        for href in (
            "%5C%5Cexample.invalid%5Cshare%5Ca.pdf", "//example.invalid/share/a.pdf",
            "file://example.invalid/share/a.pdf", "C:/outside.pdf",
            "%5C%5C?%5CC:%5Ca.pdf", "https://example.invalid/a.pdf",
        ):
            with self.subTest(href=href), patch.object(Path, "is_symlink") as inspect:
                with self.assertRaises(ValueError):
                    relative_reference(self.repository, href, self.repository)
                inspect.assert_not_called()
        with patch.object(Path, "is_symlink") as inspect:
            with self.assertRaises(ValueError):
                DocumentViewerPane._resolve_remote_target_path(
                    self.repository / "a.pdf", "%5C%5Cexample.invalid%5Cshare%5Ca.pdf"
                )
            inspect.assert_not_called()

    def test_relative_reference_containment(self):
        self.assertEqual(relative_reference(self.repository, "a%20b.pdf", self.repository),
                         self.repository / "a b.pdf")
        with self.assertRaises(ValueError):
            relative_reference(self.repository, "../outside.txt", self.repository)

    def test_network_junction_target_rejected_without_following_it(self):
        junction = self.repository / "linked"
        with patch("file_security.os.path.isjunction", side_effect=lambda path: path == junction), \
             patch("file_security.os.readlink", return_value=r"\\?\UNC\example.invalid\share"):
            with self.assertRaisesRegex(ValueError, "Network"):
                local_path(junction / "file.pdf")

    def test_export_rejects_source_folder_before_creating_temporary_files(self):
        target = self.repository / "report.csv"
        report = Report("Report", (), date.today(), ("Date",), ())
        with patch("file_security.tempfile.NamedTemporaryFile") as temporary:
            with self.assertRaisesRegex(ValueError, "outside"):
                export_report(report, target, "csv", protected_roots=(self.repository,))
        temporary.assert_not_called()
        self.assertFalse(target.exists())
        self.assertEqual(export_destination(self.root / "report.csv", (self.repository,)),
                         self.root / "report.csv")

    def test_export_resolves_aliases_into_protected_roots(self):
        alias = self.root / "alias"
        with patch("file_security.os.path.isjunction", side_effect=lambda path: path == alias), \
             patch("file_security.os.readlink", return_value=str(self.repository)):
            with self.assertRaises(ValueError):
                export_destination(alias / "report.csv", (self.repository,))

    def test_exports_replace_external_hard_links_without_modifying_source(self):
        source = self.repository / "original.txt"
        source.write_bytes(b"unchanged source")
        for kind in ("summary", "report"):
            target = self.root / (kind + ".csv")
            target.hardlink_to(source)
            if kind == "summary":
                with atomic_export(target, (self.repository,)) as output:
                    output.write_text("exported summary", encoding="utf-8")
            else:
                report = Report("Report", (), date.today(), ("Date",), ())
                export_report(report, target, "csv", protected_roots=(self.repository,))
            self.assertEqual(source.read_bytes(), b"unchanged source")
            self.assertFalse(target.samefile(source))

    @unittest.skipUnless(os.name == "nt", "Windows application-data location")
    def test_worker_workspace_cannot_create_files_inside_repository(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.repository)}), \
             patch("file_security.tempfile.TemporaryDirectory") as create:
            with self.assertRaisesRegex(ValueError, "outside"):
                private_temporary_directory("freectd-summary-", (self.repository,))
            create.assert_not_called()
            self.assertEqual(list(self.repository.iterdir()), [])
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root / "user-data")}):
            with private_temporary_directory("freectd-summary-", (self.repository,)) as name:
                workspace = Path(name)
                self.assertEqual(workspace.parent, self.root / "user-data" / "URV" / "Temporary")
                self.assertFalse(workspace.is_relative_to(self.repository))
            self.assertFalse(workspace.exists())

    @unittest.skipUnless(os.name == "nt", "Windows application-data location")
    def test_worker_workspace_permission_failure_is_actionable(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root / "user-data")}), \
             patch("file_security.tempfile.TemporaryDirectory", side_effect=PermissionError("denied")):
            with self.assertRaisesRegex(OSError, "permissions and free space"):
                private_temporary_directory("freectd-summary-", (self.repository,))

    def test_export_creation_permission_failure_is_actionable(self):
        with patch("file_security.tempfile.NamedTemporaryFile", side_effect=PermissionError("denied")):
            with self.assertRaisesRegex(OSError, "permissions and free space"):
                with atomic_export(self.root / "report.csv", (self.repository,)):
                    self.fail("Export should not begin.")

    def test_content_walk_skips_external_links(self):
        linked = self.repository / "linked"
        linked.mkdir()
        (linked / "secret.txt").write_text("outside", encoding="utf-8")
        original = local_path

        def redirected(path):
            if Path(path).is_relative_to(linked):
                return self.root / "outside" / Path(path).relative_to(linked)
            return original(path)

        errors = []
        with patch("non_ectd_content.local_path", side_effect=redirected):
            walked = list(walk_content(self.repository, errors.append))
        self.assertFalse(any("secret.txt" in files for _, _, files in walked))

    def test_source_metadata_and_messages_are_plain_text(self):
        widget = QWidget()
        form = QFormLayout(widget)
        payload = '<img src="file://example.invalid/share/image.png">'
        EctdWindow._add_form_property(form, "Title", payload)
        label = form.itemAt(0, QFormLayout.ItemRole.FieldRole).widget()
        self.assertEqual(label.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(label.text(), payload)
        self.assertEqual(QLabel(payload).textFormat(), Qt.TextFormat.PlainText)
        self.assertNotIn("<img", _plain_tooltip(payload))
        self.assertIn("&lt;img", _plain_tooltip(payload))
        widget.deleteLater()

    def test_logs_withhold_source_content_paths_and_tracebacks(self):
        record = logging.LogRecord("desktop_app", logging.ERROR, "private.py", 20,
                                   "Document %s", ("patient-secret.pdf",), None, "load")
        try:
            raise ValueError("private study identifier")
        except ValueError:
            import sys
            record.exc_info = sys.exc_info()
        text = PrivacyFormatter().format(record)
        self.assertNotIn("patient", text)
        self.assertNotIn("study", text)
        self.assertNotIn("private.py", text)
        self.assertIn("ERROR", text)

    def test_chronology_logging_exposes_only_trusted_integer_counts(self):
        record = logging.LogRecord("desktop_app", logging.INFO, "private.py", 20,
                                   "private path", (), None, "_refresh_application")
        record.chronology_node_count = 7
        text = PrivacyFormatter().format(record)
        self.assertIn("chronology nodes created: 7", text)
        self.assertNotIn("private path", text)
        record.chronology_node_count = "private path"
        self.assertNotIn("chronology nodes created", PrivacyFormatter().format(record))
        record.chronology_node_count = 7
        record.name = "other"
        self.assertNotIn("chronology nodes created", PrivacyFormatter().format(record))

    def test_loading_counts_do_not_expose_source_data(self):
        record = logging.LogRecord("desktop_app", logging.INFO, "private.py", 20,
                                   "private path", (), None, "run")
        record.loading_file_count = 12
        record.loading_folder_count = 3
        record.loading_sequence_count = "private path"
        text = PrivacyFormatter().format(record)
        self.assertIn("file entries scanned: 12", text)
        self.assertIn("folders visited: 3", text)
        self.assertNotIn("sequences identified", text)
        self.assertNotIn("private path", text)
        record.name = "other"
        self.assertNotIn("file entries scanned", PrivacyFormatter().format(record))

    def test_workspace_restoration_counts_do_not_expose_source_data(self):
        record = logging.LogRecord("desktop_app", logging.INFO, "private.py", 20,
                                   "private path", (), None, "_log_workspace_restoration_counts")
        record.loading_application_count = 2
        record.loading_failure_count = "private path"
        text = PrivacyFormatter().format(record)
        self.assertIn("applications restored: 2", text)
        self.assertNotIn("restoration errors", text)
        self.assertNotIn("private path", text)
        record.name = "other"
        self.assertNotIn("applications restored", PrivacyFormatter().format(record))

    def test_timing_thresholds_and_privacy(self):
        record = logging.LogRecord("desktop_app", logging.INFO, "private.py", 20,
                                   "private path", (), None, "timing")
        record.timing_operation = "record lookup"
        for elapsed, category in ((50.0, "normal"), (50.01, "warning"), (200.0, "warning"),
                                  (200.01, "slow"), (1000.0, "slow"), (1000.01, "very slow")):
            with self.subTest(elapsed=elapsed):
                record.timing_ms = elapsed
                text = PrivacyFormatter().format(record)
                self.assertIn("record lookup: {:.2f} ms ({})".format(elapsed, category), text)
                self.assertNotIn("private path", text)
        for operation, elapsed in (("private path", 1.0), ("record lookup", "private path"),
                                   ("record lookup", float("nan")), ("record lookup", -1.0)):
            record.timing_operation, record.timing_ms = operation, elapsed
            self.assertNotIn(": timing:", PrivacyFormatter().format(record))
        record.timing_operation, record.timing_ms = "record lookup", 1.0
        record.name = "other"
        self.assertNotIn(": timing:", PrivacyFormatter().format(record))

    def test_timing_records_elapsed_even_on_failure(self):
        with patch("privacy_logging.time.perf_counter", side_effect=[10.0, 10.25]), \
             self.assertLogs("desktop_app", logging.INFO) as captured:
            with self.assertRaisesRegex(ValueError, "failure"):
                with timing("record scanning"):
                    raise ValueError("failure")
        self.assertIn("record scanning: 250.00 ms (slow)", PrivacyFormatter().format(captured.records[0]))

    def test_timing_logger_is_enabled_for_script_startup(self):
        logger = logging.getLogger("desktop_app")
        previous = logger.level
        self.addCleanup(logger.setLevel, previous)
        logger.setLevel(logging.NOTSET)
        configure_logging()
        self.assertTrue(logger.isEnabledFor(logging.INFO))

    def test_profile_accumulates_steps_and_marks_unperformed_steps(self):
        @profiled(("scan directory enumeration", "scan bookmark extraction"))
        def scan():
            return list(profile_iterator(iter((1, 2)), "scan directory enumeration"))

        with self.assertLogs("desktop_app", logging.INFO) as captured:
            self.assertEqual(scan(), [1, 2])
        messages = [PrivacyFormatter().format(record) for record in captured.records]
        self.assertTrue(any("scan directory enumeration:" in message and " ms" in message for message in messages))
        self.assertTrue(any("scan bookmark extraction: not performed" in message for message in messages))

    def test_nested_profiles_restore_outer_context_on_failure(self):
        with collect_profile() as outer:
            with self.assertRaises(ValueError):
                with collect_profile() as inner:
                    with profile_step("scan text extraction"):
                        raise ValueError("failure")
            with profile_step("scan directory enumeration"):
                pass
        self.assertIn("scan text extraction", inner)
        self.assertNotIn("scan text extraction", outer)
        self.assertIn("scan directory enumeration", outer)

    def test_worker_failure_uses_private_logging_not_raw_stderr(self):
        from desktop_app import _search_worker
        stderr = io.StringIO()
        with patch("desktop_app.json.load", side_effect=ValueError("private study identifier")), \
             patch("desktop_app.sys.stderr", stderr), \
             self.assertLogs("desktop_app", logging.ERROR) as captured:
            self.assertEqual(_search_worker(), 1)
        self.assertEqual(stderr.getvalue(), "")
        self.assertNotIn("private study", PrivacyFormatter().format(captured.records[0]))

    def test_xml_entities_depth_size_and_node_limits(self):
        with self.assertRaises(ET.ParseError):
            fromstring_xml('<!DOCTYPE x [<!ENTITY e "expanded">]><x>&e;</x>')
        with patch("input_limits.MAX_XML_DEPTH", 2):
            with self.assertRaises(ET.ParseError):
                fromstring_xml("<a><b><c/></b></a>")
        with patch("input_limits.MAX_XML_ELEMENTS", 2):
            with self.assertRaises(ET.ParseError):
                fromstring_xml("<a><b/><c/></a>")
        with patch("input_limits.MAX_TEXT_BYTES", 8):
            with self.assertRaises(ET.ParseError):
                parse_xml(io.BytesIO(b"<a>large content</a>"))
        self.assertEqual(fromstring_xml('<!DOCTYPE a SYSTEM "unused.dtd"><a/>').tag, "a")

    def test_text_limits_reject_without_truncating(self):
        source = self.repository / "data.bin"
        source.write_bytes(b"0123456789")
        with self.assertRaises(ValueError):
            read_bytes(source, 8)
    def test_bounded_file_read_preserves_bytes_and_checks_growth(self):
        source = self.repository / "data.bin"
        for content in (b"", b"\xef\xbb\xbftext", b"01234567"):
            with self.subTest(content=content):
                source.write_bytes(content)
                self.assertEqual(read_bytes(source, 8), content)

        source.write_bytes(b"01234567")
        with patch("input_limits.os.fstat", return_value=SimpleNamespace(st_size=2)):
            self.assertEqual(read_bytes(source, 8), b"01234567")
        source.write_bytes(b"012345678")
        with patch("input_limits.checked_file", return_value=source), \
             patch("input_limits.os.fstat", return_value=SimpleNamespace(st_size=2)):
            with self.assertRaisesRegex(ValueError, "safe processing size limit"):
                read_bytes(source, 8)

        content = b"x" * (130 * 1024)
        source.write_bytes(content)
        with patch("input_limits.os.fstat", return_value=SimpleNamespace(st_size=1)):
            self.assertEqual(read_bytes(source, len(content)), content)

    def test_small_file_read_requests_its_size_plus_one(self):
        source = MagicMock(wraps=io.BytesIO(b"abc"))
        source.fileno.return_value = 0
        target = MagicMock()
        target.open.return_value.__enter__.return_value = source
        with patch("input_limits.checked_file", return_value=target), \
             patch("input_limits.os.fstat", return_value=SimpleNamespace(st_size=3)):
            self.assertEqual(read_bytes(self.repository / "data.bin"), b"abc")
        source.read.assert_called_once_with(4)

    def test_bounded_file_read_profiles_without_exposing_content(self):
        source = self.repository / "private.txt"
        source.write_bytes(b"private content")
        @profiled(("scan bounded file reads",))
        def scan():
            return read_bytes(source)

        with self.assertLogs("desktop_app", logging.INFO) as captured:
            self.assertEqual(scan(), b"private content")
        message = PrivacyFormatter().format(captured.records[0])
        self.assertIn("scan bounded file reads:", message)
        self.assertNotIn("private", message)

    def test_worker_deadline_kills_only_its_child_process(self):
        import sys
        process = QProcess()
        _limit_worker_lifetime(process)
        timer = process.findChild(QTimer)
        self.assertEqual(timer.interval(), 120_000)
        timer.setInterval(30)
        process.start(sys.executable, ["-B", "-c", "import time; time.sleep(10)"])
        self.assertTrue(process.waitForStarted(3000))
        try:
            for _ in range(300):
                if process.state() == QProcess.ProcessState.NotRunning:
                    break
                QTest.qWait(10)
            self.assertEqual(process.state(), QProcess.ProcessState.NotRunning)
            self.assertEqual(process.exitStatus(), QProcess.ExitStatus.CrashExit)
            self.assertFalse(timer.isActive())
        finally:
            if process.state() != QProcess.ProcessState.NotRunning:
                process.kill()
                process.waitForFinished(3000)

    def test_lifecycle_rejects_encoded_network_reference(self):
        from document_lifecycle import leaf_reference_key
        with patch.object(Path, "is_symlink") as inspect:
            with self.assertRaises(ValueError):
                leaf_reference_key("%5C%5Cexample.invalid%5Cshare%5Cindex.xml#leaf",
                                   self.repository / "index.xml", self.repository)
            inspect.assert_not_called()

    def test_library_network_root_is_reported_without_filesystem_access(self):
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        settings.setValue("library/root_folders", [r"\\example.invalid\share"])
        with patch.object(Path, "is_symlink") as inspect:
            panel = ApplicationLibraryPanel(settings)
            self.assertFalse(panel._applications)
            self.assertIn("could not be fully scanned", panel.status_label.text())
            self.assertIn("Network", panel.status_label.toolTip())
            inspect.assert_not_called()
        panel.deleteLater()

    def test_sequence_network_junction_is_rejected_before_target_access(self):
        from ectd_index import load_application
        sequence = self.repository / "0000"
        sequence.mkdir()
        with patch("file_security.os.path.isjunction", side_effect=lambda path: path == sequence), \
             patch("file_security.os.readlink", return_value=r"\\?\UNC\example.invalid\share"), \
             patch.object(Path, "is_file") as inspect:
            with self.assertRaisesRegex(ValueError, "Network"):
                load_application(self.repository)
            inspect.assert_not_called()

    def test_excluded_dsur_is_never_opened(self):
        excluded = self.repository / "disabled"
        request = {
            "application_id": "", "content_folders": [], "correspondence": "",
            "excluded_document_roots": [str(excluded)],
            "sequences": [{
                "number": "0000", "application_numbers": [], "sponsor": "", "contacts": [],
                "dates": [], "manufacturers": {}, "documents": [{
                    "title": "DSUR", "path": str(excluded / "dsur.pdf"),
                }],
            }],
        }
        with patch("application_summary._pdf_content") as read:
            result = extract_suggestions(request, lambda path: {})
        read.assert_not_called()
        self.assertEqual(result["values"]["next_dsur_due_date"], "")


if __name__ == "__main__":
    unittest.main()
