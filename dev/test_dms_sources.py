import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from PySide6.QtCore import QSettings

from dms_connector import DocumentIdentity, DocumentMetadata, NormalizedValue, ValueState
from dms_sources import DmsSource, DmsSourceStore, reference_from_metadata


class DmsSourceStoreTests(unittest.TestCase):
    def test_roundtrip_dates_sources_and_secret_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            settings = QSettings(str(path / "settings.ini"), QSettings.Format.IniFormat)
            store = DmsSourceStore(settings)
            identity = DocumentIdentity("profile", "system", "repository", "123")
            profile = {"metadata": {"fields": {
                "title": {"from": "/title"},
                "issued": {"from": "/issued", "date_role": "issued", "date_confidence": "low"},
                "created": {"from": "/created", "date_role": "created", "date_confidence": "unknown"},
                "api_key": {"from": "/api_key"},
                "file_content": {"from": "/file_content"},
            }}}
            metadata = DocumentMetadata(identity, {
                "title": NormalizedValue("A document", ValueState.SOURCE, "/title"),
                "issued": NormalizedValue(date(2024, 1, 1), ValueState.SOURCE, "/issued"),
                "created": NormalizedValue(
                    datetime(2023, 5, 2, tzinfo=timezone.utc), ValueState.SOURCE, "/created"),
                "api_key": NormalizedValue("secret", ValueState.SOURCE, "/api_key"),
                "file_content": NormalizedValue("document bytes", ValueState.SOURCE, "/file_content"),
            }, {"created": "2023-05-02T00:00:00Z"})
            reference = reference_from_metadata(metadata, profile)
            self.assertEqual(reference.earliest_date.day, date(2023, 5, 2))
            self.assertEqual(reference.earliest_date.original, "2023-05-02T00:00:00Z")
            self.assertNotIn("api_key", reference.metadata)
            self.assertNotIn("file_content", reference.metadata)
            source = DmsSource("profile", "system", "repository", "Source", (reference,))
            store.save(path, [source], secrets=("secret",))
            restored = DmsSourceStore(QSettings(str(path / "settings.ini"), QSettings.Format.IniFormat))
            self.assertEqual(restored.get(path), [source])
            self.assertEqual(restored.get(path / "another-product"), [])
            self.assertNotIn(b"secret", (path / "settings.ini").read_bytes())
            with self.assertRaisesRegex(ValueError, "sensitive"):
                store.save(path, [source], secrets=("A document",))
            self.assertEqual(store.get(path), [source])

    def test_undated_and_multiple_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            store = DmsSourceStore(QSettings(str(path / "settings.ini"), QSettings.Format.IniFormat))
            identity = DocumentIdentity("one", "system", "repository", "1")
            ref = reference_from_metadata(DocumentMetadata(identity, {}, {}), {"metadata": {"fields": {}}})
            self.assertIsNone(ref.earliest_date)
            sources = [DmsSource("one", "system", "repository", "One", (ref,)),
                       DmsSource("two", "system", "repository", "Two")]
            store.save(path, sources, secrets=())
            self.assertEqual(store.get(path), sources)
            with self.assertRaisesRegex(ValueError, "already"):
                store.save(path, sources + [sources[0]], secrets=())

    def test_explicit_sources_and_legacy_browsing_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            settings = QSettings(str(path / "settings.ini"), QSettings.Format.IniFormat)
            store = DmsSourceStore(settings)
            source = DmsSource("profile", "system", "repository", "Source", auto_cache=False)
            store.save(path, [source], secrets=())
            self.assertFalse(store.get(path)[0].auto_cache)
            key = store._key(path)
            raw = json.loads(settings.value(key))
            del raw[0]["auto_cache"]
            settings.setValue(key, json.dumps(raw))
            self.assertTrue(store.get(path)[0].auto_cache)
            raw[0]["auto_cache"] = "false"
            settings.setValue(key, json.dumps(raw))
            with self.assertRaisesRegex(ValueError, "Invalid saved"):
                store.get(path)

    def test_unmapped_original_dates_are_included_without_guessing_roles(self):
        identity = DocumentIdentity("p", "s", "r", "1")
        metadata = DocumentMetadata(identity, {}, {
            "createdAt": "2021-06-02T09:00:00Z",
            "history": [{"effectiveDate": "2019-02-01"}, {"effectiveDate": "invalid"}],
            "unrelated": "2000-01-01",
            "tokenDate": "1990-01-01",
        })
        reference = reference_from_metadata(metadata, {"metadata": {"fields": {}}})
        self.assertEqual(reference.earliest_date.day, date(2019, 2, 1))
        self.assertEqual(reference.earliest_date.field, "/history/0/effectiveDate")
        self.assertEqual(reference.earliest_date.role, "unspecified")
        self.assertEqual(len(reference.dates), 2)


if __name__ == "__main__":
    unittest.main()
