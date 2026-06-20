import logging
from typing import Any

from supabase import create_client, Client

from app.config import settings

logger = logging.getLogger(__name__)


class _UnavailableSupabaseClient:
    """Null object used when Supabase credentials are not configured."""

    def table(self, name: str):
        raise RuntimeError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_KEY to enable database features."
        )


def _build_supabase_client() -> Client | _UnavailableSupabaseClient:
    if not settings.supabase_url or not settings.supabase_key:
        logger.warning("Supabase credentials missing. Running in CSV/local-only mode.")
        return _UnavailableSupabaseClient()
    try:
        return create_client(settings.supabase_url, settings.supabase_key)
    except Exception as exc:
        logger.warning(f"Failed to initialize Supabase client: {exc}")
        return _UnavailableSupabaseClient()


supabase: Any = _build_supabase_client()


def get_supabase() -> Any:
    """FastAPI dependency that returns the Supabase client."""
    return supabase
