"""Sends many requests at the same instant, with and without the lock.

This is an experiment for the dashboard and the tests. Real requests never use it.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from tokentab.admission import admit, refill, spent_this_month
from tokentab.errors import OverBudget, RateLimited
from tokentab.tools import create_tool, delete_tool


@dataclass
class Burst:
    sent: int
    allowed: int
    spent: int
    seconds: float


def admit_without_lock(pool, tool_id, requested, estimate) -> int:
    """The obvious version, and it is wrong: many requests read the same old numbers."""
    with pool.connection() as conn:
        limit, budget, tokens, updated, now = conn.execute(
            "SELECT requests_per_minute, monthly_budget, bucket_tokens, bucket_updated,"
            " clock_timestamp() FROM tools WHERE id = %s",  # no FOR UPDATE
            (tool_id,),
        ).fetchone()
        tokens = refill(tokens, (now - updated).total_seconds(), limit)
        if tokens < 1:
            raise RateLimited(1)
        if spent_this_month(conn, tool_id) + estimate > budget:
            raise OverBudget
        conn.execute(
            "UPDATE tools SET bucket_tokens = %s, bucket_updated = %s WHERE id = %s",
            (tokens - 1, now, tool_id),
        )
        return conn.execute(
            "INSERT INTO requests (tool_id, requested, status, cost)"
            " VALUES (%s, %s, 'running', %s) RETURNING id",
            (tool_id, requested, estimate),
        ).fetchone()[0]


def burst(pool, workspace_id, requests, per_minute, budget, estimate, locked=True) -> Burst:
    """Uses a temporary tool, so the experiment never shows up in anyone's totals."""
    tool, key = create_tool(pool, workspace_id, f"Lab {time.time_ns()}", per_minute, budget)
    check = admit if locked else admit_without_lock
    start_line = threading.Barrier(requests)

    def send(_):
        start_line.wait()
        try:
            check(pool, tool.id, "lab", estimate)
            return True
        except (RateLimited, OverBudget):
            return False

    try:
        started = time.perf_counter()
        with ThreadPoolExecutor(requests) as threads:
            allowed = sum(threads.map(send, range(requests)))
        seconds = time.perf_counter() - started
        with pool.connection() as conn:
            spent = spent_this_month(conn, tool.id)
    finally:
        delete_tool(pool, tool.id)
    return Burst(requests, allowed, spent, seconds)
