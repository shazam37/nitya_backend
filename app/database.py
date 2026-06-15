from supabase import create_client, Client
from app.config import settings
from functools import lru_cache


@lru_cache
def get_db() -> Client:
    """Return a singleton Supabase client using the service key (server-side only)."""
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)


# Convenience alias used in routers via Depends
def get_supabase() -> Client:
    return get_db()
