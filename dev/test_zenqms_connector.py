import hashlib
import http.client
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import unittest
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch

from date_evidence import DateConfidence, DateStatus
from dms_connector import (
    Completeness, ConnectionConfig, Credentials, DmsError, DocumentIdentity,
    ErrorCode, SearchKind, SearchQuery, SessionState, ValueState,
)
from zenqms_connector import ZenQMSConnector
from mock_paths import URV_MOCKS


MOCK = URV_MOCKS / "mock-zqms"
FULL = "zq-alpha-full-9d21a4"
READ = "zq-alpha-read-4c78be"
EXPIRED = "zq-alpha-expired-0af3d1"


class ZenQMSIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = (MOCK / "server.py", MOCK / "seed.json")
        cls.before = tuple(hashlib.sha256(path.read_bytes()).digest() for path in cls.files)
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            cls.port = reservation.getsockname()[1]
        cls.process = subprocess.Popen(
            [sys.executable, "-B", "-u", str(MOCK / "server.py"), "--port", str(cls.port), "--slow", "50"],
            cwd=str(MOCK), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        cls.addClassCleanup(cls.stop_mock)
        ready = threading.Event()

        def drain_output():
            assert cls.process.stdout is not None
            for line in cls.process.stdout:
                if line.strip() == b"Mock ZenQMS is running.":
                    ready.set()

        cls.output_thread = threading.Thread(target=drain_output, daemon=True)
        cls.output_thread.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if cls.process.poll() is not None:
                raise RuntimeError("The test-owned ZenQMS mock exited before becoming ready.")
            if not ready.wait(0.05):
                continue
            connection = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=0.5)
            try:
                connection.request("GET", "/")
                response = connection.getresponse()
                response.read()
                if response.status == 200 and response.getheader("X-Mock-Server") == "zenqms":
                    if cls.process.poll() is not None:
                        raise RuntimeError("The test-owned ZenQMS mock exited during startup.")
                    return
            except OSError:
                pass
            finally:
                connection.close()
            time.sleep(0.05)
        raise RuntimeError("The test-owned ZenQMS mock did not become ready.")

    @classmethod
    def stop_mock(cls):
        if cls.process.poll() is None:
            cls.process.terminate()
            try:
                cls.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.process.kill()
                cls.process.wait(timeout=5)
        cls.output_thread.join(timeout=5)
        if cls.process.stdout is not None:
            cls.process.stdout.close()
        after = tuple(hashlib.sha256(path.read_bytes()).digest() for path in cls.files)
        if after != cls.before:
            raise AssertionError("Mock source or seed changed during the tests.")

    @classmethod
    def config(cls, *, read_timeout=3):
        return ConnectionConfig(
            "profile-1", "zenqms", "alphapharma", "http://127.0.0.1:{}".format(cls.port),
            connect_timeout=2, read_timeout=read_timeout, allow_mock_http=True,
        )

    def connector(self, token=FULL):
        connector = ZenQMSConnector(self.config())
        connector.authenticate(Credentials({"token": token}))
        self.addCleanup(connector.disconnect)
        return connector

    def identity(self, document_id, version_id=None):
        return DocumentIdentity("profile-1", "zenqms", "alphapharma", document_id, version_id)

    def test_authentication_validation_and_invalid_tokens(self):
        connector = self.connector()
        self.assertEqual(connector.session_state, SessionState.AUTHENTICATED)
        self.assertNotIn(FULL, repr(connector))
        for token, expected in (("bad-token", ErrorCode.AUTHENTICATION),
                                (EXPIRED, ErrorCode.SESSION_EXPIRED)):
            with self.subTest(expected=expected):
                with self.assertRaises(DmsError) as error:
                    connector.authenticate(Credentials({"token": token}))
                self.assertEqual(error.exception.code, expected)
                self.assertNotIn(token, str(error.exception))
        self.assertEqual(connector.session_state, SessionState.EXPIRED)
        with self.assertRaises(DmsError) as error:
            connector.search(SearchQuery())
        self.assertEqual(error.exception.code, ErrorCode.SESSION_EXPIRED)
        connector.disconnect()
        self.assertEqual(connector.session_state, SessionState.DISCONNECTED)

    def test_discovery_pagination_and_metadata_search(self):
        connector = self.connector()
        self.assertTrue(connector.capabilities.metadata_search)
        self.assertFalse(connector.capabilities.full_text_search)
        cursor = None
        records = []
        while True:
            page = connector.search(SearchQuery(page_size=6, cursor=cursor))
            records.extend(page.records)
            self.assertEqual((page.total, page.completeness), (25, Completeness.UNKNOWN))
            cursor = page.next_cursor
            if cursor is None:
                break
        self.assertEqual(len(records), 25)
        self.assertEqual(len({record.identity for record in records}), 25)
        matches = connector.search(SearchQuery(
            text="Document Control", filters={"category_id": "cat-sop", "status": "effective"}))
        self.assertEqual(len(matches.records), 1)
        self.assertEqual(matches.records[0].identity, self.identity("doc-sop-1001", "dv-sop-1001-4-0"))
        with self.assertRaises(DmsError) as error:
            connector.search(SearchQuery(kind=SearchKind.FULL_TEXT, text="anything"))
        self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
        with self.assertRaises(DmsError) as error:
            connector.search(SearchQuery(text='bad " quote'))
        self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
        first = connector.search(SearchQuery(page_size=1))
        with self.assertRaises(ValueError):
            connector.search(SearchQuery(text="different", page_size=1, cursor=first.next_cursor))

    def test_document_metadata_version_history_and_provenance(self):
        connector = self.connector()
        document = connector.resolve_key("SOP-1001")
        self.assertEqual(document, self.identity("doc-sop-1001"))
        versions = connector.list_versions(document)
        self.assertEqual({version.version_id for version in versions}, {
            "dv-sop-1001-2-0", "dv-sop-1001-3-0", "dv-sop-1001-4-0", "dv-sop-1001-4-1",
        })
        version = self.identity("doc-sop-1001", "dv-sop-1001-4-0")
        metadata = connector.get_metadata(version)
        self.assertEqual(metadata.identity, version)
        self.assertEqual(metadata.original["id"], version.version_id)
        self.assertEqual(metadata.original["status"], "effective")
        self.assertEqual(metadata.normalized["status"].source_field, "status")
        self.assertEqual(metadata.normalized["effective_at"].value, metadata.original["effective_at"])
        event_date = metadata.normalized["effective_at_date"]
        self.assertEqual(event_date.value, date(2026, 3, 2))
        self.assertEqual(event_date.state, ValueState.INFERRED)
        self.assertEqual((event_date.date_evidence.date_source, event_date.date_evidence.date_location),
                         ("ZenQMS", "effective_at"))
        self.assertEqual((event_date.date_evidence.date_confidence, event_date.date_evidence.date_status),
                         (DateConfidence.UNKNOWN, DateStatus.UNKNOWN))
        self.assertNotIn("submission_date", metadata.normalized)
        document_metadata = connector.get_metadata(document)
        self.assertEqual(document_metadata.identity, document)
        self.assertEqual(len(document_metadata.original["versions"]), 4)
        self.assertNotIn("effective_at", document_metadata.normalized)

    def test_exact_and_current_downloads_are_version_verified_and_bounded(self):
        connector = self.connector()
        old = self.identity("doc-sop-1001", "dv-sop-1001-2-0")
        effective = self.identity("doc-sop-1001", "dv-sop-1001-4-0")
        first, second = connector.download(old), connector.download(effective)
        self.assertEqual((first.identity, second.identity), (old, effective))
        self.assertTrue(first.version_verified and second.version_verified)
        self.assertTrue(first.content.startswith(b"%PDF-"))
        self.assertIn(b"Version: 2.0", first.content)
        self.assertIn(b"Version: 4.0", second.content)
        self.assertNotEqual(first.content, second.content)
        current = connector.download(self.identity("doc-sop-1001"))
        self.assertEqual(current.identity, effective)
        self.assertEqual(current.content, second.content)
        with self.assertRaises(DmsError) as error:
            connector.download(old, limit=64)
        self.assertEqual(error.exception.code, ErrorCode.LIMIT_EXCEEDED)
        self.assertNotIn(first.content, vars(connector).values())

    def test_permissions_visibility_and_missing_documents(self):
        connector = self.connector(READ)
        visible = connector.search(SearchQuery(page_size=100))
        self.assertEqual((visible.total, visible.completeness), (19, Completeness.UNKNOWN))
        with self.assertRaises(DmsError) as error:
            connector.resolve_key("CC-2026-0114")
        self.assertEqual((error.exception.code, error.exception.http_status),
                         (ErrorCode.PERMISSION_DENIED, 403))
        with self.assertRaises(DmsError) as error:
            connector.download(self.identity("doc-sop-1001", "dv-sop-1001-4-1"))
        self.assertEqual((error.exception.code, error.exception.http_status),
                         (ErrorCode.PERMISSION_DENIED, 403))
        with self.assertRaises(DmsError) as error:
            connector.resolve_key("MISSING")
        self.assertEqual(error.exception.code, ErrorCode.NOT_FOUND)
        with self.assertRaises(DmsError) as error:
            connector.get_metadata(self.identity("doc-sop-1001", "dv-val-2017-5-0"))
        self.assertEqual(error.exception.code, ErrorCode.NOT_FOUND)
        with self.assertRaises(DmsError) as error:
            connector.download(self.identity("doc-sop-1200"))
        self.assertEqual(error.exception.code, ErrorCode.NOT_FOUND)

    def test_invalid_api_response_and_wrong_or_truncated_version_are_rejected(self):
        connector = self.connector()
        with patch.object(connector, "_json_request", return_value={"pagination": {}, "data": []}):
            with self.assertRaises(DmsError) as error:
                connector.search(SearchQuery())
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        with patch.object(connector, "_json_request", return_value={
            "pagination": {"current_page": 1, "page_size": 10, "total_records": 10}, "data": [],
        }):
            with self.assertRaises(DmsError) as error:
                connector.search(SearchQuery())
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        identity = self.identity("doc-sop-1001", "dv-sop-1001-2-0")
        row = connector.get_metadata(identity).original

        class FakeResponse:
            def __init__(self, version, length, content):
                self.stream = io.BytesIO(content)
                self.headers = {"X-Mock-Server": "zenqms", "X-Mock-Document": "SOP-1001",
                                "X-Mock-Version": version, "Content-Type": "application/pdf",
                                "Content-Length": str(length)}

            def getheader(self, name, default=None):
                return self.headers.get(name, default)

            def read(self, size=-1):
                return self.stream.read(size)

        for version, length, content in (
            ("4.0", 5, b"%PDF-"), ("2.0", 10, b"%PDF-"), ("2.0", 5, b"wrong"),
        ):
            @contextmanager
            def response(*_args, **_kwargs):
                yield FakeResponse(version, length, content)

            with self.subTest(version=version, length=length, content=content):
                with patch.object(connector, "_document_rows", return_value=[row]), \
                     patch.object(connector, "_response", side_effect=response):
                    with self.assertRaises(DmsError) as error:
                        connector.download(identity)
                self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)

    def test_live_timeout_and_connection_failure(self):
        slow = ZenQMSConnector(self.config(read_timeout=0.001))
        with self.assertRaises(DmsError) as error:
            slow.authenticate(Credentials({"token": FULL}))
        self.assertEqual(error.exception.code, ErrorCode.TIMEOUT)
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            port = unused.getsockname()[1]
        config = ConnectionConfig("p", "zenqms", "r", "http://127.0.0.1:{}".format(port),
                                  connect_timeout=1, read_timeout=1, allow_mock_http=True)
        with self.assertRaises(DmsError) as error:
            ZenQMSConnector(config).authenticate(Credentials({"token": FULL}))
        self.assertIn(error.exception.code, (ErrorCode.NETWORK, ErrorCode.TIMEOUT))
        with patch("zenqms_connector.http.client.HTTPConnection.connect",
                   side_effect=ConnectionRefusedError()):
            with self.assertRaises(DmsError) as error:
                ZenQMSConnector(config).authenticate(Credentials({"token": FULL}))
        self.assertEqual(error.exception.code, ErrorCode.NETWORK)

    def test_connector_never_follows_redirects(self):
        connector = ZenQMSConnector(self.config())

        class Redirect:
            status = 302

            def close(self):
                pass

        class FakeConnection:
            def __init__(self, *_args, **_kwargs):
                self.sock = self

            def connect(self):
                pass

            def settimeout(self, _timeout):
                pass

            def request(self, *_args, **_kwargs):
                pass

            def getresponse(self):
                return Redirect()

            def close(self):
                pass

        with patch("zenqms_connector.http.client.HTTPConnection", FakeConnection):
            with self.assertRaises(DmsError) as error:
                connector.authenticate(Credentials({"token": FULL}))
        self.assertEqual((error.exception.code, error.exception.http_status),
                         (ErrorCode.INVALID_RESPONSE, 302))
        self.assertNotIn(FULL, str(error.exception))

    def test_z_mock_audit_shows_only_read_operations(self):
        self.connector()
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            connection.request("GET", "/mock/audit?limit=200", headers={"Authorization": "Bearer " + FULL})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            entries = json.loads(response.read())["data"]
        finally:
            connection.close()
        self.assertTrue(entries)
        for entry in entries:
            self.assertTrue(entry["method"] == "GET" or
                            (entry["method"] == "POST" and entry["path"] == "/v2/documents/versions/search"))


if __name__ == "__main__":
    unittest.main()
