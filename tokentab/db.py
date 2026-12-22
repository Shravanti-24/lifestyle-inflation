"""Finds a PostgreSQL to talk to and sets up the tables."""

import os
import tempfile
from pathlib import Path

from psycopg_pool import ConnectionPool

SCHEMA = Path(__file__).with_name("schema.sql")
PERSONAL_DATA = Path(__file__).parent.parent / ".pgdata"
DEMO_DATA = Path(tempfile.gettempdir()) / "tokentab-demo"  # made-up data, fine to lose


def open_pool(max_size: int = 10) -> ConnectionPool:
    pool = ConnectionPool(_database_url(), min_size=1, max_size=max_size, open=True)
    with pool.connection() as conn:
        # Two processes starting together must not create the same tables at once.
        conn.execute("SELECT pg_advisory_xact_lock(1)")
        conn.execute(SCHEMA.read_text())
    return pool


def _database_url() -> str:
    """Use DATABASE_URL if it is set, otherwise start a private local PostgreSQL."""
    if url := os.environ.get("DATABASE_URL"):
        return url
    # Imported here so that a hosted database does not need this package at all.
    import pixeltable_pgserver

    data = PERSONAL_DATA if os.environ.get("TOKENTAB_PERSONAL") else DEMO_DATA
    return pixeltable_pgserver.get_server(data).get_uri()
