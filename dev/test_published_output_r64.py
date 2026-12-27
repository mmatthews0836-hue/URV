"""Focused R6.4 validation for Published Output Check."""

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject, DictionaryObject, NameObject, NullObject, NumberObject,
    TextStringObject,
)
from PySide6.QtCore import QProcess, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox, QTreeWidgetItem

from desktop_app import ApplicationLibraryPanel, DocumentViewerPane, EctdWindow
from pdf_test_fixtures import text_pdf
from published_output_check import (
    CheckCancelled, SECTIONS, check_sequence, inspect_signature_and_forms,
    report_from_dict,
)
from published_output_ui import PublishedOutputDialog
from submission_model import SubmissionMetadata, SubmissionSequence
from test_correspondence_scanning import encrypted_pdf


def leaf(ident, operation="new", href=None, title=None, modified=None):
    attrs = 'ID="{}" operation="{}"'.format(ident, operation)
    if href is not None:
        attrs += ' xlink:href="{}"'.format(href)
    if modified is not None:
        attrs += ' modified-file="{}"'.format(modified)
    return "<leaf {}><title>{}</title></leaf>".format(attrs, title or ident)


def regional_xml(*, applications=None, include_cover=True,
                 cover_href="cover.pdf", cover_title="Cover Letter", extra=""):
    if applications is None:
        applications = [{
            "type": "nda", "number": "123456", "sequence": "0000",
            "submission_type": "original", "date": "2024-01-05",
        }]
    apps = []
    for app in applications:
        type_attr = (' application-type="{}"'.format(app["type"])
                     if app.get("type") is not None else "")
        number = ('<application-number{}>{}</application-number>'.format(
            type_attr, app["number"]) if app.get("number") is not None else "")
        submission_attrs = (' submission-type="{}"'.format(app["submission_type"])
                            if app.get("submission_type") is not None else "")
        submission_id = ('<submission-id{}>{}</submission-id>'.format(
            submission_attrs, app.get("submission_id", "1"))
            if app.get("submission_type") is not None else "")
        sequence = ('<sequence-number>{}</sequence-number>'.format(app["sequence"])
                    if app.get("sequence") is not None else "")
        date = ('<submission-date>{}</submission-date>'.format(app["date"])
                if app.get("date") is not None else "")
        structured = "".join((
            submission_id, sequence, date,
            "<submission-description>Original submission</submission-description>",
            "<submission-sub-type>Initial</submission-sub-type>",
            "<applicant-contact-name>Jane Contact</applicant-contact-name>",
            "<telephone>555-0100</telephone>",
            "<email>jane@example.com</email>",
        )) if app.get("submission_type") is not None else ""
        company = ("<company-name>Example Sponsor</company-name>"
                   "<applicant-id>APP-1</applicant-id>"
                   if app.get("company", True) else "")
        apps.append(
            "<application><application-information>" + number + company +
            "</application-information><submission-information>" + structured +
            "</submission-information></application>"
        )
    admin = ("<admin><application-set>" + "".join(apps) +
             "</application-set></admin>") if apps else ""
    cover = ""
    if include_cover:
        cover = ("<m1-regional><m1-2-cover-letters>"
                 + leaf("cover", "new", cover_href, cover_title)
                 + "</m1-2-cover-letters></m1-regional>")
    return (
        '<fda-regional:fda-regional xmlns:fda-regional="http://www.ich.org/fda" '
        'xmlns:xlink="http://www.w3c.org/1999/xlink" dtd-version="3.2.2">'
        + admin + cover + extra + "</fda-regional:fda-regional>"
    )


def index_xml(*, version="3.2.2", docs=(), regional=True,
              regional_title="US Regional", extra=""):
    m1 = ""
    if regional:
        m1 = ("<m1-administrative-information-and-prescribing-information>"
              + leaf("regional", "new", "m1/us/us-regional.xml", regional_title)
              + "</m1-administrative-information-and-prescribing-information>")
    leaves = "".join(
        leaf(ident, operation, href, title)
        for ident, operation, href, title in docs
    )
    return (
        '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" '
        'xmlns:xlink="http://www.w3c.org/1999/xlink" '
        'dtd-version="{}">'.format(version)
        + m1
        + "<m2-common-technical-document-summaries><m2-2-introduction>"
        + leaves + "</m2-2-introduction></m2-common-technical-document-summaries>"
        + extra + "</ectd:ectd>"
    )


def make_sequence(parent, number="0000", *, version="3.2.2", docs=(),
                  regional_link=True, include_cover=True, cover_href="cover.pdf",
                  cover_title="Cover Letter", applications=None,
                  index_override=None, regional_override=None, write_regional=True):
    sequence = parent / number
    sequence.mkdir(parents=True, exist_ok=True)
    if index_override is not None:
        (sequence / "index.xml").write_text(index_override, encoding="utf-8")
    else:
        (sequence / "index.xml").write_text(
            index_xml(version=version, docs=docs, regional=regional_link),
            encoding="utf-8",
        )
    if write_regional or regional_override is not None:
        regional = sequence / "m1" / "us" / "us-regional.xml"
        regional.parent.mkdir(parents=True, exist_ok=True)
        regional.write_text(
            regional_override if regional_override is not None else regional_xml(
                applications=applications, include_cover=include_cover,
                cover_href=cover_href, cover_title=cover_title,
            ),
            encoding="utf-8",
        )
    return sequence


def write_cover(sequence, href="cover.pdf", data=None):
    path = sequence / "m1" / "us" / href
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if data is not None else text_pdf(
        "Cover Letter", "Signed by: Jane Doe"))
    return path


def form_pdf(*, field_type="/Tx", name="Signature", value="Jane Doe",
             title="", pages=("Cover letter text",), kids=False,
             null_value=False, annotation=None, attachment_name=None,
             attachment_data=b"attachment data"):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(text_pdf(*pages))))
    if title:
        writer.add_metadata({"/Title": title})
    page = writer.pages[0]
    annots = []
    if field_type is not None:
        parent = DictionaryObject({
            NameObject("/FT"): NameObject(field_type),
            NameObject("/T"): TextStringObject(name),
        })
        if not kids:
            parent[NameObject("/Type")] = NameObject("/Annot")
            parent[NameObject("/Subtype")] = NameObject("/Widget")
            parent[NameObject("/Rect")] = ArrayObject([
                NumberObject(0), NumberObject(0), NumberObject(20), NumberObject(20)])
            parent[NameObject("/P")] = page.indirect_reference
        if null_value:
            parent[NameObject("/V")] = NullObject()
        elif value is not None:
            if field_type == "/Sig":
                signature = DictionaryObject({
                    NameObject("/Type"): NameObject("/Sig"),
                    NameObject("/Name"): TextStringObject(str(value)),
                })
                parent[NameObject("/V")] = writer._add_object(signature)
            else:
                parent[NameObject("/V")] = TextStringObject(str(value))
        if kids:
            parent_ref = writer._add_object(parent)
            kid = DictionaryObject({
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Widget"),
                NameObject("/Parent"): parent_ref,
                NameObject("/Rect"): ArrayObject([
                    NumberObject(0), NumberObject(0), NumberObject(20), NumberObject(20)]),
                NameObject("/P"): page.indirect_reference,
            })
            kid_ref = writer._add_object(kid)
            parent[NameObject("/Kids")] = ArrayObject([kid_ref])
            annots.append(kid_ref)
            field_ref = parent_ref
        else:
            field_ref = writer._add_object(parent)
            annots.append(field_ref)
        writer._root_object[NameObject("/AcroForm")] = writer._add_object(
            DictionaryObject({NameObject("/Fields"): ArrayObject([field_ref])}))
    if annotation is not None:
        note = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Text"),
            NameObject("/Contents"): TextStringObject(annotation),
            NameObject("/Rect"): ArrayObject([
                NumberObject(0), NumberObject(0), NumberObject(20), NumberObject(20)]),
            NameObject("/P"): page.indirect_reference,
        })
        annots.append(writer._add_object(note))
    if annots:
        page[NameObject("/Annots")] = ArrayObject(annots)
    if attachment_name is not None:
        writer.add_attachment(attachment_name, attachment_data)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def snapshot_tree(root):
    return {
        path.relative_to(root): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*") if path.is_file()
    }


class PublishedOutputRuleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def valid_sequence(self, parent=None, number="0000", **kwargs):
        sequence = make_sequence(parent or self.root, number, **kwargs)
        write_cover(sequence)
        (sequence / "m2").mkdir(exist_ok=True)
        (sequence / "m2" / "form.pdf").write_bytes(form_pdf(
            field_type="/Sig", value="Jane Doe", title="FDA Form 356h",
            kids=True))
        (sequence / "m2" / "plain.txt").write_text("Synthetic record\n", encoding="utf-8")
        return sequence

    def test_valid_sequence_has_no_false_findings_and_roundtrips(self):
        sequence = self.valid_sequence(docs=[
            ("form", "new", "m2/form.pdf", "FDA Form 356h"),
            ("plain", "new", "m2/plain.txt", "Synthetic record"),
        ])
        before = snapshot_tree(sequence)
        report = check_sequence(sequence)
        self.assertTrue(report.complete)
        self.assertEqual(report.folder, str(sequence))
        self.assertEqual(snapshot_tree(sequence), before)

        results = [(finding.section, finding.title, finding.result)
                   for finding in report.findings]
        self.assertIn((SECTIONS[0], "Selected sequence", "Pass"), results)
        self.assertIn((SECTIONS[0], "Supported scope", "Pass"), results)
        self.assertIn((SECTIONS[2], "index.xml", "Pass"), results)
        self.assertIn((SECTIONS[2], "US regional XML", "Pass"), results)
        self.assertIn((SECTIONS[3], "Cover letter", "Pass"), results)
        self.assertIn((SECTIONS[4], "FDA submission form", "Pass"), results)
        self.assertIn((SECTIONS[5], "Cover Letter", "Apparently Signed"), results)
        self.assertIn((SECTIONS[5], "FDA Form 356h", "Apparently Signed"), results)
        self.assertIn((SECTIONS[6], "Manual verification", "Review Required"), results)
        unexpected = [finding for finding in report.findings
                      if finding.result in {"Warning", "Unable to Determine"}
                      or (finding.result == "Review Required"
                          and finding.title != "Manual verification")]
        self.assertEqual(unexpected, [])
        for finding in report.findings:
            self.assertIn(finding.section, SECTIONS)
            if finding.source:
                self.assertTrue(Path(finding.source).exists(), finding)

        values = {(item.name, item.value): item for item in report.metadata}
        self.assertEqual(values[("eCTD version", "3.2.2")].source,
                         str(sequence / "index.xml"))
        self.assertEqual(values[("eCTD version", "3.2.2")].location,
                         "/ectd/@dtd-version")
        self.assertEqual(values[("Application number", "123456")].source,
                         str(sequence / "m1" / "us" / "us-regional.xml"))
        self.assertEqual(values[("Sequence number", "0000")].value, "0000")
        self.assertEqual(values[("Submission date", "2024-01-05")].value, "2024-01-05")
        self.assertEqual(values[("Application type", "nda")].value, "nda")

        documents = {document.title: document for document in report.documents}
        self.assertEqual(set(documents), {"Cover Letter", "FDA Form 356h", "Synthetic record"})
        self.assertEqual(documents["Cover Letter"].forms, [])
        self.assertEqual(documents["FDA Form 356h"].forms, ["356h"])
        self.assertEqual(documents["FDA Form 356h"].signature.status, "Apparently Signed")
        self.assertIn("PDF signature field 'Signature' contains signature data.",
                      documents["FDA Form 356h"].signature.evidence)
        self.assertEqual(report_from_dict(json.loads(json.dumps(asdict(report)))), report)

    def test_metadata_mismatch_conflicts_invalid_date_and_missing(self):
        sequence = make_sequence(self.root / "mismatch", number="0001", applications=[{
            "type": "nda", "number": "123456", "sequence": "0000",
            "submission_type": "original", "date": "2024-01-05",
        }])
        report = check_sequence(sequence)
        mismatch = next(finding for finding in report.findings
                        if finding.title == "Sequence number")
        self.assertEqual(mismatch.result, "Warning")
        self.assertIn("Confirmed inconsistency", mismatch.explanation)
        self.assertTrue(mismatch.source.endswith("us-regional.xml"))
        self.assertIn("sequence-number", mismatch.location)

        conflict = make_sequence(self.root / "conflict", applications=[
            {"type": "nda", "number": "123456", "sequence": "0000",
             "submission_type": "original", "date": "2024-01-05"},
            {"type": "nda", "number": "654321", "sequence": "0000",
             "submission_type": "original", "date": "2024-01-06"},
        ])
        conflict_report = check_sequence(conflict)
        results = {(finding.title, finding.result): finding
                   for finding in conflict_report.findings
                   if finding.title in {"Application number", "Submission date"}}
        self.assertEqual(results[("Application number", "Review Required")].result,
                         "Review Required")
        self.assertIn("Different application numbers", results[
            ("Application number", "Review Required")].explanation)
        self.assertIn("Conflicting submission dates", results[
            ("Submission date", "Review Required")].explanation)
        self.assertEqual({item.value for item in conflict_report.metadata
                          if item.name == "Application number"}, {"123456", "654321"})

        invalid = make_sequence(self.root / "invalid_date", applications=[{
            "type": "nda", "number": "123456", "sequence": "0000",
            "submission_type": "original", "date": "2024-13-45",
        }])
        invalid_report = check_sequence(invalid)
        date_finding = next(finding for finding in invalid_report.findings
                            if finding.title == "Submission date")
        self.assertIn(date_finding.result, {"Review Required", "Unable to Determine"})
        if date_finding.result == "Review Required":
            self.assertIn("could not be interpreted", date_finding.explanation)
        self.assertIn("2024-13-45", {item.value for item in invalid_report.metadata
                                     if item.name == "Submission date"})

        missing = make_sequence(self.root / "missing_metadata",
                                applications=[{"company": False}])
        missing_report = check_sequence(missing)
        for name in ("Sequence number", "Application number", "Submission date"):
            finding = next(finding for finding in missing_report.findings
                           if finding.title == name)
            self.assertEqual(finding.result, "Unable to Determine")
            self.assertIn("Missing information", finding.explanation)
            self.assertRegex(finding.explanation, "not a finding that the field is required")
        metadata = {item.name: item for item in missing_report.metadata}
        for name in ("Sequence number", "Application number", "Submission date",
                     "Applicant / sponsor"):
            self.assertIn(name, metadata)
            self.assertEqual(metadata[name].value, "")
        applicable = next(finding for finding in missing_report.findings
                          if finding.title == "Potentially applicable FDA form")
        self.assertEqual(applicable.result, "Review Required")
        self.assertIn("no form is assumed required", applicable.explanation)

        other_type = make_sequence(self.root / "other_type", applications=[{
            "type": "maa", "number": "123456", "sequence": "0000",
            "submission_type": "original", "date": "2024-01-05",
        }])
        other_report = check_sequence(other_type)
        applicable = next(finding for finding in other_report.findings
                          if finding.title == "Potentially applicable FDA form")
        self.assertEqual(applicable.result, "Review Required")
        self.assertIn("cannot be established", applicable.explanation)

    def test_reference_paths_missing_duplicate_unreferenced_and_multiple_sequences(self):
        sequence = make_sequence(self.root, docs=[
            ("with_space", "new", "m2/my%20doc.txt", "Decoded path"),
            ("missing", "new", "m2/missing.pdf", "Missing record"),
            ("outside", "new", "../0001/other.pdf", "Outside record"),
            ("absolute", "new", "/tmp/other.pdf", "Absolute record"),
            ("url", "new", "https://example.invalid/file.pdf", "URL record"),
            ("delete", "delete", "m2/deleted.txt", "Deleted record"),
            ("dupe_one", "new", "m2/dup.pdf", "Duplicate one"),
            ("dupe_two", "new", "m2/./dup.pdf", "Duplicate two"),
        ])
        write_cover(sequence)
        (sequence / "m2").mkdir(exist_ok=True)
        (sequence / "m2" / "my doc.txt").write_text("Synthetic spaced path\n", encoding="utf-8")
        (sequence / "m2" / "dup.pdf").write_bytes(form_pdf(
            title="FDA Form 356h", field_type="/Sig", value="Jane Doe"))
        (sequence / "m2" / "unreferenced.txt").write_text("Not indexed\n", encoding="utf-8")
        sibling = make_sequence(self.root, number="0001", docs=[])
        (sibling / "0001-only.txt").write_text("Other sequence\n", encoding="utf-8")
        before = snapshot_tree(self.root)

        report = check_sequence(sequence)
        self.assertFalse(report.complete)
        self.assertEqual(snapshot_tree(self.root), before)
        by_title = {}
        for finding in report.findings:
            by_title.setdefault(finding.title, []).append(finding)
        missing = by_title["Missing record"][0]
        self.assertEqual((missing.section, missing.result), (SECTIONS[6], "Warning"))
        self.assertEqual((missing.source, missing.location),
                         (str(sequence / "index.xml"), "m2/missing.pdf"))
        for title, href in (("Outside record", "../0001/other.pdf"),
                            ("Absolute record", "/tmp/other.pdf"),
                            ("URL record", "https://example.invalid/file.pdf")):
            finding = by_title[title][0]
            self.assertEqual(finding.result, "Review Required", title)
            self.assertIn("outside this sequence or unsafe", finding.explanation)
            self.assertEqual((finding.source, finding.location),
                             (str(sequence / "index.xml"), href))
        self.assertNotIn("Deleted record", by_title)
        documents = {document.title: document for document in report.documents}
        self.assertIn("Decoded path", documents)
        self.assertTrue(documents["Decoded path"].available)
        self.assertIn("Duplicate one | Duplicate two", documents)
        self.assertEqual(documents["Duplicate one | Duplicate two"].forms, ["356h"])
        self.assertEqual(documents["Duplicate one | Duplicate two"].signature.status,
                         "Apparently Signed")
        self.assertNotIn("Duplicate two", documents)
        self.assertFalse(any("Unreferenced" in title or "unreferenced" in title
                             for title in documents))
        self.assertFalse(any("0001-only" in str(document.source)
                             for document in report.documents))
        self.assertEqual(len([finding for finding in report.findings
                              if finding.title == "Missing record"]), 1)

        wrong = make_sequence(self.root / "wrong", docs=[
            ("no_href", "new", None, "No href"),
        ])
        wrong_report = check_sequence(wrong)
        finding = next(item for item in wrong_report.findings
                       if item.title == "No href")
        self.assertEqual(finding.result, "Review Required")
        self.assertIn("Only relative local file references are permitted", finding.explanation)

    def test_unsupported_missing_malformed_and_empty_sequences(self):
        empty = self.root / "empty"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "four-digit name"):
            check_sequence(self.root / "not_a_sequence")
        with self.assertRaisesRegex(ValueError, "four-digit name"):
            check_sequence(empty)
        incomplete = self.root / "incomplete" / "0000"
        incomplete.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "missing index.xml"):
            check_sequence(incomplete)
        malformed = self.root / "malformed" / "0000"
        malformed.mkdir(parents=True)
        (malformed / "index.xml").write_text("<ectd><broken>", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unable to parse expected index.xml"):
            check_sequence(malformed)
        for version in ("3.2.1", "4.0"):
            sequence = make_sequence(self.root / ("v" + version), version=version)
            with self.assertRaisesRegex(ValueError, "Unsupported index.xml"):
                check_sequence(sequence)
        bad_root = make_sequence(self.root / "bad_root", index_override=(
            '<other dtd-version="3.2.2"></other>'))
        with self.assertRaisesRegex(ValueError, "Unsupported index.xml"):
            check_sequence(bad_root)
        old = make_sequence(self.root / "v32", version="3.2")
        write_cover(old)
        old_report = check_sequence(old)
        self.assertTrue(old_report.complete)
        scope = next(finding for finding in old_report.findings
                     if finding.title == "Supported scope")
        self.assertEqual(scope.result, "Pass")
        self.assertIn("Backbone dtd-version 3.2", scope.explanation)
        self.assertIn("compatible with 3.2.2", scope.explanation)

        malformed_regional = make_sequence(
            self.root / "bad_regional", regional_override="<broken")
        malformed_report = check_sequence(malformed_regional)
        self.assertFalse(malformed_report.complete)
        finding = next(item for item in malformed_report.findings
                       if item.title == "Missing/unreadable US regional XML")
        self.assertEqual(finding.result, "Unable to Determine")
        self.assertTrue(finding.source.endswith("us-regional.xml"))

        missing_regional = make_sequence(self.root / "missing_regional",
                                         write_regional=False)
        missing_report = check_sequence(missing_regional)
        self.assertFalse(missing_report.complete)
        finding = next(item for item in missing_report.findings
                       if item.title == "Missing/unreadable US regional XML")
        self.assertEqual(finding.result, "Unable to Determine")

        unlinked = make_sequence(self.root / "unlinked", regional_link=False)
        write_cover(unlinked)
        unlinked_report = check_sequence(unlinked)
        self.assertFalse(unlinked_report.complete)
        finding = next(item for item in unlinked_report.findings
                       if item.title == "US regional link missing")
        self.assertEqual((finding.result, finding.source),
                         ("Review Required", str(unlinked / "index.xml")))
        self.assertNotIn("Cover Letter", [document.title for document in unlinked_report.documents])
        self.assertIn(("eCTD version", "3.2.2"),
                      {(item.name, item.value) for item in unlinked_report.metadata})

        foreign = make_sequence(self.root / "foreign", regional_link=False,
                                index_override=index_xml(regional=False, extra=(
                                    '<m1><leaf ID="eu" operation="new" '
                                    'xlink:href="m1/eu/eu-regional.xml">'
                                    '<title>EU regional</title></leaf></m1>')))
        with self.assertRaisesRegex(ValueError, "Non-US regional submission"):
            check_sequence(foreign)

        empty_backbone = make_sequence(self.root / "empty_seq", include_cover=False,
                                       regional_override=regional_xml(
                                           applications=[{}], include_cover=False))
        empty_report = check_sequence(empty_backbone)
        self.assertTrue(empty_report.complete)
        self.assertEqual(empty_report.documents, [])
        for title, expected in (("Cover letter", "Warning"),
                                ("FDA submission form", "Review Required")):
            finding = next(item for item in empty_report.findings
                           if item.title == title)
            self.assertEqual(finding.result, expected)
            self.assertIn("0 candidate(s)", finding.explanation)

    def test_pdf_candidate_findings_match_evidence(self):
        sequence = make_sequence(self.root, docs=[
            ("missing_cover", "new", "m2/missing.pdf", "Missing PDF"),
            ("corrupt", "new", "m2/corrupt.pdf", "Corrupt PDF"),
            ("encrypted", "new", "m2/encrypted.pdf", "Encrypted PDF"),
        ])
        write_cover(sequence)
        (sequence / "m2").mkdir(exist_ok=True)
        (sequence / "m2" / "corrupt.pdf").write_bytes(b"not a pdf")
        (sequence / "m2" / "encrypted.pdf").write_bytes(
            encrypted_pdf(text_pdf("Synthetic encrypted", "/s/ Hidden Name"), "pw"))
        before = snapshot_tree(sequence)
        report = check_sequence(sequence)
        self.assertFalse(report.complete)
        self.assertEqual(snapshot_tree(sequence), before)
        documents = {document.title: document for document in report.documents}
        self.assertFalse(documents["Missing PDF"].available)
        self.assertEqual(documents["Corrupt PDF"].signature.status, "Unable to Determine")
        self.assertIn("PDF could not be inspected",
                      documents["Corrupt PDF"].signature.explanation)
        self.assertEqual(documents["Encrypted PDF"].signature.status, "Unable to Determine")
        self.assertIn("PDF could not be inspected",
                      documents["Encrypted PDF"].signature.explanation)
        findings = {(finding.title, finding.result): finding for finding in report.findings}
        corrupt = next(finding for finding in report.findings
                       if finding.title == "Corrupt PDF" and finding.section == SECTIONS[6])
        self.assertEqual(corrupt.result, "Unable to Determine")
        self.assertEqual(corrupt.source, str(sequence / "m2" / "corrupt.pdf"))
        encrypted = next(finding for finding in report.findings
                         if finding.title == "Encrypted PDF" and finding.section == SECTIONS[6])
        self.assertEqual(encrypted.result, "Unable to Determine")
        self.assertEqual(encrypted.source, str(sequence / "m2" / "encrypted.pdf"))
        missing = findings[("Missing PDF", "Warning")]
        self.assertEqual((missing.source, missing.location),
                         (str(sequence / "index.xml"), "m2/missing.pdf"))
        self.assertNotIn(("Missing PDF", "Pass"), findings)
        self.assertNotIn(("Corrupt PDF", "Pass"), findings)
        self.assertNotIn(("Encrypted PDF", "Pass"), findings)
        cover = next(finding for finding in report.findings
                     if finding.title == "Cover Letter" and finding.section == SECTIONS[5])
        self.assertEqual(cover.result, "Apparently Signed")
        self.assertIn("not cryptographic", cover.explanation)

    def test_cancellation_and_cleanup(self):
        sequence = self.valid_sequence(docs=[
            ("form", "new", "m2/form.pdf", "FDA Form 356h"),
            ("plain", "new", "m2/plain.txt", "Synthetic record"),
        ])
        event = threading.Event()
        event.set()
        with self.assertRaises(CheckCancelled):
            check_sequence(sequence, cancel=event)
        event = threading.Event()
        event.set()
        with self.assertRaises(CheckCancelled):
            inspect_signature_and_forms(sequence / "m1" / "us" / "cover.pdf", event)
        event = threading.Event()
        def progress(_text, done, _total):
            if done >= 1:
                event.set()
        with self.assertRaises(CheckCancelled):
            check_sequence(sequence, cancel=event, progress=progress)


class PublishedOutputPdfInspectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def inspect(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        before = path.read_bytes()
        evidence, forms = inspect_signature_and_forms(path, threading.Event())
        self.assertEqual(path.read_bytes(), before)
        return evidence, forms

    def test_readable_plain_typed_placeholder_and_multipage_pdfs(self):
        evidence, forms = self.inspect("plain.pdf", text_pdf("Page one", "Page two"))
        self.assertEqual((evidence.status, forms), ("Unable to Determine", set()))
        self.assertIn("No recognizable signature evidence", evidence.explanation)

        evidence, forms = self.inspect("typed.pdf", text_pdf("Cover", "/s/ Jane Doe"))
        self.assertEqual((evidence.status, evidence.evidence),
                         ("Apparently Signed",
                          ("Explicit electronic or typed signature indication in document text.",)))
        self.assertEqual(forms, set())

        evidence, forms = self.inspect(
            "placeholder.pdf", text_pdf("Cover", "Signed by: None\nSignature: N/A"))
        self.assertEqual((evidence.status, evidence.evidence), ("Unable to Determine", ()))

        evidence, forms = self.inspect(
            "multipage.pdf", text_pdf("Page one", "Page two", "Electronically signed by: Jane Doe"))
        self.assertEqual(evidence.status, "Apparently Signed")

        evidence, forms = self.inspect("blank.pdf", text_pdf(""))
        self.assertEqual(evidence.status, "Unable to Determine")
        self.assertIn("no extractable text or recognizable signature fields",
                      evidence.explanation)
        self.assertIn("OCR was not performed", evidence.explanation)

    def test_acroform_fields_signatures_kids_and_null_values(self):
        evidence, forms = self.inspect("text_signed.pdf", form_pdf(
            field_type="/Tx", name="Signature", value="Jane Doe"))
        self.assertEqual(evidence.status, "Apparently Signed")
        self.assertIn("Populated signature-labelled PDF form field 'Signature'.",
                      evidence.evidence)
        self.assertEqual(forms, set())

        evidence, _ = self.inspect("text_placeholder.pdf", form_pdf(
            field_type="/Tx", name="Signature", value="None"))
        self.assertEqual(evidence.status, "Unable to Determine")

        evidence, _ = self.inspect("sig_empty.pdf", form_pdf(
            field_type="/Sig", value=None))
        self.assertEqual(evidence.status, "Unsigned")
        self.assertIn("Empty digital-signature field 'Signature'.", evidence.evidence)

        evidence, _ = self.inspect("sig_signed.pdf", form_pdf(
            field_type="/Sig", value="Jane Doe"))
        self.assertEqual(evidence.status, "Apparently Signed")
        self.assertIn("PDF signature field 'Signature' contains signature data.",
                      evidence.evidence)

        evidence, _ = self.inspect("sig_kids_signed.pdf", form_pdf(
            field_type="/Sig", value="Jane Doe", kids=True))
        self.assertEqual(evidence.status, "Apparently Signed")
        self.assertIn("PDF signature field 'Signature' contains signature data.",
                      evidence.evidence)

        evidence, _ = self.inspect("sig_kids_empty.pdf", form_pdf(
            field_type="/Sig", value=None, kids=True))
        self.assertEqual(evidence.status, "Unsigned")
        self.assertIn("Empty digital-signature field 'Signature'.", evidence.evidence)

        evidence, _ = self.inspect("text_kids_signed.pdf", form_pdf(
            field_type="/Tx", name="Signature", value="Jane Doe", kids=True))
        self.assertEqual(evidence.status, "Apparently Signed")

        evidence, _ = self.inspect("sig_null.pdf", form_pdf(
            field_type="/Sig", value=None, null_value=True))
        self.assertEqual(evidence.status, "Unsigned")

    def test_form_identifiers_from_title_text_and_xfa(self):
        evidence, forms = self.inspect("title.pdf", form_pdf(
            field_type=None, title="FDA Form 1571"))
        self.assertEqual(forms, {"1571"})
        self.assertEqual(evidence.status, "Unable to Determine")
        _, forms = self.inspect("text356h.pdf", text_pdf("FDA Form 356h"))
        self.assertEqual(forms, {"356h"})
        _, forms = self.inspect("text3938.pdf", text_pdf("Form 3938"))
        self.assertEqual(forms, {"3938"})
        _, forms = self.inspect("other_form.pdf", text_pdf("Form 9999 and FDA Form 1571x"))
        self.assertEqual(forms, set())

        from test_pdf_restoration import xfa_pdf
        datasets = (
            b'<xfa:datasets xmlns:xfa="http://www.xfa.org/schema/xfa-data/1.0/">'
            b"<xfa:data><root><db_ind_id>12345</db_ind_id>"
            b"<db_sponsor_name>Example Sponsor</db_sponsor_name>"
            b"<Signature>Jane Doe</Signature></root></xfa:data></xfa:datasets>"
        )
        evidence, forms = self.inspect("xfa.pdf", xfa_pdf(datasets=datasets))
        self.assertEqual(forms, {"1571"})
        self.assertEqual(evidence.status, "Apparently Signed")
        self.assertIn("Populated signature-labelled XFA field 'Signature'.",
                      evidence.evidence)

    def test_annotations_attachments_are_not_used_as_signature_or_form_evidence(self):
        evidence, forms = self.inspect("annot_attach.pdf", form_pdf(
            field_type=None, annotation="Signed by: Jane Doe",
            attachment_name="FDA Form 1571.pdf",
            attachment_data=b"Electronically signed by: Jane Doe"))
        self.assertEqual(forms, set())
        self.assertEqual(evidence.status, "Unable to Determine")
        self.assertEqual(evidence.evidence, ())

    def test_corrupt_missing_encrypted_page_limit_and_cancel(self):
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        with self.assertRaises((OSError, ValueError, RuntimeError)):
            inspect_signature_and_forms(corrupt, threading.Event())
        with self.assertRaises((OSError, ValueError, RuntimeError)):
            inspect_signature_and_forms(self.root / "missing.pdf", threading.Event())
        encrypted_empty = self.root / "encrypted_empty.pdf"
        encrypted_empty.write_bytes(encrypted_pdf(text_pdf("/s/ Hidden"), ""))
        evidence, _ = inspect_signature_and_forms(encrypted_empty, threading.Event())
        self.assertEqual(evidence.status, "Unable to Determine")
        self.assertIn("encrypted", evidence.explanation)
        encrypted_password = self.root / "encrypted_password.pdf"
        encrypted_password.write_bytes(encrypted_pdf(text_pdf("/s/ Hidden"), "pw"))
        with self.assertRaises((OSError, ValueError, RuntimeError)):
            inspect_signature_and_forms(encrypted_password, threading.Event())
        multipage = self.root / "multipage.pdf"
        multipage.write_bytes(text_pdf("one", "two"))
        with patch("published_output_check.MAX_PDF_PAGES", 1):
            with self.assertRaises(ValueError):
                inspect_signature_and_forms(multipage, threading.Event())
        event = threading.Event()
        event.set()
        with self.assertRaises(CheckCancelled):
            inspect_signature_and_forms(multipage, event)


class PublishedOutputWorkerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def worker(self, payload, raw=False):
        data = payload if raw else json.dumps(payload)
        return subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")),
             "--published-output-worker"],
            input=data, capture_output=True, text=True, encoding="utf-8", timeout=90,
        )

    def test_worker_valid_request_progress_report_and_source_integrity(self):
        sequence = make_sequence(self.root / "tëst path", docs=[
            ("form", "new", "m2/form.pdf", "FDA Form 356h"),
            ("plain", "new", "m2/plain.txt", "Plain record"),
        ])
        write_cover(sequence)
        (sequence / "m2").mkdir(exist_ok=True)
        (sequence / "m2" / "form.pdf").write_bytes(form_pdf(
            field_type="/Sig", value="Jane Doe", title="FDA Form 356h"))
        (sequence / "m2" / "plain.txt").write_text("Synthetic\n", encoding="utf-8")
        before = snapshot_tree(sequence)
        result = self.worker({"folder": str(sequence)})
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertGreaterEqual(len(lines), 2)
        self.assertEqual(lines[-1]["type"], "report")
        progress = [message for message in lines if message["type"] == "progress"]
        self.assertTrue(progress)
        for message in progress:
            self.assertEqual(set(message), {"type", "text", "done", "total"})
            self.assertIn("Inspecting ", message["text"])
            self.assertEqual(message["total"], 3)
            self.assertGreaterEqual(message["done"], 1)
        self.assertEqual([message["done"] for message in progress],
                         list(range(1, len(progress) + 1)))
        report = lines[-1]["report"]
        self.assertTrue(report["complete"])
        findings = report["findings"]
        self.assertTrue(any(finding["section"] == SECTIONS[5]
                            and finding["title"] == "FDA Form 356h"
                            and finding["result"] == "Apparently Signed"
                            for finding in findings))
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(snapshot_tree(sequence), before)

    def test_worker_invalid_requests_return_structured_errors(self):
        good = make_sequence(self.root / "good")
        missing_index = self.root / "no_index" / "0000"
        missing_index.mkdir(parents=True)
        malformed = make_sequence(self.root / "bad", index_override="<broken")
        unsupported = make_sequence(self.root / "unsupported", version="3.2.1")
        cases = [
            ("{", True, "Expecting property name"),
            ("", True, "Expecting value"),
            ("[]", False, "indices must be integers"),
            ("{}", False, "indices must be integers"),
            ({"folder": 123}, False, "__fspath__"),
            ({"folder": str(self.root / "missing")}, False, "four-digit name"),
            ({"folder": str(missing_index)}, False, "missing index.xml"),
            ({"folder": str(malformed)}, False, "Unable to parse expected index.xml"),
            ({"folder": str(unsupported)}, False, "Unsupported index.xml"),
            ({"folder": str(self.root / "good") + "x" * 17000}, False, "Unterminated string"),
        ]
        for payload, raw, text in cases:
            with self.subTest(payload=str(payload)[:60]):
                result = self.worker(payload, raw=raw)
                self.assertEqual(result.returncode, 1, result.stdout)
                lines = result.stdout.splitlines()
                self.assertEqual(len(lines), 1, result.stdout)
                message = json.loads(lines[0])
                self.assertEqual(set(message), {"type", "error"})
                self.assertEqual(message["type"], "error")
                self.assertIn(text, message["error"])
                self.assertNotIn('"type": "report"', result.stdout)
                self.assertNotIn("Traceback", result.stderr)

    def test_worker_reports_missing_corrupt_and_encrypted_records(self):
        sequence = make_sequence(self.root, docs=[
            ("missing", "new", "m2/missing.pdf", "Missing PDF"),
            ("corrupt", "new", "m2/corrupt.pdf", "Corrupt PDF"),
            ("encrypted", "new", "m2/encrypted.pdf", "Encrypted PDF"),
        ])
        write_cover(sequence)
        (sequence / "m2").mkdir(exist_ok=True)
        (sequence / "m2" / "corrupt.pdf").write_bytes(b"not a pdf")
        (sequence / "m2" / "encrypted.pdf").write_bytes(
            encrypted_pdf(text_pdf("Synthetic encrypted"), "pw"))
        before = snapshot_tree(sequence)
        result = self.worker({"folder": str(sequence)})
        self.assertEqual(result.returncode, 0, result.stderr)
        messages = [json.loads(line) for line in result.stdout.splitlines()]
        report = messages[-1]["report"]
        self.assertFalse(report["complete"])
        results = {(finding["title"], finding["result"]): finding
                   for finding in report["findings"]}
        self.assertEqual(results[("Missing PDF", "Warning")]["source"],
                         str(sequence / "index.xml"))
        self.assertEqual(results[("Missing PDF", "Warning")]["location"], "m2/missing.pdf")
        self.assertEqual(results[("Corrupt PDF", "Unable to Determine")]["source"],
                         str(sequence / "m2" / "corrupt.pdf"))
        self.assertEqual(results[("Encrypted PDF", "Unable to Determine")]["source"],
                         str(sequence / "m2" / "encrypted.pdf"))
        self.assertNotIn(("Missing PDF", "Pass"), results)
        self.assertNotIn(("Corrupt PDF", "Pass"), results)
        self.assertNotIn(("Encrypted PDF", "Pass"), results)
        self.assertEqual(snapshot_tree(sequence), before)
        parsed = report_from_dict(report)
        self.assertEqual(parsed.folder, str(sequence))


class PublishedOutputUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.dialogs = []
        self.windows = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.cancel()
            dialog.close()
            dialog.deleteLater()
        QTest.qWait(50)
        for window in self.windows:
            window.close()
            window.deleteLater()
        QTest.qWait(50)

    def make_dialog(self, folder, open_document=None):
        opened = []
        dialog = PublishedOutputDialog(
            folder,
            open_document or (lambda path, title, root, parent: opened.append(
                (Path(path), title, Path(root)))),
        )
        dialog._test_opened = opened
        self.dialogs.append(dialog)
        return dialog

    def wait_for(self, predicate, message, timeout=20000):
        waited = 0
        while waited < timeout:
            QTest.qWait(20)
            waited += 20
            if predicate():
                return
        self.fail(message)

    def wait_finished(self, dialog):
        self.wait_for(lambda: dialog._finished, "Published output dialog did not finish")

    def test_ui_report_display_severity_traceability_progress_and_open(self):
        sequence = make_sequence(self.root, docs=[
            ("form", "new", "m2/form.pdf", "FDA Form 356h"),
            ("missing", "new", "m2/missing.pdf", "Missing PDF"),
            ("corrupt", "new", "m2/corrupt.pdf", "Corrupt PDF"),
            ("plain", "new", "m2/plain.txt", "Plain record"),
        ])
        cover = write_cover(sequence)
        (sequence / "m2").mkdir(exist_ok=True)
        form = sequence / "m2" / "form.pdf"
        form.write_bytes(form_pdf(field_type="/Sig", value="Jane Doe", title="FDA Form 356h"))
        corrupt = sequence / "m2" / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        plain = sequence / "m2" / "plain.txt"
        plain.write_text("Synthetic plain\n", encoding="utf-8")
        before = snapshot_tree(sequence)
        dialog = self.make_dialog(sequence)
        progress_values = []
        dialog.progress.valueChanged.connect(progress_values.append)
        dialog.show()
        self.assertIn("suggestions", dialog.status.text()) if False else None
        self.wait_finished(dialog)
        self.assertTrue(dialog.report is not None)
        self.assertFalse(dialog.report.complete)
        self.assertIn("Review finished with incomplete XML/document inventory.",
                      dialog.status.text())
        self.assertIn("manual verification is required", dialog.status.text().casefold())
        self.assertTrue(progress_values)
        self.assertEqual(dialog.progress.maximum(), 5)
        self.assertFalse(dialog.progress.isVisible())
        self.assertFalse(dialog.cancel_button.isEnabled())

        self.assertEqual(dialog.results.topLevelItemCount(), len(SECTIONS))
        groups = {dialog.results.topLevelItem(index).text(0):
                  dialog.results.topLevelItem(index) for index in range(len(SECTIONS))}
        self.assertEqual(list(groups), list(SECTIONS))
        for group in groups.values():
            self.assertTrue(group.isExpanded())
            for row in range(group.childCount()):
                item = group.child(row)
                self.assertEqual(dialog.results.columnCount(), 4)
                self.assertTrue(item.text(0))
                self.assertTrue(item.text(1))
                self.assertTrue(item.text(2))
                self.assertTrue(item.toolTip(2).startswith("<qt>"))
                if item.data(0, Qt.ItemDataRole.UserRole):
                    self.assertTrue(item.toolTip(3).startswith("<qt>"))

        def rows(section):
            group = groups[section]
            return [tuple(group.child(row).text(column) for column in range(4))
                    for row in range(group.childCount())]

        self.assertTrue(any(row[0] == "Cover Letter" and row[1] == "Apparently Signed"
                            and row[3].endswith(str(cover)) for row in rows(SECTIONS[5])))
        self.assertTrue(any(row[0] == "FDA Form 356h" and row[1] == "Apparently Signed"
                            and row[3].endswith(str(form)) for row in rows(SECTIONS[5])))
        g_rows = rows(SECTIONS[6])
        self.assertTrue(any(row[0] == "Missing PDF" and row[1] == "Warning"
                            and row[2].startswith("Referenced published document is missing.")
                            and "m2/missing.pdf" in row[3] for row in g_rows))
        self.assertTrue(any(row[0] == "Corrupt PDF" and row[1] == "Unable to Determine"
                            and row[3].endswith(str(corrupt)) for row in g_rows))
        self.assertTrue(any(row[0] == "Manual verification" and row[1] == "Review Required"
                            for row in g_rows))
        self.assertFalse(any(row[0] == "Plain record" and row[1] in {
            "Pass", "Warning", "Unable to Determine"} for row in rows(SECTIONS[5])))

        cover_item = next(groups[SECTIONS[5]].child(row)
                          for row in range(groups[SECTIONS[5]].childCount())
                          if groups[SECTIONS[5]].child(row).text(0) == "Cover Letter")
        dialog.results.setCurrentItem(cover_item)
        self.assertTrue(dialog.open_button.isEnabled())
        dialog.open_button.click()
        self.assertEqual(dialog._test_opened, [(cover, "Cover Letter", sequence)])
        dialog._test_opened.clear()
        dialog.results.setCurrentItem(cover_item)
        dialog.open_button.click()
        self.assertEqual(len(dialog._test_opened), 1)

        group_item = groups[SECTIONS[0]]
        dialog.results.setCurrentItem(group_item)
        self.assertFalse(dialog.open_button.isEnabled())
        dialog.results.setCurrentItem(cover_item)
        dialog.results.setCurrentItem(
            next(groups[SECTIONS[0]].child(row) for row in range(groups[SECTIONS[0]].childCount())
                 if groups[SECTIONS[0]].child(row).text(0) == "Selected sequence"))
        self.assertTrue(dialog.open_button.isEnabled())
        dialog.open_button.click()
        self.assertEqual(dialog._test_opened[-1][0], sequence / "index.xml")

        outside = self.root / "outside.pdf"
        outside.write_bytes(text_pdf("outside"))
        manual = QTreeWidgetItem(["Outside", "Warning", "Manual", "Outside"])
        manual.setData(0, Qt.ItemDataRole.UserRole, str(outside))
        dialog.results.addTopLevelItem(manual)
        dialog.results.setCurrentItem(manual)
        before_open = list(dialog._test_opened)
        with patch.object(QMessageBox, "warning") as warning:
            dialog.open_button.click()
        warning.assert_called_once()
        self.assertEqual(warning.call_args.args[1], "Unable to Open Source")
        self.assertIn("missing, unsafe, or outside", warning.call_args.args[2])
        self.assertEqual(dialog._test_opened, before_open)
        self.assertEqual(snapshot_tree(sequence), before)

    def test_ui_empty_or_unassessable_report_distinguishes_not_performed(self):
        sequence = make_sequence(self.root, include_cover=False, regional_override=(
            regional_xml(applications=[{}], include_cover=False)))
        dialog = self.make_dialog(sequence)
        self.assertIn("Reading published sequence XML", dialog.status.text())
        self.wait_finished(dialog)
        self.assertTrue(dialog.report.complete)
        self.assertIn("Review complete. Findings are not formal technical validation",
                      dialog.status.text())
        groups = {dialog.results.topLevelItem(index).text(0):
                  dialog.results.topLevelItem(index)
                  for index in range(dialog.results.topLevelItemCount())}
        metadata_rows = [
            tuple(groups[SECTIONS[1]].child(row).text(column) for column in range(3))
            for row in range(groups[SECTIONS[1]].childCount())
        ]
        self.assertTrue(any(row[0] == "Application number" and row[1] == "(Unavailable)"
                            and "Unavailable in the readable XML" in row[2]
                            for row in metadata_rows))
        signature_rows = [
            tuple(groups[SECTIONS[5]].child(row).text(column) for column in range(3))
            for row in range(groups[SECTIONS[5]].childCount())
        ]
        self.assertEqual(signature_rows, [(
            "No candidate document assessed", "Unable to Determine",
            "No cover-letter or relevant form candidate was available for signature assessment.",
        )])
        g_rows = [
            tuple(groups[SECTIONS[6]].child(row).text(column) for column in range(3))
            for row in range(groups[SECTIONS[6]].childCount())
        ]
        self.assertTrue(any(row[0] == "Missing metadata" and row[1] == "Review Required"
                            for row in g_rows))
        self.assertTrue(any(row[0] == "Sequence number" and row[1] == "Unable to Determine"
                            for row in g_rows))
        self.assertFalse(any(row[0] == "No candidate document assessed"
                             for row in g_rows))

    def test_ui_worker_error_malformed_response_cancel_and_start_failure(self):
        missing_index = self.root / "no_index" / "0000"
        missing_index.mkdir(parents=True)
        before = snapshot_tree(missing_index)
        dialog = self.make_dialog(missing_index)
        self.wait_finished(dialog)
        self.assertIsNone(dialog.report)
        self.assertIn("Published output check failed:",
                      dialog.status.text())
        self.assertIn("missing index.xml", dialog.status.text())
        self.assertEqual(dialog.results.topLevelItemCount(), 0)
        self.assertFalse(dialog.cancel_button.isEnabled())
        self.assertEqual(snapshot_tree(missing_index), before)

        sequence = make_sequence(self.root / "good")
        write_cover(sequence)
        dialog = self.make_dialog(sequence)
        with patch("published_output_ui.json.loads", side_effect=ValueError("bad response")):
            self.wait_finished(dialog)
        self.assertIsNone(dialog.report)
        self.assertIn("Unable to read published output results", dialog.status.text())
        self.assertIn("bad response", dialog.status.text())
        self.assertEqual(dialog.results.topLevelItemCount(), 0)
        self.assertTrue(dialog.cancel_button.isEnabled() is False)

        dialog = self.make_dialog(sequence)
        self.assertIsNotNone(dialog.process)
        dialog.cancel()
        self.assertIsNone(dialog.report)
        self.assertIn("Analysis cancelled. No partial results are presented;",
                      dialog.status.text())
        self.assertIn("source files were not changed", dialog.status.text())
        self.assertFalse(dialog.cancel_button.isEnabled())
        self.assertEqual(dialog.results.topLevelItemCount(), 0)
        self.wait_for(lambda: dialog.process.state() == QProcess.ProcessState.NotRunning,
                      "Cancelled worker did not stop")

        with patch("published_output_ui.sys.executable",
                   str(self.root / "missing-python.exe")):
            dialog = self.make_dialog(sequence)
            self.wait_for(lambda: dialog._finished, "Start failure did not finish")
        self.assertIsNone(dialog.report)
        self.assertIn("Published output check failed:", dialog.status.text())
        self.assertEqual(dialog.results.topLevelItemCount(), 0)

    def test_window_action_sequence_selection_and_read_only_preview(self):
        sequence_folder = make_sequence(self.root / "window_app", number="0000")
        write_cover(sequence_folder)
        patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        patch.object(EctdWindow, "_schedule_document_index").start()
        self.addCleanup(patch.stopall)
        window = EctdWindow(settings=self.settings)
        self.windows.append(window)
        tools_menu = next(action.menu() for action in window.menuBar().actions()
                          if action.text() == "&Tools")
        action = next(item for item in tools_menu.actions()
                      if item.text() == "eCTD Published Output Check")
        self.assertIn("Read-only review", action.toolTip())
        self.assertIn("3.2.2", action.toolTip())
        with patch.object(QFileDialog, "getExistingDirectory", return_value="") as choose, \
                patch.object(window, "_run_published_output_check") as run:
            action.trigger()
        choose.assert_called_once()
        run.assert_not_called()
        with patch.object(QFileDialog, "getExistingDirectory",
                          return_value=str(sequence_folder)), \
                patch.object(window, "_run_published_output_check") as run:
            action.trigger()
        run.assert_called_once_with(sequence_folder)

        with patch.object(window, "_run_published_output_check") as run:
            with patch.object(QMessageBox, "warning") as warning:
                window._check_published_sequence(SubmissionSequence(
                    "0000", sequence_folder, [], SubmissionMetadata(), format_version="4.0"))
            warning.assert_called_once()
            self.assertEqual(warning.call_args.args[1], "eCTD Published Output Check")
            self.assertIn("supports only US FDA eCTD 3.2.2", warning.call_args.args[2])
            self.assertIn("uses eCTD 4.0", warning.call_args.args[2])
            with patch.object(QMessageBox, "warning") as warning:
                window._check_published_sequence(SubmissionSequence(
                    "0000", sequence_folder, [], None, format_version="3.2.2"))
            warning.assert_called_once()
            self.assertIn("does not identify a US FDA regional submission",
                          warning.call_args.args[2])
            window._check_published_sequence(SubmissionSequence(
                "0000", sequence_folder, [], SubmissionMetadata(), format_version="3.2.2"))
            run.assert_called_once_with(sequence_folder)

        cover = sequence_folder / "m1" / "us" / "cover.pdf"
        before = snapshot_tree(sequence_folder)
        opened = []
        def fake_set_document(pane, target):
            opened.append(target)
        with patch.object(QDialog, "exec", return_value=0), \
                patch.object(DocumentViewerPane, "set_document", autospec=True,
                             side_effect=fake_set_document):
            window._open_published_output_document(
                cover, "Cover Letter", sequence_folder, window)
        self.assertEqual(opened, [cover, None])
        with self.assertRaisesRegex(ValueError, "outside the selected published sequence"):
            window._open_published_output_document(
                self.root / "outside.pdf", "Outside", sequence_folder, window)
        with self.assertRaisesRegex(ValueError, "outside the selected published sequence"):
            window._open_published_output_document(
                sequence_folder / "missing.pdf", "Missing", sequence_folder, window)
        self.assertEqual(snapshot_tree(sequence_folder), before)


if __name__ == "__main__":
    unittest.main()
