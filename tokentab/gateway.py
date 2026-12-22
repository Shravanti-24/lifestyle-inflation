"""The path of one request: check limits, try providers in order, record the cost."""

import time
from collections.abc import Iterator

from tokentab.admission import admit, settle
from tokentab.catalog import Catalog, Model, estimate_cost
from tokentab.errors import AllProvidersFailed, GatewayError, ProviderError

DEFAULT_REST_SECONDS = 30
LONGEST_REST_SECONDS = 3600


class Gateway:
    def __init__(self, pool, catalog: Catalog, providers: dict):
        self.pool = pool
        self.catalog = catalog
        self.providers = providers

    def chat(self, tool, body: dict) -> dict:
        """Answer in one piece."""
        started = time.perf_counter()
        request_id, model, reply, note = self._start(tool, body, stream=False)
        usage = reply.get("usage")
        settle(
            self.pool,
            request_id,
            "ok",
            model.id,
            usage,
            _cost(model, usage),
            time.perf_counter() - started,
            note,
        )
        return reply

    def stream(self, tool, body: dict) -> Iterator[dict]:
        """Answer piece by piece. Errors before the first piece are raised right here."""
        started = time.perf_counter()
        request_id, model, chunks, note = self._start(tool, body, stream=True)
        wants_usage = (body.get("stream_options") or {}).get("include_usage")
        return self._relay(request_id, model, chunks, note, wants_usage, started)

    def _relay(self, request_id, model, chunks, note, wants_usage, started):
        usage = None
        status = "cancelled"  # stays this way if the tool hangs up and we never reach the end
        try:
            for chunk in chunks:
                usage = chunk.get("usage") or usage
                # We always ask for the usage, but only pass it on to tools that asked too.
                if chunk.get("choices") or wants_usage:
                    yield chunk
            status = "ok"
        except ProviderError:
            status = "failed"
            raise
        finally:
            settle(
                self.pool,
                request_id,
                status,
                model.id,
                usage,
                _cost(model, usage),
                time.perf_counter() - started,
                note,
            )

    def _start(self, tool, body: dict, stream: bool):
        models = self.catalog.candidates(body["model"], self.providers)
        request_id = admit(self.pool, tool.id, body["model"], estimate_cost(models, body))
        try:
            model, reply, tried = self._first_that_answers(tool, models, body, stream)
        except Exception as error:
            note = str(error) if isinstance(error, GatewayError) else type(error).__name__
            settle(self.pool, request_id, "failed", cost=0, note=note)
            raise
        return request_id, model, reply, "; ".join(tried) or None

    def _first_that_answers(self, tool, models: list[Model], body: dict, stream: bool):
        tried = []
        resting = self._resting_providers(tool.workspace_id)
        # sorted() keeps the order of equal items, so this only moves resting ones to the end.
        for model in sorted(models, key=lambda model: model.provider in resting):
            provider = self.providers[model.provider]
            request = {k: v for k, v in body.items() if k not in model.drop}
            request["model"] = model.name
            try:
                reply = provider.stream(request) if stream else provider.send(request)
                return model, reply, tried
            except ProviderError as error:
                if not error.another_might_work:
                    raise
                tried.append(f"{model.id}: {error}")
                self._rest(tool.workspace_id, model.provider, error.retry_after)
        raise AllProvidersFailed(tried)

    def _resting_providers(self, workspace_id: int) -> set[str]:
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT provider FROM provider_rests WHERE workspace_id = %s AND until > now()",
                (workspace_id,),
            ).fetchall()
        return {provider for (provider,) in rows}

    def _rest(self, workspace_id: int, provider: str, seconds: float | None) -> None:
        seconds = min(seconds or DEFAULT_REST_SECONDS, LONGEST_REST_SECONDS)
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO provider_rests (workspace_id, provider, until)"
                " VALUES (%s, %s, now() + make_interval(secs => %s))"
                " ON CONFLICT (workspace_id, provider) DO UPDATE SET until = excluded.until",
                (workspace_id, provider, seconds),
            )


def _cost(model: Model, usage: dict | None) -> int | None:
    if not usage:
        return None
    return model.cost(usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0)
