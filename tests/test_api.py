import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

from tokentab.api import EventStream, app
from tokentab.tools import update_tool

CHAT = {"model": "cheap", "messages": [{"role": "user", "content": "Hi"}]}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TOKENTAB_SIMULATE", "1")
    monkeypatch.setenv("TOKENTAB_SIMULATE_DELAY", "0")
    with TestClient(app) as client:
        yield client


def headers(key):
    return {"Authorization": f"Bearer {key}"}


def test_chat(client, make_tool):
    _, key = make_tool()
    reply = client.post("/v1/chat/completions", json=CHAT, headers=headers(key))
    assert reply.status_code == 200
    assert "simulated" in reply.json()["choices"][0]["message"]["content"]


def test_stream_is_valid_server_sent_events(client, make_tool):
    _, key = make_tool()
    reply = client.post("/v1/chat/completions", json=CHAT | {"stream": True}, headers=headers(key))
    assert reply.headers["content-type"].startswith("text/event-stream")
    events = [line.removeprefix("data: ") for line in reply.text.splitlines() if line]
    assert events[-1] == "[DONE]"
    assert json.loads(events[0])["choices"]


@pytest.mark.parametrize("sent", [{}, headers("tt-wrong"), {"Authorization": "Basic abc"}])
def test_bad_keys_are_refused(client, sent):
    reply = client.post("/v1/chat/completions", json=CHAT, headers=sent)
    assert reply.status_code == 401
    assert reply.json()["error"]["code"] == "invalid_api_key"


def test_paused_tool_is_refused(client, pool, make_tool):
    tool, key = make_tool()
    update_tool(pool, tool.id, 10, 10, active=False)
    reply = client.post("/v1/chat/completions", json=CHAT, headers=headers(key))
    assert reply.status_code == 401


def test_speed_limit_is_a_429_with_retry_after(client, make_tool):
    _, key = make_tool(per_minute=1)
    client.post("/v1/chat/completions", json=CHAT, headers=headers(key))
    reply = client.post("/v1/chat/completions", json=CHAT, headers=headers(key))
    assert reply.status_code == 429
    assert 55 <= int(reply.headers["retry-after"]) <= 60


def test_budget_error_comes_before_a_stream_starts(client, make_tool):
    _, key = make_tool(budget=0)
    reply = client.post("/v1/chat/completions", json=CHAT | {"stream": True}, headers=headers(key))
    assert reply.status_code == 402
    assert reply.json()["error"]["code"] == "budget_exceeded"


def test_models_lists_routes_first(client, make_tool):
    _, key = make_tool()
    models = client.get("/v1/models", headers=headers(key)).json()["data"]
    assert [model["id"] for model in models[:3]] == ["smart", "cheap", "local"]


def test_hanging_up_closes_the_stream_at_once():
    closed = []

    def events():
        try:
            yield "first"
            yield "second"
        finally:
            closed.append(True)

    async def send(message):
        if message.get("body"):
            raise OSError("the tool hung up")

    async def receive():
        await asyncio.Event().wait()

    scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
    stream = EventStream(events())
    with pytest.raises(ClientDisconnect):
        asyncio.run(stream(scope, receive, send))
    assert closed
