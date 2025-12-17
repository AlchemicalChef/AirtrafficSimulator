"""
Response caching for LLM outputs.

Provides deterministic replay for testing and reduces API calls
for repeated prompts with identical context.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import pickle
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """A cached LLM response with metadata."""

    response: str
    prompt_hash: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    hit_count: int = 0
    model: str = ""

    @property
    def age_seconds(self) -> float:
        """Get age of cache entry in seconds."""
        return (datetime.now(timezone.utc) - self.created_at).total_seconds()

    def is_expired(self, max_age_hours: float = 24.0) -> bool:
        """Check if entry has expired."""
        return self.age_seconds > (max_age_hours * 3600)


@dataclass
class ResponseCache:
    """
    In-memory cache for LLM responses with optional disk persistence.

    Features:
    - Hash-based lookup by (prompt_template, context)
    - TTL-based expiration
    - Optional disk persistence for replay
    - Statistics tracking

    Usage:
        cache = ResponseCache()
        cache.set("hash123", "Response text")
        response = cache.get("hash123")
    """

    # Cache storage
    _cache: dict[str, CacheEntry] = field(default_factory=dict)

    # Configuration
    max_entries: int = 10000
    max_age_hours: float = 24.0
    persist_path: Optional[Path] = None

    # Statistics
    hits: int = 0
    misses: int = 0

    def __post_init__(self) -> None:
        """Load persisted cache if available."""
        if self.persist_path and self.persist_path.exists():
            self._load_from_disk()

    @staticmethod
    def compute_hash(prompt: str, context: dict[str, Any]) -> str:
        """
        Compute a deterministic hash for prompt + context.

        Args:
            prompt: The prompt template
            context: Context variables

        Returns:
            SHA256 hash string
        """
        # Sort context keys for determinism
        sorted_context = json.dumps(context, sort_keys=True, default=str)
        combined = f"{prompt}|||{sorted_context}"
        return hashlib.sha256(combined.encode()).hexdigest()[:16]

    def get(self, key: str) -> Optional[str]:
        """
        Get cached response by key.

        Args:
            key: Cache key (hash)

        Returns:
            Cached response or None if not found/expired
        """
        entry = self._cache.get(key)

        if entry is None:
            self.misses += 1
            return None

        if entry.is_expired(self.max_age_hours):
            del self._cache[key]
            self.misses += 1
            return None

        entry.hit_count += 1
        self.hits += 1
        return entry.response

    def set(
        self,
        key: str,
        response: str,
        model: str = "",
    ) -> None:
        """
        Store response in cache.

        Args:
            key: Cache key (hash)
            response: LLM response to cache
            model: Model that generated the response
        """
        # Evict if at capacity
        if len(self._cache) >= self.max_entries:
            self._evict_oldest()

        self._cache[key] = CacheEntry(
            response=response,
            prompt_hash=key,
            model=model,
        )

        # Persist if configured
        if self.persist_path:
            self._save_to_disk()

    def clear(self) -> None:
        """Clear all cached entries."""
        self._cache.clear()
        self.hits = 0
        self.misses = 0

    def _evict_oldest(self) -> None:
        """Remove oldest entry to make room."""
        if not self._cache:
            return

        oldest_key = min(
            self._cache.keys(),
            key=lambda k: self._cache[k].created_at
        )
        del self._cache[oldest_key]

    def _save_to_disk(self) -> None:
        """Persist cache to disk."""
        if not self.persist_path:
            return

        try:
            self.persist_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.persist_path, "wb") as f:
                pickle.dump(self._cache, f)
        except Exception as e:
            logger.warning(f"Failed to persist cache: {e}")

    def _load_from_disk(self) -> None:
        """Load cache from disk."""
        if not self.persist_path or not self.persist_path.exists():
            return

        try:
            with open(self.persist_path, "rb") as f:
                self._cache = pickle.load(f)
            logger.info(f"Loaded {len(self._cache)} cached responses")
        except Exception as e:
            logger.warning(f"Failed to load cache: {e}")
            self._cache = {}

    @property
    def hit_rate(self) -> float:
        """Get cache hit rate."""
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0

    def get_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        return {
            "entries": len(self._cache),
            "max_entries": self.max_entries,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": self.hit_rate,
        }


def create_cache(
    persist_dir: Optional[str] = None,
    max_entries: int = 10000,
    max_age_hours: float = 24.0,
) -> ResponseCache:
    """
    Create a response cache with optional persistence.

    Args:
        persist_dir: Directory for cache persistence (None for in-memory only)
        max_entries: Maximum cache entries
        max_age_hours: Cache TTL in hours

    Returns:
        Configured ResponseCache
    """
    persist_path = None
    if persist_dir:
        persist_path = Path(persist_dir) / "llm_cache.pkl"

    return ResponseCache(
        max_entries=max_entries,
        max_age_hours=max_age_hours,
        persist_path=persist_path,
    )
