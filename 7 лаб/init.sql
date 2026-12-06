CREATE TABLE IF NOT EXISTS counters (
    name TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);

INSERT INTO counters (name, value)
VALUES ('visits', 0)
ON CONFLICT (name) DO NOTHING;

CREATE TABLE IF NOT EXISTS job_runs (
    slot BIGINT PRIMARY KEY,
    instance_id TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL
);
