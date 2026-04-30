-- CRM + operational DB (telemetry) for local demo. Airflow aggregates into ClickHouse mart.

CREATE SCHEMA IF NOT EXISTS crm;
CREATE SCHEMA IF NOT EXISTS telemetry;

CREATE TABLE crm.clients (
    id          SERIAL PRIMARY KEY,
    username    TEXT NOT NULL UNIQUE,
    full_name   TEXT NOT NULL,
    email       TEXT NOT NULL
);

CREATE TABLE telemetry.events (
    id              BIGSERIAL PRIMARY KEY,
    username        TEXT NOT NULL,
    ts              TIMESTAMPTZ NOT NULL,
    movement_type TEXT NOT NULL,
    signal_strength DOUBLE PRECISION NOT NULL
);

CREATE INDEX idx_telemetry_username_ts ON telemetry.events (username, ts DESC);

-- Seed: usernames align with Keycloak users from cloned realm (prothetic1..3)
INSERT INTO crm.clients (username, full_name, email) VALUES
    ('prothetic1', 'Prothetic One', 'prothetic1@example.com'),
    ('prothetic2', 'Prothetic Two', 'prothetic2@example.com'),
    ('prothetic3', 'Prothetic Three', 'prothetic3@example.com');

INSERT INTO telemetry.events (username, ts, movement_type, signal_strength)
SELECT
    c.username,
    NOW() - ((random() * 30)::double precision * INTERVAL '1 day'),
    (ARRAY['open', 'close', 'pinch', 'rotate'])[1 + floor(random() * 4)::int],
    0.3 + random() * 0.6
FROM crm.clients c
CROSS JOIN generate_series(1, 120) AS g(s);
