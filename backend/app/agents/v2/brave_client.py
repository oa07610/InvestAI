"""
Rate-limited Brave Search client with batching, caching, and 429 backoff.

Provides a single entry point for all Brave Search usage in the pipeline,
enforcing a query budget per run and aggressive caching.
"""

from __future__ import annotations

import logging
import random
import time
from typing import Any

import httpx

from app.agents.v2 import cache as _cache
from app.config import settings

logger = logging.getLogger(__name__)

# ── Configuration ─────────────────────────────────────────────────────

DEFAULT_BUDGET = 20           # max queries per pipeline run
CACHE_TTL_NEWS = 3600         # 1 hour for news
CACHE_TTL_UNIVERSE = 43200    # 12 hours for universe discovery
HTTP_TIMEOUT = 12
MAX_RETRIES = 3
BASE_BACKOFF = 1.5            # seconds


class BraveClient:
    """
    Rate-limited, budget-aware Brave Search client.

    Usage:
        client = BraveClient(budget=20)
        results = client.search("query", count=5)
        results = client.search_batched(["q1", "q2", "q3"], count=5)
        print(f"Queries used: {client.queries_used}/{client.budget}")
    """

    def __init__(self, budget: int = DEFAULT_BUDGET, cache_ttl: int = CACHE_TTL_NEWS):
        self.budget = budget
        self.queries_used = 0
        self.cache_ttl = cache_ttl
        self._api_key = settings.brave_search_api_key

    @property
    def budget_remaining(self) -> int:
        return max(0, self.budget - self.queries_used)

    def search(
        self,
        query: str,
        count: int = 5,
        freshness: str = "pw",
        cache_ns: str = "brave_search",
    ) -> list[dict[str, str]]:
        """
        Single query with caching + budget + retry.

        Returns list of {title, url, snippet, date}.
        """
        if not self._api_key:
            logger.debug("Brave Search API key not set — skipping")
            return []

        if self.queries_used >= self.budget:
            logger.warning("Brave query budget exhausted (%d/%d)", self.queries_used, self.budget)
            return []

        # Check cache first
        key = _cache.cache_key(query, str(count), freshness)
        cached = _cache.get(cache_ns, key, ttl_seconds=self.cache_ttl)
        if cached is not None:
            logger.debug("Brave cache hit for: %s", query[:60])
            return cached

        # Execute with retry + backoff
        results = self._execute(query, count, freshness)

        # Cache even empty results (prevents re-querying failed queries)
        _cache.put(cache_ns, key, results)
        self.queries_used += 1

        return results

    def search_batched(
        self,
        queries: list[str],
        count: int = 5,
        freshness: str = "pw",
        cache_ns: str = "brave_search",
    ) -> list[dict[str, str]]:
        """
        Run multiple queries sequentially, respecting budget.
        Returns combined results from all queries.
        """
        all_results: list[dict[str, str]] = []
        for q in queries:
            if self.budget_remaining <= 0:
                logger.warning("Budget exhausted, skipping remaining %d queries",
                               len(queries) - queries.index(q))
                break
            all_results.extend(self.search(q, count=count, freshness=freshness, cache_ns=cache_ns))
        return all_results

    def _execute(self, query: str, count: int, freshness: str) -> list[dict[str, str]]:
        """Execute a single Brave Search with retry + exponential backoff on 429."""
        url = "https://api.search.brave.com/res/v1/web/search"
        headers = {
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": self._api_key,
        }
        params = {
            "q": query,
            "count": min(count, 20),
            "text_decorations": "false",
            "search_lang": "en",
            "freshness": freshness,
        }

        for attempt in range(MAX_RETRIES):
            try:
                resp = httpx.get(url, headers=headers, params=params, timeout=HTTP_TIMEOUT)

                if resp.status_code == 429:
                    wait = BASE_BACKOFF * (2 ** attempt) + random.uniform(0, 1)
                    logger.warning("Brave 429 rate-limited, backing off %.1fs (attempt %d)", wait, attempt + 1)
                    time.sleep(wait)
                    continue

                resp.raise_for_status()
                data = resp.json()
                results: list[dict[str, str]] = []
                for item in (data.get("web", {}).get("results", []))[:count]:
                    results.append({
                        "title": item.get("title", ""),
                        "url": item.get("url", ""),
                        "snippet": item.get("description", ""),
                        "date": item.get("age", ""),
                    })
                return results

            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 429 and attempt < MAX_RETRIES - 1:
                    wait = BASE_BACKOFF * (2 ** attempt) + random.uniform(0, 1)
                    time.sleep(wait)
                    continue
                logger.debug("Brave Search failed for '%s': %s", query[:60], exc)
                return []
            except Exception as exc:
                logger.debug("Brave Search error for '%s': %s", query[:60], exc)
                return []

        return []
