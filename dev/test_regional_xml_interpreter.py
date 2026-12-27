"""Focused tests for the generic structure-driven regional XML interpreter.

All fixtures in this file are synthetic examples built from observed structural
patterns. None is a real regulatory submission or a schema validation fixture.
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

from ectd_index import Leaf, Section
from input_limits import InputLimitError, MAX_XML_DEPTH
from regional_xml_interpreter import (
    Confidence,
    InterpretedDocument,
    MetadataEntry,
    NodeInterpretation,
    ReferenceKind,
    classify_reference_attribute,
    interpret_xml_file,
    interpret_xml_root,
    to_section_leaf_nodes,
    to_toc_payload,
    walk_nodes,
)


SYNTHETIC_US_XML = """<?xml version="1.0" encoding="UTF-8"?>
<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda"
    xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="3.2.2">
  <admin>
    <applicant-info>
      <company-name>Synthetic Sponsor</company-name>
      <applicant-id>SYN-001</applicant-id>
      <application-set>
        <application>
          <application-information>
            <application-number application-type="nda">SYN123456</application-number>
          </application-information>
          <submission-information>
            <submission-id submission-type="original">1</submission-id>
            <sequence-number>0000</sequence-number>
            <submission-date>2024-01-05</submission-date>
          </submission-information>
        </application>
      </application-set>
    </applicant-info>
  </admin>
  <m1-regional>
    <m1-2-cover-letters>
      <leaf ID="cover" operation="new" xlink:href="docs/cover.pdf">
        <title>Cover Letter</title>
      </leaf>
    </m1-2-cover-letters>
  </m1-regional>
</fda-regional:fda-regional>
"""


SYNTHETIC_EU_XML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE eu:eu-backbone PUBLIC "-//EU//DTD eCTD EU Backbone 3.1//EN" "eu-regional.dtd">
<eu:eu-backbone xmlns:eu="http://europa.eu.int"
    xmlns:xlink="http://www.w3c.org/1999/xlink"
    dtd-version="3.1" xml:lang="en">
  <eu-envelope>
    <envelope country="EU-EMA">
      <identifier>Synthetic-1</identifier>
      <submission type="maa" mode="single">Initial</submission>
      <submission-unit type="initial">0001</submission-unit>
      <applicant>Synthetic EU Sponsor</applicant>
      <agency code="EU-EMA">EMA</agency>
      <procedure type="centralised">EMEA/SYN/000001</procedure>
      <invented-name>Synthetic Product</invented-name>
      <inn>syntheticmab</inn>
      <sequence>0001</sequence>
      <submission-description>Synthetic EU sequence</submission-description>
    </envelope>
  </eu-envelope>
  <m1-eu>
    <m1-0-cover>
      <specific country="eu">
        <leaf ID="eu-cover" operation="new"
            xlink:href="10-cover/eu/eu-cover.pdf">
          <title>EU Cover Letter</title>
        </leaf>
      </specific>
    </m1-0-cover>
    <m1-3-pi>
      <m1-3-1-spc-label-pl>
        <pi-doc xml:lang="en" type="spc" country="eu">
          <leaf ID="spc" operation="new"
              xlink:href="13-pi/131-spclabelpl/en/spc.pdf">
            <title>Summary of Product Characteristics</title>
          </leaf>
        </pi-doc>
      </m1-3-1-spc-label-pl>
    </m1-3-pi>
  </m1-eu>
</eu:eu-backbone>
"""


SYNTHETIC_CA_XML = """<?xml version="1.0" encoding="UTF-8"?>
<hcsc_ectd xmlns="hcsc_ectd"
    xmlns:xlink="http://www.w3.org/1999/xlink"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    schema-version="2.2"
    xsi:schemaLocation="hcsc_ectd ca-regional-2-2.xsd">
  <ectd-regulatory-transaction-information>
    <applicant>Synthetic CA Sponsor</applicant>
    <product-name>Synthetic Product</product-name>
    <dossier-identifier>s123456</dossier-identifier>
    <dossier-type>NDS</dossier-type>
    <regulatory-activity-type>New</regulatory-activity-type>
    <regulatory-activity-lead>CA</regulatory-activity-lead>
    <sequence-number>0000</sequence-number>
    <sequence-description>Synthetic sequence</sequence-description>
  </ectd-regulatory-transaction-information>
  <m1-administrative-and-product-information>
    <m1-0-correspondence>
      <leaf ID="ca-cover" operation="new" xlink:href="cover-letter.pdf">
        <title>Canadian Cover Letter</title>
      </leaf>
    </m1-0-correspondence>
  </m1-administrative-and-product-information>
</hcsc_ectd>
"""


SYNTHETIC_UNFAMILIAR_XML = """<?xml version="1.0" encoding="UTF-8"?>
<briefing xmlns="urn:example:synthetic:unfamiliar"
    xmlns:lk="urn:example:synthetic:links" version="7">
  <front>
    <alpha-code>ALPHA-7</alpha-code>
    <beta-value>Gamma Observation</beta-value>
  </front>
  <part label="Opening Part">
    <entry lk:href="files/overview.pdf">
      <title>Overview</title>
    </entry>
    <collection name="Supporting Material">
      <entry src="files/data-table.csv">Data Table</entry>
      <entry file="files/missing-notes.txt"/>
    </collection>
    <entry href="https://example.test/external.pdf">Remote Item</entry>
    <entry note="files/ambiguous.pdf">Ambiguous Item</entry>
    <entry id="internal-anchor" ref="#section-1">Internal Only</entry>
    <empty-node custom-attribute="kept"/>
  </part>
  <part label="Repeated Part">
    <entry path="files/other.pdf">
      <title>Another Part</title>
    </entry>
  </part>
</briefing>
"""


class RegionalXmlInterpreterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)

    def write_xml(self, name, text):
        path = self.temp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    @staticmethod
    def nodes_by_name(document, name):
        return [
            node for node in walk_nodes(document)
            if node.element_name == name
        ]

    def assert_synthetic_marker_present(self):
        self.temp.mkdir(exist_ok=True)

    def test_synthetic_us_structure_is_interpreted_without_region_registration(self):
        path = self.write_xml("us/0000/m1/us/us-regional.xml", SYNTHETIC_US_XML)
        document = interpret_xml_file(path, boundary=path.parent)
        self.assertTrue(document.ok)
        self.assertEqual(document.root.element_name, "fda-regional")
        self.assertEqual(document.root.namespace, "http://www.ich.org/fda")
        cover = self.nodes_by_name(document, "leaf")[0]
        self.assertEqual(cover.interpretation, NodeInterpretation.DOCUMENT_REFERENCE)
        self.assertEqual(cover.title, "Cover Letter")
        self.assertEqual(cover.label, "Cover Letter")
        clickable = [ref for ref in cover.references if ref.is_clickable]
        self.assertEqual(len(clickable), 1)
        self.assertEqual(clickable[0].kind, ReferenceKind.LOCAL_DOCUMENT)
        self.assertEqual(clickable[0].value, "docs/cover.pdf")
        self.assertEqual(clickable[0].resolved_target, path.parent / "docs/cover.pdf")
        values = {entry.value for entry in document.metadata}
        self.assertIn("Synthetic Sponsor", values)
        self.assertIn("2024-01-05", values)
        self.assertTrue(any(
            entry.source_element == "company-name" for entry in document.metadata
        ))
        self.assertTrue(any(
            entry.attribute_name == "dtd-version" and entry.value == "3.2.2"
            for entry in document.metadata
        ))
        mapped = to_section_leaf_nodes(document, include_metadata=True)
        self.assertEqual(len(mapped), 1)
        self.assertIsInstance(mapped[0], Section)

    def test_synthetic_eu_structure_preserves_dtd_text_and_w3c_xlink_namespace(self):
        path = self.write_xml("eu/0001/m1/eu/eu-regional.xml", SYNTHETIC_EU_XML)
        document = interpret_xml_file(path, boundary=path.parent)
        self.assertTrue(document.ok)
        self.assertEqual(document.root.element_name, "eu-backbone")
        self.assertEqual(document.root.namespace, "http://europa.eu.int")
        cover = next(
            node for node in self.nodes_by_name(document, "leaf")
            if node.title == "EU Cover Letter"
        )
        clickable = [ref for ref in cover.references if ref.is_clickable]
        self.assertEqual(len(clickable), 1)
        self.assertEqual(clickable[0].value, "10-cover/eu/eu-cover.pdf")
        self.assertTrue(clickable[0].is_clickable)
        specific = self.nodes_by_name(document, "specific")[0]
        self.assertIn("Specific", specific.label)
        self.assertIn("country: eu", specific.label)
        self.assertIn("1.0 Cover", self.nodes_by_name(document, "m1-0-cover")[0].label)
        values = {entry.value for entry in document.metadata}
        self.assertIn("Synthetic EU Sponsor", values)
        self.assertIn("EMEA/SYN/000001", values)
        self.assertTrue(any(
            entry.attribute_name == "country" and entry.value == "EU-EMA"
            for entry in document.metadata
        ))
        self.assertTrue(any(
            entry.value == "Initial" and entry.source_element == "submission"
            for entry in document.metadata
        ))

    def test_synthetic_canadian_structure_uses_relative_namespace_and_schema_metadata(self):
        path = self.write_xml("ca/0000/m1/ca/ca-regional.xml", SYNTHETIC_CA_XML)
        document = interpret_xml_file(path, boundary=path.parent)
        self.assertTrue(document.ok)
        self.assertEqual(document.root.element_name, "hcsc_ectd")
        self.assertEqual(document.root.namespace, "hcsc_ectd")
        cover = self.nodes_by_name(document, "leaf")[0]
        clickable = [ref for ref in cover.references if ref.is_clickable]
        self.assertEqual([ref.value for ref in clickable], ["cover-letter.pdf"])
        self.assertEqual(clickable[0].resolved_target, path.parent / "cover-letter.pdf")
        schema_refs = [
            ref for ref in document.references
            if ref.kind == ReferenceKind.SCHEMA_REFERENCE
        ]
        self.assertEqual(len(schema_refs), 1)
        self.assertFalse(schema_refs[0].is_clickable)
        self.assertIn("ca-regional-2-2.xsd", schema_refs[0].value)
        values = {entry.value for entry in document.metadata}
        self.assertIn("Synthetic CA Sponsor", values)
        self.assertIn("s123456", values)
        self.assertTrue(any(
            entry.attribute_name == "schema-version" and entry.value == "2.2"
            for entry in document.metadata
        ))

    def test_unfamiliar_structure_is_preserved_and_classified(self):
        path = self.write_xml("unknown/briefing.xml", SYNTHETIC_UNFAMILIAR_XML)
        document = interpret_xml_file(path, boundary=self.temp)
        self.assertTrue(document.ok)
        self.assertEqual(document.root.element_name, "briefing")
        self.assertEqual(document.root.namespace, "urn:example:synthetic:unfamiliar")
        entries = self.nodes_by_name(document, "entry")
        self.assertEqual(len(entries), 7)
        overview = next(node for node in entries if node.title == "Overview")
        self.assertEqual(overview.interpretation, NodeInterpretation.DOCUMENT_REFERENCE)
        self.assertEqual(overview.references[0].attribute_local_name, "href")
        self.assertEqual(overview.references[0].value, "files/overview.pdf")
        self.assertTrue(overview.references[0].is_clickable)
        data_table = next(node for node in entries if node.text == "Data Table")
        self.assertEqual(data_table.interpretation, NodeInterpretation.DOCUMENT_REFERENCE)
        self.assertEqual(data_table.references[0].value, "files/data-table.csv")
        self.assertTrue(data_table.references[0].is_clickable)
        missing_title = next(
            node for node in entries
            if any(ref.value == "files/missing-notes.txt" for ref in node.references)
        )
        self.assertEqual(missing_title.title, None)
        self.assertEqual(missing_title.interpretation, NodeInterpretation.DOCUMENT_REFERENCE)
        self.assertIn("Entry (file: files/missing-notes.txt)", missing_title.label)
        remote = next(node for node in entries if node.text == "Remote Item")
        remote_refs = [ref for ref in remote.references if ref.kind == ReferenceKind.EXTERNAL_URL]
        self.assertEqual(len(remote_refs), 1)
        self.assertFalse(remote_refs[0].is_clickable)
        ambiguous = next(node for node in entries if node.text == "Ambiguous Item")
        self.assertEqual(ambiguous.interpretation, NodeInterpretation.AMBIGUOUS_REFERENCE)
        ambiguous_refs = [ref for ref in ambiguous.references if ref.kind == ReferenceKind.AMBIGUOUS]
        self.assertEqual(len(ambiguous_refs), 1)
        self.assertFalse(ambiguous_refs[0].is_clickable)
        internal = next(node for node in entries if node.text == "Internal Only")
        self.assertEqual(
            {ref.kind for ref in internal.references},
            {ReferenceKind.INTERNAL_IDENTIFIER},
        )
        empty = self.nodes_by_name(document, "empty-node")[0]
        self.assertEqual(empty.interpretation, NodeInterpretation.UNKNOWN)
        self.assertEqual(empty.attributes["custom-attribute"], "kept")
        self.assertIn("custom-attribute: kept", empty.label)
        parts = self.nodes_by_name(document, "part")
        self.assertEqual([node.label for node in parts], ["Opening Part", "Repeated Part"])
        self.assertEqual([node.element_path for node in parts], [
            "/briefing[1]/part[1]", "/briefing[1]/part[2]",
        ])
        collection = self.nodes_by_name(document, "collection")[0]
        self.assertEqual(collection.label, "Supporting Material")
        values = [entry.value for entry in document.metadata]
        self.assertIn("ALPHA-7", values)
        self.assertIn("Gamma Observation", values)
        self.assertIn("files/ambiguous.pdf", values)
        leaf_nodes = to_section_leaf_nodes(document)
        flattened = []
        stack = list(leaf_nodes)
        while stack:
            node = stack.pop()
            if isinstance(node, Section):
                stack.extend(node.children)
            elif isinstance(node, Leaf):
                flattened.append(node)
        self.assertEqual(
            sorted(node.href for node in flattened),
            [
                "files/data-table.csv", "files/missing-notes.txt",
                "files/other.pdf", "files/overview.pdf",
            ],
        )

    def test_default_and_prefixed_namespaces_have_the_same_local_names(self):
        default_xml = (
            '<root xmlns="urn:example:ns"><doc href="a.pdf"><title>A</title></doc>'
            '</root>'
        )
        prefixed_xml = (
            '<p:root xmlns:p="urn:example:ns"><p:doc href="b.pdf">'
            '<p:title>B</p:title></p:doc></p:root>'
        )
        first = interpret_xml_file(self.write_xml("default.xml", default_xml),
                                   boundary=self.temp)
        second = interpret_xml_file(self.write_xml("prefixed.xml", prefixed_xml),
                                    boundary=self.temp)
        self.assertEqual(first.root.element_name, second.root.element_name)
        self.assertEqual(first.root.namespace, second.root.namespace)
        self.assertEqual(first.root.namespace, "urn:example:ns")
        self.assertEqual(self.nodes_by_name(first, "doc")[0].title, "A")
        self.assertEqual(self.nodes_by_name(second, "doc")[0].title, "B")
        self.assertTrue(self.nodes_by_name(first, "doc")[0].document_reference.is_clickable)
        self.assertTrue(self.nodes_by_name(second, "doc")[0].document_reference.is_clickable)

    def test_deeply_nested_and_repeated_sections_keep_order_and_paths(self):
        depth = 25
        nested = "<level>" * depth + '<doc href="docs/deep.pdf"><title>Deep</title></doc>' + "</level>" * depth
        repeated = (
            '<root xmlns="urn:example:deep">'
            '<part><title>First</title></part>'
            '<part><title>Second</title></part>'
            '<part><title>Third</title></part>'
            + nested + '</root>'
        )
        path = self.write_xml("deep.xml", repeated)
        document = interpret_xml_file(path, boundary=self.temp)
        self.assertTrue(document.ok)
        parts = self.nodes_by_name(document, "part")
        self.assertEqual([part.label for part in parts], ["First", "Second", "Third"])
        self.assertEqual([part.element_path for part in parts], [
            "/root[1]/part[1]", "/root[1]/part[2]", "/root[1]/part[3]",
        ])
        levels = self.nodes_by_name(document, "level")
        self.assertEqual(len(levels), depth)
        self.assertEqual(levels[0].element_path, "/root[1]/level[1]")
        self.assertEqual(levels[-1].element_path.count("/level["), depth)
        deep_doc = self.nodes_by_name(document, "doc")[0]
        self.assertTrue(deep_doc.document_reference.is_clickable)
        self.assertEqual(deep_doc.element_path.count("/level["), depth)

    def test_explicit_and_missing_titles_use_stable_label_priority(self):
        xml = (
            '<root xmlns="urn:example:titles">'
            '<section><leaf href="a.pdf"/></section>'
            '<section title="Explicit Attr"><leaf href="b.pdf"/></section>'
            '<section><title>Explicit Child</title><leaf href="c.pdf"/></section>'
            '<section name="Named Section"><leaf href="d.pdf">Direct Text</leaf></section>'
            '</root>'
        )
        document = interpret_xml_file(self.write_xml("titles.xml", xml), boundary=self.temp)
        sections = self.nodes_by_name(document, "section")
        self.assertEqual([section.label for section in sections], [
            "Section", "Explicit Attr", "Explicit Child", "Named Section",
        ])
        self.assertEqual([section.title for section in sections], [
            None, "Explicit Attr", "Explicit Child", None,
        ])
        leaves = self.nodes_by_name(document, "leaf")
        self.assertEqual([leaf.title for leaf in leaves], [None, None, None, None])
        self.assertIn("Leaf (href: a.pdf)", leaves[0].label)
        self.assertEqual(leaves[3].label, "Direct Text")

    def test_metadata_is_structural_and_never_normalizes_regulatory_fields(self):
        xml = (
            '<dossier xmlns="urn:example:metadata">'
            '<alpha-code>A-1</alpha-code><beta-value>Beta</beta-value>'
            '<event-date>2025-02-03</event-date>'
            '<section><title>Doc Section</title>'
            '<record href="docs/report.pdf"><title>Report</title></record>'
            '</section></dossier>'
        )
        path = self.write_xml("metadata.xml", xml)
        document = interpret_xml_file(path, boundary=self.temp)
        entries = document.metadata
        self.assertIn("A-1", [entry.value for entry in entries])
        self.assertIn("Beta", [entry.value for entry in entries])
        self.assertIn("2025-02-03", [entry.value for entry in entries])
        alpha = next(entry for entry in entries if entry.value == "A-1")
        self.assertEqual(alpha.label, "Alpha Code")
        self.assertEqual(alpha.source_element, "alpha-code")
        self.assertEqual(alpha.element_path, "/dossier[1]/alpha-code[1]")
        rendered = [entry.value for entry in entries]
        self.assertNotIn("Report", rendered)
        self.assertNotIn("Doc Section", rendered)
        self.assertFalse(any(entry.label in {"Fda Application Number"} for entry in entries))
        self.assertIsInstance(entries[0], MetadataEntry)

    def test_alternate_reference_attributes_and_ambiguous_paths(self):
        xml = (
            '<root xmlns="urn:example:refs">'
            '<item href="docs/href.pdf">Href</item>'
            '<item src="docs/src.pdf"/>'
            '<item file="docs/file.pdf"/>'
            '<item path="docs/path.pdf"/>'
            '<item source="docs/source.pdf"/>'
            '<item href="https://example.test/remote.pdf">Remote</item>'
            '<item schemaLocation="urn:example:ns docs/schema.xsd">Schema</item>'
            '<item dtd="util/dtd/example.dtd">DTD</item>'
            '<item stylesheet="style/regional.xsl">XSL</item>'
            '<item ID="anchor-one">ID</item>'
            '<item ref="#fragment">Fragment</item>'
            '<item ref="docs/ambiguous.pdf">Ref Path</item>'
            '<item note="docs/ambiguous-note.pdf">Note Path</item>'
            '<item checksum="deadbeef" title="A/B" operation="new">No Ref</item>'
            '</root>'
        )
        path = self.write_xml("m1/custom.xml", xml)
        document = interpret_xml_file(path, boundary=self.temp)
        self.assertTrue(document.ok)
        items = self.nodes_by_name(document, "item")
        clickable_values = [
            ref.value for node in items for ref in node.references if ref.is_clickable
        ]
        self.assertEqual(clickable_values, [
            "docs/href.pdf", "docs/src.pdf", "docs/file.pdf", "docs/path.pdf",
            "docs/source.pdf",
        ])
        remote = next(node for node in items if node.text == "Remote")
        remote_ref = next(ref for ref in remote.references if ref.kind == ReferenceKind.EXTERNAL_URL)
        self.assertFalse(remote_ref.is_clickable)
        schema = next(node for node in items if node.text == "Schema")
        schema_ref = next(ref for ref in schema.references if ref.kind == ReferenceKind.SCHEMA_REFERENCE)
        self.assertFalse(schema_ref.is_clickable)
        dtd = next(node for node in items if node.text == "DTD")
        dtd_ref = next(ref for ref in dtd.references if ref.kind == ReferenceKind.SCHEMA_REFERENCE)
        self.assertFalse(dtd_ref.is_clickable)
        stylesheet = next(node for node in items if node.text == "XSL")
        style_ref = next(
            ref for ref in stylesheet.references
            if ref.kind == ReferenceKind.STYLESHEET_REFERENCE
        )
        self.assertFalse(style_ref.is_clickable)
        internal = next(node for node in items if node.text == "ID")
        self.assertEqual(
            {ref.kind for ref in internal.references},
            {ReferenceKind.INTERNAL_IDENTIFIER},
        )
        fragment = next(node for node in items if node.text == "Fragment")
        self.assertEqual(
            {ref.kind for ref in fragment.references},
            {ReferenceKind.INTERNAL_IDENTIFIER},
        )
        ref_path = next(node for node in items if node.text == "Ref Path")
        self.assertEqual(
            {ref.kind for ref in ref_path.references if ref.attribute_local_name == "ref"},
            {ReferenceKind.AMBIGUOUS},
        )
        note_path = next(node for node in items if node.text == "Note Path")
        self.assertEqual(
            {ref.kind for ref in note_path.references},
            {ReferenceKind.AMBIGUOUS},
        )
        no_ref = next(node for node in items if node.text == "No Ref")
        self.assertEqual(no_ref.references, ())
        self.assertEqual(no_ref.attributes["checksum"], "deadbeef")
        self.assertEqual(no_ref.attributes["title"], "A/B")
        self.assertFalse(no_ref.document_reference is not None and no_ref.document_reference.is_clickable)

    def test_reference_classification_direct_api(self):
        source = self.temp / "0000" / "m1" / "doc.xml"
        boundary = self.temp / "0000"
        namespaced = classify_reference_attribute(
            "{http://www.w3.org/1999/xlink}href", "docs/cover.pdf",
            source_path=source, boundary=boundary,
            source_element="leaf", element_path="/root[1]/leaf[1]",
        )
        self.assertIsNotNone(namespaced)
        self.assertEqual(namespaced.attribute_local_name, "href")
        self.assertEqual(namespaced.kind, ReferenceKind.LOCAL_DOCUMENT)
        self.assertTrue(namespaced.is_clickable)
        self.assertEqual(namespaced.resolved_target, boundary / "m1" / "docs" / "cover.pdf")
        self.assertEqual(namespaced.source_element, "leaf")

        external = classify_reference_attribute("href", "https://example.test/a.pdf")
        self.assertEqual(external.kind, ReferenceKind.EXTERNAL_URL)
        self.assertFalse(external.is_clickable)
        schema = classify_reference_attribute(
            "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation",
            "urn:test ca.xsd",
        )
        self.assertEqual(schema.kind, ReferenceKind.SCHEMA_REFERENCE)
        self.assertFalse(schema.is_clickable)
        stylesheet = classify_reference_attribute("stylesheet", "style.xsl")
        self.assertEqual(stylesheet.kind, ReferenceKind.STYLESHEET_REFERENCE)
        self.assertFalse(stylesheet.is_clickable)
        self.assertEqual(
            classify_reference_attribute("ID", "anchor").kind,
            ReferenceKind.INTERNAL_IDENTIFIER,
        )
        ambiguous = classify_reference_attribute("note", "files/a.pdf")
        self.assertEqual(ambiguous.kind, ReferenceKind.AMBIGUOUS)
        self.assertFalse(ambiguous.is_clickable)
        self.assertIsNone(classify_reference_attribute("title", "A/B"))
        self.assertIsNone(classify_reference_attribute("checksum", "deadbeef"))

    def test_unsafe_absolute_and_escaping_paths_are_not_clickable(self):
        xml = (
            '<root xmlns="urn:example:paths">'
            '<item href="docs/safe.pdf">Safe</item>'
            '<item href="../inside.pdf">Inside Parent</item>'
            '<item href="../../outside.pdf">Outside</item>'
            '<item href="/absolute/file.pdf">Absolute</item>'
            '<item href="C:/absolute/file.pdf">Drive</item>'
            '<item href="docs/safe.pdf#page=2">Fragment</item>'
            '<item href="https://example.test/file.pdf">Remote</item>'
            '<item annotation="docs/ambiguous.pdf">Ambiguous</item>'
            '</root>'
        )
        sequence = self.temp / "0000"
        path = sequence / "m1" / "custom.xml"
        path.parent.mkdir(parents=True)
        path.write_text(xml, encoding="utf-8")
        document = interpret_xml_file(path, boundary=sequence)
        self.assertTrue(document.ok)
        by_text = {node.text: node for node in self.nodes_by_name(document, "item")}
        self.assertTrue(by_text["Safe"].document_reference.is_clickable)
        self.assertTrue(by_text["Inside Parent"].document_reference.is_clickable)
        self.assertEqual(
            by_text["Inside Parent"].document_reference.resolved_target,
            sequence / "inside.pdf",
        )
        self.assertFalse(by_text["Outside"].document_reference.is_clickable)
        self.assertFalse(by_text["Absolute"].document_reference.is_clickable)
        self.assertFalse(by_text["Drive"].document_reference.is_clickable)
        self.assertFalse(by_text["Fragment"].document_reference.is_clickable)
        self.assertEqual(
            by_text["Remote"].document_reference.kind,
            ReferenceKind.EXTERNAL_URL,
        )
        self.assertEqual(
            by_text["Ambiguous"].document_reference.kind,
            ReferenceKind.AMBIGUOUS,
        )
        self.assertFalse(by_text["Ambiguous"].document_reference.is_clickable)
        leaf_nodes = to_section_leaf_nodes(document, include_metadata=True)
        hrefs = []
        stack = list(leaf_nodes)
        while stack:
            node = stack.pop()
            if isinstance(node, Section):
                stack.extend(node.children)
            elif isinstance(node, Leaf):
                hrefs.append(node.href)
        self.assertEqual(sorted(hrefs), sorted(["docs/safe.pdf", "../inside.pdf"]))

    def test_malformed_xxe_oversized_and_direct_limit_handling(self):
        malformed = self.write_xml("malformed.xml", "<root><broken>")
        result = interpret_xml_file(malformed)
        self.assertFalse(result.ok)
        self.assertIsNone(result.root)
        self.assertTrue(any("parsed safely" in warning for warning in result.warnings))

        secret = self.temp / "secret.txt"
        secret.write_text("do-not-leak", encoding="utf-8")
        xxe = self.write_xml(
            "xxe.xml",
            '<!DOCTYPE root [<!ENTITY xxe SYSTEM "file:///{}">]>'
            '<root><value>&xxe;</value></root>'.format(secret.as_posix()),
        )
        result = interpret_xml_file(xxe)
        self.assertFalse(result.ok)
        combined = " ".join(result.warnings) + " ".join(
            entry.value for entry in result.metadata
        )
        self.assertNotIn("do-not-leak", combined)
        self.assertNotIn("secret.txt", combined)

        deep_file = self.write_xml("deep-file.xml", "<a>" * 140 + "</a>" * 140)
        result = interpret_xml_file(deep_file)
        self.assertFalse(result.ok)
        self.assertTrue(any("safe" in warning for warning in result.warnings))

        valid = self.write_xml("valid.xml", '<root><item href="a.pdf"/></root>')
        with patch(
            "regional_xml_interpreter.parse_xml",
            side_effect=InputLimitError("too large"),
        ):
            result = interpret_xml_file(valid)
        self.assertFalse(result.ok)
        self.assertTrue(any("exceeds safe limits" in warning for warning in result.warnings))

        root = ET.Element("root")
        current = root
        for _ in range(MAX_XML_DEPTH + 2):
            child = ET.SubElement(current, "level")
            current = child
        result = interpret_xml_root(root)
        self.assertFalse(result.ok)
        self.assertTrue(any("safe limits" in warning for warning in result.warnings))

    def test_source_is_unchanged_and_output_order_is_stable(self):
        path = self.write_xml("stable/payload.xml", SYNTHETIC_UNFAMILIAR_XML)
        original_bytes = path.read_bytes()
        original_mtime = path.stat().st_mtime_ns
        first = interpret_xml_file(path, boundary=path.parent)
        second = interpret_xml_file(path, boundary=path.parent)
        self.assertEqual(path.read_bytes(), original_bytes)
        self.assertEqual(path.stat().st_mtime_ns, original_mtime)
        self.assertTrue(first.ok)
        self.assertEqual(first, second)
        self.assertEqual(
            [node.element_path for node in walk_nodes(first)],
            [node.element_path for node in walk_nodes(second)],
        )
        self.assertEqual(
            [entry.element_path for entry in first.metadata],
            [entry.element_path for entry in second.metadata],
        )
        self.assertEqual(
            [reference.value for reference in first.references],
            [reference.value for reference in second.references],
        )

    def test_toc_payload_and_adapter_keep_metadata_and_unknown_structure(self):
        path = self.write_xml("adapter/unfamiliar.xml", SYNTHETIC_UNFAMILIAR_XML)
        document = interpret_xml_file(path, boundary=self.temp)
        nodes, rows, warnings = to_toc_payload(document)
        self.assertEqual(warnings, ())
        self.assertEqual(rows, document.metadata_rows())
        self.assertIn(("Alpha Code", "ALPHA-7"), rows)
        self.assertIn(("Beta Value", "Gamma Observation"), rows)
        self.assertIn(("Note", "files/ambiguous.pdf"), rows)
        self.assertEqual(len(nodes), 1)
        root = nodes[0]
        self.assertIsInstance(root, Section)
        self.assertEqual(root.name, "briefing")
        self.assertEqual(root.source_path, path)
        all_sections = []
        all_leaves = []
        stack = [root]
        while stack:
            current = stack.pop()
            if isinstance(current, Section):
                all_sections.append(current)
                stack.extend(current.children)
            elif isinstance(current, Leaf):
                all_leaves.append(current)
        self.assertIn("Opening Part", [section.title for section in all_sections])
        self.assertIn("Supporting Material", [section.title for section in all_sections])
        ambiguous_section = next(
            section for section in all_sections if section.title == "Ambiguous Item"
        )
        self.assertEqual(ambiguous_section.attributes["note"], "files/ambiguous.pdf")
        self.assertTrue(all(leaf.source_path == path for leaf in all_leaves))
        self.assertEqual(
            sorted(leaf.href for leaf in all_leaves),
            [
                "files/data-table.csv", "files/missing-notes.txt",
                "files/other.pdf", "files/overview.pdf",
            ],
        )
        with_metadata = to_section_leaf_nodes(document, include_metadata=True)
        self.assertEqual(len(with_metadata), 1)

    def test_engine_source_has_no_authority_specific_format_rules(self):
        import regional_xml_interpreter

        source = Path(regional_xml_interpreter.__file__).read_text(encoding="utf-8")
        for forbidden in (
            "fda-regional", "http://www.ich.org/fda", "eu-backbone",
            "europa.eu.int", "hcsc_ectd", "jp-regional", "m1/us", "m1/eu",
            "m1/ca", "m1/jp", "regional_adapters", "regional_detection",
        ):
            self.assertNotIn(forbidden, source)
        self.assertNotIn("PySide6", source)


if __name__ == "__main__":
    unittest.main()
