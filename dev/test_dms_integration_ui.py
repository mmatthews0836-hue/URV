import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit, urlunsplit
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel, QSettings, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication, QLineEdit, QListWidget, QMenu, QMessageBox
from openpyxl import Workbook

from desktop_app import (ApplicationLibraryPanel, EctdWindow, DocumentViewerPane,
                         DmsNavigationDocument, DmsNavigationSource)
from dms_connector import DmsError, DocumentIdentity, DocumentMetadata, Download, ErrorCode, NormalizedValue, SearchPage, ValueState
from dms_connection_management import DmsConnectionStore, SavedDmsConnection, new_dms_profile
from http.server import ThreadingHTTPServer
from dms_integration_ui import (
    DmsBrowserDialog,
    MemoryCredentialProvider,
    _approved_connector,
    load_approved_profiles,
)
from test_universal_dms_connector import (
    MOCK_FILES,
    MOCKS,
    PROFILES,
    _SessionRenewalHandler,
    _approved_connector as _test_approved_connector,
    _free_port,
)
from universal_dms_connector import EndpointApproval, ProfileError, SecurityPolicy, _profile_route_set, profile_digest, validate_profile
from submission_model import SubmissionModel


class DmsIntegrationUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.mock_storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.mock_storage.cleanup)
        cls.processes = {}
        cls.output_threads = []
        cls.mock_hashes = {}
        cls.ports = {}
        for vendor, (folder, _profile_name, _credentials) in MOCK_FILES.items():
            directory = MOCKS / folder
            files = (directory / "server.py", directory / "seed.json")
            cls.mock_hashes[vendor] = tuple(
                hashlib.sha256(path.read_bytes()).digest() for path in files
            )
            port = _free_port()
            cls.ports[vendor] = port
            ready = threading.Event()
            command = [
                    sys.executable, "-B", "-u", str(directory / "server.py"),
                    "--port", str(port),
                ]
            if vendor == "mastercontrol":
                command.extend(["--storage", cls.mock_storage.name])
            process = subprocess.Popen(
                command,
                cwd=str(directory),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            cls.processes[vendor] = process

            def drain(proc=process, event=ready, system=vendor):
                if proc.stdout is None:
                    return
                expected = {
                    "mastercontrol": b"Mock MasterControl is running.",
                    "vault": b"mock Vault API",
                    "zenqms": b"Mock ZenQMS is running.",
                }[system]
                for line in proc.stdout:
                    if expected in line:
                        event.set()

            thread = threading.Thread(target=drain, daemon=True)
            thread.start()
            cls.output_threads.append(thread)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("A test-owned DMS mock exited during startup.")
                if ready.wait(0.05):
                    break
            else:
                raise RuntimeError("A test-owned DMS mock did not become ready.")

    @classmethod
    def tearDownClass(cls):
        for process in cls.processes.values():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            if process.stdout is not None:
                process.stdout.close()
        for thread in cls.output_threads:
            thread.join(timeout=3)
        for vendor, (folder, _profile_name, _credentials) in MOCK_FILES.items():
            directory = MOCKS / folder
            current = tuple(
                hashlib.sha256(path.read_bytes()).digest()
                for path in (directory / "server.py", directory / "seed.json")
            )
            if current != cls.mock_hashes[vendor]:
                raise AssertionError("A DMS mock or seed file changed during UI testing.")

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.settings = QSettings(
            str(Path(self.temporary_directory.name) / "settings.ini"),
            QSettings.Format.IniFormat,
        )
        self.settings.setValue("license/tier", "professional")
        self.settings.setProperty("urv_temporary_defaults", True)
        self.scan_patch = patch.object(ApplicationLibraryPanel, "scan")
        self.scan_patch.start()
        self.addCleanup(self.scan_patch.stop)
        self.index_patch = patch.object(EctdWindow, "_schedule_document_index")
        self.index_patch.start()
        self.addCleanup(self.index_patch.stop)
        self.window = EctdWindow(settings=self.settings)
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self._close_window)

    def _close_window(self):
        self.window.close()
        while self.window.document_tabs.count():
            self.window._close_document_tab(0)
        QTest.qWait(100)

    def _profile(self, vendor, port):
        _folder, profile_name, _credentials = MOCK_FILES[vendor]
        profile = validate_profile(PROFILES / profile_name)
        parsed = urlsplit(profile["connection"]["base_url"])
        profile["connection"]["base_url"] = urlunsplit((
            "http",
            "127.0.0.1:" + str(port),
            parsed.path,
            "",
            "",
        ))
        return {profile["profile_id"]: profile}

    def _connector_factory(self, profile, credentials):
        provider = MemoryCredentialProvider(credentials)
        connector = _test_approved_connector(
            profile, credentials, provider=provider
        )
        return connector, provider

    def _dialog(self, vendor, port=None, profiles=None, page_size=1, sessions=None):
        if profiles is None:
            profiles = self._profile(vendor, port or self.ports[vendor])
        dialog = DmsBrowserDialog(
            self.window,
            profiles=profiles,
            connector_factory=self._connector_factory,
            page_size=page_size,
            sessions=sessions,
        )
        dialog.open_document_requested.connect(self.window._open_dms_document)
        self.addCleanup(dialog._disconnect)
        dialog.show()
        self.app.processEvents()
        return dialog

    def _wait(self, dialog, timeout=10000):
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            self.app.processEvents()
            if dialog._active_task is None and not dialog._opening_document and not dialog._adding_to_products:
                return
            QTest.qWait(20)
        self.fail("DMS UI operation did not finish within the bounded test timeout.")

    @staticmethod
    def _fill_credentials(dialog, credentials):
        for slot, value in credentials.items():
            editor = dialog.findChild(
                QLineEdit, "dmsCredential_" + slot.replace(".", "_")
            )
            if editor is None:
                raise AssertionError("Expected DMS credential field is missing.")
            editor.setText(value)

    def _connect_and_browse(self, vendor):
        _folder, _profile_name, credentials = MOCK_FILES[vendor]
        dialog = self._dialog(vendor)
        self.addCleanup(dialog.close)
        profile_id = next(iter(dialog.profiles))
        expected_name = {
            "mastercontrol": "MasterControl (local mock)",
            "vault": "Veeva Vault (local mock)",
            "zenqms": "ZenQMS (local mock)",
        }[vendor]
        self.assertEqual(dialog.profile_combo.currentText(), expected_name)

        invalid = {name: "invalid-credential" for name in credentials}
        self._fill_credentials(dialog, invalid)
        QTest.mouseClick(dialog.test_connection_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertIn("Connection failed: Authentication failed.", dialog.status_label.text())

        self._fill_credentials(dialog, credentials)
        QTest.mouseClick(dialog.test_connection_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertIn("Connection test succeeded", dialog.status_label.text())

        QTest.mouseClick(dialog.connect_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertIsNotNone(dialog.connector)
        self.assertTrue(all(not editor.text() for editor in dialog._credential_inputs.values()))
        self.assertIn("metadata search", dialog.capabilities_label.text())
        self.assertIn("Not supported:", dialog.capabilities_label.text())

        QTest.mouseClick(dialog.search_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertGreater(dialog.results_table.rowCount(), 0)
        self.assertTrue(dialog.load_more_button.isEnabled())
        first_record = dialog._selected_record
        self.assertIsNotNone(first_record)
        self.assertTrue(first_record.original)

        QTest.mouseClick(dialog.load_more_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertGreaterEqual(dialog.results_table.rowCount(), 2)

        QTest.mouseClick(dialog.refresh_metadata_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertIn("Original source metadata:", dialog.metadata_view.toPlainText())

        QTest.mouseClick(dialog.load_versions_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertGreater(dialog.version_combo.count(), 0)
        if not dialog.connector.capabilities.exact_version_retrieval:
            self.assertGreater(dialog.version_combo.count(), 1)
            dialog.version_combo.setCurrentIndex(1)
            self.assertFalse(dialog.retrieve_button.isEnabled())
            self.assertIn("cannot retrieve an exact historical version", dialog.status_label.text())
            dialog.version_combo.setCurrentIndex(0)
            self.assertTrue(dialog.retrieve_button.isEnabled())
        else:
            self.assertTrue(dialog.retrieve_button.isEnabled())

        QTest.mouseClick(dialog.retrieve_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertFalse(dialog.isVisible())
        self.assertIn("Document opened in the viewer.", dialog.status_label.text())
        pane = self.window.document_tabs.currentWidget()
        self.assertIsInstance(pane, DocumentViewerPane)
        self._wait_for_viewer(pane)
        self.assertIsNone(pane.document_path)
        self.assertIsNone(pane.document_source)
        self.assertIsNotNone(pane.remote_dms_document)
        self.assertEqual(pane.remote_dms_document.profile_id, profile_id)
        self.assertTrue(pane.remote_provenance_action.isVisible())
        self.assertFalse(pane.external_action.isEnabled())
        self.assertGreater(pane.pdf_document.pageCount(), 0)
        self.assertEqual(
            pane.remote_dms_document.download.version_verified,
            dialog.connector.capabilities.exact_version_retrieval,
        )
        self.assertIn("Document ID:", dialog.metadata_view.toPlainText())

        dialog.show()
        QTest.mouseClick(dialog.disconnect_button, Qt.MouseButton.LeftButton)
        self.assertIsNone(dialog.connector)
        self.assertIn(
            "credentials and session tokens were cleared",
            dialog.status_label.text().casefold(),
        )
        self._fill_credentials(dialog, credentials)
        QTest.mouseClick(dialog.connect_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertIsNotNone(dialog.connector)
        QTest.mouseClick(dialog.disconnect_button, Qt.MouseButton.LeftButton)
        self.assertIsNone(dialog.connector)
        dialog.close()

    def _wait_for_viewer(self, pane):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            self.app.processEvents()
            if (
                pane._active_source_task is None
                and pane.pdf_document.status()
                in {QPdfDocument.Status.Ready, QPdfDocument.Status.Error}
            ):
                return
            QTest.qWait(20)
        self.fail(
            "The DMS document was not rendered by the existing viewer: "
            "task={}, pdf_status={}, pdf_error={}, pages={}, remote_name={}, "
            "current_view={}".format(
                pane._active_source_task,
                pane.pdf_document.status(),
                pane.pdf_document.error(),
                pane.pdf_document.pageCount(),
                pane.remote_dms_document.name if pane.remote_dms_document else None,
                pane.viewer_stack.currentWidget(),
            )
        )

    def test_generic_ui_workflow_against_all_three_mocks(self):
        tools_menu = next(
            menu for menu in self.window.menuBar().findChildren(QMenu)
            if any(
                action.text() == "Connect to DMS (Development)..."
                for action in menu.actions()
            )
        )
        self.assertTrue(any(
            action.text() == "Connect to DMS (Development)..."
            for action in tools_menu.actions()
        ))
        for vendor in MOCK_FILES:
            with self.subTest(vendor=vendor):
                self._connect_and_browse(vendor)

    def test_mastercontrol_1007_opens_and_session_survives_dialog_reopening(self):
        dialog = self._dialog("mastercontrol", page_size=25)
        self.addCleanup(dialog.close)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog.connect_button.click()
        self._wait(dialog)
        connector = dialog.connector
        dialog.search_button.click()
        self._wait(dialog)
        row = next(
            index for index, record in enumerate(dialog._records)
            if record.identity.document_id == "1007"
        )
        dialog.results_table.setCurrentCell(row, 0)
        self.window.document_viewer_dock.hide()
        dialog.close()
        self.assertIs(dialog.connector, connector)
        self.window._dms_dialog = dialog

        watchdog = QTimer()
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(dialog.accept)
        watchdog.start(10000)
        QTimer.singleShot(0, dialog.retrieve_button.click)
        self.window._open_dms_browser()
        watchdog.stop()
        self.app.processEvents()

        pane = self.window.document_tabs.currentWidget()
        self.assertIsInstance(pane, DocumentViewerPane)
        self.assertEqual(pane.remote_dms_document.identity.document_id, "1007")
        self.assertEqual(pane.pdf_document.status(), QPdfDocument.Status.Ready)
        self.assertEqual(pane.pdf_document.pageCount(), 3)
        self.assertIs(pane.viewer_stack.currentWidget(), pane.pdf_view)
        self.assertTrue(self.window.document_viewer_dock.isVisible())
        self.assertFalse(dialog.isVisible())
        self.assertIn("did not verify", dialog.status_label.text())
        self.assertIs(dialog.connector, connector)
        focus = self.app.focusWidget()
        self.assertTrue(focus is pane.pdf_view or pane.pdf_view.isAncestorOf(focus))

        for close_dialog in (dialog.close, dialog.close_button.click):
            timed_out = []
            close_watchdog = QTimer()
            close_watchdog.setSingleShot(True)
            close_watchdog.timeout.connect(lambda: (timed_out.append(True), dialog.accept()))
            close_watchdog.start(3000)
            QTimer.singleShot(0, close_dialog)
            self.window._open_dms_browser()
            close_watchdog.stop()
            self.assertFalse(timed_out, "Closing the modal DMS dialog did not return.")
            self.assertIs(self.window._dms_dialog, dialog)
            self.assertIs(dialog.connector, connector)
            self.assertGreater(dialog.results_table.rowCount(), 0)
        self.settings.sync()
        settings_bytes = (Path(self.temporary_directory.name) / "settings.ini").read_bytes()
        self.assertNotIn(MOCK_FILES["mastercontrol"][2]["mastercontrol.api_key"].encode(), settings_bytes)
        dialog.show()
        dialog.disconnect_button.click()
        self.assertIsNone(dialog.connector)
        self.assertIsNone(dialog.credential_provider)

    def test_retrieval_and_render_errors_keep_dialog_and_local_document(self):
        dialog = self._dialog("mastercontrol", page_size=25)
        self.addCleanup(dialog.close)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog.connect_button.click()
        self._wait(dialog)
        dialog.search_button.click()
        self._wait(dialog)
        row = next(
            index for index, record in enumerate(dialog._records)
            if record.identity.document_id == "1007"
        )
        dialog.results_table.setCurrentCell(row, 0)
        connector = dialog.connector
        identity = dialog._selected_identity()
        source = connector.download(identity).content
        local_path = Path(self.temporary_directory.name) / "local.pdf"
        local_path.write_bytes(source)
        source_hash = hashlib.sha256(source).digest()
        local_pane = self.window.document_tabs.currentWidget()
        local_pane.set_document(local_path)
        self.assertEqual(local_pane.pdf_document.status(), QPdfDocument.Status.Ready)
        tab_count = self.window.document_tabs.count()

        with patch.object(connector, "download", side_effect=DmsError(ErrorCode.LOCKED)):
            dialog.retrieve_button.click()
            self._wait(dialog)
        self.assertIn("Document retrieval failed", dialog.status_label.text())
        self.assertTrue(dialog.isVisible())
        self.assertIs(dialog.connector, connector)
        self.assertEqual(self.window.document_tabs.count(), tab_count)

        with patch.object(connector, "download", side_effect=DmsError(ErrorCode.UNSUPPORTED_FORMAT)):
            dialog.retrieve_button.click()
            self._wait(dialog)
        self.assertIn("format is not permitted", dialog.status_label.text())
        self.assertTrue(dialog.isVisible())
        self.assertIs(dialog.connector, connector)

        with patch.object(DocumentViewerPane, "set_remote_document", side_effect=RuntimeError("viewer unavailable")), \
                patch("sys.excepthook") as exception_hook:
            dialog.retrieve_button.click()
            self._wait(dialog)
            QTest.qWait(50)
            exception_hook.assert_not_called()
        self.assertIn("viewer could not be initialized", dialog.status_label.text())
        self.assertTrue(dialog.isVisible())
        self.assertIs(dialog.connector, connector)
        self.assertEqual(self.window.document_tabs.count(), tab_count)

        archive = Download(identity, b"not a preview", False, "application/zip")
        with patch.object(connector, "download", return_value=archive), patch(
            "dms_integration_ui._document_name", return_value="archive.zip"
        ):
            dialog.retrieve_button.click()
            self._wait(dialog)
        self.assertIn("Unsupported document format", dialog.status_label.text())
        self.assertTrue(dialog.isVisible())
        self.assertIs(dialog.connector, connector)

        damaged = Download(identity, b"%PDF-1.7\nbroken", False, "application/pdf")
        with patch.object(connector, "download", return_value=damaged):
            dialog.retrieve_button.click()
            self._wait(dialog)
        self.assertIn("Document rendering failed", dialog.status_label.text())
        self.assertTrue(dialog.isVisible())
        self.assertIs(dialog.connector, connector)
        self.assertEqual(self.window.document_tabs.count(), tab_count)
        self.assertIs(self.window.document_tabs.currentWidget(), local_pane)
        self.assertEqual(local_pane.pdf_document.status(), QPdfDocument.Status.Ready)
        self.assertEqual(hashlib.sha256(local_path.read_bytes()).digest(), source_hash)

    def test_window_shutdown_disconnects_and_clears_session_credentials(self):
        dialog = self._dialog("mastercontrol")
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog.connect_button.click()
        self._wait(dialog)
        provider = dialog.credential_provider
        dialog.close()
        self.window._dms_dialog = dialog
        self.window.close()
        self.assertIsNone(dialog.connector)
        self.assertIsNone(dialog.credential_provider)
        self.assertEqual(provider._credentials, {})

    def test_application_sessions_survive_dialog_recreation_and_profile_switch(self):
        profiles = {}
        for vendor in ("mastercontrol", "vault"):
            profiles.update(self._profile(vendor, self.ports[vendor]))
        sessions = self.window._dms_sessions
        dialog = self._dialog("mastercontrol", profiles=profiles, sessions=sessions)
        first_profile = dialog.profile_combo.currentData()
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog.connect_button.click()
        self._wait(dialog)
        first = dialog.connector
        first_provider = dialog.credential_provider
        dialog.profile_combo.setCurrentIndex(1)
        self._fill_credentials(dialog, MOCK_FILES["vault"][2])
        dialog.connect_button.click()
        self._wait(dialog)
        second = dialog.connector
        second_provider = dialog.credential_provider
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        dialog.close()
        recreated = self._dialog("mastercontrol", profiles=profiles, sessions=sessions)
        self.assertEqual(recreated.profile_combo.currentData(), first_profile)
        self.assertIs(recreated.connector, first)
        recreated.profile_combo.setCurrentIndex(1)
        self.assertIs(recreated.connector, second)
        recreated._disconnect()
        self.assertEqual(second_provider._credentials, {})
        recreated.profile_combo.setCurrentIndex(0)
        self.assertIs(recreated.connector, first)
        self.window.close()
        self.assertEqual(first_provider._credentials, {})

    def test_product_source_discovery_persistence_and_on_demand_open(self):
        product = SubmissionModel(
            Path(self.temporary_directory.name) / "product", "Product", "Not provided", [],
            workspace_product=True, product_name="Product", product_id="Product",
        )
        self.window.library_panel.workspace_applications._save([product])
        self.window._load_library_application(product)
        dialog = self._dialog("mastercontrol", page_size=25, sessions=self.window._dms_sessions)
        self.window._dms_dialog = dialog
        dialog.search_page_loaded.connect(self.window._cache_dms_search_page)
        dialog.session_changed.connect(self.window._update_dms_session_labels)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog.connect_button.click()
        self._wait(dialog)
        self.window._associate_dms_source(product)
        source = self.window.dms_sources.get(product.folder_path)[0]
        self.assertEqual(source.references, ())
        with patch.object(dialog.connector, "download", wraps=dialog.connector.download) as download:
            dialog.search_button.click()
            self._wait(dialog)
            self.assertEqual(download.call_count, 0)
            source = self.window.dms_sources.get(product.folder_path)[0]
            reference = next(item for item in source.references if item.identity.document_id == "1007")
            state = self.window._loaded_applications[self.window._application_key(product)]
            source_item = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                               if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                                             DmsNavigationSource))
            self.assertGreater(source_item.childCount(), 0)
            selection = next(source_item.child(i).data(0, Qt.ItemDataRole.UserRole)
                             for i in range(source_item.childCount())
                             if source_item.child(i).data(0, Qt.ItemDataRole.UserRole).reference == reference)
            self.assertIsInstance(selection, DmsNavigationDocument)
            self.window._open_dms_reference(selection)
            self._wait(dialog)
            self.assertEqual(download.call_count, 1)
            pane = self.window.document_tabs.currentWidget()
            self.assertEqual(pane.remote_dms_document.identity.document_id, "1007")
            self.assertEqual(pane.pdf_document.pageCount(), 3)
        self.settings.sync()
        saved = (Path(self.temporary_directory.name) / "settings.ini").read_bytes()
        self.assertNotIn(MOCK_FILES["mastercontrol"][2]["mastercontrol.api_key"].encode(), saved)
        self.assertNotIn(b"%PDF", saved)
        dialog._disconnect()
        self.window._refresh_lifecycle_for_application(product, reuse_content=True)
        state = self.window._loaded_applications[self.window._application_key(product)]
        source_item = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                           if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                                         DmsNavigationSource))
        self.assertIn("Disconnected", source_item.text(0))
        self.assertTrue(any(source_item.child(i).data(0, Qt.ItemDataRole.UserRole).reference == reference
                            for i in range(source_item.childCount())))
        self.window.close()
        reopened_settings = QSettings(self.settings.fileName(), QSettings.Format.IniFormat)
        reopened_settings.setProperty("urv_temporary_defaults", True)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            reopened = EctdWindow(settings=reopened_settings)
        try:
            self.assertIn(reopened._application_key(product), reopened._loaded_applications)
            restored = reopened.dms_sources.get(product.folder_path)[0]
            self.assertIn(reference, restored.references)
            state = reopened._loaded_applications[reopened._application_key(product)]
            node = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                        if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                                      DmsNavigationSource))
            self.assertIn("Disconnected", node.text(0))
            fresh = DmsBrowserDialog(
                reopened, profiles=self._profile("mastercontrol", self.ports["mastercontrol"]),
                connector_factory=self._connector_factory, sessions=reopened._dms_sessions,
            )
            reopened._dms_dialog = fresh
            fresh.open_document_requested.connect(reopened._open_dms_document)
            self._fill_credentials(fresh, MOCK_FILES["mastercontrol"][2])
            fresh._connect()
            self._wait(fresh)
            restored_selection = DmsNavigationDocument(product.folder_path, restored, reference)
            reopened._open_dms_reference(restored_selection)
            self._wait(fresh)
            pane = reopened.document_tabs.currentWidget()
            self.assertEqual(pane.remote_dms_document.identity.document_id, "1007")
            self.assertEqual(pane.pdf_document.pageCount(), 3)
        finally:
            reopened.close()

    def test_add_selected_documents_to_products_and_reconnect_after_restart(self):
        root = Path(self.temporary_directory.name)
        first = SubmissionModel(root / "first", "First", "Not provided", [],
                                workspace_product=True, product_name="First", product_id="First")
        second = SubmissionModel(root / "second", "Second", "Not provided", [],
                                 workspace_product=True, product_name="Second", product_id="Second")
        self.window.library_panel.workspace_applications._save([first, second])
        self.window._load_library_application(first)
        dialog = self._dialog("mastercontrol", page_size=25, sessions=self.window._dms_sessions)
        self.window._dms_dialog = dialog
        dialog.add_to_product_requested.connect(self.window._add_dms_documents_to_product)
        dialog.search_page_loaded.connect(self.window._cache_dms_search_page)
        dialog.session_changed.connect(self.window._update_dms_session_labels)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog._connect()
        self._wait(dialog)
        dialog._search()
        self._wait(dialog)
        self.assertEqual(self.window.dms_sources.get(first.folder_path), [])
        row_1007 = next(i for i, record in enumerate(dialog._records)
                        if record.identity.document_id == "1007")
        other_row = next(i for i in range(len(dialog._records)) if i != row_1007)

        dialog.results_table.setCurrentCell(row_1007, 0)
        self.assertTrue(dialog.add_to_product_button.isEnabled())
        with patch.object(self.window, "_choose_dms_products", return_value=[first]), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(self.window, "_show_dms_add_results"), \
             patch.object(dialog.connector, "download", wraps=dialog.connector.download) as download, \
             patch.object(self.window, "_refresh_lifecycle_for_application") as rebuild:
            dialog.add_to_product_button.click()
            self._wait(dialog)
            download.assert_not_called()
            rebuild.assert_not_called()
        source = self.window.dms_sources.get(first.folder_path)[0]
        self.assertFalse(source.auto_cache)
        self.assertEqual([ref.identity.document_id for ref in source.references], ["1007"])
        state = self.window._loaded_applications[self.window._application_key(first)]
        source_item = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                           if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                                         DmsNavigationSource))
        self.assertEqual(source_item.childCount(), 1)

        selection_model = dialog.results_table.selectionModel()
        selection_model.select(dialog.results_table.model().index(other_row, 0),
                               QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        with patch.object(self.window, "_choose_dms_products", return_value=[first]), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(self.window, "_show_dms_add_results"):
            dialog.add_to_product_button.click()
            self._wait(dialog)
            dialog.add_to_product_button.click()
            self._wait(dialog)
        source = self.window.dms_sources.get(first.folder_path)[0]
        self.assertEqual(len(source.references), 2)
        self.assertEqual(source_item.childCount(), 2)
        self.assertIn("Skipped as duplicates: 2", dialog.status_label.text())
        selection_model.clearSelection()
        selection_model.select(dialog.results_table.model().index(row_1007, 0),
                               QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        with patch.object(self.window, "_choose_dms_products", return_value=[second]), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(self.window, "_show_dms_add_results"):
            dialog.add_to_product_button.click()
            self._wait(dialog)
        second_references = self.window.dms_sources.get(second.folder_path)[0].references
        self.assertEqual([ref.identity.document_id for ref in second_references], ["1007"])
        self.assertIn(self.window._application_key(second), self.window._loaded_applications)

        dialog._search()
        self._wait(dialog)
        self.assertEqual(len(self.window.dms_sources.get(first.folder_path)[0].references), 2)
        self.assertEqual(self.window.dms_sources.get(second.folder_path)[0].references, second_references)
        self.window._refresh_navigator_projection()
        reference = next(ref for ref in source.references if ref.identity.document_id == "1007")
        if reference.earliest_date is not None:
            rows = [row for row in self.window._collect_history_rows()
                    if row.event.event_date == reference.earliest_date.day]
            self.assertTrue(any(row.event.event_title == reference.title + " [" + source.name + "]" for row in rows))
        self.settings.sync()
        saved = (root / "settings.ini").read_bytes()
        self.assertNotIn(MOCK_FILES["mastercontrol"][2]["mastercontrol.api_key"].encode(), saved)
        self.assertNotIn(b"%PDF", saved)
        self.window.close()

        restored_settings = QSettings(self.settings.fileName(), QSettings.Format.IniFormat)
        restored_settings.setProperty("urv_temporary_defaults", True)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            reopened = EctdWindow(settings=restored_settings)
        try:
            restored = reopened.dms_sources.get(first.folder_path)[0]
            self.assertEqual(restored.references, source.references)
            self.assertFalse(restored.auto_cache)
            self.assertEqual(reopened.dms_sources.get(second.folder_path)[0].references, second_references)
            restored_state = reopened._loaded_applications[reopened._application_key(first)]
            restored_node = next(
                restored_state.tree_item.child(i) for i in range(restored_state.tree_item.childCount())
                if isinstance(restored_state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                              DmsNavigationSource)
            )
            self.assertIn("Disconnected", restored_node.text(0))
            self.assertEqual(restored_node.childCount(), 2)
            fresh = DmsBrowserDialog(
                reopened, profiles=self._profile("mastercontrol", self.ports["mastercontrol"]),
                connector_factory=self._connector_factory, sessions=reopened._dms_sessions,
            )
            reopened._dms_dialog = fresh
            fresh.open_document_requested.connect(reopened._open_dms_document)
            QTimer.singleShot(0, fresh.reject)
            with patch("desktop_app.QMessageBox.information"), \
                 patch.object(fresh, "retrieve_identity", wraps=fresh.retrieve_identity) as retrieve:
                reopened._open_dms_reference(DmsNavigationDocument(first.folder_path, restored, reference))
                retrieve.assert_not_called()
            def reconnect():
                self._fill_credentials(fresh, MOCK_FILES["mastercontrol"][2])
                fresh._connect()
            timed_out = []
            watchdog = QTimer()
            watchdog.setSingleShot(True)
            watchdog.timeout.connect(lambda: (timed_out.append(True), fresh.done(0)))
            watchdog.start(10000)
            QTimer.singleShot(0, reconnect)
            with patch("desktop_app.QMessageBox.information") as prompt:
                reopened._open_dms_reference(DmsNavigationDocument(first.folder_path, restored, reference))
            watchdog.stop()
            self.assertFalse(timed_out, fresh.status_label.text())
            prompt.assert_called_once()
            self._wait(fresh)
            pane = reopened.document_tabs.currentWidget()
            self.assertEqual(pane.remote_dms_document.identity.document_id, "1007")
            self.assertEqual(pane.pdf_document.pageCount(), 3)
        finally:
            reopened.close()

    def test_selection_controls_and_loaded_pages(self):
        profiles = {**self._profile("mastercontrol", self.ports["mastercontrol"]),
                    **self._profile("vault", self.ports["vault"])}
        dialog = self._dialog("mastercontrol", profiles=profiles, page_size=2)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog._connect()
        self._wait(dialog)
        dialog._search()
        self._wait(dialog)
        table = dialog.results_table

        def click(row, modifier=Qt.KeyboardModifier.NoModifier):
            rectangle = table.visualItemRect(table.item(row, 0))
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, modifier, rectangle.center())

        click(0)
        click(1, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(len(dialog._selected_records), 2)
        dialog._load_more()
        self._wait(dialog)
        self.assertEqual(len(dialog._selected_records), 2)
        self.assertEqual(len(table.selectionModel().selectedRows()), 2)
        click(3, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(len(dialog._selected_records), 4)
        table.setFocus()
        QTest.keyClick(table, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        QTest.keyRelease(table, Qt.Key.Key_Control)
        self.assertEqual(len(dialog._selected_records), 4)
        dialog._load_more()
        self._wait(dialog)
        self.assertEqual(len(dialog._selected_records), 4)
        dialog.select_displayed_button.click()
        self.assertEqual(len(dialog._selected_records), table.rowCount())
        self.assertIn("only to loaded", dialog.selection_count_label.text())
        selected = len(dialog._selected_records)
        dialog.search_input.setText("no such document")
        self.assertEqual(len(dialog._selected_records), selected)
        self.assertEqual(table.rowCount(), 0)
        self.assertIn("0 displayed", dialog.selection_count_label.text())
        dialog._search()
        self._wait(dialog)
        self.assertEqual(len(dialog._selected_records), selected)
        dialog.clear_selection_button.click()
        self.assertFalse(dialog._selected_records)
        self.assertFalse(dialog.add_to_product_button.isEnabled())
        dialog.search_input.clear()
        dialog._search()
        self._wait(dialog)
        self.assertTrue(dialog._selected_records)
        dialog.profile_combo.setCurrentIndex(1)
        self.assertFalse(dialog._selected_records)
        dialog.sessions.shutdown()
        self.assertEqual(QApplication.keyboardModifiers(), Qt.KeyboardModifier.NoModifier)

    def test_custom_connection_requires_independent_approval_and_reopens_documents(self):
        builtin = self._profile("mastercontrol", self.ports["mastercontrol"])
        profile = json.loads(json.dumps(next(iter(builtin.values()))))
        profile["profile_id"] = "user-custom-ui-test"
        store = DmsConnectionStore(self.settings, set(builtin))
        store.save([SavedDmsConnection("Configured DMS", profile)], secrets=())
        unapproved = DmsBrowserDialog(self.window, profiles=builtin, connector_factory=self._connector_factory,
                                      settings=self.settings)
        try:
            unapproved.profile_combo.setCurrentIndex(unapproved.profile_combo.findData(profile["profile_id"]))
            self.assertIn("Configuration invalid", unapproved.status_label.text())
            self.assertFalse(unapproved.connect_button.isEnabled())
            with patch("socket.getaddrinfo") as dns:
                with self.assertRaises((ProfileError, ValueError)):
                    unapproved._create_connector(profile, {"mastercontrol.api_key": "temporary"})
                dns.assert_not_called()
        finally:
            unapproved.close()

        approval = EndpointApproval(
            profile_id=profile["profile_id"], origin="http://127.0.0.1:" + str(self.ports["mastercontrol"]),
            profile_sha256=profile_digest(profile), operations=_profile_route_set(profile),
            allow_mock_http=True, allowed_headers=frozenset({"accept", "content-type", "authorization", "x-api-key"}),
            allow_credentials=True,
        )
        policy = SecurityPolicy([approval])
        dialog = DmsBrowserDialog(self.window, profiles=builtin, connector_factory=self._connector_factory,
                                  settings=self.settings, sessions=self.window._dms_sessions,
                                  custom_security_policy=policy, page_size=2)
        self.addCleanup(dialog._disconnect)
        self.window._dms_dialog = dialog
        dialog.add_to_product_requested.connect(self.window._add_dms_documents_to_product)
        dialog.open_document_requested.connect(self.window._open_dms_document)
        dialog.profile_combo.setCurrentIndex(dialog.profile_combo.findData(profile["profile_id"]))
        dialog.show()
        self.assertTrue(dialog.connect_button.isEnabled())
        credentials = MOCK_FILES["mastercontrol"][2]
        self._fill_credentials(dialog, {"mastercontrol.api_key": "invalid-test-key"})
        dialog._test_connection()
        self._wait(dialog)
        self.assertIn("failed", dialog.status_label.text().casefold())
        self.assertNotIn("invalid-test-key", dialog.status_label.text())
        self._fill_credentials(dialog, credentials)
        dialog._test_connection()
        self._wait(dialog)
        self.assertIn("succeeded", dialog.status_label.text())
        dialog._connect()
        self._wait(dialog)
        dialog._search()
        self._wait(dialog)
        self.assertGreaterEqual(len(dialog._records), 2)
        self.assertIsNotNone(dialog._next_cursor)
        while (not any(record.identity.document_id == "1007" for record in dialog._records)
               and dialog._next_cursor is not None):
            dialog._load_more()
            self._wait(dialog)
        selected = next(i for i, record in enumerate(dialog._records) if record.identity.document_id == "1007")
        dialog.results_table.setCurrentCell(selected, 0)
        loaded_count = len(dialog._records)
        with patch("dms_integration_ui.DmsConnectionManager") as manager:
            manager.return_value.changed = True
            store.save([SavedDmsConnection("Configured DMS", profile),
                        SavedDmsConnection("Other", new_dms_profile())], secrets=())
            dialog._manage_connections()
        self.assertEqual(len(dialog._records), loaded_count)
        self.assertEqual(dialog.results_table.currentRow(), selected)
        self.assertIn(dialog._records[selected].identity, dialog._selected_records)
        other = next(i for i in range(len(dialog._records)) if i != selected)
        dialog.results_table.selectionModel().select(
            dialog.results_table.model().index(other, 0),
            QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
        )
        root = Path(self.temporary_directory.name)
        products = [SubmissionModel(root / name, name, "Not provided", [],
                                    workspace_product=True, product_name=name, product_id=name)
                    for name in ("Custom1", "Custom2")]
        self.window.library_panel.workspace_applications._save(products)
        with patch.object(self.window, "_choose_dms_products", return_value=products), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(self.window, "_show_dms_add_results"):
            dialog.add_to_product_button.click()
            self._wait(dialog)
        sources = [self.window.dms_sources.get(product.folder_path)[0] for product in products]
        self.assertTrue(all(source.profile_id == profile["profile_id"] for source in sources))
        self.assertTrue(all(len(source.references) == 2 for source in sources))
        self.settings.sync()
        self.assertNotIn(credentials["mastercontrol.api_key"].encode(), (root / "settings.ini").read_bytes())
        self.assertNotIn(b"%PDF", (root / "settings.ini").read_bytes())
        reference = next(ref for ref in sources[0].references if ref.identity.document_id == "1007")
        dialog._disconnect()
        self.window.close()
        restored_settings = QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)
        restored_settings.setProperty("urv_temporary_defaults", True)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            reopened = EctdWindow(settings=restored_settings)
        try:
            restored_source = reopened.dms_sources.get(products[0].folder_path)[0]
            self.assertEqual(restored_source.references, sources[0].references)
            self.assertEqual(reopened.dms_sources.get(products[1].folder_path)[0].references, sources[1].references)
            fresh = DmsBrowserDialog(reopened, profiles=builtin, connector_factory=self._connector_factory,
                                     settings=restored_settings, sessions=reopened._dms_sessions,
                                     custom_security_policy=policy)
            reopened._dms_dialog = fresh
            fresh.open_document_requested.connect(reopened._open_dms_document)
            fresh.profile_combo.setCurrentIndex(fresh.profile_combo.findData(profile["profile_id"]))
            self._fill_credentials(fresh, credentials)
            fresh._connect()
            self._wait(fresh)
            reopened._open_dms_reference(DmsNavigationDocument(products[0].folder_path, restored_source, reference))
            self._wait(fresh)
            self.assertEqual(reopened.document_tabs.currentWidget().pdf_document.pageCount(), 3)
            fresh._disconnect()
        finally:
            reopened.close()
        changed = json.loads(json.dumps(profile))
        changed["connection"]["base_url"] += "/changed"
        store.save([SavedDmsConnection("Configured DMS", changed)], secrets=())
        rejected = DmsBrowserDialog(self.window, profiles=builtin, connector_factory=self._connector_factory,
                                    settings=self.settings, custom_security_policy=policy)
        try:
            rejected.profile_combo.setCurrentIndex(rejected.profile_combo.findData(profile["profile_id"]))
            self.assertFalse(rejected.connect_button.isEnabled())
            self.assertIn("independent", rejected.status_label.text())
        finally:
            rejected.close()

    def test_independently_approved_custom_profiles_cover_all_mock_authentication_modes(self):
        builtin = {}
        custom = []
        approvals = []
        for vendor in MOCK_FILES:
            original = self._profile(vendor, self.ports[vendor])
            builtin.update(original)
            profile = json.loads(json.dumps(next(iter(original.values()))))
            profile["profile_id"] = "user-custom-" + vendor
            custom.append(SavedDmsConnection("Custom " + vendor, profile))
            parsed = urlsplit(profile["connection"]["base_url"])
            approvals.append(EndpointApproval(
                profile_id=profile["profile_id"], origin=parsed.scheme + "://" + parsed.netloc,
                profile_sha256=profile_digest(profile), operations=_profile_route_set(profile),
                allow_mock_http=True, allowed_headers=frozenset({"accept", "content-type", "authorization", "x-api-key"}),
                allow_credentials=True,
            ))
        DmsConnectionStore(self.settings, set(builtin)).save(custom, secrets=())
        dialog = DmsBrowserDialog(self.window, profiles=builtin, connector_factory=self._connector_factory,
                                  settings=self.settings, sessions=self.window._dms_sessions,
                                  custom_security_policy=SecurityPolicy(approvals), page_size=1)
        dialog.open_document_requested.connect(self.window._open_dms_document)
        self.addCleanup(dialog._disconnect)
        for vendor in MOCK_FILES:
            with self.subTest(vendor=vendor):
                dialog.profile_combo.setCurrentIndex(dialog.profile_combo.findData("user-custom-" + vendor))
                self._fill_credentials(dialog, MOCK_FILES[vendor][2])
                dialog._connect()
                self._wait(dialog)
                self.assertIsNotNone(dialog.connector, dialog.status_label.text())
                dialog._search()
                self._wait(dialog)
                self.assertEqual(len(dialog._records), 1)
                self.assertIsNotNone(dialog._next_cursor)
                dialog._load_more()
                self._wait(dialog)
                self.assertGreaterEqual(len(dialog._records), 2)
                dialog._load_versions()
                self._wait(dialog)
                self.assertGreater(dialog.version_combo.count(), 0)
                dialog.version_combo.setCurrentIndex(0)
                dialog._retrieve_selected()
                self._wait(dialog)
                self.assertIn("Document opened", dialog.status_label.text())
                dialog._disconnect()

    def test_user_managed_profiles_cover_all_mock_authentication_modes(self):
        builtin = {}
        custom = []
        for vendor in MOCK_FILES:
            original = self._profile(vendor, self.ports[vendor])
            builtin.update(original)
            profile = json.loads(json.dumps(next(iter(original.values()))))
            profile["profile_id"] = "user-managed-" + vendor
            parsed = urlsplit(profile["connection"]["base_url"])
            profile["connection"]["base_url"] = urlunsplit(("https", parsed.netloc, parsed.path, "", ""))
            custom.append(SavedDmsConnection("User " + vendor, profile))
        DmsConnectionStore(self.settings, set(builtin)).save(custom, secrets=())
        dialog = DmsBrowserDialog(self.window, profiles=builtin, connector_factory=self._connector_factory,
                                  settings=self.settings, sessions=self.window._dms_sessions, page_size=1)
        dialog.open_document_requested.connect(self.window._open_dms_document)
        self.addCleanup(dialog._disconnect)

        class SimulatedTls:
            def wrap_socket(self, sock, *, server_hostname):
                if server_hostname != "127.0.0.1":
                    raise AssertionError("Unexpected hostname")
                return sock

        with patch("dms_integration_ui.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes) as confirm, \
             patch.object(SecurityPolicy, "resolve_address", return_value="127.0.0.1"), \
             patch("universal_dms_connector.ssl.create_default_context", return_value=SimulatedTls()):
            for vendor in MOCK_FILES:
                with self.subTest(vendor=vendor):
                    dialog.profile_combo.setCurrentIndex(dialog.profile_combo.findData("user-managed-" + vendor))
                    if vendor == "mastercontrol":
                        self._fill_credentials(dialog, {"mastercontrol.api_key": "incorrect-test-key"})
                        dialog._test_connection()
                        self._wait(dialog)
                        self.assertIn("failed", dialog.status_label.text().casefold())
                        self.assertNotIn("incorrect-test-key", dialog.status_label.text())
                    self._fill_credentials(dialog, MOCK_FILES[vendor][2])
                    dialog._test_connection()
                    self._wait(dialog)
                    self.assertIn("succeeded", dialog.status_label.text())
                    dialog._connect()
                    self._wait(dialog)
                    self.assertIsNotNone(dialog.connector, dialog.status_label.text())
                    dialog._search()
                    self._wait(dialog)
                    self.assertEqual(len(dialog._records), 1)
                    dialog._retrieve_selected()
                    self._wait(dialog)
                    self.assertIn("Document opened", dialog.status_label.text())
                    dialog._disconnect()
            self.assertEqual(confirm.call_count, 3)

    def test_bulk_multiple_products_duplicates_and_partial_failures(self):
        root = Path(self.temporary_directory.name)
        products = [SubmissionModel(root / name, name, "Not provided", [],
                                    workspace_product=True, product_name=name, product_id=name)
                    for name in ("First", "Second")]
        self.window.library_panel.workspace_applications._save(products)
        for product in products:
            self.window._load_library_application(product)
        chooser_observations = []

        def choose_both():
            chooser = QApplication.activeModalWidget()
            items = chooser.findChild(QListWidget)
            chooser_observations.append((items.count(), items.item(0).checkState(),
                                         items.item(1).checkState()))
            items.item(1).setCheckState(Qt.CheckState.Checked)
            chooser.accept()

        QTimer.singleShot(0, choose_both)
        self.assertEqual(self.window._choose_dms_products(self.window, products, 0, 5), products)
        self.assertEqual(chooser_observations, [(2, Qt.CheckState.Checked, Qt.CheckState.Unchecked)])
        shown_results = []

        def close_results():
            message = QApplication.activeModalWidget()
            shown_results.append((message.text(), message.detailedText(), message.icon()))
            message.accept()

        QTimer.singleShot(0, close_results)
        self.window._show_dms_add_results(self.window, "Summary", "Document details", has_errors=True)
        self.assertEqual(shown_results, [("Summary", "Document details", QMessageBox.Icon.Warning)])
        dialog = self._dialog("mastercontrol", sessions=self.window._dms_sessions)
        self.window._dms_dialog = dialog
        dialog.add_to_product_requested.connect(self.window._add_dms_documents_to_product)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog._connect()
        self._wait(dialog)
        profile = dialog._selected_profile()

        def record(document_id, version, title):
            identity = DocumentIdentity(profile["profile_id"], profile["source_system"],
                                        profile["repository_id"], document_id, version)
            return DocumentMetadata(identity, {"title": NormalizedValue(title, ValueState.SOURCE, "/title")}, {})

        secret = MOCK_FILES["mastercontrol"][2]["mastercontrol.api_key"]
        records = (record("one", "v1", "One"), record("one", "v2", "One revised"),
                   record("two", "v1", "Two"), record("bad", "v1", "x" * 4097),
                   record("secret", "v1", secret))
        dialog._show_search_page(SearchPage(records), "", append=False)
        dialog.select_displayed_button.click()
        real_save = self.window.dms_sources.save

        def save(product, sources, *, secrets):
            if product == products[1].folder_path:
                raise OSError("settings unavailable")
            return real_save(product, sources, secrets=secrets)

        with patch.object(self.window, "_choose_dms_products", return_value=products), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.No), \
             patch.object(self.window.dms_sources, "save") as rejected_save:
            dialog.add_to_product_button.click()
            rejected_save.assert_not_called()
        with patch.object(self.window, "_choose_dms_products", return_value=products), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes) as confirm, \
             patch.object(self.window, "_show_dms_add_results") as results, \
             patch.object(self.window.dms_sources, "save", side_effect=save), \
             patch.object(dialog.connector, "download", wraps=dialog.connector.download) as download:
            dialog.add_to_product_button.click()
            self._wait(dialog)
            download.assert_not_called()
            self.assertIn("5 selected", confirm.call_args.args[2])
            self.assertTrue(results.call_args.kwargs["has_errors"])
            self.assertIn(" / one", results.call_args.args[2])
            self.assertIn("settings unavailable", results.call_args.args[2])
        self.assertIn("Selected documents: 5", dialog.status_label.text())
        self.assertIn("associations added: 2", dialog.status_label.text())
        self.assertIn("Skipped as duplicates: 2", dialog.status_label.text())
        self.assertIn("Failed: 6", dialog.status_label.text())
        references = self.window.dms_sources.get(products[0].folder_path)[0].references
        self.assertEqual([ref.identity.document_id for ref in references], ["one", "two"])
        self.assertEqual(self.window.dms_sources.get(products[1].folder_path), [])
        with patch.object(self.window, "_choose_dms_products", return_value=products), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(self.window, "_show_dms_add_results"):
            dialog.add_to_product_button.click()
            self._wait(dialog)
        self.assertEqual([ref.identity.document_id for ref in
                          self.window.dms_sources.get(products[1].folder_path)[0].references], ["one", "two"])
        self.assertIn("associations added: 2", dialog.status_label.text())
        self.assertIn("Skipped as duplicates: 4", dialog.status_label.text())
        self.assertIn("Failed: 4", dialog.status_label.text())
        self.settings.sync()
        self.assertNotIn(secret.encode(), (root / "settings.ini").read_bytes())

    def test_bulk_add_batches_and_responsiveness(self):
        root = Path(self.temporary_directory.name)
        products = [SubmissionModel(root / str(count), str(count), "Not provided", [],
                                    workspace_product=True, product_name=str(count), product_id=str(count))
                    for count in (10, 50, 100, 1000)]
        self.window.library_panel.workspace_applications._save(products)
        for product in products:
            self.window._load_library_application(product)
        dialog = self._dialog("mastercontrol", sessions=self.window._dms_sessions)
        self.window._dms_dialog = dialog
        dialog.add_to_product_requested.connect(self.window._add_dms_documents_to_product)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog._connect()
        self._wait(dialog)
        profile = dialog._selected_profile()
        for count, product in zip((10, 50, 100, 1000), products):
            with self.subTest(count=count):
                dialog._clear_results(clear_selection=True)
                records = tuple(DocumentMetadata(
                    DocumentIdentity(profile["profile_id"], profile["source_system"],
                                     profile["repository_id"], str(i), "v1"), {},
                    {"createdAt": "2020-01-{:02d}".format(i % 28 + 1)} if i % 2 else {},
                ) for i in range(count))
                dialog._show_search_page(SearchPage(records), "", append=False)
                dialog.select_displayed_button.click()
                ticks = [time.perf_counter()]
                heartbeat = QTimer()
                heartbeat.setInterval(10)
                heartbeat.timeout.connect(lambda: ticks.append(time.perf_counter()))
                heartbeat.start()
                start = time.perf_counter()
                with patch.object(self.window, "_choose_dms_products", return_value=[product]), \
                     patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
                     patch.object(self.window, "_show_dms_add_results"), \
                     patch.object(self.window, "_sync_dms_source_nodes",
                                  wraps=self.window._sync_dms_source_nodes) as sync:
                    dialog.add_to_product_button.click()
                    self._wait(dialog)
                    sync.assert_called_once()
                elapsed = (time.perf_counter() - start) * 1000
                QTest.qWait(20)
                heartbeat.stop()
                gap = max((b - a) * 1000 for a, b in zip(ticks, ticks[1:]))
                print("BULK_PERF records={} elapsed_ms={:.1f} heartbeat_gap_ms={:.1f}".format(count, elapsed, gap))
                self.assertLess(gap, 1000)
                self.assertEqual(len(self.window.dms_sources.get(product.folder_path)[0].references), count)
                self.assertIn("associations added: {}".format(count), dialog.status_label.text())

    def test_selected_documents_use_earliest_source_date_and_undated_group(self):
        root = Path(self.temporary_directory.name)
        product = SubmissionModel(root / "product", "Product", "Not provided", [],
                                  workspace_product=True, product_name="Product", product_id="Product")
        self.window.library_panel.workspace_applications._save([product])
        self.window._load_library_application(product)
        dialog = self._dialog("mastercontrol", sessions=self.window._dms_sessions)
        self.window._dms_dialog = dialog
        dialog.add_to_product_requested.connect(self.window._add_dms_documents_to_product)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog._connect()
        self._wait(dialog)
        profile = dialog._selected_profile()
        def identity(document_id):
            return DocumentIdentity(profile["profile_id"], profile["source_system"],
                                    profile["repository_id"], document_id, "v1")
        records = (
            DocumentMetadata(identity("dated"), {}, {
                "effectiveDate": "2022-01-01",
                "createdAt": "2020-03-04T12:00:00Z",
                "updatedAt": "invalid",
            }),
            DocumentMetadata(identity("undated"), {}, {"createdAt": "invalid"}),
        )
        dialog._show_search_page(SearchPage(records), "", append=False)
        dialog.results_table.selectionModel().select(
            dialog.results_table.model().index(1, 0),
            QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
        )
        with patch.object(self.window, "_choose_dms_products", return_value=[]), \
             patch.object(self.window.dms_sources, "save") as save:
            dialog.add_to_product_button.click()
            save.assert_not_called()
        with patch.object(self.window, "_choose_dms_products", return_value=[product]), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(self.window.dms_sources, "save", side_effect=OSError("settings unavailable")), \
             patch.object(self.window, "_show_dms_add_results") as warning:
            dialog.add_to_product_button.click()
            self._wait(dialog)
            warning.assert_called_once()
        self.assertEqual(self.window.dms_sources.get(product.folder_path), [])
        with patch.object(self.window, "_choose_dms_products", return_value=[product]), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(self.window, "_show_dms_add_results"):
            dialog.add_to_product_button.click()
            self._wait(dialog)
        source = self.window.dms_sources.get(product.folder_path)[0]
        dated, undated = source.references
        self.assertEqual(dated.identity, records[0].identity)
        self.assertEqual(dated.earliest_date.value, "2020-03-04")
        self.assertEqual(dated.earliest_date.field, "/createdAt")
        self.assertEqual(dated.earliest_date.original, "2020-03-04T12:00:00Z")
        self.assertEqual(len(dated.dates), 2)
        self.assertIsNone(undated.earliest_date)
        state = self.window._loaded_applications[self.window._application_key(product)]
        group = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                     if state.tree_item.child(i).text(0) == "Undated DMS Documents")
        self.assertEqual(group.child(0).data(0, Qt.ItemDataRole.UserRole).reference, undated)
        self.assertEqual(self.window._collect_history_rows()[0].event.event_date.isoformat(), "2020-03-04")

    def test_multiple_product_sources_and_paginated_reference_discovery(self):
        product = SubmissionModel(
            Path(self.temporary_directory.name) / "product", "Product", "Not provided", [],
            workspace_product=True, product_name="Product", product_id="Product",
        )
        self.window._load_library_application(product)
        profiles = {}
        for vendor in ("mastercontrol", "vault"):
            profiles.update(self._profile(vendor, self.ports[vendor]))
        dialog = self._dialog("mastercontrol", profiles=profiles, page_size=1,
                              sessions=self.window._dms_sessions)
        self.window._dms_dialog = dialog
        dialog.search_page_loaded.connect(self.window._cache_dms_search_page)
        dialog.session_changed.connect(self.window._update_dms_session_labels)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog._connect()
        self._wait(dialog)
        self.window._associate_dms_source(product)
        dialog._search()
        self._wait(dialog)
        self.assertEqual(len(self.window.dms_sources.get(product.folder_path)[0].references), 1)
        state = self.window._loaded_applications[self.window._application_key(product)]
        source_item = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                           if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                                         DmsNavigationSource))
        source_item.setExpanded(True)
        selected = source_item.child(0)
        self.window.tree.setCurrentItem(selected)
        with patch.object(self.window, "_refresh_lifecycle_for_application") as rebuild:
            dialog._load_more()
            self._wait(dialog)
            rebuild.assert_not_called()
        self.assertIs(self.window.tree.currentItem(), selected)
        self.assertTrue(source_item.isExpanded())
        self.assertEqual(len(self.window.dms_sources.get(product.folder_path)[0].references), 2)
        with patch.object(self.window.dms_sources, "save") as save, \
             patch.object(self.window, "_refresh_lifecycle_for_application") as rebuild:
            self.window._cache_dms_search_page("mastercontrol-local-mock", tuple(dialog._records))
            save.assert_not_called()
            rebuild.assert_not_called()
        with patch.object(dialog, "exec", return_value=0), \
             patch.object(self.window, "_refresh_lifecycle_for_application") as rebuild:
            self.window._open_dms_browser()
            rebuild.assert_not_called()
        dialog._disconnect()
        self.assertIn("Disconnected", source_item.text(0))
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog._connect()
        self._wait(dialog)
        self.assertIn("Connected", source_item.text(0))
        self.assertIs(self.window.tree.currentItem(), selected)
        dialog.profile_combo.setCurrentIndex(1)
        self._fill_credentials(dialog, MOCK_FILES["vault"][2])
        dialog._connect()
        self._wait(dialog)
        self.window._associate_dms_source(product)
        self.assertEqual(len(self.window.dms_sources.get(product.folder_path)), 2)
        self.assertIsNotNone(self.window._dms_sessions.get("mastercontrol-local-mock"))
        state = self.window._loaded_applications[self.window._application_key(product)]
        nodes = [state.tree_item.child(i) for i in range(state.tree_item.childCount())
                 if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                               DmsNavigationSource)]
        self.assertEqual(len(nodes), 2)

    def test_existing_spreadsheet_preview_waits_for_success_or_failure(self):
        dialog = self._dialog("mastercontrol")
        self.addCleanup(dialog.close)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog.connect_button.click()
        self._wait(dialog)
        dialog.search_button.click()
        self._wait(dialog)
        connector = dialog.connector
        identity = dialog._selected_identity()
        workbook = Workbook()
        workbook.active["A1"] = "Read-only preview"
        stream = io.BytesIO()
        workbook.save(stream)
        workbook.close()
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        with patch.object(connector, "download", return_value=Download(identity, stream.getvalue(), False, mime)):
            dialog.retrieve_button.click()
            self._wait(dialog)
        pane = self.window.document_tabs.currentWidget()
        self.assertFalse(dialog.isVisible())
        self.assertIs(pane.viewer_stack.currentWidget(), pane.excel_preview)
        self.assertTrue(pane.excel_preview.sheets)

        dialog.show()
        with patch.object(connector, "download", return_value=Download(identity, b"bad workbook", False, mime)):
            dialog.retrieve_button.click()
            self._wait(dialog)
        self.assertTrue(dialog.isVisible())
        self.assertIn("Document rendering failed", dialog.status_label.text())
        self.assertIs(self.window.document_tabs.currentWidget(), pane)
        self.assertIs(dialog.connector, connector)

    def test_existing_word_text_fallback_is_a_successful_open(self):
        dialog = self._dialog("mastercontrol")
        self.addCleanup(dialog.close)
        self._fill_credentials(dialog, MOCK_FILES["mastercontrol"][2])
        dialog.connect_button.click()
        self._wait(dialog)
        dialog.search_button.click()
        self._wait(dialog)
        connector = dialog.connector
        identity = dialog._selected_identity()
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

        def broken_render(task):
            task.signals.completed.emit(task, b"not a PDF", None, (), "")

        with patch.object(connector, "download", return_value=Download(identity, b"word data", False, mime)), \
                patch("document_viewer.DocxRenderTask.run", broken_render), \
                patch("document_viewer.extract_word_preview", return_value=("Fallback text", ())):
            dialog.retrieve_button.click()
            self._wait(dialog)
        pane = self.window.document_tabs.currentWidget()
        self.assertFalse(dialog.isVisible())
        self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
        self.assertEqual(pane.text_preview.toPlainText(), "Fallback text")
        self.assertIs(dialog.connector, connector)

    def test_locked_documents_are_reported_without_opening_them(self):
        for vendor, query in (
            ("mastercontrol", "Handling of Laboratory Out of Specification Results"),
            ("vault", "5.3.5.3 Study ZAF-309 Report"),
        ):
            with self.subTest(vendor=vendor):
                _folder, _profile_name, credentials = MOCK_FILES[vendor]
                dialog = self._dialog(vendor)
                self.addCleanup(dialog.close)
                opened = []
                dialog.open_document_requested.connect(opened.append)
                self._fill_credentials(dialog, credentials)
                QTest.mouseClick(dialog.connect_button, Qt.MouseButton.LeftButton)
                self._wait(dialog)
                dialog.search_input.setText(query)
                QTest.mouseClick(dialog.search_button, Qt.MouseButton.LeftButton)
                self._wait(dialog)
                self.assertGreater(dialog.results_table.rowCount(), 0)
                tab_count = self.window.document_tabs.count()
                QTest.mouseClick(dialog.retrieve_button, Qt.MouseButton.LeftButton)
                self._wait(dialog)
                self.assertIn("Document retrieval failed: The document is locked.", dialog.status_label.text())
                self.assertEqual(opened, [])
                self.assertEqual(self.window.document_tabs.count(), tab_count)

    def test_connection_failure_and_profile_self_approval_are_rejected(self):
        profiles = load_approved_profiles()
        altered = dict(profiles["mastercontrol-local-mock"])
        altered["connection"] = dict(altered["connection"])
        unavailable_port = _free_port()
        altered["connection"]["base_url"] = (
            "http://127.0.0.1:" + str(unavailable_port) + "/alphapharma/restapi/v1"
        )
        with self.assertRaises(ProfileError):
            _approved_connector(altered, {"mastercontrol.api_key": "test-token"})

        dialog = self._dialog(
            "mastercontrol",
            port=unavailable_port,
            profiles={"mastercontrol-local-mock": altered},
        )
        self.addCleanup(dialog.close)
        self._fill_credentials(dialog, {"mastercontrol.api_key": "test-token"})
        QTest.mouseClick(dialog.test_connection_button, Qt.MouseButton.LeftButton)
        self._wait(dialog)
        self.assertIn("Connection failed: The connection failed.", dialog.status_label.text())

    def test_expired_vault_session_is_renewed_during_ui_search(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _SessionRenewalHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            _folder, profile_name, credentials = MOCK_FILES["vault"]
            profile = validate_profile(PROFILES / profile_name)
            parsed = urlsplit(profile["connection"]["base_url"])
            profile["connection"]["base_url"] = urlunsplit((
                "http", "127.0.0.1:" + str(server.server_port), parsed.path, "", "",
            ))
            _SessionRenewalHandler.logins = 0
            _SessionRenewalHandler.searches = 0
            dialog = self._dialog(
                "vault",
                profiles={profile["profile_id"]: profile},
            )
            self.addCleanup(dialog.close)
            self._fill_credentials(dialog, credentials)
            QTest.mouseClick(dialog.connect_button, Qt.MouseButton.LeftButton)
            self._wait(dialog)
            QTest.mouseClick(dialog.search_button, Qt.MouseButton.LeftButton)
            self._wait(dialog)
            self.assertEqual(_SessionRenewalHandler.logins, 2)
            self.assertEqual(_SessionRenewalHandler.searches, 2)
            self.assertIn("0 of 0 documents loaded", dialog.status_label.text())
            connector = dialog.connector
            dialog.close()
            dialog.show()
            QTest.mouseClick(dialog.search_button, Qt.MouseButton.LeftButton)
            self._wait(dialog)
            self.assertIs(dialog.connector, connector)
            self.assertEqual(_SessionRenewalHandler.logins, 2)
            self.settings.sync()
            settings_bytes = (Path(self.temporary_directory.name) / "settings.ini").read_bytes()
            self.assertNotIn(b"renewed-session", settings_bytes)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
