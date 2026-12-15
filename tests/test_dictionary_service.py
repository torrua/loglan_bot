"""Tests for DictionaryService layer with caching"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.dictionary import DictionaryService


@pytest.fixture(autouse=True)
def clear_dict_cache():
    """Clears dictionary cache before each test."""
    DictionaryService.clear_cache()
    yield
    DictionaryService.clear_cache()


def _mock_session_with_scalars(items):
    mock_session = AsyncMock()
    mock_unique = MagicMock()
    mock_unique.all.return_value = items
    mock_scalars = MagicMock()
    mock_scalars.unique.return_value = mock_unique
    mock_scalars.all.return_value = items
    mock_session.scalars.return_value = mock_scalars
    return mock_session


@pytest.mark.asyncio
async def test_get_words_by_name(mock_word):
    mock_session = _mock_session_with_scalars([mock_word])
    with patch("app.services.dictionary.async_session_maker") as mock_maker:
        mock_maker.return_value.__aenter__.return_value = mock_session

        words = await DictionaryService.get_words_by_name("kliri")
        assert len(words) == 1
        assert words[0].name == "kliri"
        assert mock_session.scalars.call_count == 1

        # Second call should use cache and not hit DB
        cached_words = await DictionaryService.get_words_by_name("kliri")
        assert len(cached_words) == 1
        assert mock_session.scalars.call_count == 1


@pytest.mark.asyncio
async def test_get_word_by_id(mock_word):
    mock_session = AsyncMock()
    mock_session.scalar.return_value = mock_word
    with patch("app.services.dictionary.async_session_maker") as mock_maker:
        mock_maker.return_value.__aenter__.return_value = mock_session

        word = await DictionaryService.get_word_by_id(42)
        assert word is not None
        assert word.id == 42
        assert mock_session.scalar.call_count == 1

        # Second call should use cache
        cached_word = await DictionaryService.get_word_by_id(42)
        assert cached_word is not None
        assert mock_session.scalar.call_count == 1


@pytest.mark.asyncio
async def test_get_definitions_by_key(mock_definition):
    mock_session = _mock_session_with_scalars([mock_definition])
    with patch("app.services.dictionary.async_session_maker") as mock_maker:
        mock_maker.return_value.__aenter__.return_value = mock_session

        defs = await DictionaryService.get_definitions_by_key("clear")
        assert len(defs) == 1
        assert defs[0].id == 101


@pytest.mark.asyncio
async def test_get_events_map():
    mock_events = [
        SimpleNamespace(id=1, name="LOD 1.0"),
        SimpleNamespace(id=2, name="LOD 2.0"),
    ]
    mock_session = _mock_session_with_scalars(mock_events)
    with patch("app.services.dictionary.async_session_maker") as mock_maker:
        mock_maker.return_value.__aenter__.return_value = mock_session

        events = await DictionaryService.get_events_map()
        assert events == {2: "LOD 2.0", 1: "LOD 1.0"}
        assert mock_session.scalars.call_count == 1

        # Second call uses cached dictionary
        cached_events = await DictionaryService.get_events_map()
        assert cached_events == {2: "LOD 2.0", 1: "LOD 1.0"}
        assert mock_session.scalars.call_count == 1
