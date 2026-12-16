"""Lightweight DTO models matching loglan_api v2 JSON responses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class TypeDTO:
    id: int
    type_: str
    type_x: str = ""
    group: str = ""
    parentable: bool = False
    description: str | None = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> TypeDTO:
        return cls(
            id=int(data["id"]),
            type_=str(data.get("type_", "")),
            type_x=str(data.get("type_x", "")),
            group=str(data.get("group", "")),
            parentable=bool(data.get("parentable", False)),
            description=data.get("description"),
        )


@dataclass(slots=True)
class AuthorDTO:
    id: int
    abbreviation: str
    full_name: str | None = None
    notes: str | None = None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> AuthorDTO:
        return cls(
            id=int(data["id"]),
            abbreviation=str(data.get("abbreviation", "")),
            full_name=data.get("full_name"),
            notes=data.get("notes"),
        )


@dataclass(slots=True)
class EventDTO:
    id: int
    event_id: int
    name: str
    date: str | None = None
    definition: str = ""
    annotation: str = ""
    suffix: str = ""

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> EventDTO:
        return cls(
            id=int(data["id"]),
            event_id=int(data.get("event_id", data["id"])),
            name=str(data.get("name", "")),
            date=data.get("date"),
            definition=str(data.get("definition", "")),
            annotation=str(data.get("annotation", "")),
            suffix=str(data.get("suffix", "")),
        )


@dataclass(slots=True)
class DefinitionDTO:
    id: int
    word_id: int
    position: int
    body: str
    usage: str | None = None
    grammar_code: str | None = None
    slots: int | None = None
    case_tags: str | None = None
    language: str | None = None
    notes: str | None = None
    source_word: WordDTO | None = None

    @property
    def grammar(self) -> str:
        sl_str = self.slots if self.slots is not None else ""
        gr_str = self.grammar_code or ""
        return f"({sl_str}{gr_str})" if (sl_str != "" or gr_str) else ""

    @classmethod
    def from_api(cls, data: dict[str, Any], source_word: WordDTO | None = None) -> DefinitionDTO:
        return cls(
            id=int(data["id"]),
            word_id=int(data.get("word_id", 0)),
            position=int(data.get("position", 0)),
            body=str(data.get("body", "")),
            usage=data.get("usage"),
            grammar_code=data.get("grammar_code"),
            slots=data.get("slots"),
            case_tags=data.get("case_tags"),
            language=data.get("language"),
            notes=data.get("notes"),
            source_word=source_word,
        )


@dataclass(slots=True)
class WordDTO:
    id: int
    name: str
    type_id: int
    event_start_id: int
    event_end_id: int | None = None
    origin: str | None = None
    origin_x: str | None = None
    match: str | None = None
    rank: str | None = None
    year: int | None = None
    notes: dict[str, Any] | None = None
    type: TypeDTO = field(default_factory=lambda: TypeDTO(id=0, type_=""))
    event_start: EventDTO | None = None
    event_end: EventDTO | None = None
    authors: list[AuthorDTO] = field(default_factory=list)
    definitions: list[DefinitionDTO] = field(default_factory=list)
    derivatives: list[WordDTO] = field(default_factory=list)
    djifoa: list[WordDTO] = field(default_factory=list)
    complexes: list[WordDTO] = field(default_factory=list)
    parents: list[WordDTO] = field(default_factory=list)

    @classmethod
    def from_api(
        cls,
        data: dict[str, Any],
        types_by_id: dict[int, TypeDTO] | None = None,
    ) -> WordDTO:
        type_map = types_by_id or {}
        raw_type = data.get("type")
        type_id = int(data.get("type_id", 0))
        if isinstance(raw_type, dict):
            word_type = TypeDTO.from_api(raw_type)
        else:
            word_type = type_map.get(type_id, TypeDTO(id=type_id, type_=""))

        word = cls(
            id=int(data["id"]),
            name=str(data.get("name", "")),
            type_id=type_id,
            event_start_id=int(data.get("event_start_id", 0)),
            event_end_id=data.get("event_end_id"),
            origin=data.get("origin"),
            origin_x=data.get("origin_x"),
            match=data.get("match"),
            rank=data.get("rank"),
            year=data.get("year"),
            notes=data.get("notes") if isinstance(data.get("notes"), dict) else None,
            type=word_type,
            event_start=EventDTO.from_api(data["event_start"])
            if isinstance(data.get("event_start"), dict)
            else None,
            event_end=EventDTO.from_api(data["event_end"])
            if isinstance(data.get("event_end"), dict)
            else None,
            authors=[AuthorDTO.from_api(a) for a in data.get("authors") or []],
        )
        word.definitions = [
            DefinitionDTO.from_api(d, source_word=word) for d in data.get("definitions") or []
        ]
        word.derivatives = [cls.from_api(d, type_map) for d in data.get("derivatives") or []]
        word.djifoa = [cls.from_api(d, type_map) for d in data.get("djifoa") or []]
        word.complexes = [cls.from_api(d, type_map) for d in data.get("complexes") or []]
        word.parents = [cls.from_api(d, type_map) for d in data.get("parents") or []]
        return word
