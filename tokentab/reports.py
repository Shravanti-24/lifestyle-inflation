"""The numbers behind the dashboard. Each function is one SQL query."""

import pandas as pd

MONTH_START = "date_trunc('month', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'"


def _frame(pool, query: str, *values) -> pd.DataFrame:
    with pool.connection() as conn:
        cursor = conn.execute(query, values)
        return pd.DataFrame(cursor.fetchall(), columns=[c.name for c in cursor.description])


def month_summary(pool, workspace_id: int) -> dict:
    return (
        _frame(
            pool,
            f"""
            SELECT coalesce(sum(r.cost), 0)::bigint AS cost,
                   coalesce(sum(r.input_tokens + r.output_tokens), 0)::bigint AS tokens,
                   count(*) FILTER (WHERE r.status = 'ok') AS answered,
                   count(*) FILTER (WHERE r.status = 'ok' AND r.note IS NOT NULL) AS rescued,
                   count(*) FILTER (WHERE r.status IN ('rate_limited', 'over_budget')) AS blocked,
                   count(*) FILTER (WHERE r.status = 'failed') AS failed
            FROM requests r JOIN tools t ON t.id = r.tool_id
            WHERE t.workspace_id = %s AND r.created_at >= {MONTH_START}
            """,
            workspace_id,
        )
        .iloc[0]
        .to_dict()
    )


def daily_cost(pool, workspace_id: int, days: int = 30) -> pd.DataFrame:
    """One row per day, including days with no requests."""
    return _frame(
        pool,
        """
        SELECT day::date AS day, coalesce(sum(r.cost), 0)::float / 1e6 AS dollars
        FROM generate_series((now() AT TIME ZONE 'UTC')::date - %s::int,
                             (now() AT TIME ZONE 'UTC')::date, '1 day') AS day
        LEFT JOIN (requests r JOIN tools t ON t.id = r.tool_id AND t.workspace_id = %s)
               ON (r.created_at AT TIME ZONE 'UTC')::date = day::date
        GROUP BY day ORDER BY day
        """,
        days - 1,
        workspace_id,
    )


def cost_by_model(pool, workspace_id: int) -> pd.DataFrame:
    return _frame(
        pool,
        f"""
        SELECT r.model, sum(r.cost)::float / 1e6 AS dollars, count(*) AS requests,
               sum(r.input_tokens + r.output_tokens)::bigint AS tokens,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY r.latency_ms)::int AS typical_ms
        FROM requests r JOIN tools t ON t.id = r.tool_id
        WHERE t.workspace_id = %s AND r.status = 'ok' AND r.created_at >= {MONTH_START}
        GROUP BY r.model ORDER BY dollars DESC
        """,
        workspace_id,
    )


def tools(pool, workspace_id: int) -> pd.DataFrame:
    return _frame(
        pool,
        f"""
        SELECT t.id, t.name, t.key_hint, t.requests_per_minute, t.monthly_budget, t.active,
               coalesce(sum(r.cost), 0)::bigint AS spent, count(r.id) AS requests
        FROM tools t
        LEFT JOIN requests r ON r.tool_id = t.id AND r.created_at >= {MONTH_START}
        WHERE t.workspace_id = %s
        GROUP BY t.id ORDER BY t.id
        """,
        workspace_id,
    )


def recent_requests(pool, workspace_id: int, limit: int = 100) -> pd.DataFrame:
    return _frame(
        pool,
        """
        SELECT r.created_at, t.name AS tool, r.requested, r.model, r.status,
               r.input_tokens + r.output_tokens AS tokens, r.cost::float / 1e6 AS dollars,
               r.latency_ms, r.note
        FROM requests r JOIN tools t ON t.id = r.tool_id
        WHERE t.workspace_id = %s ORDER BY r.created_at DESC, r.id DESC LIMIT %s
        """,
        workspace_id,
        limit,
    )


def subscriptions(pool, workspace_id: int) -> pd.DataFrame:
    return _frame(
        pool,
        "SELECT id, name, monthly_cost, renewal_day FROM subscriptions"
        " WHERE workspace_id = %s ORDER BY renewal_day, id",
        workspace_id,
    )
