"""Workspaces, tools and their keys, and flat subscriptions."""

import hashlib
import secrets
from dataclasses import dataclass

from tokentab.errors import BadKey


@dataclass(frozen=True)
class Tool:
    id: int
    workspace_id: int
    name: str


def personal_workspace(pool) -> int:
    """The single workspace used when you run TokenTab for yourself."""
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(2)")
        row = conn.execute("SELECT id FROM workspaces WHERE name = 'Personal'").fetchone()
        return row[0] if row else _insert_workspace(conn, "Personal")


def create_workspace(pool, name: str) -> int:
    with pool.connection() as conn:
        return _insert_workspace(conn, name)


def _insert_workspace(conn, name: str) -> int:
    return conn.execute(
        "INSERT INTO workspaces (name) VALUES (%s) RETURNING id", (name,)
    ).fetchone()[0]


def create_tool(pool, workspace_id, name, requests_per_minute, monthly_budget) -> tuple[Tool, str]:
    """Returns the tool and its key. This is the only time the key can be seen."""
    key = "tt-" + secrets.token_urlsafe(24)
    with pool.connection() as conn:
        tool_id = conn.execute(
            "INSERT INTO tools (workspace_id, name, key_hash, key_hint, requests_per_minute,"
            " monthly_budget, bucket_tokens) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                workspace_id,
                name,
                _hash(key),
                f"tt-...{key[-4:]}",
                requests_per_minute,
                monthly_budget,
                requests_per_minute,
            ),
        ).fetchone()[0]
    return Tool(tool_id, workspace_id, name), key


def find_tool(pool, key: str) -> Tool:
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT id, workspace_id, name FROM tools WHERE key_hash = %s AND active",
            (_hash(key),),
        ).fetchone()
    if row is None:
        raise BadKey("This key is unknown or its tool is paused.")
    return Tool(*row)


def update_tool(pool, tool_id, requests_per_minute, monthly_budget, active) -> None:
    with pool.connection() as conn:
        conn.execute(
            "UPDATE tools SET requests_per_minute = %s, monthly_budget = %s, active = %s"
            " WHERE id = %s",
            (requests_per_minute, monthly_budget, active, tool_id),
        )


def delete_tool(pool, tool_id: int) -> None:
    with pool.connection() as conn:
        conn.execute("DELETE FROM tools WHERE id = %s", (tool_id,))


def add_subscription(pool, workspace_id, name, monthly_cost, renewal_day) -> None:
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO subscriptions (workspace_id, name, monthly_cost, renewal_day)"
            " VALUES (%s, %s, %s, %s)",
            (workspace_id, name, monthly_cost, renewal_day),
        )


def delete_subscription(pool, subscription_id: int) -> None:
    with pool.connection() as conn:
        conn.execute("DELETE FROM subscriptions WHERE id = %s", (subscription_id,))


def _hash(key: str) -> str:
    # A plain hash is enough here: the key is long and random, so it cannot be guessed.
    return hashlib.sha256(key.encode()).hexdigest()
