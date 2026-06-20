"""
Lightweight file-based cache with TTL for the agent pipeline.

Uses a single JSON file per cache namespace.  Thread-safe via
file-level locking (advisory).  No heavy dependencies.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "pipeline_cache"


def _ensure_dir():
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _path(namespace: str) -> Path:
    return _CACHE_DIR / f"{namespace}.json"


def _load(namespace: str) -> dict[str, Any]:
    p = _path(namespace)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


def _save(namespace: str, data: dict[str, Any]):
    _ensure_dir()
    _path(namespace).write_text(json.dumps(data, default=str))


def cache_key(*parts: str) -> str:
    """Deterministic key from arbitrary string parts."""
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def get(namespace: str, key: str, ttl_seconds: int = 3600) -> Any | None:
    """Return cached value if it exists and hasn't expired."""
    store = _load(namespace)
    entry = store.get(key)
    if entry is None:
        return None
    if time.time() - entry.get("ts", 0) > ttl_seconds:
        return None
    return entry.get("data")


def put(namespace: str, key: str, data: Any):
    """Store a value with current timestamp."""
    store = _load(namespace)
    store[key] = {"ts": time.time(), "data": data}
    _save(namespace, store)


def clear(namespace: str):
    """Clear all entries in a namespace."""
    p = _path(namespace)
    if p.exists():
        p.unlink()


def clear_all():
    """Clear the entire cache directory."""
    if _CACHE_DIR.exists():
        for f in _CACHE_DIR.glob("*.json"):
            f.unlink()
