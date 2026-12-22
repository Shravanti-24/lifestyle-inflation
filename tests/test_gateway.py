import pytest

from tokentab.errors import AllProvidersFailed, ProviderError, UnknownModel
from tokentab.gateway import Gateway
from tokentab.providers import simulate_providers

HELLO = {"messages": [{"role": "user", "content": "Hello there"}]}
SMART = HELLO | {"model": "smart"}


class FakeProvider:
    """Fails with the given error, or answers and remembers what it was sent."""

    def __init__(self, error=None):
        self.error = error
        self.received = []

    def send(self, body):
        self.received.append(body)
        if self.error:
            raise self.error
        return {"choices": [], "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}

    def stream(self, body):
        self.received.append(body)
        yield {"choices": [{"delta": {"content": "half a rep"}}]}
        raise ProviderError(503, "The connection dropped during the reply")


@pytest.fixture
def tool(make_tool):
    return make_tool()[0]


@pytest.fixture
def make_gateway(pool, catalog):
    return lambda **providers: Gateway(pool, catalog, providers)


def test_answer_is_priced_by_the_model_that_gave_it(make_gateway, tool, last_request):
    make_gateway(anthropic=FakeProvider()).chat(tool, SMART)
    row = last_request()
    assert row["model"] == "anthropic/claude-opus-5-6"
    assert row["cost"] == 1000 * 4 + 100 * 20  # micro-dollars


def test_falls_back_and_notes_why(make_gateway, tool, last_request):
    broken = FakeProvider(ProviderError(429, "quota used up"))
    make_gateway(anthropic=broken, openai=FakeProvider()).chat(tool, SMART)
    row = last_request()
    assert row["status"] == "ok"
    assert row["model"] == "openai/gpt-6.2-sol"
    assert "quota used up" in row["note"]


def test_failed_provider_is_tried_last_next_time(make_gateway, tool):
    broken = FakeProvider(ProviderError(503, "down"))
    gateway = make_gateway(anthropic=broken, openai=FakeProvider())
    gateway.chat(tool, SMART)
    gateway.chat(tool, SMART)
    assert len(broken.received) == 1


def test_resting_provider_is_still_used_when_it_is_the_only_one(make_gateway, tool):
    provider = FakeProvider(ProviderError(503, "down"))
    gateway = make_gateway(anthropic=provider)
    with pytest.raises(AllProvidersFailed):
        gateway.chat(tool, SMART)
    provider.error = None
    gateway.chat(tool, SMART)


def test_bad_request_is_not_sent_to_everyone(make_gateway, tool, last_request):
    backup = FakeProvider()
    gateway = make_gateway(anthropic=FakeProvider(ProviderError(400, "bad")), openai=backup)
    with pytest.raises(ProviderError):
        gateway.chat(tool, SMART)
    assert backup.received == []
    assert (last_request()["status"], last_request()["cost"]) == ("failed", 0)


def test_failure_costs_nothing(make_gateway, tool, last_request):
    with pytest.raises(AllProvidersFailed):
        make_gateway(anthropic=FakeProvider(ProviderError(500, "oops"))).chat(tool, SMART)
    assert (last_request()["status"], last_request()["cost"]) == ("failed", 0)


def test_unsupported_settings_are_dropped_and_the_rest_kept(make_gateway, tool):
    provider = FakeProvider()
    make_gateway(anthropic=provider).chat(tool, SMART | {"temperature": 0.2, "stop": ["END"]})
    sent = provider.received[0]
    assert "temperature" not in sent
    assert sent["stop"] == ["END"]
    assert sent["model"] == "claude-opus-5-6"


def test_unknown_model_and_missing_key_are_explained(make_gateway, tool):
    gateway = make_gateway(anthropic=FakeProvider())
    with pytest.raises(UnknownModel, match="not in models.toml"):
        gateway.chat(tool, HELLO | {"model": "nonsense"})
    with pytest.raises(UnknownModel, match="no API key"):
        gateway.chat(tool, HELLO | {"model": "openai/gpt-6-luna"})


@pytest.fixture
def simulated(pool, catalog):
    return Gateway(pool, catalog, simulate_providers(catalog, down=["anthropic"], delay=0))


def test_stream_falls_back_and_hides_usage_nobody_asked_for(simulated, tool, last_request):
    chunks = list(simulated.stream(tool, SMART))
    assert all(chunk["choices"] for chunk in chunks)
    row = last_request()
    assert (row["status"], row["model"]) == ("ok", "openai/gpt-6.2-sol")
    assert row["output_tokens"] > 0


def test_stream_passes_usage_on_when_asked(simulated, tool):
    chunks = list(simulated.stream(tool, SMART | {"stream_options": {"include_usage": True}}))
    assert "usage" in chunks[-1]


def test_hanging_up_keeps_the_reserved_cost(simulated, tool, last_request):
    chunks = simulated.stream(tool, SMART)
    next(chunks)
    chunks.close()
    row = last_request()
    assert row["status"] == "cancelled"
    assert row["cost"] > 0


def test_stream_that_breaks_halfway_is_recorded(make_gateway, tool, last_request):
    with pytest.raises(ProviderError):
        list(make_gateway(anthropic=FakeProvider()).stream(tool, SMART))
    assert last_request()["status"] == "failed"
    assert last_request()["cost"] > 0
