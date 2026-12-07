BEGIN IMMEDIATE;
PRAGMA application_id = 1296256843;

CREATE TABLE IF NOT EXISTS api_attempts (
    id INTEGER PRIMARY KEY,
    provider TEXT NOT NULL,
    batch TEXT NOT NULL,
    request_key TEXT NOT NULL,
    utc_day TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('reserved', 'ok', 'failed')),
    error TEXT
);
CREATE INDEX IF NOT EXISTS attempts_by_day ON api_attempts(provider, utc_day);
CREATE INDEX IF NOT EXISTS attempts_by_request ON api_attempts(provider, request_key);
CREATE INDEX IF NOT EXISTS attempts_by_batch ON api_attempts(provider, batch);

CREATE TABLE IF NOT EXISTS sessions (
    day TEXT PRIMARY KEY,
    early_close INTEGER NOT NULL CHECK (early_close IN (0, 1))
);

CREATE TABLE IF NOT EXISTS study_period (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    prep_start TEXT NOT NULL REFERENCES sessions(day),
    prep_end TEXT NOT NULL REFERENCES sessions(day),
    history_start TEXT NOT NULL REFERENCES sessions(day),
    history_end TEXT NOT NULL REFERENCES sessions(day)
);

CREATE TABLE IF NOT EXISTS news_windows (
    ticker TEXT NOT NULL,
    day TEXT NOT NULL REFERENCES sessions(day),
    query TEXT NOT NULL,
    window_start TEXT NOT NULL,
    window_end TEXT NOT NULL,
    duration_hours REAL NOT NULL,
    total_articles INTEGER,
    received INTEGER NOT NULL,
    unique_outlets INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('observed', 'partial', 'missing')),
    page_truncated INTEGER NOT NULL CHECK (page_truncated IN (0, 1)),
    attempt_id INTEGER NOT NULL UNIQUE REFERENCES api_attempts(id),
    PRIMARY KEY (ticker, day, query)
);

CREATE TABLE IF NOT EXISTS articles (
    attempt_id INTEGER NOT NULL REFERENCES api_attempts(id),
    canonical_url TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    publisher TEXT NOT NULL,
    domain TEXT NOT NULL,
    published_at TEXT NOT NULL,
    PRIMARY KEY (attempt_id, canonical_url)
);

-- Presentation values only. Raw provider prices belong in the acquisition archive.
CREATE TABLE IF NOT EXISTS market_display (
    ticker TEXT NOT NULL,
    day TEXT NOT NULL REFERENCES sessions(day),
    rebased_close REAL,
    peak INTEGER NOT NULL CHECK (peak IN (0, 1)),
    earnings INTEGER NOT NULL CHECK (earnings IN (0, 1)),
    PRIMARY KEY (ticker, day)
);

-- Adjusted daily closes (splits and dividends), private to the study archive.
-- They are refreshed in full on every update because adjustments change past values.
CREATE TABLE IF NOT EXISTS prices (
    ticker TEXT NOT NULL,
    day TEXT NOT NULL,
    close REAL NOT NULL CHECK (close > 0),
    attempt_id INTEGER NOT NULL REFERENCES api_attempts(id),
    PRIMARY KEY (ticker, day)
);

-- SEC 8-K filings with Item 2.02 (results). day is the trading session whose news window
-- (16:00 to 16:00 New York) contains the filing time.
CREATE TABLE IF NOT EXISTS earnings (
    ticker TEXT NOT NULL,
    accession TEXT NOT NULL,
    accepted_at TEXT NOT NULL,
    day TEXT NOT NULL,
    PRIMARY KEY (ticker, accession)
);
CREATE INDEX IF NOT EXISTS earnings_by_day ON earnings(ticker, day);
COMMIT;
