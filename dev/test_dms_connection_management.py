import base64
import json
import os
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from dms_connection_management import (
    DmsConnectionEditor, DmsConnectionManager, DmsConnectionStore, SavedDmsConnection, new_dms_profile,
)
from dms_connector import DmsError, ErrorCode, SearchQuery
from dms_integration_ui import DmsBrowserDialog, _independently_approved_connector, _user_managed_policy, load_approved_profiles
from dms_sessions import DmsSessions
from universal_dms_connector import EndpointApproval, ProfileError, SecurityPolicy, _profile_route_set, profile_digest, validate_profile


class DmsConnectionManagementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "settings.ini"
        self.settings = QSettings(str(self.path), QSettings.Format.IniFormat)
        self.builtins = load_approved_profiles()
        self.store = DmsConnectionStore(self.settings, set(self.builtins))
        self.parent = QWidget()
        self.addCleanup(self.parent.close)

    def test_store_validation_roundtrip_and_secret_rejection(self):
        profile = validate_profile(new_dms_profile())
        connection = SavedDmsConnection("My DMS", profile)
        self.store.save([connection], secrets=("never-save-this-credential",))
        restored = DmsConnectionStore(QSettings(str(self.path), QSettings.Format.IniFormat), set(self.builtins))
        self.assertEqual(restored.get(), [connection])
        identifier = profile["profile_id"]
        renamed = SavedDmsConnection("Renamed", profile)
        self.store.save([renamed], secrets=())
        self.assertEqual(restored.get()[0].profile["profile_id"], identifier)
        with self.assertRaisesRegex(ValueError, "credentials"):
            self.store.save([SavedDmsConnection("never-save-this-credential", profile)],
                            secrets=("never-save-this-credential",))
        self.assertNotIn(b"never-save-this-credential", self.path.read_bytes())
        with self.assertRaisesRegex(ValueError, "already"):
            self.store.save([connection, connection], secrets=())
        invalid = new_dms_profile()
        invalid["authentication"]["mode"] = "oauth2"
        with self.assertRaises(ProfileError):
            self.store.save([SavedDmsConnection("Unsupported", invalid)], secrets=())
        unsafe = new_dms_profile()
        unsafe["operations"]["metadata"]["document"]["request"]["method"] = "DELETE"
        with self.assertRaises(ProfileError):
            self.store.save([SavedDmsConnection("Unsafe", unsafe)], secrets=())
        invalid_url = new_dms_profile()
        invalid_url["connection"]["base_url"] = "https://dms.example:invalid"
        with self.assertRaises(ValueError):
            self.store.save([SavedDmsConnection("Invalid port", invalid_url)], secrets=())
        invalid_url["connection"]["base_url"] = "http://192.168.1.1"
        with self.assertRaises(ValueError):
            self.store.save([SavedDmsConnection("Unapproved HTTP", invalid_url)], secrets=())
        self.assertEqual(self.store.get(), [renamed])
        self.settings.setValue("dms_connections/profiles", '[{"name":"first","name":"second","profile":{}}]')
        with self.assertRaisesRegex(ValueError, "Invalid saved"):
            self.store.get()

    def test_editor_validates_auth_endpoints_mappings_and_references(self):
        connection = SavedDmsConnection("Example", new_dms_profile())
        editor = DmsConnectionEditor(connection, self.parent)
        editor.url.setText("https://dms.example.test/api")
        editor.repository.setText("tenant")
        editor.search_path.setText("/records")
        editor.items_pointer.setText("/data")
        editor.mappings["file_format"].setText("/mimeType")
        editor.mappings["created_at"].setText("/createdAt")
        editor.page_mode.setCurrentIndex(editor.page_mode.findData("offset"))
        editor.page_parameter.setText("offset")
        editor.size_parameter.setText("limit")
        editor.history_enabled.setChecked(True)
        editor.identity_header.setText("X-Record-Id")
        editor.identity_pointer.setText("/recordId")
        editor.auth.setCurrentIndex(editor.auth.findData("username_password_session"))
        editor.login_path.setText("/login")
        editor.token_pointer.setText("/session")
        editor._validate_and_accept()
        result = editor.result_connection
        self.assertIsNotNone(result)
        profile = result.profile
        self.assertEqual(profile["authentication"]["login"]["body"]["password"], {"$ref": "credential.password"})
        self.assertEqual(profile["metadata"]["fields"]["created_at"]["date_role"], "creation_date")
        self.assertEqual(profile["metadata"]["fields"]["file_format"]["from"], "/mimeType")
        self.assertEqual(profile["operations"]["search"]["request"]["path"], "/records")
        self.assertEqual(profile["operations"]["search"]["pagination"]["mode"], "offset")
        self.assertEqual(profile["operations"]["search"]["request"]["query"]["offset"],
                         {"$ref": "page.offset"})
        self.assertTrue(profile["capabilities"]["version_history"])
        self.assertEqual(profile["operations"]["download"]["document"]["identity_checks"][0]["source"]["header"],
                         "X-Record-Id")
        self.assertEqual(profile["profile_id"], connection.profile["profile_id"])
        locked = DmsConnectionEditor(result, self.parent, referenced=True)
        self.assertFalse(locked.source.isEnabled())
        self.assertFalse(locked.repository.isEnabled())
        locked.url.setText("ftp://dms.example.test")
        with patch("dms_connection_management.QMessageBox.warning") as warning:
            locked._validate_and_accept()
            warning.assert_called_once()
        self.assertIsNone(locked.result_connection)

    def test_user_managed_confirmation_validation_and_enterprise_isolation(self):
        profile = new_dms_profile()
        profile["connection"]["base_url"] = "https://dms.example.test/api"
        self.store.save([SavedDmsConnection("Example", profile)], secrets=())
        dialog = DmsBrowserDialog(self.parent, profiles={}, settings=self.settings)
        self.addCleanup(dialog.close)
        self.assertIn("User-managed", dialog.status_label.text())
        self.assertTrue(dialog.connect_button.isEnabled())
        credentials = {"dms.api_key": "temporary-test-key"}
        with self.assertRaises(ProfileError):
            dialog._create_connector(profile, credentials)
        with patch("dms_integration_ui.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.No) as confirm:
            self.assertFalse(dialog._confirm_user_managed(profile))
            self.assertIn("https://dms.example.test/api", confirm.call_args.args[2])
            self.assertIn("api key", confirm.call_args.args[2])
        with patch("dms_integration_ui.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.Yes) as confirm:
            self.assertTrue(dialog._confirm_user_managed(profile))
            connector, provider = dialog._create_connector(profile, credentials)
            connector.disconnect()
            provider.close()
            self.assertTrue(dialog._confirm_user_managed(profile))
            self.assertEqual(confirm.call_count, 1)
            changed = json.loads(json.dumps(profile))
            changed["connection"]["base_url"] = "https://other.example.test/api"
            with self.assertRaises(ProfileError):
                dialog._create_connector(changed, credentials)
            self.assertTrue(dialog._confirm_user_managed(changed))
            self.assertEqual(confirm.call_count, 2)
            duplicate = json.loads(json.dumps(profile))
            duplicate["profile_id"] = "user-distinct"
            self.assertTrue(dialog._confirm_user_managed(duplicate))
            self.assertEqual(confirm.call_count, 3)
            self.store.save([SavedDmsConnection("Example", changed)], secrets=())
            with patch("dms_integration_ui.DmsConnectionManager") as manager:
                manager.return_value.changed = True
                dialog._manage_connections()
            self.assertNotIn(profile["profile_id"], dialog._user_confirmations)
            self.store.save([SavedDmsConnection("Example", profile)], secrets=())
            with patch("dms_integration_ui.DmsConnectionManager") as manager:
                manager.return_value.changed = True
                dialog._manage_connections()
            self.assertTrue(dialog._confirm_user_managed(profile))
            self.assertEqual(confirm.call_count, 4)
        for method in ("PUT", "PATCH", "DELETE"):
            invalid = json.loads(json.dumps(profile))
            invalid["operations"]["search"]["request"]["method"] = method
            with self.subTest(method=method), self.assertRaises(ProfileError):
                _user_managed_policy(invalid)
        for role in ("create", "update", "delete", "upload"):
            invalid = json.loads(json.dumps(profile))
            invalid["operations"]["search"]["request"]["role"] = role
            with self.subTest(role=role), self.assertRaises(ProfileError):
                _user_managed_policy(invalid)
        invalid = json.loads(json.dumps(profile))
        invalid["connection"]["base_url"] = "http://127.0.0.1:8000"
        with self.assertRaises(ValueError):
            _user_managed_policy(invalid)
        invalid = json.loads(json.dumps(profile))
        invalid["authentication"]["send_as"]["name"] = "X-Unapproved-Credential"
        with self.assertRaises(ProfileError):
            _user_managed_policy(invalid)
        connector, provider = dialog._create_connector(profile, credentials)
        dialog.sessions.add(str(profile["profile_id"]), connector, provider, policy_context=None)
        managed_policy = _user_managed_policy(profile)
        approved_enterprise = DmsBrowserDialog(
            self.parent, profiles={}, settings=self.settings, sessions=dialog.sessions,
            custom_security_policy=managed_policy,
        )
        self.addCleanup(approved_enterprise.close)
        self.assertIsNone(dialog.sessions.get(profile["profile_id"]))
        self.assertTrue(approved_enterprise.connect_button.isEnabled())
        self.assertEqual(provider._credentials, {})
        connector, provider = approved_enterprise._create_connector(profile, credentials)
        dialog.sessions.add(str(profile["profile_id"]), connector, provider, policy_context=managed_policy)
        managed_policy.limits = replace(managed_policy.limits, response_bytes=1024)
        approved_enterprise._load_saved_connections()
        self.assertIsNone(dialog.sessions.get(profile["profile_id"]))
        self.assertEqual(provider._credentials, {})
        approval = EndpointApproval(
            profile_id=profile["profile_id"], origin="https://dms.example.test",
            profile_sha256=profile_digest(profile), operations=frozenset(),
            allow_credentials=True,
        )
        enterprise = DmsBrowserDialog(self.parent, profiles={}, settings=self.settings,
                                      custom_security_policy=SecurityPolicy([approval]))
        self.addCleanup(enterprise.close)
        self.assertFalse(enterprise.connect_button.isEnabled())
        with self.assertRaises(ProfileError):
            enterprise._create_connector(profile, credentials)

    def test_new_user_connection_is_not_configured_until_destination_is_set(self):
        self.store.save([SavedDmsConnection("New", new_dms_profile())], secrets=())
        dialog = DmsBrowserDialog(self.parent, profiles={}, settings=self.settings)
        self.addCleanup(dialog.close)
        self.assertIn("Not configured", dialog.status_label.text())
        self.assertFalse(dialog.test_connection_button.isEnabled())
        self.assertFalse(dialog.connect_button.isEnabled())

    def test_user_managed_policy_rejects_private_dns_and_mixed_answers(self):
        profile = new_dms_profile()
        profile["connection"]["base_url"] = "https://dms.example.test"
        policy = _user_managed_policy(profile)
        approval = policy.authorize_profile(profile)
        for addresses in (["127.0.0.1"], ["8.8.8.8", "192.168.1.1"]):
            records = [(2, 1, 6, "", (address, 443)) for address in addresses]
            with self.subTest(addresses=addresses), patch("socket.getaddrinfo", return_value=records):
                with self.assertRaises(DmsError) as error:
                    policy.resolve_address(profile, approval)
                self.assertEqual(error.exception.code, ErrorCode.PERMISSION_DENIED)

    @unittest.skipUnless(os.name == "nt", "Windows certificate fixture requires .NET")
    def test_user_managed_real_tls_checks_hostname_before_sending_credentials(self):
        script = r"""
$ErrorActionPreference = 'Stop'
$rsa = [System.Security.Cryptography.RSA]::Create(2048)
try {
    $request = New-Object System.Security.Cryptography.X509Certificates.CertificateRequest(
        'CN=dms.example.test', $rsa, [System.Security.Cryptography.HashAlgorithmName]::SHA256,
        [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
    $san = New-Object System.Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder
    $san.AddDnsName('dms.example.test')
    $request.CertificateExtensions.Add($san.Build())
    $cert = $request.CreateSelfSigned([DateTimeOffset]::UtcNow.AddDays(-1), [DateTimeOffset]::UtcNow.AddDays(1))
    $p = $rsa.ExportParameters($true)
    @{
        certificate = [Convert]::ToBase64String($cert.RawData)
        parts = @($p.Modulus, $p.Exponent, $p.D, $p.P, $p.Q, $p.DP, $p.DQ, $p.InverseQ |
            ForEach-Object { [Convert]::ToBase64String($_) })
    } | ConvertTo-Json -Compress
    $cert.Dispose()
} finally { $rsa.Dispose() }
"""
        executable = str(Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")
        generated = subprocess.run([executable, "-NoProfile", "-NonInteractive", "-Command", script],
                                   check=True, capture_output=True, text=True, timeout=30)
        material = json.loads(generated.stdout)

        def encoded(tag, value):
            length = len(value)
            size = bytes([length]) if length < 128 else (
                bytes([0x80 | ((length.bit_length() + 7) // 8)])
                + length.to_bytes((length.bit_length() + 7) // 8, "big")
            )
            return bytes([tag]) + size + value

        def integer(value):
            value = value.lstrip(b"\0") or b"\0"
            return encoded(2, (b"\0" if value[0] & 0x80 else b"") + value)

        key_der = encoded(0x30, integer(b"\0") + b"".join(
            integer(base64.b64decode(value)) for value in material["parts"]
        ))
        certificate = Path(self.temporary.name) / "fixture-cert.pem"
        private_key = Path(self.temporary.name) / "fixture-key.pem"
        certificate.write_text(ssl.DER_cert_to_PEM_cert(base64.b64decode(material["certificate"])), encoding="ascii")
        key_text = base64.encodebytes(key_der).decode("ascii")
        private_key.write_text("-----BEGIN RSA PRIVATE KEY-----\n" + key_text + "-----END RSA PRIVATE KEY-----\n",
                               encoding="ascii")
        seen = []
        paths = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_GET(self):
                seen.append(self.headers.get("X-API-Key"))
                paths.append(self.path)
                if self.path.startswith("/redirect"):
                    self.send_response(302)
                    self.send_header("Location", "https://other.example.test/steal")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                payload = b'{"items":[],"total":0}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(str(certificate), str(private_key))
        server.socket = server_context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            profile = new_dms_profile()
            profile["connection"]["base_url"] = "https://dms.example.test:" + str(server.server_port)
            self.store.save([SavedDmsConnection("TLS", profile)], secrets=())
            dialog = DmsBrowserDialog(self.parent, profiles={}, settings=self.settings)
            self.addCleanup(dialog.close)
            with patch("dms_integration_ui.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
                 patch.object(SecurityPolicy, "resolve_address", return_value="127.0.0.1"), \
                 patch.dict(os.environ, {"SSL_CERT_FILE": str(certificate)}):
                self.assertTrue(dialog._confirm_user_managed(profile))
                connector, provider = dialog._create_connector(profile, {"dms.api_key": "temporary-test-key"})
                try:
                    connector.connect()
                    self.assertEqual(len(connector.search(SearchQuery()).records), 0)
                finally:
                    connector.disconnect()
                    provider.close()
                self.assertEqual(seen, ["temporary-test-key"])
                redirect = json.loads(json.dumps(profile))
                redirect["operations"]["search"]["request"]["path"] = "/redirect"
                self.assertTrue(dialog._confirm_user_managed(redirect))
                connector, provider = dialog._create_connector(redirect, {"dms.api_key": "temporary-test-key"})
                try:
                    connector.connect()
                    with self.assertRaises(DmsError):
                        connector.search(SearchQuery())
                finally:
                    connector.disconnect()
                    provider.close()
                self.assertEqual(len(seen), 2)
                self.assertTrue(paths[-1].startswith("/redirect"))
                with patch.dict(os.environ, {"SSL_CERT_FILE": str(private_key)}):
                    self.assertTrue(dialog._confirm_user_managed(profile))
                    connector, provider = dialog._create_connector(profile, {"dms.api_key": "temporary-test-key"})
                    try:
                        connector.connect()
                        with self.assertRaises(DmsError):
                            connector.search(SearchQuery())
                    finally:
                        connector.disconnect()
                        provider.close()
                self.assertEqual(seen, ["temporary-test-key", "temporary-test-key"])
                wrong_host = json.loads(json.dumps(profile))
                wrong_host["connection"]["base_url"] = "https://other.example.test:" + str(server.server_port)
                self.assertTrue(dialog._confirm_user_managed(wrong_host))
                connector, provider = dialog._create_connector(wrong_host, {"dms.api_key": "temporary-test-key"})
                try:
                    connector.connect()
                    with self.assertRaises(DmsError):
                        connector.search(SearchQuery())
                finally:
                    connector.disconnect()
                    provider.close()
                self.assertEqual(seen, ["temporary-test-key", "temporary-test-key"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_manager_create_duplicate_edit_and_delete_with_references(self):
        labels = {identifier: identifier for identifier in self.builtins}
        manager = DmsConnectionManager(self.parent, self.store, self.builtins, labels, DmsSessions(), (), set())
        self.addCleanup(manager.close)

        def finish_editor(name):
            editor = QApplication.activeModalWidget()
            editor.name.setText(name)
            editor._validate_and_accept()

        QTimer.singleShot(0, lambda: finish_editor("First"))
        manager._new()
        self.assertEqual([item.name for item in self.store.get()], ["First"])
        first_id = self.store.get()[0].profile["profile_id"]
        manager.list.setCurrentRow(len(self.builtins))
        QTimer.singleShot(0, lambda: finish_editor("Renamed"))
        manager._edit()
        self.assertEqual(self.store.get()[0].name, "Renamed")
        self.assertEqual(self.store.get()[0].profile["profile_id"], first_id)
        manager.list.setCurrentRow(0)
        with patch("dms_connection_management.QMessageBox.information") as info:
            manager._delete()
            info.assert_called_once()
        QTimer.singleShot(0, lambda: finish_editor("Mock copy"))
        manager._duplicate()
        self.assertEqual(len(self.store.get()), 2)
        self.assertTrue(self.store.get()[1].profile["profile_id"].startswith("user-"))
        self.settings.setValue("dms_sources/abc/sources", json.dumps([{"profile_id": first_id}]))
        manager.list.setCurrentRow(len(self.builtins))
        with patch("dms_connection_management.QMessageBox.question",
                   return_value=QMessageBox.StandardButton.No) as confirm:
            manager._delete()
            self.assertIn("Products reference", confirm.call_args.args[2])
        self.assertEqual(len(self.store.get()), 2)
        with patch("dms_connection_management.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            manager._delete()
        self.assertEqual(len(self.store.get()), 1)
        self.assertTrue(self.store.referenced(first_id))

    def test_generic_editor_profile_connects_with_independent_policy(self):
        body = b"%PDF-1.4\nsynthetic test document\n"
        malformed = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_GET(self):
                if self.headers.get("X-API-Key") != "transient-test-key":
                    self.send_response(401)
                    self.end_headers()
                    return
                parsed = urlsplit(self.path)
                if parsed.path == "/documents":
                    if malformed.is_set():
                        payload = b'{"items":"not-an-array","total":2}'
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(payload)))
                        self.end_headers()
                        self.wfile.write(payload)
                        return
                    offset = int(parse_qs(parsed.query).get("offset", ["0"])[0])
                    payload = json.dumps({"items": [{"id": str(offset + 1), "title": "Record"}], "total": 2}).encode()
                    content_type = "application/json"
                elif parsed.path == "/documents/1":
                    payload = b'{"id":"1","title":"Record"}'
                    content_type = "application/json"
                elif parsed.path == "/documents/1/content":
                    payload = body
                    content_type = "application/pdf"
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(payload)))
                if parsed.path.endswith("/content"):
                    self.send_header("X-Document-Id", "1")
                self.end_headers()
                self.wfile.write(payload)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            editor = DmsConnectionEditor(SavedDmsConnection("Generic", new_dms_profile()), self.parent)
            origin = "http://127.0.0.1:" + str(server.server_port)
            editor.url.setText(origin)
            editor.page_mode.setCurrentIndex(editor.page_mode.findData("offset"))
            editor.page_parameter.setText("offset")
            editor.size_parameter.setText("limit")
            editor._validate_and_accept()
            connection = editor.result_connection
            self.assertIsNotNone(connection)
            profile = connection.profile
            self.store.save([connection], secrets=("transient-test-key",))
            self.assertNotIn(b"transient-test-key", self.path.read_bytes())
            approval = EndpointApproval(
                profile_id=profile["profile_id"], origin=origin, profile_sha256=profile_digest(profile),
                operations=_profile_route_set(profile), allow_mock_http=True, allow_credentials=True,
                allowed_headers=frozenset({"accept", "content-type", "x-api-key"}),
            )
            with self.assertRaises(ProfileError):
                _independently_approved_connector(
                    profile, {"dms.api_key": "transient-test-key"},
                    SecurityPolicy([replace(approval, operations=frozenset())]))
            connector, provider = _independently_approved_connector(
                profile, {"dms.api_key": "transient-test-key"}, SecurityPolicy([approval]))
            try:
                connector.connect()
                DmsBrowserDialog._verify_custom_connection(connector, profile)
                first = connector.search(SearchQuery(page_size=1))
                second = connector.search(SearchQuery(page_size=1, cursor=first.next_cursor))
                self.assertEqual((first.records[0].identity.document_id, second.records[0].identity.document_id),
                                 ("1", "2"))
                metadata = connector.get_metadata(first.records[0].identity)
                self.assertEqual(metadata.identity.document_id, "1")
                self.assertEqual(connector.download(first.records[0].identity).content, body)
                malformed.set()
                with self.assertRaises(DmsError):
                    connector.search(SearchQuery(page_size=1))
                malformed.clear()
            finally:
                connector.disconnect()
                provider.close()
            connector, provider = _independently_approved_connector(
                profile, {"dms.api_key": "invalid"}, SecurityPolicy([approval]))
            try:
                connector.connect()
                with self.assertRaises(DmsError):
                    DmsBrowserDialog._verify_custom_connection(connector, profile)
            finally:
                connector.disconnect()
                provider.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
