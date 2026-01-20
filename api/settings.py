from __future__ import annotations

from dataclasses import dataclass
from os import getenv
from pathlib import Path

from dotenv import load_dotenv

# Load .env file - check api/ directory first, then parent directory
api_dir = Path(__file__).parent
parent_dir = api_dir.parent
# Try api/.env first (where it currently exists), then femida-backend/.env
env_path = api_dir / ".env" if (api_dir / ".env").exists() else parent_dir / ".env"
load_dotenv(dotenv_path=env_path, override=True)


@dataclass(frozen=True)
class Settings:
    """
    Runtime configuration via environment variables.

    NOTE: This service is designed to be production-ready, but DB/RAG integrations are stubbed for now.
    """

    openai_api_key: str | None = None
    openai_model: str = "gpt-5.2"

    # Database (for chat memory). Optional: server can still run with in-memory stubs.
    db_dsn: str | None = None

    # Memory behavior (ChatGPT-like): summary + last N messages
    history_last_n: int = 12

    # Simple operational knobs
    sse_keepalive_seconds: float = 15.0


def load_settings() -> Settings:
    import logging
    logger = logging.getLogger(__name__)
    
    # Log which .env file is being loaded
    api_dir = Path(__file__).parent
    parent_dir = api_dir.parent
    env_path = api_dir / ".env" if (api_dir / ".env").exists() else parent_dir / ".env"
    logger.info(f"Loading settings from .env file: {env_path}")
    
    key = getenv("OPENAI_API_KEY")
    model = getenv("OPENAI_MODEL", "gpt-5.2")
    db_dsn = getenv("DB_DSN")
    last_n = int(getenv("HISTORY_LAST_N", "12"))
    keepalive = float(getenv("SSE_KEEPALIVE_SECONDS", "15"))
    
    # Log what was loaded (but don't log sensitive data in full)
    logger.info(f"DB_DSN loaded: {'Yes' if db_dsn else 'No'}")
    if db_dsn:
        # Log first part of DSN for debugging (without password)
        dsn_preview = db_dsn.split('password=')[0] + 'password=***' if 'password=' in db_dsn else db_dsn[:50]
        logger.info(f"DB_DSN preview: {dsn_preview}")
    
    return Settings(
        openai_api_key=key,
        openai_model=model,
        db_dsn=db_dsn,
        history_last_n=last_n,
        sse_keepalive_seconds=keepalive,
    )

