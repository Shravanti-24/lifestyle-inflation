"""The HTTP address your AI tools connect to. It speaks OpenAI's chat format."""

import json
import math
import os
from collections.abc import Iterator
from contextlib import asynccontextmanager, closing
from typing import Annotated

import anyio
from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from tokentab import db
from tokentab.catalog import Catalog
from tokentab.errors import BadKey, GatewayError
from tokentab.gateway import Gateway
from tokentab.providers import connect_providers, simulate_providers
from tokentab.tools import Tool, find_tool


@asynccontextmanager
async def lifespan(app: FastAPI):
    catalog = Catalog()
    if os.environ.get("TOKENTAB_SIMULATE"):
        delay = float(os.environ.get("TOKENTAB_SIMULATE_DELAY", "0.15"))
        providers = simulate_providers(catalog, delay=delay)
    else:
        providers = connect_providers(catalog)
    with db.open_pool() as pool:
        app.state.gateway = Gateway(pool, catalog, providers)
        yield


app = FastAPI(title="TokenTab", lifespan=lifespan)


class ChatRequest(BaseModel):
    """Only what the gateway itself needs. Everything else is passed on untouched."""

    model_config = ConfigDict(extra="allow")

    model: str
    messages: list[dict] = Field(min_length=1)
    stream: bool | None = False
    max_tokens: int | None = Field(default=None, gt=0)
    max_completion_tokens: int | None = Field(default=None, gt=0)


def current_tool(request: Request, authorization: Annotated[str, Header()] = "") -> Tool:
    scheme, _, key = authorization.partition(" ")
    if scheme.lower() != "bearer":
        raise BadKey("Send your TokenTab key as 'Authorization: Bearer tt-...'.")
    return find_tool(request.app.state.gateway.pool, key.strip())


CurrentTool = Annotated[Tool, Depends(current_tool)]


@app.post("/v1/chat/completions")
def chat_completions(chat: ChatRequest, request: Request, tool: CurrentTool):
    gateway: Gateway = request.app.state.gateway
    body = chat.model_dump(exclude_unset=True)
    if not chat.stream:
        return gateway.chat(tool, body)
    return EventStream(_as_events(gateway.stream(tool, body)), media_type="text/event-stream")


class EventStream(StreamingResponse):
    """Closes its events as soon as the tool hangs up, so the cost is recorded right away."""

    def __init__(self, events, **options):
        super().__init__(events, **options)
        self.events = events

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await anyio.to_thread.run_sync(self.events.close)


@app.get("/v1/models")
def list_models(request: Request, tool: CurrentTool):
    gateway: Gateway = request.app.state.gateway
    names = gateway.catalog.available(gateway.providers)
    return {
        "object": "list",
        "data": [{"id": name, "object": "model", "owned_by": "tokentab"} for name in names],
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.exception_handler(GatewayError)
def show_error(request: Request, error: GatewayError):
    headers = {}
    if error.retry_after is not None:
        headers["Retry-After"] = str(math.ceil(error.retry_after))
    return JSONResponse(_error_body(error), status_code=error.status, headers=headers)


def _as_events(chunks: Iterator[dict]) -> Iterator[str]:
    try:
        with closing(chunks):
            for chunk in chunks:
                yield f"data: {json.dumps(chunk)}\n\n"
        yield "data: [DONE]\n\n"
    except GatewayError as error:
        # The reply has already started, so it is too late to send an HTTP error status.
        yield f"data: {json.dumps(_error_body(error))}\n\n"


def _error_body(error: GatewayError) -> dict:
    return {"error": {"message": str(error), "type": error.code, "code": error.code}}
