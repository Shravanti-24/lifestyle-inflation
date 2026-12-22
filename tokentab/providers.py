"""Talks to AI providers. They all accept OpenAI's chat format, so one class covers them."""

import json
import os
import random
import time
from collections.abc import Iterator

import httpx

from tokentab.errors import ProviderError


class HttpProvider:
    def __init__(self, base_url: str, key: str, max_tokens_field="max_tokens", transport=None):
        self.max_tokens_field = max_tokens_field
        self.client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {key}"},
            timeout=httpx.Timeout(120, connect=10),
            transport=transport,
        )

    def send(self, body: dict) -> dict:
        response = self._post(body)
        try:
            response.read()
            return response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError(503, f"The reply could not be read: {error}") from error
        finally:
            response.close()

    def stream(self, body: dict) -> Iterator[dict]:
        """Connects right away, so a failure can still be handled by another provider."""
        response = self._post(body | {"stream_options": {"include_usage": True}})
        return self._read_events(response)

    def _post(self, body: dict) -> httpx.Response:
        if self.max_tokens_field != "max_tokens" and "max_tokens" in body:
            body = dict(body)
            body[self.max_tokens_field] = body.pop("max_tokens")
        request = self.client.build_request("POST", "chat/completions", json=body)
        try:
            response = self.client.send(request, stream=True)
            if response.is_success:
                return response
            response.read()
        except httpx.HTTPError as error:
            raise ProviderError(503, f"Could not reach it: {type(error).__name__}") from error
        raise ProviderError(response.status_code, _message(response), _retry_after(response))

    @staticmethod
    def _read_events(response: httpx.Response) -> Iterator[dict]:
        try:
            for line in response.iter_lines():
                data = line.removeprefix("data:").strip()
                if line.startswith("data:") and data != "[DONE]":
                    yield json.loads(data)
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError(503, "The connection dropped during the reply") from error
        finally:
            response.close()


def _message(response: httpx.Response) -> str:
    try:
        error = response.json()["error"]
        return str(error["message"])[:300]
    except (ValueError, KeyError, TypeError):
        return f"HTTP {response.status_code}"


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):  # missing, or given as a date
        return None


class SimulatedProvider:
    """Behaves like a provider without a network, a key or a bill. Used by the demo."""

    def __init__(self, down: bool = False, delay: float = 0.15):
        self.down = down
        self.delay = delay

    def send(self, body: dict) -> dict:
        self._think()
        words = self._reply(body).split()
        return {
            "id": "simulated",
            "object": "chat.completion",
            "model": body["model"],
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": " ".join(words)},
                    "finish_reason": "stop",
                }
            ],
            "usage": self._usage(body, words),
        }

    def stream(self, body: dict) -> Iterator[dict]:
        self._think()
        return self._chunks(body, self._reply(body).split())

    def _chunks(self, body, words):
        base = {"id": "simulated", "object": "chat.completion.chunk", "model": body["model"]}
        for word in words:
            time.sleep(self.delay / 10)
            delta = {"role": "assistant", "content": word + " "}
            yield base | {"choices": [{"index": 0, "delta": delta, "finish_reason": None}]}
        yield base | {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
        yield base | {"choices": [], "usage": self._usage(body, words)}

    def _think(self):
        time.sleep(random.uniform(self.delay / 2, self.delay * 1.5))
        if self.down:
            raise ProviderError(503, "simulated outage")

    @staticmethod
    def _reply(body: dict) -> str:
        return (
            f"This is a simulated reply from {body['model']}. No AI was called and nothing was"
            " charged, but the limits, the fallback and the cost you see went through the same"
            " code that handles real requests."
        )

    @staticmethod
    def _usage(body: dict, words: list[str]) -> dict:
        prompt = sum(len(str(message.get("content", ""))) for message in body["messages"]) // 4
        reply = len(words) * 4 // 3
        return {
            "prompt_tokens": prompt,
            "completion_tokens": reply,
            "total_tokens": prompt + reply,
        }


def connect_providers(catalog) -> dict[str, HttpProvider]:
    """One entry for each provider whose API key is set."""
    return {
        name: HttpProvider(
            settings["base_url"], key, settings.get("max_tokens_field", "max_tokens")
        )
        for name, settings in catalog.providers.items()
        if (key := os.environ.get(settings["key_env"]))
    }


def simulate_providers(catalog, down=(), delay=0.15) -> dict[str, SimulatedProvider]:
    return {name: SimulatedProvider(name in down, delay) for name in catalog.providers}
