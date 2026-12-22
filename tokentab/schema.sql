-- Money is stored in micro-dollars (1,000,000 = $1) as whole numbers, so sums are exact.

CREATE TABLE IF NOT EXISTS workspaces (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A tool is anything that sends AI requests: an editor plugin, a chat UI, a script.
CREATE TABLE IF NOT EXISTS tools (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id         BIGINT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    name                 TEXT NOT NULL,
    key_hash             TEXT NOT NULL UNIQUE,  -- the key itself is never stored
    key_hint             TEXT NOT NULL,
    requests_per_minute  INTEGER NOT NULL CHECK (requests_per_minute > 0),
    monthly_budget       BIGINT NOT NULL CHECK (monthly_budget >= 0),
    active               BOOLEAN NOT NULL DEFAULT TRUE,
    -- Token bucket: how many requests may be sent right now, as of bucket_updated.
    bucket_tokens        DOUBLE PRECISION NOT NULL,
    bucket_updated       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, name)
);

-- One row per request. While it is running, cost holds the highest likely cost, so the
-- budget already counts it. It is replaced by the real cost when the reply is complete.
CREATE TABLE IF NOT EXISTS requests (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tool_id        BIGINT NOT NULL REFERENCES tools (id) ON DELETE CASCADE,
    requested      TEXT NOT NULL,  -- the route or model the tool asked for
    model          TEXT,           -- the model that answered
    status         TEXT NOT NULL CHECK (status IN
                       ('running', 'ok', 'failed', 'cancelled', 'rate_limited', 'over_budget')),
    input_tokens   INTEGER NOT NULL DEFAULT 0,
    output_tokens  INTEGER NOT NULL DEFAULT 0,
    cost           BIGINT NOT NULL DEFAULT 0,
    latency_ms     INTEGER,
    note           TEXT,           -- which providers failed on the way
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS requests_tool_time_idx ON requests (tool_id, created_at);

-- A provider that just failed is tried last until this time.
CREATE TABLE IF NOT EXISTS provider_rests (
    workspace_id  BIGINT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    provider      TEXT NOT NULL,
    until         TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (workspace_id, provider)
);

-- Flat plans such as ChatGPT Plus. They expose no usage, so they are entered by hand.
CREATE TABLE IF NOT EXISTS subscriptions (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id  BIGINT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    monthly_cost  BIGINT NOT NULL CHECK (monthly_cost >= 0),
    renewal_day   INTEGER NOT NULL CHECK (renewal_day BETWEEN 1 AND 31)
);
