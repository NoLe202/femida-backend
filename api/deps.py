from __future__ import annotations

import logging
import warnings
from functools import lru_cache

import psycopg2

from api.memory.in_memory import InMemoryMemoryStore
from api.memory.postgres import PostgresMemoryStore
from api.retrieval.stub import StubLegalRetriever
from api.settings import Settings, load_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def _test_postgres_connection(db_dsn: str) -> tuple[bool, str | None]:
    """Test if PostgreSQL connection is available. Returns (success, error_message)."""
    logger.info(f"Testing PostgreSQL connection with DSN: {db_dsn[:50]}...")
    try:
        conn = psycopg2.connect(db_dsn, connect_timeout=5)
        # Test a simple query
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        conn.close()
        logger.info("✓ PostgreSQL connection successful")
        return True, None
    except (psycopg2.OperationalError, psycopg2.DatabaseError) as e:
        error_msg = str(e)
        logger.error(f"✗ PostgreSQL connection failed: {error_msg}")
        return False, error_msg
    except Exception as e:
        error_msg = str(e)
        logger.error(f"✗ Unexpected connection error: {error_msg}")
        return False, error_msg


@lru_cache(maxsize=1)
def get_memory_store() -> InMemoryMemoryStore | PostgresMemoryStore:
    """
    Memory dependency.

    If DB_DSN is set, try to use PostgresMemoryStore; if connection fails,
    fall back to in-memory stub so the server can still start without DB.
    """
    settings = get_settings()
    logger.info(f"Loading memory store. DB_DSN is {'set' if settings.db_dsn else 'not set'}")
    
    if settings.db_dsn:
        success, error_msg = _test_postgres_connection(settings.db_dsn)
        if success:
            logger.info("Using PostgresMemoryStore")
            return PostgresMemoryStore(settings.db_dsn)
        else:
            error_detail = f" Error: {error_msg}" if error_msg else ""
            warnings.warn(
                f"PostgreSQL connection failed (DSN: {settings.db_dsn[:50]}...).{error_detail} "
                "Falling back to in-memory storage. "
                "Ensure PostgreSQL is running and accessible.",
                UserWarning,
            )
            logger.warning("Falling back to InMemoryMemoryStore")
    
    logger.info("Using InMemoryMemoryStore")
    return InMemoryMemoryStore()


@lru_cache(maxsize=1)
def get_retriever() -> StubLegalRetriever:
    return StubLegalRetriever()

