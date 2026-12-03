-- Global Media Hub — canonical schema
-- Every fact row carries its own provenance: source, method, collected_at.
-- NULL means "not available". It never means zero.

PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS platforms (
    id          TEXT PRIMARY KEY,          -- substack | linkedin | x | threads | reddit | zhihu
    label       TEXT NOT NULL,
    api_status  TEXT NOT NULL,             -- full_api | partial_api | public_read | manual_only
    notes       TEXT
);

CREATE TABLE IF NOT EXISTS posts (
    id              TEXT PRIMARY KEY,
    platform_id     TEXT NOT NULL REFERENCES platforms(id),
    external_id     TEXT,
    url             TEXT,
    title           TEXT NOT NULL,
    format          TEXT,                  -- longform | short | thread | question | note
    language        TEXT,                  -- en | zh-Hans | zh-Hant
    topic           TEXT,
    published_at    TEXT,
    collected_at    TEXT NOT NULL,
    method          TEXT NOT NULL CHECK (method IN ('api','manual','import')),
    notes           TEXT
);
CREATE INDEX IF NOT EXISTS idx_posts_platform ON posts(platform_id, published_at DESC);

CREATE TABLE IF NOT EXISTS post_metrics (
    post_id         TEXT NOT NULL REFERENCES posts(id),
    collected_at    TEXT NOT NULL,
    method          TEXT NOT NULL,
    impressions     INTEGER,
    views           INTEGER,
    reach           INTEGER,
    likes           INTEGER,
    comments        INTEGER,
    replies         INTEGER,
    shares          INTEGER,
    reposts         INTEGER,
    quotes          INTEGER,
    clicks          INTEGER,
    saves           INTEGER,
    bookmarks       INTEGER,                 -- added 2026-12-03, for X
    score           INTEGER,
    upvote_ratio    REAL,
    open_rate       REAL,
    click_rate      REAL,
    paid_views      INTEGER,
    restacks        INTEGER,
    PRIMARY KEY (post_id, collected_at)
);

CREATE TABLE IF NOT EXISTS audience_daily (
    platform_id     TEXT NOT NULL REFERENCES platforms(id),
    date            TEXT NOT NULL,
    followers       INTEGER,
    subscribers     INTEGER,
    paid_subs       INTEGER,
    method          TEXT NOT NULL,
    collected_at    TEXT NOT NULL,
    PRIMARY KEY (platform_id, date)
);

CREATE TABLE IF NOT EXISTS reader_profile (
    platform_id     TEXT NOT NULL REFERENCES platforms(id),
    collected_at    TEXT NOT NULL,
    dimension       TEXT NOT NULL,          -- country | city | age_band | gender | occupation | interest | region
    segment         TEXT NOT NULL,
    value_pct       REAL NOT NULL,
    sample_note     TEXT,
    method          TEXT NOT NULL,
    source          TEXT NOT NULL,
    PRIMARY KEY (platform_id, collected_at, dimension, segment)
);

CREATE TABLE IF NOT EXISTS engagement_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    platform_id     TEXT NOT NULL REFERENCES platforms(id),
    post_id         TEXT REFERENCES posts(id),
    observed_at     TEXT NOT NULL,
    author          TEXT,
    text            TEXT NOT NULL,
    kind            TEXT,
    sentiment       TEXT,
    theme           TEXT,
    method          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_engagement_post ON engagement_log(post_id);

CREATE TABLE IF NOT EXISTS content_plan (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT NOT NULL,
    topic           TEXT,
    canonical_url   TEXT,
    status          TEXT NOT NULL,          -- draft | scheduled | published | measured
    primary_language TEXT,
    created_at      TEXT NOT NULL,
    notes           TEXT
);

CREATE TABLE IF NOT EXISTS manual_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    platform_id     TEXT NOT NULL REFERENCES platforms(id),
    captured_at     TEXT NOT NULL,
    source_label    TEXT,
    raw_json        TEXT NOT NULL,
    imported_at     TEXT NOT NULL
);
