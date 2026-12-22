from datetime import timedelta

import pytest

from tokentab.admission import admit, refill, settle, spent_this_month
from tokentab.errors import OverBudget, RateLimited
from tokentab.lab import burst


def test_bucket_refills_steadily_and_never_overflows():
    assert refill(0, seconds=30, per_minute=10) == 5
    assert refill(9, seconds=3600, per_minute=10) == 10
    assert refill(4, seconds=-5, per_minute=10) == 4


def test_speed_limit_blocks_and_says_when_to_retry(pool, make_tool):
    tool, _ = make_tool(per_minute=2)
    admit(pool, tool.id, "cheap", 1)
    admit(pool, tool.id, "cheap", 1)
    with pytest.raises(RateLimited) as blocked:
        admit(pool, tool.id, "cheap", 1)
    assert 28 < blocked.value.retry_after <= 30


def test_speed_limit_opens_again_after_waiting(pool, make_tool):
    tool, _ = make_tool(per_minute=1)
    admit(pool, tool.id, "cheap", 1)
    with pool.connection() as conn:  # pretend a minute has passed
        conn.execute(
            "UPDATE tools SET bucket_updated = bucket_updated - %s WHERE id = %s",
            (timedelta(minutes=1), tool.id),
        )
    admit(pool, tool.id, "cheap", 1)


def test_running_requests_count_towards_the_budget(pool, make_tool):
    tool, _ = make_tool(budget=100)
    first = admit(pool, tool.id, "cheap", 80)
    with pytest.raises(OverBudget):
        admit(pool, tool.id, "cheap", 30)
    settle(pool, first, "ok", cost=10)  # it turned out much cheaper
    admit(pool, tool.id, "cheap", 30)


def test_unknown_cost_keeps_the_reservation(pool, make_tool):
    tool, _ = make_tool()
    settle(pool, admit(pool, tool.id, "cheap", 80), "cancelled")
    with pool.connection() as conn:
        assert spent_this_month(conn, tool.id) == 80


def test_last_months_spending_does_not_count(pool, make_tool):
    tool, _ = make_tool(budget=100)
    request_id = admit(pool, tool.id, "cheap", 100)
    with pool.connection() as conn:
        conn.execute(
            "UPDATE requests SET created_at = created_at - interval '32 days' WHERE id = %s",
            (request_id,),
        )
    admit(pool, tool.id, "cheap", 100)


def test_budget_holds_when_requests_arrive_together(pool, workspace):
    result = burst(pool, workspace, 40, per_minute=10_000, budget=50, estimate=10)
    assert (result.allowed, result.spent) == (5, 50)


def test_speed_limit_holds_when_requests_arrive_together(pool, workspace):
    # One request per minute refills far too slowly to matter during the burst.
    result = burst(pool, workspace, 40, per_minute=1, budget=1_000_000, estimate=1)
    assert result.allowed == 1


def test_simple_check_overspends(pool, workspace):
    """Shows that the test above can fail. Timing decides by how much, so try a few times."""
    allowed = [
        burst(pool, workspace, 40, 10_000, budget=50, estimate=10, locked=False).allowed
        for _ in range(5)
    ]
    assert max(allowed) > 5
