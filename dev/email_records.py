"""Read email metadata and describe contained records without extracting them."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser, Parser
from html.parser import HTMLParser
import io
from pathlib import Path
import re
import struct

import olefile

from container_records import ContainedRecord, read_contained_record
from content_sources import ContentSource
from input_limits import MAX_FILE_BYTES, MAX_TEXT_BYTES, checked_file, read_bytes


@dataclass(frozen=True)
class EmailRecord:
    sender: str
    recipient: str
    cc: str
    subject: str
    date: str
    body: str
    children: tuple[ContainedRecord, ...]
    application_headers: tuple[str, ...] = ()

    def preview(self) -> str:
        lines = ["{}: {}".format(label, value) for label, value in (
            ("From", self.sender), ("To", self.recipient), ("Cc", self.cc),
            ("Date", self.date), ("Subject", self.subject),
        ) if value.strip()]
        if self.body:
            lines.extend(("", self.body))
        if self.children:
            lines.extend(("", "Attachments:", *(child.name for child in self.children)))
        return "\n".join(lines)


def _application_headers(message) -> tuple[str, ...]:
    return tuple(
        "{}: {}".format(name, value) for name, value in message.items()
        if name.casefold() in {"from", "to", "cc"}
        or re.search(r"(?:application|submission|regulatory|(?:^|[-_])(?:ind|nda|anda|bla|dmf)(?:$|[-_]))",
                     name, re.IGNORECASE)
    )


class _HtmlBody(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"head", "script", "style", "template"}:
            self.hidden.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.hidden:
            del self.hidden[self.hidden.index(tag):]

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def _html_text(content: str) -> str:
    parser = _HtmlBody()
    parser.feed(content)
    parser.close()
    return " ".join(parser.parts)


def _read_eml(data: bytes, parent: Path | ContainedRecord | ContentSource,
              stamp: tuple[int, int]) -> EmailRecord:
    message = BytesParser(policy=policy.default).parsebytes(data)
    body_part = message.get_body(preferencelist=("plain", "html"))
    body = ""
    if body_part is not None:
        try:
            body = body_part.get_content()
        except LookupError as error:
            raise ValueError("Unable to decode email body: {}".format(error)) from error
        if not isinstance(body, str):
            raise ValueError("Email body could not be decoded as text.")
        if body_part.get_content_subtype() == "html":
            body = _html_text(body)
    children = tuple(
        ContainedRecord(parent, str(index), part.get_filename() or "(unnamed attachment {})".format(index + 1),
                        source_stamp=stamp)
        for index, part in enumerate(message.iter_attachments())
    )
    return EmailRecord(
        str(message.get("From", "")), str(message.get("To", "")), str(message.get("Cc", "")),
        str(message.get("Subject", "")), str(message.get("Date", "")), body, children,
        _application_headers(message),
    )


def _read_msg(data: bytes | Path, parent: Path | ContainedRecord | ContentSource,
              stamp: tuple[int, int]) -> EmailRecord:
    with olefile.OleFileIO(io.BytesIO(data) if isinstance(data, bytes) else str(data)) as ole:
        if not ole.exists("__properties_version1.0"):
            raise ValueError("MSG message properties are missing.")

        def stream(parts: list[str]) -> bytes:
            if ole.get_size(parts) > MAX_TEXT_BYTES:
                raise ValueError("MSG property exceeds the safe processing size limit.")
            with ole.openstream(parts) as source:
                return source.read()

        properties = stream(["__properties_version1.0"])
        if len(properties) < 32 or (len(properties) - 32) % 16:
            raise ValueError("Invalid MSG message properties.")
        fixed = {struct.unpack_from("<I", properties, offset)[0]: properties[offset + 8:offset + 16]
                 for offset in range(32, len(properties), 16)}
        codepage = struct.unpack("<I", fixed.get(0x3FFD0003, b"\xe4\x04\x00\x00" + b"\x00" * 4)[:4])[0]

        def text(property_id: str, parent: tuple[str, ...] = ()) -> str:
            for suffix, encoding in (("001F", "utf-16-le"), ("001E", "cp{}".format(codepage))):
                name = [*parent, "__substg1.0_" + property_id + suffix]
                if ole.exists(name):
                    try:
                        return stream(name).decode(encoding).rstrip("\x00")
                    except (UnicodeError, LookupError) as error:
                        raise ValueError("Unable to decode MSG property {}: {}".format(property_id, error)) from error
            return ""

        headers = Parser(policy=policy.default).parsestr(text("007D"), headersonly=True)
        sender = text("0C1A") or text("0C1F") or str(headers.get("From", ""))
        recipient = text("0E04") or str(headers.get("To", ""))
        cc = text("0E03") or str(headers.get("Cc", ""))
        subject = text("0037") or str(headers.get("Subject", ""))
        date_text = str(headers.get("Date", ""))
        if not date_text:
            for tag in (0x00390040, 0x0E060040):
                if tag in fixed:
                    ticks = struct.unpack("<Q", fixed[tag])[0]
                    try:
                        date_text = (datetime(1601, 1, 1, tzinfo=timezone.utc)
                                     + timedelta(microseconds=ticks // 10)).strftime(
                                         "%a, %d %b %Y %H:%M:%S +0000")
                    except OverflowError as error:
                        raise ValueError("Invalid MSG message date.") from error
                    break
        body = text("1000")
        if not body:
            html = text("1013")
            if html:
                body = _html_text(html)
        html_name = ["__substg1.0_10130102"]
        if not body and ole.exists(html_name):
            html_data = stream(html_name)
            try:
                html = html_data.decode("utf-8-sig")
            except UnicodeDecodeError:
                try:
                    html = html_data.decode("cp{}".format(codepage))
                except (UnicodeError, LookupError) as error:
                    raise ValueError("Unable to decode MSG HTML body: {}".format(error)) from error
            body = _html_text(html)
        if not body and ole.exists("__substg1.0_10090102"):
            body = "(Compressed RTF email body is not supported.)"
        children = []
        storages = sorted(parts[0] for parts in ole.listdir(streams=False, storages=True)
                          if len(parts) == 1 and parts[0].lower().startswith("__attach_version1.0_#"))
        for index, storage in enumerate(storages):
            attachment_storage = (storage,)
            embedded = ole.exists([storage, "__substg1.0_3701000D"])
            name = (text("3707", attachment_storage) or text("3704", attachment_storage)
                    or text("3001", attachment_storage))
            if not name and embedded:
                name = text("0037", (storage, "__substg1.0_3701000D")) or "Embedded email"
            if not name:
                name = "(unnamed attachment {})".format(index + 1)
            if embedded and not name.casefold().endswith(".msg"):
                name += ".msg"
            children.append(ContainedRecord(
                parent, storage, name,
                "Embedded MSG messages are not supported." if embedded else "",
                stamp,
            ))
        return EmailRecord(sender, recipient, cc, subject, date_text, body, tuple(children),
                           _application_headers(headers))


def _source_stamp(path: Path) -> tuple[int, int]:
    stat = checked_file(path, MAX_FILE_BYTES).stat()
    return stat.st_mtime_ns, stat.st_size


def read_email(path: Path | ContainedRecord | ContentSource) -> EmailRecord:
    source = (path.source_path if isinstance(path, ContainedRecord) else
              path.origin_path if isinstance(path, ContentSource) else path)
    stamp = _source_stamp(source)
    suffix = Path(path.name).suffix.casefold()
    if isinstance(path, ContainedRecord):
        data: bytes | Path = read_contained_record(path)
    elif isinstance(path, ContentSource):
        data = path.read(MAX_TEXT_BYTES)
    elif suffix == ".msg":
        data = checked_file(source, MAX_TEXT_BYTES)
    else:
        data = read_bytes(path)
    if suffix == ".eml":
        if not isinstance(data, bytes):
            raise ValueError("Unable to read email content.")
        result = _read_eml(data, path, stamp)
    elif suffix == ".msg":
        result = _read_msg(data, path, stamp)
    else:
        raise ValueError("Not a supported email file.")
    if _source_stamp(source) != stamp:
        raise ValueError("The source email changed while being read. Refresh the application.")
    return result


def read_email_attachment(record: ContainedRecord) -> bytes:
    source = record.source_path
    before = _source_stamp(source)
    if record.source_stamp is not None and before != record.source_stamp:
        raise ValueError("The source email changed. Refresh the application before opening attachments.")
    if record.limitation:
        raise ValueError(record.limitation)
    parent = record.parent
    data = (read_contained_record(parent) if isinstance(parent, ContainedRecord) else
            parent.read(MAX_TEXT_BYTES) if isinstance(parent, ContentSource) else read_bytes(parent))
    suffix = Path(parent.name).suffix.casefold()
    if suffix == ".eml":
        parent_email = _read_eml(data, parent, before)
    elif suffix == ".msg":
        parent_email = _read_msg(data, parent, before)
    else:
        raise ValueError("Unsupported email container.")
    if not any(child.key == record.key and child.name == record.name for child in parent_email.children):
        raise ValueError("The attachment has changed. Refresh the application.")
    if suffix == ".eml":
        message = BytesParser(policy=policy.default).parsebytes(data)
        try:
            part = list(message.iter_attachments())[int(record.key)]
        except (ValueError, IndexError) as error:
            raise ValueError("The attachment is no longer present.") from error
        if part.get_content_type() == "message/rfc822":
            payload = part.get_payload()
            if not isinstance(payload, list) or len(payload) != 1:
                raise ValueError("Unable to read the attached email.")
            content = payload[0].as_bytes(policy=policy.default)
        else:
            content = part.get_payload(decode=True)
            if not isinstance(content, bytes):
                raise ValueError("Unable to decode the attachment.")
    elif suffix == ".msg":
        with olefile.OleFileIO(io.BytesIO(data)) as ole:
            name = [record.key, "__substg1.0_37010102"]
            if not ole.exists(name):
                raise ValueError("This MSG attachment is not stored as an embedded file.")
            if ole.get_size(name) > MAX_FILE_BYTES:
                raise ValueError("The attachment exceeds the supported viewing size limit.")
            with ole.openstream(name) as stream:
                content = stream.read(MAX_FILE_BYTES + 1)
    else:
        raise ValueError("Unsupported email container.")
    if len(content) > MAX_FILE_BYTES:
        raise ValueError("The attachment exceeds the supported viewing size limit.")
    if _source_stamp(source) != before:
        raise ValueError("The source email changed while the attachment was being read.")
    return content
