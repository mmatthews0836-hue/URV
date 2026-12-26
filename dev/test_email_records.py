import io
import struct
import tempfile
import unittest
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch

from container_records import read_contained_record
from email_records import read_email


def _msg_fixture() -> bytes:
    """Create a small compound file containing an Outlook message and one attachment."""
    free, end, fat_sector = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD
    timestamp = datetime(2024, 1, 2, 12, tzinfo=timezone.utc)
    ticks = int((timestamp - datetime(1601, 1, 1, tzinfo=timezone.utc)).total_seconds() * 10_000_000)
    def text(value):
        return (value + "\0").encode("utf-16-le")
    streams = {
        "__properties_version1.0": b"\0" * 32 + struct.pack("<IIQ", 0x00390040, 0, ticks),
        "__substg1.0_0C1A001F": text("Sender"),
        "__substg1.0_0E04001F": text("Recipient"),
        "__substg1.0_0037001F": text("Fixture subject"),
        "__substg1.0_1000001F": text("Fixture body"),
    }
    attachment_streams = {
        "__substg1.0_3707001F": text("document.pdf"),
        "__substg1.0_37010102": b"%PDF-1.4",
    }
    storage = "__attach_version1.0_#00000000"
    entries = [("Root Entry", 5, None)]
    entries.extend((name, 2, data) for name, data in streams.items())
    storage_index = len(entries)
    entries.append((storage, 1, None))
    attachment_start = len(entries)
    entries.extend((name, 2, data) for name, data in attachment_streams.items())
    directory_sectors = (len(entries) + 3) // 4
    fat_index = directory_sectors
    next_sector = fat_index + 1
    fat = [free] * 128
    for sector in range(directory_sectors):
        fat[sector] = sector + 1 if sector + 1 < directory_sectors else end
    fat[fat_index] = fat_sector
    directory = bytearray(directory_sectors * 512)
    data_sectors = []
    for index, (name, kind, data) in enumerate(entries):
        entry = index * 128
        encoded = (name + "\0").encode("utf-16-le")
        directory[entry:entry + len(encoded)] = encoded
        struct.pack_into("<HBB", directory, entry + 64, len(encoded), kind, 1)
        sibling = (index + 1 if 1 <= index < storage_index
                   or attachment_start <= index < len(entries) - 1 else free)
        child = 1 if index == 0 else attachment_start if index == storage_index else free
        struct.pack_into("<III", directory, entry + 68, free, sibling, child)
        start = end
        size = 0
        if data is not None:
            start = next_sector
            size = 4096
            for block in range(8):
                fat[next_sector + block] = next_sector + block + 1 if block < 7 else end
            next_sector += 8
            data_sectors.append(data.ljust(size, b"\0"))
        struct.pack_into("<IQ", directory, entry + 116, start, size)
    header = bytearray(512)
    header[:8] = bytes.fromhex("d0cf11e0a1b11ae1")
    struct.pack_into("<HHHHH", header, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<IIIIIIIII", header, 40, 0, 1, 0, 0, 4096, end, 0, end, 0)
    struct.pack_into("<109I", header, 76, fat_index, *([free] * 108))
    return bytes(header) + bytes(directory) + struct.pack("<128I", *fat) + b"".join(data_sectors)


class EmailRecordTests(unittest.TestCase):
    def test_eml_metadata_body_and_attachment_records(self):
        message = EmailMessage()
        message["From"] = "sender@example.test"
        message["To"] = "reviewer@example.test"
        message["Subject"] = "Information request"
        message["Date"] = "Tue, 02 Jan 2024 12:00:00 +0000"
        message.set_content("Please review the documents.")
        message.add_attachment(b"%PDF-1.4", maintype="application", subtype="pdf", filename="Questions.pdf")
        message.add_attachment(b"spreadsheet", maintype="application", subtype="octet-stream", filename="Data.xlsx")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "message.eml"
            original = message.as_bytes()
            path.write_bytes(original)
            email = read_email(path)
            self.assertEqual(email.sender, "sender@example.test")
            self.assertEqual(email.recipient, "reviewer@example.test")
            self.assertEqual(email.subject, "Information request")
            self.assertIn("review the documents", email.body)
            self.assertEqual([item.name for item in email.children], ["Questions.pdf", "Data.xlsx"])
            self.assertEqual([item.key for item in email.children], ["0", "1"])
            self.assertTrue(all(item.parent == path for item in email.children))
            self.assertEqual(read_contained_record(email.children[0]), b"%PDF-1.4")
            self.assertEqual(read_contained_record(email.children[1]), b"spreadsheet")
            self.assertEqual(path.read_bytes(), original)
            path.write_bytes(original + b"\n")
            with self.assertRaisesRegex(ValueError, "changed"):
                read_contained_record(email.children[0])

    def test_reads_real_msg_compound_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "message.msg"
            original = _msg_fixture()
            path.write_bytes(original)
            email = read_email(path)
            self.assertEqual((email.sender, email.recipient, email.subject, email.body),
                             ("Sender", "Recipient", "Fixture subject", "Fixture body"))
            self.assertIn("02 Jan 2024", email.date)
            self.assertEqual([item.name for item in email.children], ["document.pdf"])
            self.assertEqual(email.children[0].parent, path)
            self.assertTrue(read_contained_record(email.children[0]).startswith(b"%PDF-1.4"))
            self.assertEqual(path.read_bytes(), original)

    def test_nested_eml_attachment_can_be_resolved_without_files(self):
        nested = EmailMessage()
        nested["Subject"] = "Forwarded"
        nested.set_content("Inner body")
        nested.add_attachment(b"inner text", maintype="text", subtype="plain", filename="inner.txt")
        message = EmailMessage()
        message.set_content("Outer body")
        message.add_attachment(nested, filename="forwarded.eml")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outer.eml"
            original = message.as_bytes()
            path.write_bytes(original)
            child = read_email(path).children[0]
            inner = read_email(child)
            self.assertEqual(inner.subject, "Forwarded")
            self.assertEqual(inner.children[0].parent, child)
            self.assertEqual(read_contained_record(inner.children[0]), b"inner text")
            self.assertEqual(path.read_bytes(), original)

    def test_msg_properties_and_attachment_names_without_reading_payloads(self):
        timestamp = datetime(2024, 1, 2, 12, tzinfo=timezone.utc)
        ticks = int((timestamp - datetime(1601, 1, 1, tzinfo=timezone.utc)).total_seconds() * 10_000_000)
        fixed_date = struct.pack("<IIQ", 0x00390040, 0, ticks)
        parent = "__attach_version1.0_#00000000"
        nested = "__attach_version1.0_#00000003"
        def encoded(value):
            return (value + "\0").encode("utf-16-le")
        streams = {
            ("__properties_version1.0",): b"\0" * 32 + fixed_date,
            ("__substg1.0_0C1A001F",): encoded("Reviewer"),
            ("__substg1.0_0E04001F",): encoded("Agency"),
            ("__substg1.0_0037001F",): encoded("Question"),
            ("__substg1.0_1000001F",): encoded("Message body"),
            (parent, "__substg1.0_3707001F"): encoded("data.xlsx"),
            (parent, "__substg1.0_37010102"): b"must not be read",
            (nested, "__substg1.0_3001001F"): encoded("Forwarded"),
        }

        class FakeOle:
            def __init__(self):
                self.opened = []

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def exists(self, name):
                name = (name,) if isinstance(name, str) else tuple(name)
                return name in streams or name == (nested, "__substg1.0_3701000D")

            def get_size(self, name):
                return len(streams[tuple(name)])

            def openstream(self, name):
                self.opened.append(tuple(name))
                return io.BytesIO(streams[tuple(name)])

            def listdir(self, streams=False, storages=True):
                return [[nested], [parent]]

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "message.msg"
            path.write_bytes(b"fixture")
            source = FakeOle()
            with patch("email_records.olefile.OleFileIO", return_value=source):
                email = read_email(path)
            self.assertEqual((email.sender, email.recipient, email.subject, email.body),
                             ("Reviewer", "Agency", "Question", "Message body"))
            self.assertIn("02 Jan 2024", email.date)
            self.assertEqual([item.name for item in email.children], ["data.xlsx", "Forwarded.msg"])
            self.assertIn("not supported", email.children[1].limitation)
            self.assertNotIn((parent, "__substg1.0_37010102"), source.opened)
            self.assertEqual(path.read_bytes(), b"fixture")

    def test_invalid_msg_reports_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.msg"
            path.write_bytes(b"not an Outlook message")
            with self.assertRaises((OSError, ValueError)):
                read_email(path)
