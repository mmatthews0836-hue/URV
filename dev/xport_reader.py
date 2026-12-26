"""Bounded, read-only SAS XPORT V5/V8 parsing (SAS TS-140/TS-140_2)."""

from dataclasses import dataclass, field, replace
import math
from pathlib import Path
import struct

from input_limits import MAX_FILE_BYTES, read_bytes


MAX_VARIABLES = 10_000
MAX_MEMBERS = 128
MAX_ROW_BYTES = 16 * 1024 * 1024
TEXT_ENCODING = "cp1252"


@dataclass(frozen=True)
class XportVariable:
    name: str
    label: str
    numeric: bool
    length: int
    offset: int


@dataclass(frozen=True)
class XportDataset:
    name: str
    label: str
    variables: tuple[XportVariable, ...]
    row_bytes: int
    data_offset: int
    minimum_records: int
    maximum_records: int

    @property
    def record_count(self) -> int | None:
        return self.minimum_records if self.minimum_records == self.maximum_records else None

    def value(self, content: bytes, row: int, column: int) -> str | float | None:
        if not 0 <= row < self.maximum_records or not 0 <= column < len(self.variables):
            raise IndexError("Dataset cell is out of range.")
        variable = self.variables[column]
        start = self.data_offset + row * self.row_bytes + variable.offset
        raw = content[start:start + variable.length]
        return decode_number(raw) if variable.numeric else decode_text(raw)


@dataclass(frozen=True)
class XportFile:
    path: Path
    version: int
    datasets: tuple[XportDataset, ...]
    content: bytes = field(repr=False)


def decode_text(raw: bytes) -> str:
    # XPORT has no encoding declaration. Preserve undefined bytes visibly rather
    # than replacing them; the preview explicitly identifies this Windows encoding.
    return raw.rstrip(b" \x00").decode(TEXT_ENCODING, errors="backslashreplace")


def decode_number(raw: bytes) -> float | str | None:
    if not 2 <= len(raw) <= 8:
        raise ValueError("SAS numeric values must contain 2 to 8 bytes.")
    first = raw[0]
    if first in (ord("."), ord("_"), *range(ord("A"), ord("Z") + 1)) and not any(raw[1:]):
        return None if first == ord(".") else "." + chr(first)
    padded = raw.ljust(8, b"\x00")
    fraction = int.from_bytes(padded[1:], "big")
    if not fraction:
        return 0.0
    return (-1 if first & 0x80 else 1) * math.ldexp(float(fraction), 4 * ((first & 0x7f) - 64) - 56)


def _header(kind: str) -> bytes:
    return ("HEADER RECORD*******" + kind.ljust(8) + "HEADER RECORD!!!!!!!").encode("ascii")


class _Reader:
    def __init__(self, content: bytes) -> None:
        self.content = content
        self.position = 0

    def take(self, length: int) -> bytes:
        if length < 0 or self.position + length > len(self.content):
            raise ValueError("The XPORT file is truncated.")
        result = self.content[self.position:self.position + length]
        self.position += length
        return result

    def header(self, kind: str) -> bytes:
        value = self.take(80)
        if not value.startswith(_header(kind)):
            raise ValueError("Expected the XPORT {} header.".format(kind))
        return value

    def align(self) -> None:
        padding = self.take((-self.position) % 80)
        if padding.strip(b" "):
            raise ValueError("Invalid XPORT descriptor padding.")


def _decimal(raw: bytes, field_name: str) -> int:
    value = raw.strip()
    if not value or not value.isdigit():
        raise ValueError("Invalid XPORT {}.".format(field_name))
    return int(value)


def read_xport(path: Path, *, content: bytes | None = None) -> XportFile:
    content = read_bytes(path, MAX_FILE_BYTES) if content is None else content
    if len(content) > MAX_FILE_BYTES:
        raise ValueError("XPORT exceeds the safe processing size limit.")
    if not content or len(content) % 80:
        raise ValueError("XPORT files must contain complete 80-byte records.")
    reader = _Reader(content)
    if content.startswith(_header("LIBRARY")):
        version, member, descriptor, names, observations = 5, "MEMBER", "DSCRPTR", "NAMESTR", "OBS"
    elif content.startswith(_header("LIBV8")):
        version, member, descriptor, names, observations = 8, "MEMBV8", "DSCPTV8", "NAMSTV8", "OBSV8"
    else:
        raise ValueError("This is not a supported SAS XPORT V5/V8 file.")
    reader.header("LIBRARY" if version == 5 else "LIBV8")
    library = reader.take(80)
    if library[:24] != b"SAS     SAS     SASLIB  ":
        raise ValueError("Invalid XPORT library descriptor.")
    reader.take(80)
    datasets = []
    while reader.position < len(content):
        if len(datasets) >= MAX_MEMBERS:
            raise ValueError("XPORT exceeds the supported member limit.")
        member_header = reader.header(member)
        size = _decimal(member_header[48:].rstrip(b" ")[-4:], "variable descriptor size")
        if size not in ((136, 140) if version == 5 else (140,)):
            raise ValueError("Unsupported XPORT variable descriptor size.")
        reader.header(descriptor)
        member_data = reader.take(80)
        name_end = 16 if version == 5 else 40
        if member_data[:8] != b"SAS     " or member_data[name_end:name_end + 8] != b"SASDATA ":
            raise ValueError("Invalid XPORT dataset descriptor.")
        name = decode_text(member_data[8:name_end])
        if not name:
            raise ValueError("An XPORT dataset has no name.")
        label = decode_text(reader.take(80)[32:72])
        name_header = reader.header(names)
        count = _decimal(name_header[54:58 if version == 5 else 60], "variable count")
        if version == 8:
            def descriptor_boundary(number: int) -> bool:
                end = ((reader.position + number * size + 79) // 80) * 80
                return content[end:end + 48] in (_header(observations), _header("LABELV8"), _header("LABELV9"))

            # Some V8 writers retain the V5 four-digit count. Accept that
            # layout only when its exact descriptor boundary is confirmed.
            if not descriptor_boundary(count):
                legacy_count = _decimal(name_header[54:58], "variable count")
                if name_header[58:60] == b"00" and descriptor_boundary(legacy_count):
                    count = legacy_count
        if not 1 <= count <= MAX_VARIABLES:
            raise ValueError("XPORT exceeds the supported variable limit or has no variables.")
        variables = []
        numbers: dict[int, int] = {}
        row_bytes = 0
        for index in range(count):
            raw = reader.take(size)
            kind, _hash, length, number = struct.unpack_from(">4H", raw)
            offset = struct.unpack_from(">I", raw, 84)[0]
            variable_name = decode_text(raw[88:120] if version == 8 else raw[8:16])
            if not variable_name:
                variable_name = decode_text(raw[8:16])
            if (kind not in (1, 2) or not variable_name or length < 1
                    or (kind == 1 and not 2 <= length <= 8)
                    or number in numbers):
                raise ValueError("Invalid XPORT variable descriptor.")
            numbers[number] = index
            variables.append(XportVariable(variable_name, decode_text(raw[16:56]), kind == 1, length, offset))
            row_bytes = max(row_bytes, offset + length)
            if row_bytes > MAX_ROW_BYTES:
                raise ValueError("XPORT exceeds the supported observation width.")
        if len({variable.name.casefold() for variable in variables}) != count:
            raise ValueError("XPORT contains duplicate variable names.")
        expected = 0
        for variable in sorted(variables, key=lambda value: value.offset):
            if variable.offset != expected:
                raise ValueError("XPORT variable positions overlap or contain unsupported gaps.")
            expected += variable.length
        reader.align()
        if version == 8 and content[reader.position:reader.position + 48].startswith(
                (_header("LABELV8"), _header("LABELV9"))):
            long_header = reader.take(80)
            extended = long_header.startswith(_header("LABELV9"))
            long_count = _decimal(long_header[48:53], "long label count")
            if not 1 <= long_count <= count:
                raise ValueError("Invalid XPORT long label count.")
            seen = set()
            for _ in range(long_count):
                lengths = struct.unpack(">5H" if extended else ">3H", reader.take(10 if extended else 6))
                number, name_length, label_length = lengths[:3]
                if number not in numbers or number in seen or not name_length:
                    raise ValueError("Invalid XPORT long label reference.")
                seen.add(number)
                variable_name = decode_text(reader.take(name_length))
                variable_label = decode_text(reader.take(label_length))
                if extended:
                    reader.take(lengths[3] + lengths[4])
                index = numbers[number]
                if variable_name != variables[index].name:
                    raise ValueError("XPORT long label refers to a different variable.")
                variables[index] = replace(variables[index], label=variable_label)
            reader.align()
        reader.header(observations)
        start = reader.position
        # Members start on physical-record boundaries. Require the paired
        # descriptor header, not a bare word inside an observation.
        end = len(content)
        candidate = content.find(_header(member), start)
        while candidate != -1:
            if candidate % 80 == 0 and content[candidate + 80:candidate + 128] == _header(descriptor):
                end = candidate
                break
            candidate = content.find(_header(member), candidate + 1)
        length = end - start
        trailing = content[max(start, end - 79):end]
        spaces = len(trailing) - len(trailing.rstrip(b" "))
        minimum = (length - spaces + row_bytes - 1) // row_bytes
        maximum = length // row_bytes
        if minimum > maximum:
            raise ValueError("XPORT observations are truncated or have invalid trailing padding.")
        # There is no observation count in XPORT. Never silently strip complete
        # blank observations: retain all possibilities when padding is ambiguous.
        datasets.append(XportDataset(name, label, tuple(variables), row_bytes, start, minimum, maximum))
        reader.position = end
    if not datasets:
        raise ValueError("The XPORT file contains no datasets.")
    return XportFile(path, version, tuple(datasets), content)
