"""Dictionary Service Layer backed by loglan_api v2 with In-Memory Caching"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from typing import TYPE_CHECKING, Any

import aiohttp

from app.config import settings
from app.services.models import DefinitionDTO, TypeDTO, WordDTO

if TYPE_CHECKING:
    from collections.abc import Sequence


class _LRUCache[T]:
    """Lightweight bounded LRU in-memory cache."""

    def __init__(self, maxsize: int = 512):
        self._maxsize = maxsize
        self._cache: OrderedDict[Any, T] = OrderedDict()

    def get(self, key: Any) -> T | None:
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        return None

    def set(self, key: Any, value: T) -> None:
        if key in self._cache:
            self._cache.move_to_end(key)
        self._cache[key] = value
        if len(self._cache) > self._maxsize:
            self._cache.popitem(last=False)

    def clear(self) -> None:
        self._cache.clear()


class DictionaryService:
    """Service providing high-level async query interface via loglan_api v2."""

    _events_cache: dict[int, str] | None = None
    _types_cache: dict[int, TypeDTO] | None = None
    _words_by_name_cache: _LRUCache[Sequence[WordDTO]] = _LRUCache(maxsize=512)
    _word_by_id_cache: _LRUCache[WordDTO] = _LRUCache(maxsize=512)
    _definitions_by_key_cache: _LRUCache[Sequence[DefinitionDTO]] = _LRUCache(maxsize=512)
    _session: aiohttp.ClientSession | None = None

    @classmethod
    def clear_cache(cls) -> None:
        """Clears all in-memory query, types, and events caches."""
        cls._events_cache = None
        cls._types_cache = None
        cls._words_by_name_cache.clear()
        cls._word_by_id_cache.clear()
        cls._definitions_by_key_cache.clear()

    @classmethod
    async def _get_session(cls) -> aiohttp.ClientSession:
        if cls._session is None or cls._session.closed:
            timeout = aiohttp.ClientTimeout(total=15)
            cls._session = aiohttp.ClientSession(timeout=timeout)
        return cls._session

    @classmethod
    async def close(cls) -> None:
        """Close the shared HTTP session."""
        if cls._session is not None and not cls._session.closed:
            await cls._session.close()
            cls._session = None

    @classmethod
    async def _get_json(cls, path: str, params: dict[str, Any] | None = None) -> Any:
        session = await cls._get_session()
        url = f"{settings.api_url}{path}"
        clean_params = {k: str(v) for k, v in (params or {}).items() if v is not None}
        async with session.get(url, params=clean_params) as resp:
            if resp.status == 404:
                return None
            resp.raise_for_status()
            return await resp.json()

    @classmethod
    async def _get_types_map(cls) -> dict[int, TypeDTO]:
        if cls._types_cache is not None:
            return cls._types_cache
        payload = await cls._get_json("/api/v2/types", {"limit": 500})
        items = payload.get("data", []) if isinstance(payload, dict) else []
        cls._types_cache = {int(t["id"]): TypeDTO.from_api(t) for t in items}
        return cls._types_cache

    @classmethod
    async def get_words_by_name(
        cls,
        name: str,
        case_sensitive: bool = False,
        event_id: int | None = None,
    ) -> Sequence[WordDTO]:
        """Fetch Loglan words matching the given name with loaded relationships (cached)."""
        cache_key = (name.strip(), case_sensitive, event_id)
        if (cached := cls._words_by_name_cache.get(cache_key)) is not None:
            return cached

        params: dict[str, Any] = {
            "name": name.strip(),
            "case_sensitive": str(case_sensitive).lower(),
            "detailed": "true",
            "limit": 100,
        }
        if event_id is not None:
            params["event_id"] = event_id

        types_map, payload = await asyncio.gather(
            cls._get_types_map(),
            cls._get_json("/api/v2/words", params),
        )
        items = payload.get("data", []) if isinstance(payload, dict) else []
        result: Sequence[WordDTO] = [WordDTO.from_api(w, types_map) for w in items]
        cls._words_by_name_cache.set(cache_key, result)
        return result

    @classmethod
    async def get_word_by_id(cls, word_id: int) -> WordDTO | None:
        """Fetch a single Loglan word by its record ID (cached)."""
        if (cached := cls._word_by_id_cache.get(word_id)) is not None:
            return cached

        types_map, data = await asyncio.gather(
            cls._get_types_map(),
            cls._get_json(f"/api/v2/words/{word_id}"),
        )
        if not isinstance(data, dict):
            return None
        word = WordDTO.from_api(data, types_map)
        cls._word_by_id_cache.set(word_id, word)
        return word

    @classmethod
    async def get_definitions_by_key(
        cls,
        key: str,
        language: str | None = None,
        case_sensitive: bool = False,
        event_id: int | None = None,
    ) -> Sequence[DefinitionDTO]:
        """Fetch definitions matching a search key in English or another language (cached)."""
        cache_key = (key.strip(), language, case_sensitive, event_id)
        if (cached := cls._definitions_by_key_cache.get(cache_key)) is not None:
            return cached

        params: dict[str, Any] = {
            "key": key.strip(),
            "case_sensitive": str(case_sensitive).lower(),
            "limit": 200,
        }
        if language is not None:
            params["language"] = language
        if event_id is not None:
            params["event_id"] = event_id

        word_params = {**params, "detailed": "true"}
        types_map, defs_payload, words_payload = await asyncio.gather(
            cls._get_types_map(),
            cls._get_json("/api/v2/definitions", params),
            cls._get_json("/api/v2/words", word_params),
        )
        word_items = words_payload.get("data", []) if isinstance(words_payload, dict) else []
        words_by_id = {int(w["id"]): WordDTO.from_api(w, types_map) for w in word_items}

        def_items = defs_payload.get("data", []) if isinstance(defs_payload, dict) else []
        result: Sequence[DefinitionDTO] = [
            DefinitionDTO.from_api(d, source_word=words_by_id.get(int(d.get("word_id", 0))))
            for d in def_items
        ]
        cls._definitions_by_key_cache.set(cache_key, result)
        return result

    @classmethod
    async def get_events_map(cls) -> dict[int, str]:
        """Fetch all dictionary editions/events as a mapping of event_id -> name (cached)."""
        if cls._events_cache is not None:
            return cls._events_cache

        payload = await cls._get_json("/api/v2/events", {"limit": 100})
        items = payload.get("data", []) if isinstance(payload, dict) else []
        cls._events_cache = {
            int(ev.get("event_id", ev["id"])): str(ev["name"]) for ev in reversed(items)
        }
        return cls._events_cache
