"""Reads models.toml: providers, prices and fallback routes."""

import json
import math
import tomllib
from dataclasses import dataclass
from pathlib import Path

from tokentab.errors import UnknownModel

CATALOG_FILE = Path(__file__).parent.parent / "models.toml"
DEFAULT_REPLY_TOKENS = 4096  # assumed when a tool does not say how long the reply may be
TOKENS_PER_IMAGE = 1500


@dataclass(frozen=True)
class Model:
    id: str  # "provider/name"
    input_price: float  # dollars per million tokens, which is micro-dollars per token
    output_price: float
    drop: tuple[str, ...] = ()

    @property
    def provider(self) -> str:
        return self.id.split("/", 1)[0]

    @property
    def name(self) -> str:
        """The name the provider itself uses."""
        return self.id.split("/", 1)[1]

    def cost(self, input_tokens: int, output_tokens: int) -> int:
        """Micro-dollars, rounded up."""
        exact = input_tokens * self.input_price + output_tokens * self.output_price
        return math.ceil(round(exact, 6))


class Catalog:
    def __init__(self, path: Path = CATALOG_FILE):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        self.providers: dict[str, dict] = data["providers"]
        self.routes: dict[str, list[str]] = data["routes"]
        self.models = {
            id: Model(id, m["input"], m["output"], tuple(m.get("drop", ())))
            for id, m in data["models"].items()
        }

    def candidates(self, requested: str, connected) -> list[Model]:
        """The models to try, in order, skipping providers you have no key for."""
        ids = self.routes.get(requested, [requested])
        found = [self.models[id] for id in ids if id in self.models]
        usable = [model for model in found if model.provider in connected]
        if not usable:
            reason = "its provider has no API key" if found else "it is not in models.toml"
            raise UnknownModel(f"Cannot use '{requested}': {reason}.")
        return usable

    def available(self, connected) -> list[str]:
        """Every route and model that would work right now."""
        routes = [
            name
            for name, ids in self.routes.items()
            if any(self.models[id].provider in connected for id in ids)
        ]
        return routes + [id for id, m in self.models.items() if m.provider in connected]


def estimate_cost(models: list[Model], body: dict) -> int:
    """The most this request is likely to cost, on the most expensive model it may reach."""
    input_tokens = _estimate_input_tokens(body)
    output_tokens = (
        body.get("max_completion_tokens") or body.get("max_tokens") or DEFAULT_REPLY_TOKENS
    )
    return max(model.cost(input_tokens, output_tokens) for model in models)


def _estimate_input_tokens(body: dict) -> int:
    characters = len(json.dumps(body.get("tools", "")))
    images = 0
    for message in body["messages"]:
        content = message.get("content") or ""
        if isinstance(content, str):
            characters += len(content)
            continue
        for part in content:
            if part.get("type") == "text":
                characters += len(part["text"])
            else:
                images += 1
    # English averages about 4 characters per token. Dividing by 3 errs on the high side.
    return characters // 3 + images * TOKENS_PER_IMAGE + 10 * len(body["messages"])
