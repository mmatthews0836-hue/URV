import hashlib
import http.client
import io
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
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
from mastercontrol_connector import MasterControlConnector
from mock_paths import URV_MOCKS


MOCK = URV_MOCKS / "mock-mc"
FULL = "mc-alpha-full-7f3a91"
READ = "mc-alpha-readonly-2b90cd"
REVOKED = "mc-alpha-revoked-11c0ee"


class MasterControlIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = (MOCK / "server.py", MOCK / "seed.json")
        cls.before = tuple(hashlib.sha256(path.read_bytes()).digest() for path in cls.files)
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            cls.port = reservation.getsockname()[1]
        cls.process = subprocess.Popen(
            [sys.executable, "-B", "-u", str(MOCK / "server.py"), "--port", str(cls.port), "--slow", "50",
             "--storage", cls.storage.name],
            cwd=str(MOCK), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        cls.addClassCleanup(cls.stop_mock)
        ready = threading.Event()
        cls.requests = []

        def drain_output():
            assert cls.process.stdout is not None
            for line in cls.process.stdout:
                if line.strip() == b"Mock MasterControl is running.":
                    ready.set()
                match = re.match(rb"^\d\d:\d\d:\d\d\s+(GET|POST|DELETE)\s+\d+\s+[\d.]+\s+ms\s+(\S+)", line)
                if match:
                    cls.requests.append((match.group(1).decode("ascii"), match.group(2).decode("utf-8")))

        cls.output_thread = threading.Thread(target=drain_output, daemon=True)
        cls.output_thread.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if cls.process.poll() is not None:
                raise RuntimeError("The test-owned MasterControl mock exited before becoming ready.")
            if not ready.wait(0.05):
                continue
            connection = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=0.5)
            try:
                connection.request("GET", "/")
                response = connection.getresponse()
                response.read()
                if response.status == 200 and response.getheader("X-Mock-Server") == "mastercontrol":
                    if cls.process.poll() is not None:
                        raise RuntimeError("The test-owned MasterControl mock exited during startup.")
                    return
            except OSError:
                pass
            finally:
                connection.close()
            time.sleep(0.05)
        raise RuntimeError("The test-owned MasterControl mock did not become ready.")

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
        if not cls.requests or any(
            method != "GET" and not (method == "POST" and path == "/alphapharma/restapi/v1/document/search")
            for method, path in cls.requests
        ):
            raise AssertionError("A non-read request was sent to the MasterControl mock.")
        if any("?" in path for _, path in cls.requests):
            raise AssertionError("Search criteria appeared in a request URL.")

    @classmethod
    def config(cls, *, read_timeout=3, tenant="alphapharma", port=None):
        return ConnectionConfig(
            "profile-1", "mastercontrol", "repository-1",
            "http://127.0.0.1:{}/{}/restapi/v1".format(port or cls.port, tenant),
            connect_timeout=2, read_timeout=read_timeout, allow_mock_http=True,
        )

    def connector(self, key=FULL):
        connector = MasterControlConnector(self.config())
        connector.authenticate(Credentials({"api_key": key}))
        self.addCleanup(connector.disconnect)
        return connector

    def identity(self, document_id, revision=None):
        return DocumentIdentity("profile-1", "mastercontrol", "repository-1", document_id, revision)

    def test_authentication_and_session_reset(self):
        connector = self.connector()
        self.assertEqual(connector.session_state, SessionState.AUTHENTICATED)
        self.assertNotIn(FULL, repr(connector))
        for key in ("invalid-key", REVOKED):
            with self.subTest(key=key):
                with self.assertRaises(DmsError) as error:
                    connector.authenticate(Credentials({"api_key": key}))
                self.assertEqual((error.exception.code, error.exception.http_status),
                                 (ErrorCode.AUTHENTICATION, 401))
                self.assertNotIn(key, str(error.exception))
                self.assertEqual(connector.session_state, SessionState.DISCONNECTED)
        with self.assertRaises(DmsError) as error:
            connector.search(SearchQuery())
        self.assertEqual(error.exception.code, ErrorCode.AUTHENTICATION)
        with self.assertRaises(DmsError) as error:
            MasterControlConnector(self.config(tenant="wrong")).authenticate(Credentials({"api_key": FULL}))
        self.assertEqual(error.exception.code, ErrorCode.NOT_FOUND)

    def test_discovery_search_and_query_bound_pagination(self):
        connector = self.connector()
        self.assertTrue(connector.capabilities.metadata_search)
        self.assertFalse(connector.capabilities.full_text_search)
        self.assertEqual(connector.capabilities.search_filters, frozenset({"status", "type", "department"}))
        records, cursor = [], None
        while True:
            page = connector.search(SearchQuery(page_size=4, cursor=cursor))
            self.assertEqual((page.total, page.completeness), (14, Completeness.UNKNOWN))
            records.extend(page.records)
            cursor = page.next_cursor
            if cursor is None:
                break
        self.assertEqual(len(records), 14)
        self.assertEqual(len({record.identity for record in records}), 14)
        self.assertTrue(all(record.identity.version_id is None for record in records))
        matches = connector.search(SearchQuery(
            text="Document Control", filters={"status": "Released", "type": "SOP",
                                               "department": "Quality Assurance"}))
        self.assertEqual([row.identity for row in matches.records], [self.identity("1001")])
        first = connector.search(SearchQuery(page_size=1))
        with self.assertRaises(ValueError):
            connector.search(SearchQuery(text="different", page_size=1, cursor=first.next_cursor))
        for query in (SearchQuery(kind=SearchKind.FULL_TEXT, text="anything"),
                      SearchQuery(filters={"unknown": "value"})):
            with self.assertRaises(DmsError) as error:
                connector.search(query)
            self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
        with self.assertRaises(ValueError):
            connector.search(SearchQuery(filters={"status": ""}))

    def test_infocard_revision_identity_metadata_and_provenance(self):
        connector = self.connector()
        document = self.identity("1001")
        card = connector.get_metadata(document)
        self.assertEqual(card.identity, document)
        self.assertEqual((card.original["infocardId"], card.original["documentNumber"]), (1001, "SOP-QA-0042"))
        self.assertEqual(card.normalized["document_number"].source_field, "documentNumber")
        self.assertEqual(card.normalized["status"].value, "Released")
        value = card.normalized["versionDate"]
        self.assertEqual((value.value, value.state, value.source_field),
                         (date(2026, 4, 12), ValueState.SOURCE, "versionDate"))
        self.assertEqual((value.date_evidence.date_source, value.date_evidence.date_location),
                         ("MasterControl", "versionDate"))
        self.assertEqual((value.date_evidence.date_confidence, value.date_evidence.date_status),
                         (DateConfidence.UNKNOWN, DateStatus.UNKNOWN))
        self.assertNotIn("submission_date", card.normalized)
        self.assertEqual(card.normalized["expiryDate"].state, ValueState.MISSING)
        versions = connector.list_versions(document)
        self.assertEqual([v.version_id for v in versions], ["1.0", "2.0", "3.0"])
        historical = connector.get_metadata(versions[1])
        self.assertEqual(historical.identity, self.identity("1001", "2.0"))
        self.assertEqual((historical.original["revision"], historical.original["status"]), ("2.0", "Obsolete"))
        self.assertEqual(historical.normalized["versionDate"].value, date(2024, 7, 2))
        with self.assertRaises(ValueError):
            connector.get_metadata(self.identity("SOP-QA-0042"))
        with self.assertRaises(DmsError) as error:
            connector.get_metadata(self.identity("1001", "current"))
        self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)

    def test_current_file_and_historical_revision_limit(self):
        connector = self.connector()
        document = self.identity("1001")
        self.assertTrue(connector.capabilities.version_history)
        self.assertTrue(connector.capabilities.document_download)
        self.assertFalse(connector.capabilities.exact_version_retrieval)
        for revision in connector.list_versions(document):
            with self.assertRaises(DmsError) as error:
                connector.download(revision)
            self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
        result = connector.download(document)
        self.assertEqual(result.identity, document)
        self.assertFalse(result.version_verified)
        self.assertTrue(result.content.startswith(b"%PDF-"))
        self.assertIn(b"Document number: SOP-QA-0042", result.content)
        self.assertIn(b"Revision: 3.0", result.content)
        self.assertNotIn(result.content, vars(connector).values())
        with self.assertRaises(DmsError) as error:
            connector.download(document, limit=64)
        self.assertEqual(error.exception.code, ErrorCode.LIMIT_EXCEEDED)
        review = connector.download(self.identity("1004"))
        self.assertIn(b"Revision: 1.0", review.content)
        self.assertIn(b"Status: In Review", review.content)
        self.assertFalse(review.version_verified)

    def test_permissions_lock_and_missing_records(self):
        readonly = self.connector(READ)
        self.assertEqual(readonly.get_metadata(self.identity("1007")).identity, self.identity("1007"))
        for document in ("1001", "1007"):
            with self.subTest(document=document):
                with self.assertRaises(DmsError) as error:
                    readonly.download(self.identity(document))
                self.assertEqual((error.exception.code, error.exception.http_status),
                                 (ErrorCode.PERMISSION_DENIED, 403))
        full = self.connector()
        with self.assertRaises(DmsError) as error:
            full.download(self.identity("1013"))
        self.assertEqual((error.exception.code, error.exception.http_status), (ErrorCode.LOCKED, 409))
        for identity in (self.identity("99999"), self.identity("1001", "9.9")):
            with self.subTest(identity=identity):
                with self.assertRaises(DmsError) as error:
                    full.get_metadata(identity)
                self.assertEqual((error.exception.code, error.exception.http_status), (ErrorCode.NOT_FOUND, 404))

    def test_malformed_paging_identity_and_download_rejected(self):
        connector = self.connector()
        bad_page = {"total": 10, "page": 0, "size": 25, "items": []}
        with patch.object(connector, "_json_request", return_value=bad_page):
            with self.assertRaises(DmsError) as error:
                connector.search(SearchQuery())
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        real = connector.get_metadata(self.identity("1001"))
        wrong_card = dict(real.original, infocardId=1002)
        with patch.object(connector, "_json_request", return_value=wrong_card):
            with self.assertRaises(DmsError) as error:
                connector.get_metadata(self.identity("1001"))
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        with patch.object(connector, "_json_request", return_value=real.original):
            with self.assertRaises(DmsError) as error:
                connector.get_metadata(self.identity("1001", "2.0"))
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        with patch.object(connector, "_json_request", return_value={"infocardId": 1002,
                          "documentNumber": "SOP-QA-0042", "current": "3.0", "revisions": []}):
            with self.assertRaises(DmsError) as error:
                connector.list_versions(self.identity("1001"))
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)

        class FakeResponse:
            def __init__(self, number, length, content, server):
                self.stream = io.BytesIO(content)
                self.headers = {"X-Mock-Server": server, "X-Mock-Document": number,
                                "Content-Type": "application/pdf", "Content-Length": str(length)}

            def getheader(self, name, default=None):
                return self.headers.get(name, default)

            def read(self, size=-1):
                return self.stream.read(size)

        for number, length, content, server, expected in (
            ("wrong", 5, b"%PDF-", "mastercontrol", ErrorCode.INVALID_RESPONSE),
            ("SOP-QA-0042", 10, b"%PDF-", "mastercontrol", ErrorCode.INVALID_RESPONSE),
            ("SOP-QA-0042", 5, b"wrong", "mastercontrol", ErrorCode.INVALID_RESPONSE),
            ("SOP-QA-0042", 5, b"%PDF-", None, ErrorCode.UNSUPPORTED),
            ("SOP-QA-0042", "9" * 5000, b"%PDF-", "mastercontrol", ErrorCode.INVALID_RESPONSE),
        ):
            @contextmanager
            def response(*_args, **_kwargs):
                yield FakeResponse(number, length, content, server)

            with self.subTest(expected=expected, number=number, length=length, content=content):
                with patch.object(connector, "_get_metadata", return_value=real), \
                     patch.object(connector, "_response", side_effect=response):
                    with self.assertRaises(DmsError) as error:
                        connector.download(self.identity("1001"))
                self.assertEqual(error.exception.code, expected)

    def test_live_timeout_network_failure_and_no_redirects(self):
        slow = MasterControlConnector(self.config(read_timeout=0.001))
        with self.assertRaises(DmsError) as error:
            slow.authenticate(Credentials({"api_key": FULL}))
        self.assertEqual(error.exception.code, ErrorCode.TIMEOUT)
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            port = unused.getsockname()[1]
        unreachable = MasterControlConnector(self.config(port=port, read_timeout=1))
        with self.assertRaises(DmsError) as error:
            unreachable.authenticate(Credentials({"api_key": FULL}))
        self.assertIn(error.exception.code, (ErrorCode.NETWORK, ErrorCode.TIMEOUT))
        with patch("mastercontrol_connector.http.client.HTTPConnection.connect",
                   side_effect=ConnectionRefusedError("private")):
            with self.assertRaises(DmsError) as error:
                unreachable.authenticate(Credentials({"api_key": FULL}))
            self.assertEqual(error.exception.code, ErrorCode.NETWORK)
            self.assertNotIn("private", str(error.exception))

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

        with patch("mastercontrol_connector.http.client.HTTPConnection", FakeConnection):
            with self.assertRaises(DmsError) as error:
                unreachable.authenticate(Credentials({"api_key": FULL}))
        self.assertEqual((error.exception.code, error.exception.http_status), (ErrorCode.INVALID_RESPONSE, 302))
        self.assertNotIn(FULL, str(error.exception))

        class Conflict(Redirect):
            status = 409

            def read(self, _size):
                return b'{"errorCode":"OTHER_CONFLICT","message":"private"}'

        class ConflictConnection(FakeConnection):
            def getresponse(self):
                return Conflict()

        with patch("mastercontrol_connector.http.client.HTTPConnection", ConflictConnection):
            with self.assertRaises(DmsError) as error:
                unreachable.authenticate(Credentials({"api_key": FULL}))
        self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        self.assertNotIn("private", str(error.exception))


if __name__ == "__main__":
    unittest.main()
