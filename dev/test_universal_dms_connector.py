import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import unittest
from urllib.parse import parse_qs, urlsplit, urlunsplit
from unittest.mock import patch

from dms_connector import DmsError, ErrorCode, SearchQuery
from mock_paths import URV_MOCKS
from universal_dms_connector import (
    EndpointApproval, MemoryCredentialProvider, ProfileError, SecurityPolicy, UniversalDmsConnector,
    _profile_route_set, profile_digest, validate_profile,
)


ROOT = Path(__file__).resolve().parent
MOCKS = URV_MOCKS
PROFILES = ROOT / "docs"
MOCK_FILES = {
    "mastercontrol": ("mock-mc", "DMS_PROFILE_MASTERCONTROL_MOCK.json",
                      {"mastercontrol.api_key": "mc-alpha-full-7f3a91"}),
    "vault": ("mock-vault", "DMS_PROFILE_VAULT_MOCK.json",
              {"veeva.username": "urv", "veeva.password": "urv"}),
    "zenqms": ("mock-zqms", "DMS_PROFILE_ZENQMS_MOCK.json",
               {"zenqms.access_token": "zq-alpha-full-9d21a4"}),
}


def _free_port():
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        return reservation.getsockname()[1]


def _approved_connector(profile, credentials, *, provider=None):
    profile = validate_profile(profile)
    parsed = urlsplit(profile["connection"]["base_url"])
    approval = EndpointApproval(
        profile_id=profile["profile_id"],
        origin="{}://{}{}".format(parsed.scheme, parsed.hostname, ":" + str(parsed.port)
                                  if parsed.port else ""),
        profile_sha256=profile_digest(profile),
        operations=_profile_route_set(profile),
        allow_mock_http=parsed.scheme == "http",
        allowed_headers=frozenset({
            "accept", "content-type", "authorization", "user-agent", "x-api-key",
        }),
        allow_credentials=True,
    )
    return UniversalDmsConnector(
        profile, security_policy=SecurityPolicy([approval]),
        credential_provider=provider or MemoryCredentialProvider(credentials),
    )


class _SyntheticApiHandler(BaseHTTPRequestHandler):
    download_content_type = "application/pdf"
    rows = [
        {
            "id": "dv-fourth-1",
            "document_id": "doc-fourth",
            "name": "Fourth API record",
            "key_id": "DOC-FOURTH",
            "description": None,
            "category": {"id": "cat-fourth", "name": "SOP"},
            "status": "effective",
            "owner": "qa",
            "major": 1,
            "minor": 0,
            "created_at": "2026-01-02T03:04:05Z",
            "updated_at": "2026-01-03T03:04:05Z",
            "approved_at": None,
            "effective_at": "2026-01-04T03:04:05Z",
            "retired_at": None,
        },
        {
            "id": "dv-fourth-2",
            "document_id": "doc-fourth-2",
            "name": "Second fourth API record",
            "key_id": "DOC-FOURTH-2",
            "description": None,
            "category": {"id": "cat-fourth", "name": "SOP"},
            "status": "effective",
            "owner": "qa",
            "major": 1,
            "minor": 0,
            "created_at": "2026-01-02T03:04:05Z",
            "updated_at": "2026-01-03T03:04:05Z",
            "approved_at": None,
            "effective_at": "2026-01-04T03:04:05Z",
            "retired_at": None,
        },
    ]
    seen_requests = []

    def do_GET(self):
        parsed = urlsplit(self.path)
        params = parse_qs(parsed.query)
        self.__class__.seen_requests.append((self.command, parsed.path, params))
        if self.headers.get("X-API-Key") != "synthetic-token":
            self.send_error(401)
            return
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 5 and parts[0:2] == ["v1", "documents"] and parts[3] == "versions":
            document_id, version_id = parts[2], parts[4]
            row = next((item for item in self.rows
                        if item["document_id"] == document_id and item["id"] == version_id), None)
            if row is None:
                self.send_error(404)
                return
            encoded = json.dumps(row).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
            return
        if (len(parts) == 6 and parts[0:2] == ["v1", "documents"]
                and parts[3] == "versions" and parts[5] == "file"):
            document_id, version_id = parts[2], parts[4]
            row = next((item for item in self.rows
                        if item["document_id"] == document_id and item["id"] == version_id), None)
            if row is None:
                self.send_error(404)
                return
            content = b"%PDF-1.4\nsynthetic fourth API\n%%EOF\n"
            self.send_response(200)
            self.send_header("Content-Type", self.download_content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Document-ID", document_id)
            self.send_header("X-Version-ID", version_id)
            self.end_headers()
            self.wfile.write(content)
            return
        cursor = params.get("cursor", [""])[0]
        index = 0 if not cursor else int(cursor)
        body = {
            "items": self.rows[index:index + 1],
            "total": len(self.rows),
            "next_cursor": str(index + 1) if index + 1 < len(self.rows) else None,
        }
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, _format, *_args):
        return


class _SessionRenewalHandler(BaseHTTPRequestHandler):
    logins = 0
    searches = 0

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        if self.path.endswith("/auth"):
            self.__class__.logins += 1
            payload = {"responseStatus": "SUCCESS", "sessionId": "renewed-session"}
            self._json_response(200, payload)
            return
        if self.path.endswith("/query"):
            self.__class__.searches += 1
            if self.__class__.searches == 1:
                self._json_response(401, {
                    "responseStatus": "FAILURE",
                    "errors": [{"type": "INVALID_SESSION_ID"}],
                })
                return
            payload = {
                "responseStatus": "SUCCESS",
                "responseDetails": {"limit": 10, "offset": 0, "total": 0},
                "data": [],
            }
            self._json_response(200, payload)
            return
        self._json_response(404, {"responseStatus": "FAILURE"})

    def _json_response(self, status, payload):
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, _format, *_args):
        return


class _RedirectHandler(BaseHTTPRequestHandler):
    target_hits = 0

    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/should-not-follow")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.__class__.target_hits += 1
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, _format, *_args):
        return


class _SlowHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        time.sleep(1)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "2")
        self.end_headers()
        try:
            self.wfile.write(b"{}")
        except OSError:
            pass

    def log_message(self, _format, *_args):
        return


class UniversalDmsProfileTests(unittest.TestCase):
    def test_existing_profiles_validate_with_the_same_schema(self):
        for name in ("MASTERCONTROL", "VAULT", "ZENQMS"):
            with self.subTest(profile=name):
                profile = validate_profile(PROFILES / f"DMS_PROFILE_{name}_MOCK.json")
                self.assertEqual(profile["schema_version"], "1.0")
                self.assertTrue(profile["metadata"]["preserve_original"])

    def test_injected_credentials_survive_disconnect_and_are_redacted(self):
        profile = validate_profile(PROFILES / "DMS_PROFILE_MASTERCONTROL_MOCK.json")
        provider = MemoryCredentialProvider({"mastercontrol.api_key": "unit-secret"})
        connector = _approved_connector(
            profile, {}, provider=provider,
        )
        connector.disconnect()
        lease = provider.resolve(profile["profile_id"], "mastercontrol.api_key")
        try:
            self.assertEqual(lease.reveal_for_request(), "unit-secret")
        finally:
            lease.close()
        self.assertNotIn("unit-secret", repr(provider))
        self.assertNotIn("unit-secret", repr(connector))
        self.assertEqual(connector.session_state.value, "disconnected")

    def test_endpoint_approval_is_bound_to_profile_and_loopback_http(self):
        profile = validate_profile(PROFILES / "DMS_PROFILE_MASTERCONTROL_MOCK.json")
        connector = _approved_connector(profile, {"mastercontrol.api_key": "test-key"})
        policy = connector._policy
        changed = copy.deepcopy(profile)
        changed["connection"]["request_headers"]["X-Changed"] = "value"
        with self.assertRaises(ProfileError):
            UniversalDmsConnector(
                changed, security_policy=policy,
                credential_provider=MemoryCredentialProvider(
                    {"mastercontrol.api_key": "test-key"},
                ),
            )
        non_loopback = copy.deepcopy(profile)
        non_loopback["connection"]["base_url"] = (
            "http://192.0.2.1:8094/alphapharma/restapi/v1"
        )
        with self.assertRaises(ProfileError):
            _approved_connector(non_loopback, {"mastercontrol.api_key": "test-key"})

    def test_redirect_responses_are_not_followed(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _RedirectHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        _RedirectHandler.target_hits = 0
        thread.start()
        try:
            profile = copy.deepcopy(validate_profile(
                PROFILES / "DMS_PROFILE_ZENQMS_MOCK.json",
            ))
            profile["connection"]["base_url"] = "http://127.0.0.1:{}".format(
                server.server_port,
            )
            profile["authentication"].pop("validate_with", None)
            profile["operations"]["search"]["request"] = {
                "role": "search",
                "method": "GET",
                "path": "/redirect",
            }
            profile = validate_profile(profile)
            connector = _approved_connector(
                profile, {"zenqms.access_token": "redirect-test-token"},
            )
            connector.connect()
            with self.assertRaises(DmsError) as error:
                connector.search(SearchQuery())
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
            self.assertEqual(_RedirectHandler.target_hits, 0)
            connector.disconnect()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_slow_api_respects_read_timeout(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _SlowHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            profile = copy.deepcopy(validate_profile(
                PROFILES / "DMS_PROFILE_ZENQMS_MOCK.json",
            ))
            profile["connection"]["base_url"] = "http://127.0.0.1:{}".format(
                server.server_port,
            )
            profile["connection"]["timeouts"]["read_seconds"] = 0.2
            profile["connection"]["timeouts"]["total_seconds"] = 2
            profile["authentication"].pop("validate_with", None)
            profile["operations"]["search"]["request"] = {
                "role": "search",
                "method": "GET",
                "path": "/slow",
            }
            profile = validate_profile(profile)
            connector = _approved_connector(
                profile, {"zenqms.access_token": "timeout-test-token"},
            )
            connector.connect()
            with self.assertRaises(DmsError) as error:
                connector.search(SearchQuery())
            self.assertEqual(error.exception.code, ErrorCode.TIMEOUT)
            connector.disconnect()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_expired_session_is_renewed_once(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _SessionRenewalHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        _SessionRenewalHandler.logins = 0
        _SessionRenewalHandler.searches = 0
        thread.start()
        try:
            profile = validate_profile(PROFILES / "DMS_PROFILE_VAULT_MOCK.json")
            profile["connection"]["base_url"] = (
                "http://127.0.0.1:{}/api/v26.1".format(server.server_port)
            )
            profile = validate_profile(profile)
            connector = _approved_connector(
                profile, {"veeva.username": "user", "veeva.password": "password"},
            )
            connector.connect()
            page = connector.search(SearchQuery())
            self.assertEqual(page.records, ())
            self.assertEqual(_SessionRenewalHandler.logins, 2)
            self.assertEqual(_SessionRenewalHandler.searches, 2)
            connector.disconnect()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_fourth_get_continuation_api_uses_profile_only(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _SyntheticApiHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            profile = copy.deepcopy(validate_profile(
                PROFILES / "DMS_PROFILE_ZENQMS_MOCK.json",
            ))
            profile["profile_id"] = "synthetic-fourth-api"
            profile["source_system"] = "synthetic"
            profile["repository_id"] = "fourth-repository"
            profile["connection"]["base_url"] = "http://127.0.0.1:{}".format(server.server_port)
            profile["authentication"].pop("validate_with", None)
            profile["authentication"]["mode"] = "api_key"
            profile["authentication"]["credential_slot"] = "fourth.api_key"
            profile["authentication"]["send_as"] = {
                "name": "X-API-Key",
                "prefix": "",
            }
            search = profile["operations"]["search"]
            search["request"] = {
                "role": "search",
                "method": "GET",
                "path": "/v1/documents",
                "query": {
                    "q": {"$operation": "search_expression"},
                    "limit": {"$ref": "page.size"},
                },
            }
            search["response"] = {
                "items_pointer": "/items",
                "total_pointer": "/total",
            }
            search["pagination"] = {
                "mode": "continuation",
                "start": 0,
                "page_size_default": 1,
                "page_size_max": 10,
                "continuation_input": {"location": "query", "name": "cursor"},
                "continuation_pointer": "/next_cursor",
                "end_condition": "continuation_missing",
            }
            profile["operations"]["metadata"]["version"] = {
                "kind": "request",
                "request": {
                    "role": "metadata",
                    "method": "GET",
                    "path": "/v1/documents/{document_id}/versions/{version_id}",
                    "path_parameters": {
                        "document_id": {"$ref": "identity.document_id"},
                        "version_id": {"$ref": "identity.version_id"},
                    },
                },
                "root_pointer": "",
            }
            profile["operations"]["download"]["version"] = {
                "supported": True,
                "prepare": "metadata.version",
                "request": {
                    "role": "download",
                    "method": "GET",
                    "path": "/v1/documents/{document_id}/versions/{version_id}/file",
                    "path_parameters": {
                        "document_id": {"$ref": "identity.document_id"},
                        "version_id": {"$ref": "identity.version_id"},
                    },
                },
                "identity_checks": [
                    {"source": {"header": "X-Document-ID"},
                     "equals": {"pointer": "/document_id"}},
                    {"source": {"header": "X-Version-ID"},
                     "equals": {"pointer": "/id"}},
                ],
                "version_verified": True,
                "version_evidence": [
                    "The metadata endpoint and file response identify the requested version.",
                ],
            }
            profile["operations"]["download"]["content_type"] = ["application/pdf"]
            profile = validate_profile(profile)
            connector = _approved_connector(
                profile, {"fourth.api_key": "synthetic-token"},
            )
            connector.connect()
            first = connector.search(SearchQuery(page_size=1))
            second = connector.search(SearchQuery(page_size=1, cursor=first.next_cursor))
            self.assertEqual(len(first.records), 1)
            self.assertEqual(len(second.records), 1)
            self.assertIsNone(second.next_cursor)
            self.assertEqual(first.records[0].identity.document_id, "doc-fourth")
            self.assertEqual(first.records[0].original["id"], "dv-fourth-1")
            result = connector.download(first.records[0].identity)
            self.assertTrue(result.version_verified)
            self.assertEqual(result.content, b"%PDF-1.4\nsynthetic fourth API\n%%EOF\n")
            with patch.object(_SyntheticApiHandler, "download_content_type", "application/zip"):
                with self.assertRaises(DmsError) as error:
                    connector.download(first.records[0].identity)
                self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED_FORMAT)
            connector.disconnect()
            self.assertGreaterEqual(len(_SyntheticApiHandler.seen_requests), 4)
            self.assertNotIn("cursor", _SyntheticApiHandler.seen_requests[0][2])
            self.assertEqual(_SyntheticApiHandler.seen_requests[1][2]["cursor"], ["1"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


class UniversalDmsMockIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.processes = {}
        cls.ports = {}
        cls.output_threads = []
        cls.hashes = {}
        for vendor, (folder, _profile_name, _credentials) in MOCK_FILES.items():
            directory = MOCKS / folder
            files = (directory / "server.py", directory / "seed.json")
            cls.hashes[vendor] = tuple(hashlib.sha256(path.read_bytes()).digest() for path in files)
            port = _free_port()
            cls.ports[vendor] = port
            ready = threading.Event()
            process = subprocess.Popen(
                [sys.executable, "-B", "-u", str(directory / "server.py"),
                 "--port", str(port)],
                cwd=str(directory), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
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

            output_thread = threading.Thread(target=drain, daemon=True)
            output_thread.start()
            cls.output_threads.append(output_thread)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"The test-owned {vendor} mock exited during startup.")
                if ready.wait(0.05):
                    break
            else:
                raise RuntimeError(f"The test-owned {vendor} mock did not become ready.")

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
            current = tuple(hashlib.sha256(path.read_bytes()).digest()
                            for path in (directory / "server.py", directory / "seed.json"))
            if current != cls.hashes[vendor]:
                raise AssertionError(f"The {vendor} mock code or seed changed during testing.")

    def connector(self, vendor, credentials_override=None, *, connect=True):
        _folder, profile_name, default_credentials = MOCK_FILES[vendor]
        credentials = default_credentials if credentials_override is None else credentials_override
        profile = validate_profile(PROFILES / profile_name)
        parts = urlsplit(profile["connection"]["base_url"])
        profile["connection"]["base_url"] = urlunsplit((
            "http", f"127.0.0.1:{self.ports[vendor]}", parts.path, "", "",
        ))
        connector = _approved_connector(profile, credentials)
        if connect:
            connector.connect()
        self.addCleanup(connector.disconnect)
        return connector

    def test_mastercontrol_discovery_history_and_current_download_only(self):
        invalid = self.connector(
            "mastercontrol", {"mastercontrol.api_key": "do-not-log-this"}, connect=False,
        )
        with self.assertRaises(DmsError) as error:
            invalid.connect()
        self.assertEqual(error.exception.code, ErrorCode.AUTHENTICATION)
        self.assertNotIn("do-not-log-this", str(error.exception))
        invalid.disconnect()
        connector = self.connector("mastercontrol")
        page = connector.search(SearchQuery(page_size=3))
        self.assertTrue(page.records)
        document = page.records[0]
        self.assertIsNone(document.identity.version_id)
        self.assertEqual(connector.get_metadata(document.identity), document)
        versions = connector.list_versions(document.identity)
        self.assertTrue(versions)
        current = connector.download(document.identity)
        self.assertFalse(current.version_verified)
        with self.assertRaises(DmsError) as error:
            connector.download(versions[0])
        self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
        with self.assertRaises(DmsError) as error:
            connector.download(connector._identity("1013"))
        self.assertEqual(error.exception.code, ErrorCode.LOCKED)

    def test_veeva_document_identity_history_and_download(self):
        connector = self.connector("vault")
        page = connector.search(SearchQuery(page_size=2))
        self.assertTrue(page.records)
        document = page.records[0]
        versions = connector.list_versions(document.identity)
        self.assertTrue(versions)
        version_metadata = connector.get_metadata(versions[0])
        self.assertEqual(version_metadata.identity, versions[0])
        current = connector.download(document.identity)
        self.assertEqual(current.identity.document_id, document.identity.document_id)
        self.assertFalse(current.version_verified)
        with self.assertRaises(DmsError) as error:
            connector.download(versions[0])
        self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
        with self.assertRaises(DmsError) as error:
            connector.download(connector._identity("1011"))
        self.assertEqual(error.exception.code, ErrorCode.LOCKED)

    def test_zenqms_version_identity_and_verified_download(self):
        connector = self.connector("zenqms")
        page = connector.search(SearchQuery(page_size=2))
        self.assertTrue(page.records)
        version = page.records[0].identity
        self.assertIsNotNone(version.version_id)
        history = connector.list_versions(
            connector._identity(version.document_id),
        )
        self.assertIn(version, history)
        download = connector.download(version)
        self.assertEqual(download.identity, version)
        self.assertTrue(download.version_verified)


if __name__ == "__main__":
    unittest.main()
