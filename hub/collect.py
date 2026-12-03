"""Collect platform data into the local SQLite store.

    python hub/collect.py                       # every platform
    python hub/collect.py --only reddit threads # selected platforms
    python hub/collect.py --import path.json    # merge a manual snapshot

Writes to hub/data/hub.db. Never overwrites a metric snapshot that already
exists for the same post and timestamp — collection is additive.
"""

from __future__ import annotations

import argparse
import importlib
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapters import manual  # noqa: E402
from adapters.common import ROOT, now_iso  # noqa: E402

DB_PATH = os.path.join(ROOT, "hub", "data", "hub.db")
SCHEMA_PATH = os.path.join(ROOT, "hub", "db", "schema.sql")

# Each platform may have more than one collector. Posts and comments are
# separate because they cost different amounts of API quota and are useful
# on different schedules.
PLATFORMS = {
    "substack": ["adapters.substack", "adapters.substack_comments"],
    "linkedin": ["adapters.linkedin_public"],
    "x": ["adapters.x"],
    "threads": ["adapters.threads"],
    "reddit": ["adapters.reddit", "adapters.reddit_comments"],
}

PLATFORM_META = [
    ("substack", "Substack", "partial_api",
     "public post + subscriber endpoints; impressions need a session cookie"),
    ("linkedin", "LinkedIn", "public_read",
     "official read API is closed (r_member_social), but a published Pulse "
     "article's comment and like counts are readable from the page's own "
     "schema.org metadata; feed-post analytics still need the app"),
    ("x", "X", "public_read",
     "public embed endpoint returns like and reply counts with no "
     "credential; reposts, quotes, bookmarks, impressions and clicks are "
     "behind the pay-per-use API"),
    ("threads", "Threads", "full_api",
     "official API; no app review needed to read own account, demographics "
     "need >= 100 followers"),
    ("reddit", "Reddit", "full_api",
     "official OAuth script app; impressions are advertiser-only"),
    ("zhihu", "Zhihu", "manual_only",
     "developer.zhihu.com (2026-05) exposes content and search, not creator "
     "reading metrics"),
]


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    with open(SCHEMA_PATH, "r", encoding="utf-8") as fh:
        conn.executescript(fh.read())
    _migrate(conn)
    conn.execute(
        "INSERT OR IGNORE INTO platforms (id, label, api_status, notes) VALUES (?,?,?,?)",
        PLATFORM_META[0],
    )
    for meta in PLATFORM_META[1:]:
        conn.execute(
            "INSERT INTO platforms (id, label, api_status, notes) VALUES (?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET label=excluded.label, "
            "api_status=excluded.api_status, notes=excluded.notes",
            meta,
        )
    conn.commit()
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Add columns that were introduced after a database was first created.

    `CREATE TABLE IF NOT EXISTS` does nothing to a table that already
    exists, so a column added to schema.sql later would silently be
    missing from every database created before it — and the query that
    reads it would fail in a way that looks like "no data" rather than
    "the column is not there yet". SQLite has no
    `ADD COLUMN IF NOT EXISTS`, so it is checked by hand.
    """
    added = {"post_metrics": {"bookmarks": "INTEGER"}}
    for table, columns in added.items():
        have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for column, decl in columns.items():
            if column not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def upsert_post(conn, p: dict) -> str:
    from adapters.common import lookup_topic, post_id
    pid = p.get("id") or post_id(p["platform_id"], p.get("external_id") or p.get("title") or "")

    # A post collected from an API carries no topic. The source draft does,
    # so the topic is looked up by URL or slug. An explicit topic on the
    # incoming row always wins.
    topic = p.get("topic")
    if not topic:
        topic = lookup_topic(p.get("url"), p.get("external_id"))
    if not topic:
        topic = lookup_topic(None, p.get("slug"))

    conn.execute(
        "INSERT INTO posts (id, platform_id, external_id, url, title, format, language, "
        "topic, published_at, collected_at, method, notes) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET url=excluded.url, title=excluded.title, "
        "format=excluded.format, language=excluded.language, "
        "topic=COALESCE(excluded.topic, posts.topic), "
        "published_at=excluded.published_at, method=excluded.method",
        (
            pid, p["platform_id"], p.get("external_id"), p.get("url"),
            p.get("title") or "(untitled)", p.get("format"), p.get("language"),
            topic, p.get("published_at"), now_iso(), p.get("method", "api"),
            p.get("notes"),
        ),
    )
    return pid


METRIC_FIELDS = [
    "impressions", "views", "reach", "likes", "comments", "replies", "shares",
    "reposts", "quotes", "clicks", "saves", "bookmarks", "score", "upvote_ratio",
    "open_rate", "click_rate", "paid_views", "restacks",
]


def insert_metrics(conn, metrics: list[dict], ext_to_id: dict) -> None:
    for m in metrics:
        pid = m.get("post_id") or ext_to_id.get(m.get("external_id"))
        if not pid:
            continue
        cols = ["post_id", "collected_at", "method"] + METRIC_FIELDS
        vals = [pid, m.get("collected_at") or now_iso(), m.get("method", "api")]
        for f in METRIC_FIELDS:
            vals.append(m.get(f))
        conn.execute(
            f"INSERT OR IGNORE INTO post_metrics ({','.join(cols)}) "
            f"VALUES ({','.join('?' * len(cols))})",
            vals,
        )


def insert_comments(conn, comments: list) -> int:
    """Store reader comments.

    Comments are the input to the L3 semantic layer, so the stored fields
    are the ones that layer needs: who said it, what they said, which piece
    it was under, and when. `theme` stays null unless a human set it —
    an inferred theme is computed at analysis time and never written back
    as if it were confirmed.
    """
    n = 0
    for c in comments:
        text = (c.get("text") or "").strip()
        if not text:
            continue
        conn.execute(
            "INSERT INTO engagement_log "
            "(platform_id, post_id, observed_at, author, text, kind, "
            " sentiment, theme, method) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (c.get("platform_id"), c.get("post_id"),
             c.get("observed_at") or now_iso(), c.get("author"), text,
             c.get("kind") or "comment", c.get("sentiment"), c.get("theme"),
             c.get("method") or "api"),
        )
        n += 1
    return n


def insert_audience(conn, rows: list[dict], platform_id: str) -> None:
    for r in rows:
        conn.execute(
            "INSERT OR REPLACE INTO audience_daily "
            "(platform_id, date, followers, subscribers, paid_subs, method, collected_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (platform_id, r.get("date") or now_iso()[:10], r.get("followers"),
             r.get("subscribers"), r.get("paid_subs"), r.get("method", "api"),
             r.get("collected_at") or now_iso()),
        )


def insert_profile(conn, rows: list[dict], platform_id: str) -> None:
    for r in rows:
        if r.get("value_pct") is None:
            continue
        conn.execute(
            "INSERT OR REPLACE INTO reader_profile "
            "(platform_id, collected_at, dimension, segment, value_pct, sample_note, method, source) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (platform_id, r.get("collected_at") or now_iso(), r.get("dimension"),
             r.get("segment"), r.get("value_pct"), r.get("sample_note"),
             r.get("method", "api"), r.get("source", "unknown")),
        )


GAP_MARKERS = ("not configured", "config missing", "no usable token",
                "session cookie", "needs a live", "not publicly accessible")


def _is_gap(err: dict) -> bool:
    """True when the error means 'this platform was not set up', not 'it broke'.

    Missing credentials are the normal state before a platform is connected.
    Treating them as failures would break `collect && export` chains and
    would train the reader to ignore real errors.
    """
    text = (err.get("error") or "").lower()
    return any(m in text for m in GAP_MARKERS)


def main() -> int:
    ap = argparse.ArgumentParser(description="Collect Global Media Hub platform data")
    ap.add_argument("--only", nargs="*", help="platform ids to collect")
    ap.add_argument("--import", dest="imports", nargs="*", default=[],
                    help="manual snapshot JSON files to merge")
    ap.add_argument("--strict", action="store_true",
                    help="exit non-zero when any collector reports a problem "
                         "(default: only a hard crash is an error)")
    args = ap.parse_args()

    conn = connect()
    failures = 0
    gaps = 0

    for name, module_paths in PLATFORMS.items():
        if args.only and name not in args.only:
            continue
        platform_posts = 0
        platform_comments = 0
        platform_gaps = 0
        platform_errors = 0

        for module_path in module_paths:
            try:
                mod = importlib.import_module(module_path)
                result = mod.collect()
            except Exception as exc:
                print(f"[{name}] {module_path} crashed: {exc!r}")
                platform_errors += 1
                continue

            ext_to_id = {}
            for p in result.get("posts", []):
                pid = upsert_post(conn, p)
                if p.get("external_id"):
                    ext_to_id[p["external_id"]] = pid
            insert_metrics(conn, result.get("metrics", []), ext_to_id)
            insert_audience(conn, result.get("audience", []), name)
            insert_profile(conn, result.get("profile", []), name)
            n_comments = insert_comments(conn, result.get("comments", []))
            conn.commit()

            platform_posts += len(result.get("posts", []))
            platform_comments += n_comments

            errs = result.get("errors", [])
            skipped = [e for e in errs if _is_gap(e)]
            real = [e for e in errs if not _is_gap(e)]
            platform_gaps += len(skipped)
            platform_errors += len(real)

            label = module_path.split(".")[-1]
            print(f"  [{name}/{label}] posts={len(result.get('posts', []))} "
                  f"comments={n_comments} gaps={len(skipped)} "
                  f"errors={len(real)}")
            for e in (skipped + real)[:2]:
                tag = "gap" if e in skipped else "err"
                print(f"      {tag}: {e.get('error', '')[:130]}")

        failures += platform_errors
        gaps += platform_gaps

    if args.imports:
        result = manual.collect(args.imports)
        ext_to_id = {}
        audience_by_platform = {}
        profile_by_platform = {}
        for p in result.get("posts", []):
            pid = upsert_post(conn, p)
            if p.get("external_id"):
                ext_to_id[p["external_id"]] = pid
        insert_metrics(conn, result.get("metrics", []), ext_to_id)
        for a in result.get("audience", []):
            plat = a.pop("_platform_id", None)
            audience_by_platform.setdefault(plat, []).append(a)
        for pr in result.get("profile", []):
            plat = pr.pop("_platform_id", None)
            profile_by_platform.setdefault(plat, []).append(pr)
        n_comments = insert_comments(conn, result.get("comments", []))
        conn.commit()
        print(f"[manual] merged {len(result.get('posts', []))} posts, "
              f"{n_comments} comment(s) from {len(args.imports)} snapshot file(s)")

    conn.close()

    if gaps and not failures:
        print(f"\n{gaps} platform(s) skipped for missing credentials. "
              f"Fill config/secrets.json to activate them.")
    if failures:
        print(f"\n{failures} real error(s) — see above.")
        return 1
    if args.strict and gaps:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
