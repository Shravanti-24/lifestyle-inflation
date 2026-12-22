"""Fills a visitor's private demo workspace with made-up history."""

import random
from datetime import UTC, datetime, timedelta

from tokentab.catalog import Catalog
from tokentab.tools import add_subscription, create_tool, create_workspace

DOLLAR = 1_000_000


def create_demo_workspace(pool, catalog: Catalog) -> int:
    with pool.connection() as conn:
        conn.execute(
            "DELETE FROM workspaces WHERE name = 'Demo' AND created_at < now() - interval '1 day'"
        )
    workspace_id = create_workspace(pool, "Demo")
    rng = random.Random(7)  # every visitor starts from the same history
    rows = []
    for name, route, per_day, per_minute, budget in [
        ("Coding assistant", "smart", 14, 30, 15 * DOLLAR),
        ("Notes summarizer", "cheap", 9, 10, 1 * DOLLAR),
        ("Research chat", "smart", 5, 20, 8 * DOLLAR),
    ]:
        tool, _ = create_tool(pool, workspace_id, name, per_minute, budget)
        rows += _history(rng, tool.id, route, per_day, catalog)
    with pool.connection() as conn, conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO requests (tool_id, requested, model, status, input_tokens,"
            " output_tokens, cost, latency_ms, note, created_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            rows,
        )
    add_subscription(pool, workspace_id, "Example chat plan", 20 * DOLLAR, 5)
    add_subscription(pool, workspace_id, "Example image plan", 10 * DOLLAR, 18)
    return workspace_id


def _history(rng, tool_id, route, per_day, catalog):
    now = datetime.now(UTC)
    first, second = (catalog.models[id] for id in catalog.routes[route][:2])
    for day in range(30):
        for _ in range(rng.randint(per_day // 2, per_day)):
            rescued = rng.random() < 0.06
            model = second if rescued else first
            input_tokens, output_tokens = rng.randint(300, 6000), rng.randint(100, 1500)
            yield (
                tool_id,
                route,
                model.id,
                "ok",
                input_tokens,
                output_tokens,
                model.cost(input_tokens, output_tokens),
                rng.randint(600, 6000),
                f"{first.id}: simulated outage" if rescued else None,
                now - timedelta(days=day, minutes=rng.randint(5, 1400)),
            )
