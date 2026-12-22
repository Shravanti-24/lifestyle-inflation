"""Loads three real gateway processes that share one PostgreSQL. AI replies are simulated and
instant, so the timings show only what TokenTab itself adds.

Run it with: python benchmark.py
"""

import os
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import httpx

from tokentab import db
from tokentab.admission import spent_this_month
from tokentab.tools import create_tool, create_workspace

PORTS = (8101, 8102, 8103)
CLIENTS = 60
NO_LIMIT = 1_000_000_000


def main():
    environment = os.environ | {"TOKENTAB_SIMULATE": "1", "TOKENTAB_SIMULATE_DELAY": "0"}
    with db.open_pool() as pool:
        workspace = create_workspace(pool, "Benchmark")
        gateways = [
            subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "tokentab.api:app"]
                + ["--port", str(port), "--log-level", "error"],
                env=environment,
            )
            for port in PORTS
        ]
        try:
            for port in PORTS:
                wait_until_ready(port)
            check_speed_limit(pool, workspace)
            check_budget(pool, workspace)
            measure(pool, workspace, tools=1)
            measure(pool, workspace, tools=30)
        finally:
            for gateway in gateways:
                gateway.terminate()
                gateway.wait()
            with pool.connection() as conn:
                conn.execute("DELETE FROM workspaces WHERE id = %s", (workspace,))


def check_speed_limit(pool, workspace):
    _, key = create_tool(pool, workspace, "Speed", 100, NO_LIMIT)
    statuses, seconds, _ = send([key], 900)
    most = 100 + int(seconds * 100 / 60) + 1
    print(f"Speed limit 100/min: 900 sent in {seconds:.1f}s, {statuses[200]} allowed")
    print(f"  (at most {most} is correct, because the limit refills while the test runs)")


def check_budget(pool, workspace):
    budget = 5_000  # half a cent
    tool, key = create_tool(pool, workspace, "Budget", 1_000_000, budget)
    statuses, _, _ = send([key], 900)
    with pool.connection() as conn:
        spent = spent_this_month(conn, tool.id)
    print(
        f"Budget ${budget / 1e6:.4f}: 900 sent, {statuses[200]} allowed,"
        f" {statuses[402]} refused, ${spent / 1e6:.4f} spent"
    )


def measure(pool, workspace, tools):
    keys = [
        create_tool(pool, workspace, f"{tools} tools, number {n}", 1_000_000, NO_LIMIT)[1]
        for n in range(tools)
    ]
    send(keys, 300)  # warm up
    statuses, seconds, latencies = send(keys, 3000)
    median, slow = latencies[len(latencies) // 2], latencies[int(len(latencies) * 0.95)]
    print(
        f"{tools:>2} tools, {CLIENTS} clients: {statuses[200] / seconds:.0f} requests/s,"
        f" median {median * 1000:.0f} ms, 95th percentile {slow * 1000:.0f} ms,"
        f" {statuses.total() - statuses[200]} errors"
    )


def send(keys, count):
    """Send `count` requests from CLIENTS threads, spread over all gateways and keys."""
    body = {
        "model": "cheap",
        "messages": [{"role": "user", "content": "Hello"}],
        "max_tokens": 1000,
    }
    limits = httpx.Limits(max_connections=CLIENTS, max_keepalive_connections=CLIENTS)
    with httpx.Client(timeout=60, limits=limits) as client:

        def request(n):
            started = time.perf_counter()
            reply = client.post(
                f"http://127.0.0.1:{PORTS[n % len(PORTS)]}/v1/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {keys[n % len(keys)]}"},
            )
            return reply.status_code, time.perf_counter() - started

        started = time.perf_counter()
        with ThreadPoolExecutor(CLIENTS) as threads:
            answers = list(threads.map(request, range(count)))
        seconds = time.perf_counter() - started
    return Counter(status for status, _ in answers), seconds, sorted(t for _, t in answers)


def wait_until_ready(port):
    for _ in range(100):
        try:
            httpx.get(f"http://127.0.0.1:{port}/health").raise_for_status()
            return
        except httpx.HTTPError:
            time.sleep(0.2)
    raise RuntimeError(f"The gateway on port {port} did not start")


if __name__ == "__main__":
    main()
