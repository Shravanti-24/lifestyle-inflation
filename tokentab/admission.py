"""Decides whether a request may go ahead.

Both the speed limit and the budget are "look, then act" checks. If two requests look at the
same moment, both see room for one more and both go through. So the tool's row is locked
first, which makes requests from the same tool take turns. Other tools are not affected, and
the lock is released before the AI provider is called.
"""

import math

from tokentab.errors import OverBudget, RateLimited


def admit(pool, tool_id: int, requested: str, estimate: int) -> int:
    """Reserve `estimate` micro-dollars and return the new request's id, or raise."""
    with pool.connection() as conn:
        limit, budget, tokens, updated = conn.execute(
            "SELECT requests_per_minute, monthly_budget, bucket_tokens, bucket_updated"
            " FROM tools WHERE id = %s FOR UPDATE",
            (tool_id,),
        ).fetchone()
        # Asked for after the lock is ours, so time spent waiting for it is counted.
        now = conn.execute("SELECT clock_timestamp()").fetchone()[0]
        tokens = refill(tokens, (now - updated).total_seconds(), limit)

        if tokens < 1:
            status = "rate_limited"
        elif spent_this_month(conn, tool_id) + estimate > budget:
            status = "over_budget"
        else:
            status = "running"
            tokens -= 1

        conn.execute(
            "UPDATE tools SET bucket_tokens = %s, bucket_updated = %s WHERE id = %s",
            (tokens, now, tool_id),
        )
        request_id = conn.execute(
            "INSERT INTO requests (tool_id, requested, status, cost)"
            " VALUES (%s, %s, %s, %s) RETURNING id",
            (tool_id, requested, status, estimate if status == "running" else 0),
        ).fetchone()[0]
    # Raised only now, because raising inside the block would undo the row we just wrote.
    if status == "rate_limited":
        raise RateLimited(retry_after=(1 - tokens) * 60 / limit)
    if status == "over_budget":
        raise OverBudget
    return request_id


def refill(tokens: float, seconds: float, per_minute: int) -> float:
    """Token bucket: it fills at a steady rate and never holds more than a minute's worth."""
    return min(per_minute, tokens + max(0.0, seconds) * per_minute / 60)


def spent_this_month(conn, tool_id: int) -> int:
    """Micro-dollars spent since the 1st (UTC), including requests still running."""
    return conn.execute(
        "SELECT coalesce(sum(cost), 0)::bigint FROM requests WHERE tool_id = %s"
        " AND created_at >= date_trunc('month', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'",
        (tool_id,),
    ).fetchone()[0]


def settle(pool, request_id, status, model=None, usage=None, cost=None, latency=0.0, note=None):
    """Replace the reservation with what really happened.

    If the cost is unknown (the tool hung up early, say), the reservation stays. The total
    can then be slightly too high, but a budget is never quietly overspent.
    """
    usage = usage or {}
    with pool.connection() as conn:
        conn.execute(
            "UPDATE requests SET status = %s, model = %s, input_tokens = %s, output_tokens = %s,"
            " cost = coalesce(%s, cost), latency_ms = %s, note = %s WHERE id = %s",
            (
                status,
                model,
                usage.get("prompt_tokens") or 0,
                usage.get("completion_tokens") or 0,
                cost,
                math.ceil(latency * 1000),
                note,
                request_id,
            ),
        )
