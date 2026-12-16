"""Tests for HTTP-backed DictionaryService layer with caching."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.services.dictionary import DictionaryService


@pytest.fixture(autouse=True)
def clear_dict_cache():
    """Clears dictionary cache before each test."""
    DictionaryService.clear_cache()
    yield
    DictionaryService.clear_cache()


def _sample_types_payload() -> dict:
    return {
        "data": [
            {"id": 9, "type_": "C-Prim", "type_x": "Predicate", "group": "Prim"},
            {"id": 14, "type_": "Afx", "type_x": "Affix", "group": "Affix"},
        ]
    }


def _sample_word_payload() -> dict:
    return {
        "id": 42,
        "name": "kliri",
        "type_id": 9,
        "event_start_id": 1,
        "event_end_id": None,
        "origin": "kli",
        "origin_x": None,
        "match": "clear",
        "rank": "1.0",
        "year": 1975,
        "notes": None,
        "type": {"id": 9, "type_": "C-Prim", "type_x": "Predicate", "group": "Prim"},
        "authors": [{"id": 1, "abbreviation": "L4", "full_name": "Loglan 4&5", "notes": None}],
        "definitions": [
            {
                "id": 101,
                "word_id": 42,
                "position": 1,
                "body": "G is «clear» than J, see {kliri}",
                "usage": "",
                "grammar_code": "a",
                "slots": 2,
                "case_tags": "G-J",
                "language": "en",
                "notes": None,
            }
        ],
        "derivatives": [],
        "djifoa": [{"id": 43, "name": "kli", "type_id": 14, "event_start_id": 1}],
        "complexes": [],
        "parents": [],
    }


@pytest.mark.asyncio
async def test_get_words_by_name():
    async def fake_get_json(path: str, params=None):
        if path == "/api/v2/types":
            return _sample_types_payload()
        if path == "/api/v2/words":
            return {"data": [_sample_word_payload()]}
        return None

    with patch.object(
        DictionaryService, "_get_json", new=AsyncMock(side_effect=fake_get_json)
    ) as m:
        words = await DictionaryService.get_words_by_name("kliri")
        assert len(words) == 1
        assert words[0].name == "kliri"
        assert words[0].definitions[0].grammar == "(2a)"
        assert m.call_count == 2

        # Second call should use cache and not hit API
        cached_words = await DictionaryService.get_words_by_name("kliri")
        assert len(cached_words) == 1
        assert m.call_count == 2


@pytest.mark.asyncio
async def test_get_word_by_id():
    async def fake_get_json(path: str, params=None):
        if path == "/api/v2/types":
            return _sample_types_payload()
        if path == "/api/v2/words/42":
            return _sample_word_payload()
        return None

    with patch.object(
        DictionaryService, "_get_json", new=AsyncMock(side_effect=fake_get_json)
    ) as m:
        word = await DictionaryService.get_word_by_id(42)
        assert word is not None
        assert word.id == 42
        assert word.year == 1975
        assert m.call_count == 2

        # Second call should use cache
        cached_word = await DictionaryService.get_word_by_id(42)
        assert cached_word is not None
        assert m.call_count == 2


@pytest.mark.asyncio
async def test_get_definitions_by_key():
    word_payload = _sample_word_payload()

    async def fake_get_json(path: str, params=None):
        if path == "/api/v2/types":
            return _sample_types_payload()
        if path == "/api/v2/definitions":
            return {"data": word_payload["definitions"]}
        if path == "/api/v2/words":
            return {"data": [word_payload]}
        return None

    with patch.object(DictionaryService, "_get_json", new=AsyncMock(side_effect=fake_get_json)):
        defs = await DictionaryService.get_definitions_by_key("clear")
        assert len(defs) == 1
        assert defs[0].id == 101
        assert defs[0].source_word is not None
        assert defs[0].source_word.name == "kliri"


@pytest.mark.asyncio
async def test_get_events_map():
    events_payload = {
        "data": [
            {"id": 1, "event_id": 1, "name": "LOD 1.0"},
            {"id": 2, "event_id": 2, "name": "LOD 2.0"},
        ]
    }
    with patch.object(
        DictionaryService, "_get_json", new=AsyncMock(return_value=events_payload)
    ) as m:
        events = await DictionaryService.get_events_map()
        assert events == {2: "LOD 2.0", 1: "LOD 1.0"}
        assert m.call_count == 1

        # Second call uses cached dictionary
        cached_events = await DictionaryService.get_events_map()
        assert cached_events == {2: "LOD 2.0", 1: "LOD 1.0"}
        assert m.call_count == 1
