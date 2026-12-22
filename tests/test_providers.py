"""Checks the exact HTTP conversation with a provider, using a fake network."""

import json

import httpx
import pytest

from tokentab.errors import ProviderError
from tokentab.providers import HttpProvider

BODY = {"model": "m", "messages": [], "max_tokens": 5}


def provider(handler, **settings):
    return HttpProvider(
        "https://ai.example/v1", "secret", transport=httpx.MockTransport(handler), **settings
    )


def test_sends_the_key_and_renames_max_tokens():
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), key=request.headers["authorization"])
        seen.update(body=json.loads(request.content))
        return httpx.Response(200, json={"ok": True})

    provider(handler, max_tokens_field="max_completion_tokens").send(BODY)
    assert seen["url"] == "https://ai.example/v1/chat/completions"
    assert seen["key"] == "Bearer secret"
    assert seen["body"] == {"model": "m", "messages": [], "max_completion_tokens": 5}


def test_reads_a_stream():
    text = ': keep-alive\n\ndata: {"n": 1}\n\ndata: {"n": 2}\n\ndata: [DONE]\n\n'

    def handler(request):
        assert json.loads(request.content)["stream_options"] == {"include_usage": True}
        return httpx.Response(200, text=text)

    assert list(provider(handler).stream(BODY)) == [{"n": 1}, {"n": 2}]


def test_error_keeps_status_message_and_wait_time():
    def handler(request):
        error = {"error": {"message": "slow down"}}
        return httpx.Response(429, json=error, headers={"retry-after": "7"})

    with pytest.raises(ProviderError, match="slow down") as raised:
        provider(handler).stream(BODY)
    assert (raised.value.status, raised.value.retry_after) == (429, 7)


@pytest.mark.parametrize("body", ["<html>Bad gateway</html>", "[]", '{"error": "text"}'])
def test_odd_error_bodies_do_not_crash(body):
    with pytest.raises(ProviderError, match="HTTP 502"):
        provider(lambda request: httpx.Response(502, text=body)).send(BODY)


def test_no_connection_becomes_a_provider_error():
    def handler(request):
        raise httpx.ConnectError("no route")

    with pytest.raises(ProviderError) as raised:
        provider(handler).send(BODY)
    assert raised.value.another_might_work
