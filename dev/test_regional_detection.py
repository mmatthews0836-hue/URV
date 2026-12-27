"""Focused tests for region-agnostic regional XML format detection."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

from input_limits import InputLimitError, parse_xml
from regional_detection import (
    RecognitionStatus,
    RegionalAdapterRegistration,
    RegionalFormatRegistry,
    RegionalFormatSpec,
    US_FDA_FORMAT_ID,
    US_FDA_NAMESPACE,
    US_FDA_REGION,
    detect_regional_root,
    detect_regional_xml,
)

US_XML = (
    '<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda" '
    'xmlns:xlink="http://www.w3.org/1999/xlink">'
    '<m1-regional><m1-2-cover-letters>'
    '<leaf ID="a" operation="new" xlink:href="cover.txt"><title>Cover</title></leaf>'
    '</m1-2-cover-letters></m1-regional>'
    '</fda-regional:fda-regional>'
)


class RegionalDetectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)

    def write(self, name, text):
        path = self.temp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_recognized_us_regional_xml(self):
        path = self.write("m1/us/us-regional.xml", US_XML)
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
        self.assertEqual(result.region, US_FDA_REGION)
        self.assertEqual(result.format_id, US_FDA_FORMAT_ID)
        self.assertIsNone(result.version)
        self.assertIsNone(result.adapter_id)
        self.assertFalse(result.adapter_available)
        self.assertFalse(result.adapter_validated)
        self.assertEqual(result.root_local_name, "fda-regional")
        self.assertEqual(result.namespace, US_FDA_NAMESPACE)
        self.assertTrue(any("root element: fda-regional" in item for item in result.evidence))
        self.assertTrue(any(US_FDA_NAMESPACE in item for item in result.evidence))

    def test_namespace_prefix_variations_are_recognized(self):
        variants = (
            '<fda-regional xmlns="http://www.ich.org/fda"><m1-regional/></fda-regional>',
            '<x:fda-regional xmlns:x="http://www.ich.org/fda"><x:m1-regional/></x:fda-regional>',
            '<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda"/>',
        )
        for index, xml in enumerate(variants):
            with self.subTest(index=index):
                path = self.write("variant{}.xml".format(index), xml)
                result = detect_regional_xml(path)
                self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
                self.assertEqual(result.region, "US")

    def test_valid_us_xml_with_nonstandard_filename_is_recognized(self):
        path = self.write("m1/us/custom-regional-backbone.xml", US_XML)
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
        self.assertEqual(result.region, "US")
        self.assertEqual(result.format_id, US_FDA_FORMAT_ID)
        self.assertTrue(any("directory context hints region: US" in item
                            for item in result.evidence))

    def test_unrelated_xml_named_us_regional_is_conflicting(self):
        path = self.write("us-regional.xml", '<ectd><m1-regional/></ectd>')
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.CONFLICTING)
        self.assertIsNone(result.region)
        self.assertIsNone(result.format_id)
        self.assertIsNone(result.adapter_id)
        self.assertTrue(any("Filename 'us-regional.xml' suggests region US" in item
                            for item in result.warnings))

    def test_filename_and_content_disagreement_is_conflicting(self):
        path = self.write("eu-regional.xml", US_XML)
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.CONFLICTING)
        self.assertIsNone(result.region)
        self.assertIsNone(result.format_id)
        self.assertTrue(any("eu-regional.xml" in item and "EU" in item
                            for item in result.warnings))

    def test_unknown_regional_xml(self):
        path = self.write("m1/xx/regional-other.xml",
                          '<regional xmlns="http://example.test/regional"/>')
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.UNKNOWN)
        self.assertIsNone(result.region)
        self.assertIsNone(result.format_id)

    def test_missing_namespace_is_not_recognized(self):
        path = self.write("m1/us/us-regional.xml",
                          "<fda-regional><m1-regional/></fda-regional>")
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.UNKNOWN)
        self.assertIsNone(result.region)
        self.assertIsNone(result.format_id)
        self.assertTrue(any("namespace" in item for item in result.warnings))

    def test_unexpected_root_element_is_unknown(self):
        path = self.write("m1/us/unexpected.xml",
                          '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd"/>')
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.UNKNOWN)
        self.assertIsNone(result.region)
        self.assertIsNone(result.format_id)

    def test_missing_and_unknown_versions(self):
        missing = self.write("missing-version.xml", US_XML)
        result = detect_regional_xml(missing)
        self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
        self.assertIsNone(result.version)

        known = self.write("known-version.xml",
            US_XML.replace("http://www.w3.org/1999/xlink\"",
                           "http://www.w3.org/1999/xlink\" dtd-version=\"3.2.2\""))
        result = detect_regional_xml(known)
        self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
        self.assertEqual(result.version, "3.2.2")

        unknown = self.write("unknown-version.xml",
            US_XML.replace("http://www.w3.org/1999/xlink\"",
                           "http://www.w3.org/1999/xlink\" dtd-version=\"9.9\""))
        result = detect_regional_xml(unknown)
        self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
        self.assertEqual(result.version, "9.9")
        self.assertTrue(any("9.9" in item for item in result.warnings))

        unsupported = self.write("unsupported-version.xml",
            US_XML.replace("http://www.w3.org/1999/xlink\"",
                           "http://www.w3.org/1999/xlink\" dtd-version=\"4.0\""))
        result = detect_regional_xml(unsupported)
        self.assertEqual(result.status, RecognitionStatus.UNKNOWN)
        self.assertIsNone(result.region)
        self.assertEqual(result.version, "4.0")
        self.assertTrue(any("not a supported" in item for item in result.warnings))

    def test_malformed_xml_is_invalid(self):
        path = self.write("us-regional.xml", "<fda-regional><broken>")
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.INVALID)
        self.assertIsNone(result.region)
        self.assertTrue(result.warnings)

    def test_xxe_and_entity_rejection(self):
        secret = self.temp / "secret.txt"
        secret.write_text("do-not-leak", encoding="utf-8")
        path = self.write("us-regional.xml",
            '<!DOCTYPE fda-regional [<!ENTITY xxe SYSTEM "file:///{}">]>'
            '<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda">'
            '<title>&xxe;</title></fda-regional:fda-regional>'.format(secret.as_posix()))
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.INVALID)
        self.assertIsNone(result.region)
        combined = " ".join(result.warnings + result.evidence)
        self.assertNotIn("do-not-leak", combined)
        self.assertNotIn("secret.txt", combined)

    def test_oversized_xml_is_invalid(self):
        deep = "<a>" * 140 + "</a>" * 140
        path = self.write("deep.xml", deep)
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.INVALID)
        self.assertTrue(any("safe" in item or "limit" in item for item in result.warnings))

        path = self.write("size-limit.xml", US_XML)
        with patch("regional_detection.parse_xml", side_effect=InputLimitError("too large")):
            result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.INVALID)
        self.assertTrue(any("exceeds safe limits" in item for item in result.warnings))

    def test_missing_file_is_invalid(self):
        result = detect_regional_xml(self.temp / "missing" / "us-regional.xml")
        self.assertEqual(result.status, RecognitionStatus.INVALID)
        self.assertIsNone(result.region)
        self.assertEqual(result.adapter_id, None)
        self.assertTrue(any("missing" in item for item in result.warnings))

    def test_detection_does_not_modify_source_file(self):
        path = self.write("m1/us/us-regional.xml", US_XML)
        original_bytes = path.read_bytes()
        original_mtime = path.stat().st_mtime_ns
        result = detect_regional_xml(path)
        self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
        self.assertEqual(path.read_bytes(), original_bytes)
        self.assertEqual(path.stat().st_mtime_ns, original_mtime)

    def test_registry_distinguishes_recognition_adapter_and_validation(self):
        registry = RegionalFormatRegistry()
        spec = RegionalFormatSpec(
            format_id="test-regional",
            region="ZZ",
            display_name="Test Region",
            root_local_name="test-regional",
            namespace="http://example.test/regional",
            filename_hints=("zz-regional.xml",),
        )
        registry.register_format(spec)
        root = ET.Element("{http://example.test/regional}test-regional")
        result = detect_regional_root(root, registry=registry)
        self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
        self.assertEqual(result.format_id, "test-regional")
        self.assertIsNone(result.adapter_id)
        self.assertFalse(result.adapter_available)
        self.assertFalse(result.adapter_validated)

        registry.register_adapter(RegionalAdapterRegistration(
            adapter_id="test-adapter", format_id="test-regional",
            available=True, validated=False,
        ))
        result = detect_regional_root(root, registry=registry)
        self.assertEqual(result.status, RecognitionStatus.RECOGNIZED)
        self.assertEqual(result.adapter_id, "test-adapter")
        self.assertTrue(result.adapter_available)
        self.assertFalse(result.adapter_validated)

        validated_registry = RegionalFormatRegistry()
        validated_registry.register_format(spec)
        validated_registry.register_adapter(RegionalAdapterRegistration(
            adapter_id="test-adapter", format_id="test-regional",
            available=True, validated=True,
        ))
        result = detect_regional_root(root, registry=validated_registry)
        self.assertTrue(result.adapter_available)
        self.assertTrue(result.adapter_validated)

        us_result = detect_regional_xml(self.write("m1/us/us-regional.xml", US_XML))
        self.assertEqual(us_result.status, RecognitionStatus.RECOGNIZED)
        self.assertIsNone(us_result.adapter_id)
        self.assertFalse(us_result.adapter_available)
        self.assertFalse(us_result.adapter_validated)


if __name__ == "__main__":
    unittest.main()
