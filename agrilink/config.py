"""Environment configuration for AgriLink.

Loads the project ``.env`` file (never committed) and exposes the
``DATABASE_URL`` used by the PostgreSQL repository. Keeping this in one
place means the GUI, the migration runner and the tests all read the same
credentials and nothing sensitive is ever hard-coded.
"""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError as exc:  # pragma: no cover - friendly message only
    raise RuntimeError(
        "python-dotenv is required. Install it with: pip install python-dotenv"
    ) from exc

# agrilink/config.py -> project root is two levels up.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

_loaded = False


def load_config() -> str:
    """Load ``.env`` once and return the configured ``DATABASE_URL``.

    Raises a clear error if the variable is missing so the application
    fails fast instead of silently falling back to in-memory storage.
    """
    global _loaded
    if not _loaded:
        # ``override=False`` keeps any real environment variable (e.g. CI).
        load_dotenv(ENV_PATH if ENV_PATH.exists() else None, override=False)
        _loaded = True

    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        raise RuntimeError(
            "DATABASE_URL is not configured. Copy .env.example to .env and set "
            "your PostgreSQL connection, e.g. "
            "postgresql://postgres:YOUR_PASSWORD@localhost:5432/AgriLink"
        )
    return dsn


def database_url() -> str:
    """Convenience accessor used by the repository and migration runner."""
    return load_config()