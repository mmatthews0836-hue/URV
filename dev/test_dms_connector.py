import io
import unittest
from contextlib import contextmanager
from datetime import date
from unittest.mock import PropertyMock, patch

from date_evidence import DateConfidence, DateEvidence, DateStatus
from dms_connector import (
    Capabilities, Completeness, ConnectionConfig, Credentials, DmsConnector, DmsError,
    DocumentIdentity, DocumentMetadata, DownloadStream, ErrorCode, NormalizedValue,
    SearchKind, SearchPage, SearchQuery, SessionState, ValueState,
)


# Controlled response shapes from the mocks; these are not vendor connectors.
MOCKS = {
    "mastercontrol": {
        "repository": "alphapharma",
        "rows": (
            {"infocardId": 1001, "documentNumber": "SOP-QA-0042", "title": "Quality SOP",
             "revision": "3.0", "versionDate": "2026-04-12", "status": "Released"},
            {"infocardId": 1002, "documentNumber": "VAL-002", "title": "Validation",
             "revision": "1.0", "versionDate": "2026-01-05", "status": "Draft"},
        ),
        "id": "infocardId", "title": "title", "date": "versionDate", "status": "status",
        "versions": ("2.0", "3.0"), "exact": False,
    },
    "vault": {
        "repository": "vault-99001",
        "rows": (
            {"id": "1001", "name__v": "Cover Letter", "document_date__v": "2026-11-12",
             "major_version_number__v": "1", "minor_version_number__v": "0", "status__v": "Approved"},
            {"id": "1002", "name__v": "Report", "document_date__v": "2026-11-13",
             "major_version_number__v": "1", "minor_version_number__v": "0", "status__v": "Draft"},
        ),
        "id": "id", "title": "name__v", "date": "document_date__v", "status": "status__v",
        "versions": ("1",), "exact": False,
    },
    "zenqms": {
        "repository": "alphapharma",
        "rows": (
            {"document_id": "doc-sop-1001", "id": "dv-sop-1001-4-0",
             "name": "Document Control", "effective_at": "2026-03-02", "status": "effective",
             "category": {"id": "cat-sop", "name": "SOP"}},
            {"document_id": "doc-val-1002", "id": "dv-val-1002-1-0",
             "name": "Validation", "effective_at": "2026-02-01", "status": "draft",
             "category": {"id": "cat-val", "name": "Validation"}},
        ),
        "id": "document_id", "title": "name", "date": "effective_at", "status": "status",
        "versions": ("dv-sop-1001-3-0", "dv-sop-1001-4-0"), "exact": True,
    },
}


class FixtureConnector(DmsConnector):
    def __init__(self, vendor):
        self.spec = MOCKS[vendor]
        super().__init__(ConnectionConfig(
            "profile-1", vendor, self.spec["repository"], "http://127.0.0.1:8090",
            allow_mock_http=True,
        ))
        self.state = SessionState.DISCONNECTED
        self.can_download = True
        self.open_count = 0
        self.closed = False
        self.response_identity = None
        self.verified_override = None
        self.payload = None

    @property
    def capabilities(self):
        return Capabilities(
            discovery=True, metadata_search=True, pagination=True, version_history=True,
            exact_version_retrieval=self.spec["exact"], document_download=True,
            search_filters=frozenset({"status"}),
        )

    @property
    def session_state(self):
        return self.state

    def authenticate(self, credentials):
        values = credentials.values
        if self.config.source_system == "vault":
            valid = values.get("username") == "urv" and values.get("password") == "urv"
        elif self.config.source_system == "mastercontrol":
            valid = values.get("api_key") == "valid-key"
        else:
            if values.get("token") == "expired-token":
                raise DmsError(ErrorCode.SESSION_EXPIRED, http_status=401)
            valid = values.get("token") == "valid-token"
        if not valid:
            raise DmsError(ErrorCode.AUTHENTICATION, http_status=401)
        self.state = SessionState.AUTHENTICATED

    def disconnect(self):
        self.state = SessionState.DISCONNECTED

    def require_session(self):
        if self.state is SessionState.EXPIRED:
            raise DmsError(ErrorCode.SESSION_EXPIRED, http_status=401)
        if self.state is not SessionState.AUTHENTICATED:
            raise DmsError(ErrorCode.AUTHENTICATION, http_status=401)

    def identity(self, row, version=None):
        return DocumentIdentity(self.config.profile_id, self.config.source_system,
                                self.config.repository_id, str(row[self.spec["id"]]), version)

    def metadata(self, row, version=None):
        source_date = self.spec["date"]
        record_date = date.fromisoformat(row[source_date])
        evidence = DateEvidence(record_date, DateConfidence.UNKNOWN, "DMS",
                                source_date, "", DateStatus.UNKNOWN)
        return DocumentMetadata(self.identity(row, version), {
            "title": NormalizedValue(row[self.spec["title"]], ValueState.SOURCE, self.spec["title"]),
            "record_date": NormalizedValue(record_date, ValueState.SOURCE, source_date, evidence),
            "description": NormalizedValue(None, ValueState.MISSING),
        }, row)

    def _search(self, query):
        self.require_session()
        start = int(query.cursor or "0")
        size = query.page_size or 2
        rows = [row for row in self.spec["rows"]
                if query.text.casefold() in row[self.spec["title"]].casefold()
                and ("status" not in query.filters or
                     row[self.spec["status"]].casefold() == query.filters["status"].casefold())]
        batch = rows[start:start + size]
        # Exercise the distinct documented response envelopes using synthetic data.
        if self.config.source_system == "mastercontrol":
            response = {"total": len(rows), "page": start // size, "size": size, "items": batch}
            result, total = response["items"], response["total"]
        elif self.config.source_system == "vault":
            response = {"responseStatus": "SUCCESS", "responseDetails": {
                "limit": size, "offset": start, "total": len(rows)}, "data": batch}
            result, total = response["data"], response["responseDetails"]["total"]
        else:
            response = {"pagination": {"current_page": start // size + 1,
                                       "page_size": size, "total_records": len(rows)}, "data": batch}
            result, total = response["data"], response["pagination"]["total_records"]
        next_cursor = str(start + size) if start + size < total else None
        return SearchPage(tuple(self.metadata(
            row, row["id"] if self.config.source_system == "zenqms" else None
        ) for row in result), next_cursor,
                          total, Completeness.UNKNOWN)

    def _get_metadata(self, identity):
        self.require_session()
        for row in self.spec["rows"]:
            if str(row[self.spec["id"]]) == identity.document_id:
                return self.metadata(row, identity.version_id)
        raise DmsError(ErrorCode.NOT_FOUND, http_status=404)

    def _list_versions(self, identity):
        self.require_session()
        return tuple(DocumentIdentity(identity.profile_id, identity.source_system,
                                      identity.repository_id, identity.document_id, version)
                     for version in self.spec["versions"])

    @contextmanager
    def _open_download(self, identity):
        self.require_session()
        self.open_count += 1
        if not self.can_download:
            raise DmsError(ErrorCode.PERMISSION_DENIED, http_status=403)
        self.closed = False
        payload = self.payload
        if payload is None:
            payload = ("mock PDF " + (identity.version_id or "current")).encode("ascii")
        stream = io.BytesIO(payload)
        try:
            actual = self.response_identity or identity
            verified = identity.version_id is not None
            if self.verified_override is not None:
                verified = self.verified_override
            yield DownloadStream(actual, stream, verified, "application/pdf")
        finally:
            stream.close()
            self.closed = True


class DmsContractTests(unittest.TestCase):
    @staticmethod
    def credentials(vendor):
        if vendor == "vault":
            return Credentials({"username": "urv", "password": "urv"})
        if vendor == "mastercontrol":
            return Credentials({"api_key": "valid-key"})
        return Credentials({"token": "valid-token"})

    def connector(self, vendor):
        connector = FixtureConnector(vendor)
        connector.authenticate(self.credentials(vendor))
        return connector

    def test_authentication_and_session_errors_for_each_mock_shape(self):
        for vendor in MOCKS:
            with self.subTest(vendor=vendor):
                connector = FixtureConnector(vendor)
                with self.assertRaises(DmsError) as error:
                    connector.authenticate(Credentials({"username": "bad", "password": "bad",
                                                        "api_key": "revoked-key", "token": "invalid-token"}))
                self.assertEqual(error.exception.code, ErrorCode.AUTHENTICATION)
                self.assertEqual(connector.session_state, SessionState.DISCONNECTED)
                if vendor == "zenqms":
                    with self.assertRaises(DmsError) as error:
                        connector.authenticate(Credentials({"token": "expired-token"}))
                    self.assertEqual(error.exception.code, ErrorCode.SESSION_EXPIRED)
                connector.authenticate(self.credentials(vendor))
                self.assertEqual(connector.session_state, SessionState.AUTHENTICATED)
                if vendor == "vault":
                    connector.state = SessionState.EXPIRED
                    with self.assertRaises(DmsError) as error:
                        connector.search(SearchQuery())
                    self.assertEqual(error.exception.code, ErrorCode.SESSION_EXPIRED)
                connector.disconnect()
                self.assertEqual(connector.session_state, SessionState.DISCONNECTED)

    def test_discovery_identity_pagination_and_metadata_preservation(self):
        for vendor, spec in MOCKS.items():
            with self.subTest(vendor=vendor):
                connector = self.connector(vendor)
                first = connector.search(SearchQuery(page_size=1))
                second = connector.search(SearchQuery(page_size=1, cursor=first.next_cursor))
                self.assertEqual((len(first.records), len(second.records)), (1, 1))
                self.assertIsNone(second.next_cursor)
                self.assertEqual(first.total, 2)
                self.assertEqual(first.completeness, Completeness.UNKNOWN)
                record = first.records[0]
                version = spec["rows"][0]["id"] if vendor == "zenqms" else None
                self.assertEqual(record.identity, connector.identity(spec["rows"][0], version))
                self.assertEqual(record.original, spec["rows"][0])
                self.assertEqual(record.normalized["title"].source_field, spec["title"])
                self.assertEqual(record.normalized["record_date"].date_evidence.date_status,
                                 DateStatus.UNKNOWN)
                self.assertEqual(record.normalized["description"].state, ValueState.MISSING)
                self.assertEqual(connector.get_metadata(record.identity), record)
                self.assertNotEqual(first.records[0].identity, second.records[0].identity)
                matches = connector.search(SearchQuery(
                    text=spec["rows"][0][spec["title"]], filters={"status": spec["rows"][0][spec["status"]]}))
                self.assertEqual(matches.records, (record,))

    def test_version_history_and_exact_retrieval_are_distinct(self):
        for vendor, spec in MOCKS.items():
            with self.subTest(vendor=vendor):
                connector = self.connector(vendor)
                document = connector.identity(spec["rows"][0])
                versions = connector.list_versions(document)
                self.assertEqual(tuple(v.version_id for v in versions), spec["versions"])
                self.assertTrue(connector.capabilities.version_history)
                self.assertEqual(connector.capabilities.exact_version_retrieval, spec["exact"])
                if spec["exact"]:
                    result = connector.download(versions[0])
                    self.assertEqual(result.identity, versions[0])
                    self.assertTrue(result.version_verified)
                    self.assertNotEqual(result.content, connector.download(versions[1]).content)
                else:
                    with self.assertRaises(DmsError) as error:
                        connector.download(versions[0])
                    self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
                    self.assertEqual(connector.open_count, 0)
                    result = connector.download(document)
                    self.assertIsNone(result.identity.version_id)
                    self.assertFalse(result.version_verified)

    def test_permission_missing_and_unsupported_operations(self):
        for vendor in MOCKS:
            with self.subTest(vendor=vendor):
                connector = self.connector(vendor)
                document = connector.search(SearchQuery()).records[0].identity
                connector.can_download = False
                with self.assertRaises(DmsError) as error:
                    connector.download(document)
                self.assertEqual((error.exception.code, error.exception.http_status),
                                 (ErrorCode.PERMISSION_DENIED, 403))
                with self.assertRaises(DmsError) as error:
                    connector.get_metadata(DocumentIdentity(
                        document.profile_id, document.source_system, document.repository_id, "missing"))
                self.assertEqual(error.exception.code, ErrorCode.NOT_FOUND)
                for query in (SearchQuery(kind=SearchKind.FULL_TEXT, text="word"),
                              SearchQuery(filters={"unknown": "value"})):
                    with self.assertRaises(DmsError) as error:
                        connector.search(query)
                    self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)

    def test_retrieval_limit_closes_stream_and_never_substitutes_a_version(self):
        connector = self.connector("zenqms")
        document = connector.identity(connector.spec["rows"][0])
        first, second = connector.list_versions(document)
        connector.payload = b"12345"
        self.assertEqual(connector.download(first, limit=5).content, b"12345")
        self.assertTrue(connector.closed)
        with self.assertRaises(DmsError) as error:
            connector.download(first, limit=4)
        self.assertEqual(error.exception.code, ErrorCode.LIMIT_EXCEEDED)
        self.assertTrue(connector.closed)
        connector.response_identity = second
        with self.assertRaises(DmsError) as error:
            connector.download(first)
        self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        self.assertTrue(connector.closed)
        connector.response_identity = first
        connector.verified_override = False
        with self.assertRaises(DmsError) as error:
            connector.download(first)
        self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)

    def test_wrong_connection_and_bad_response_do_not_succeed(self):
        connector = self.connector("zenqms")
        document = connector.identity(connector.spec["rows"][0])
        other = DocumentIdentity("other", document.source_system, document.repository_id,
                                 document.document_id)
        with self.assertRaises(ValueError):
            connector.download(other)
        with patch.object(connector, "_search", return_value=SearchPage((), next_cursor="")):
            with self.assertRaises(DmsError) as error:
                connector.search(SearchQuery())
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        invalid_metadata = DocumentMetadata(document, {"title": "not a normalized value"}, {})
        with patch.object(connector, "_get_metadata", return_value=invalid_metadata):
            with self.assertRaises(DmsError) as error:
                connector.get_metadata(document)
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)
        with patch.object(connector, "_list_versions", return_value=(other,)):
            with self.assertRaises(DmsError) as error:
                connector.list_versions(document)
            self.assertEqual(error.exception.code, ErrorCode.INVALID_RESPONSE)

    def test_timeout_and_network_errors_are_safe(self):
        connector = self.connector("zenqms")
        document = connector.search(SearchQuery()).records[0].identity
        for exception, expected in ((TimeoutError("secret-token"), ErrorCode.TIMEOUT),
                                    (OSError("secret-token"), ErrorCode.NETWORK)):
            with self.subTest(expected=expected):
                with patch.object(connector, "_open_download", side_effect=exception):
                    with self.assertRaises(DmsError) as error:
                        connector.download(document)
                self.assertEqual(error.exception.code, expected)
                self.assertNotIn("secret-token", str(error.exception))

    def test_locked_and_unsupported_capabilities_are_explicit(self):
        connector = self.connector("vault")
        document = connector.search(SearchQuery()).records[0].identity
        with patch.object(connector, "_open_download", side_effect=DmsError(ErrorCode.LOCKED, http_status=423)):
            with self.assertRaises(DmsError) as error:
                connector.download(document)
        self.assertEqual((error.exception.code, error.exception.http_status), (ErrorCode.LOCKED, 423))
        with patch.object(FixtureConnector, "capabilities", new_callable=PropertyMock,
                          return_value=Capabilities(discovery=True)):
            with patch.object(connector, "_list_versions") as backend:
                with self.assertRaises(DmsError) as error:
                    connector.list_versions(document)
                self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
                backend.assert_not_called()
            with patch.object(connector, "_search") as backend:
                with self.assertRaises(DmsError) as error:
                    connector.search(SearchQuery(page_size=1))
                self.assertEqual(error.exception.code, ErrorCode.UNSUPPORTED)
                backend.assert_not_called()

    def test_configuration_rejects_insecure_or_secret_bearing_urls(self):
        def config(url, allow=False):
            return ConnectionConfig("profile", "system", "repo", url, allow_mock_http=allow)

        config("https://dms.example.test/api")
        config("http://127.0.0.1:8093", True)
        config("http://[::1]:8093", True)
        for url, allow in (("http://127.0.0.1", False), ("http://example.test", True),
                           ("http://localhost", True), ("https://user:password@example.test", False),
                           ("https://example.test?token=secret", False),
                           ("https://example.test/#secret", False)):
            with self.subTest(url=url), self.assertRaises(ValueError):
                config(url, allow)
        self.assertNotIn("secret", repr(Credentials({"token": "secret"})))
        self.assertNotIn("example.test", repr(config("https://example.test")))

    def test_normalized_dates_keep_evidence_and_verification_distinct(self):
        value = date(2026, 4, 12)
        evidence = DateEvidence(value, DateConfidence.USER_CONFIRMED, "DMS",
                                "versionDate", "", DateStatus.VERIFIED)
        confirmed = NormalizedValue(value, ValueState.CONFIRMED, "versionDate", evidence)
        self.assertEqual(confirmed.date_evidence, evidence)
        inferred = NormalizedValue("suggested", ValueState.INFERRED)
        self.assertEqual(inferred.state, ValueState.INFERRED)
        with self.assertRaises(ValueError):
            NormalizedValue(value, ValueState.SOURCE, "versionDate", evidence)
        with self.assertRaises(ValueError):
            NormalizedValue(None, ValueState.SOURCE, "versionDate")


if __name__ == "__main__":
    unittest.main()
