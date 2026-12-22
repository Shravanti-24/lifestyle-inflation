# TokenTab

**One tab for all your AI tools.** Your editor plugin, chat app and scripts each want their own
AI key, and the bills arrive in different places. TokenTab sits between them and the AI
providers. Every tool gets its own key, speed limit and monthly budget, and you see the total
cost on one dashboard. If a provider goes down, the request moves to the next one.

![The dashboard, showing monthly cost, cost per day and budgets per tool](docs/overview.png)

*The screenshot shows the demo, which uses made-up history and simulated AI replies.*

## How it works

```mermaid
flowchart LR
    T["Your AI tools"] -->|"TokenTab key"| G["Gateway<br/>FastAPI"]
    G -->|"1. check limits, reserve cost"| P[("PostgreSQL")]
    G -->|"2. try providers in order"| A["OpenAI, Claude, Gemini,<br/>Groq, Ollama"]
    G -->|"3. record real cost"| P
    P --> D["Dashboard<br/>Streamlit"]
```

1. **Check.** The gateway finds the tool by its key and checks its speed limit and budget.
2. **Ask.** It sends the request to the first model in the route. If that provider is down, out of
   quota or slow to connect, it tries the next one.
3. **Record.** It replaces the reserved cost with the real one. It stores counts and costs, never
   your messages.

The gateway speaks OpenAI's chat format, including streaming, so it is meant for any tool that
lets you change the OpenAI address.

## The hard part: many requests at once

An AI agent can send dozens of requests in the same moment. The obvious budget check reads the
total, sees room for one more and lets the request in. If 40 requests read the total together, they
all see the same room and the budget is overspent.

TokenTab prevents this in two steps, both in [`admission.py`](tokentab/admission.py):

- **It locks the tool's row** with `SELECT ... FOR UPDATE`, so requests from one tool are checked
  one at a time. The lock is released before the AI provider is called.
- **It reserves the likely cost up front.** The real cost is only known after the reply, so running
  requests already count towards the budget.

The dashboard's **Rush test** page runs both versions so you can watch the simple one fail.

### Measured

`python benchmark.py` starts three gateway processes that share one PostgreSQL, with 60 clients
sending at once. AI replies are simulated and instant, so the times are what TokenTab itself adds.
This run was on a 4-core cloud machine that also ran the clients and the database.

| Test | Result |
| --- | --- |
| Limit of 100 requests a minute, 900 sent in 1.9 s | 103 allowed (up to 104 is correct, because the limit refills) |
| Budget of $0.0050, 900 sent | $0.0021 spent, 808 refused |
| One tool, 3,000 requests | 338 requests/s, median 155 ms, 95th percentile 395 ms, no errors |
| 30 tools, 3,000 requests | 388 requests/s, median 124 ms, 95th percentile 321 ms, no errors |

The budget test stops well short of its limit because reservations are deliberately high.

## Try the demo

The demo needs no API key. You need Python 3.11 or newer.

```bash
git clone https://github.com/Shravanti-24/seat-sure-mvp.git
cd seat-sure-mvp
python -m venv .venv
source .venv/bin/activate   # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

PostgreSQL starts by itself. The demo keeps its data in your temporary folder. To use your own
database, set `DATABASE_URL`.

## Run it for yourself

1. Install it as above.
2. Copy `.env.example` to `.env` and add at least one provider key.
3. Run `python -m tokentab`. Your data is kept in the `.pgdata` folder.
4. Open http://localhost:8501, go to **Tools and limits** and create a key.
5. In your AI tool, choose "OpenAI compatible" and enter the address `http://localhost:8000/v1`,
   your new key and the model `smart` or `cheap`.

Both programs only listen on your own computer. The dashboard has no login, so don't put it on
the internet in this mode. Routes, models and prices are in [`models.toml`](models.toml).

## Limits worth knowing

- **Chat subscriptions can't be measured.** ChatGPT Plus and Claude Pro don't share their usage, so
  you enter their price by hand.
- **Costs are estimates.** They use the list prices in `models.toml` and ignore discounts such as
  cached input. Your provider's bill is the final word.
- **One reply can pass the budget slightly** if the tool sets no maximum length and the reply is
  longer than the 4,096 tokens TokenTab assumes.
- **A reply that breaks halfway is not retried**, because the tool has already received part of it.
- **Claude is reached through Anthropic's OpenAI-compatible address**, which Anthropic
  [recommends for testing](https://platform.claude.com/docs/en/cli-sdks-libraries/libraries/openai-sdk)
  rather than production. It lacks features such as prompt caching.
- **Larger teams should look at [LiteLLM](https://github.com/BerriAI/litellm)**, a mature gateway.
  TokenTab aims to be small enough to read in one sitting.

## Find your way around

| File | What it does |
| --- | --- |
| [`tokentab/api.py`](tokentab/api.py) | The HTTP address tools connect to |
| [`tokentab/gateway.py`](tokentab/gateway.py) | The path of one request, including fallback |
| [`tokentab/admission.py`](tokentab/admission.py) | Speed limits and budgets |
| [`tokentab/providers.py`](tokentab/providers.py) | Talking to AI providers, real or simulated |
| [`tokentab/schema.sql`](tokentab/schema.sql) | The tables |
| [`tokentab/reports.py`](tokentab/reports.py) | The SQL behind the dashboard |
| [`views/`](views) | The dashboard pages |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use a real PostgreSQL and include bursts of 40 simultaneous requests. One test checks
that the simple version really does overspend, which shows the burst tests can catch the bug.
