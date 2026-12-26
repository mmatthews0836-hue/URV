"""Models shared by structured form extractors."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ExtractedField:
    name: str
    value: str
    source: str
    method: str = "XFA datasets XML"
    confidence: str = "Direct stored value; not independently verified"
    label: str = ""
    field_id: str = ""
    checked_value: str | None = None
    unchecked_value: str | None = None
    choices: tuple[tuple[str, str], ...] = ()
    choice_kind: str = ""

    def search_text(self) -> str:
        return f"{self.source}: {self.value}" + (f"\n{self.label}" if self.label else "")


@dataclass(frozen=True)
class ExtractedAttachment:
    name: str
    description: str
    size: int | None
    key: str


@dataclass(frozen=True)
class ExtractedForm:
    title: str
    fields: tuple[ExtractedField, ...]
    attachments: tuple[ExtractedAttachment, ...]

    def search_text(self) -> str:
        return "\n".join(
            [self.title]
            + [field.search_text() for field in self.fields]
            + [attachment.name for attachment in self.attachments]
        )
