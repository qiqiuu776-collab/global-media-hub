"""Export the SQLite store into the static JSON the dashboard reads.

    python hub/export.py

Writes:
    site/data/metrics.json     content performance
    site/data/audience.json    reader profile
    site/data/overview.json    headline figures + platform coverage

The dashboard is deliberately static: it fetches these three files and
renders them. No server, no runtime dependencies, and the data is exactly
what was in the database at export time. The export stamps its own
timestamp so the dashboard can say when the numbers are from rather than
implying they are live.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapters.blueprint import blueprint_rows  # noqa: E402
from adapters.common import ROOT, now_iso  # noqa: E402
from analyse import analyse  # noqa: E402
from l3_semantic import analyse_l3  # noqa: E402

DB_PATH = os.path.join(ROOT, "hub", "data", "hub.db")
DATA_DIR = os.path.join(ROOT, "site", "data")

PLATFORM_ORDER = ["substack", "linkedin", "x", "threads", "reddit", "zhihu"]

PLATFORM_LABELS = {
    "substack": "Substack",
    "linkedin": "LinkedIn",
    "x": "X",
    "threads": "Threads",
    "reddit": "Reddit",
    "zhihu": "Zhihu",
}


def rows(conn, sql, args=()):
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def export_metrics(conn) -> dict:
    """Latest metric snapshot per post, plus trend if more than one exists."""
    posts = rows(conn, """
        SELECT p.id, p.platform_id, p.external_id, p.url, p.title, p.format,
               p.language, p.topic, p.published_at, p.method AS post_method,
               m.collected_at, m.method AS metric_method,
               m.impressions, m.views, m.reach, m.likes, m.comments, m.replies,
               m.shares, m.reposts, m.quotes, m.clicks, m.saves, m.bookmarks,
               m.score, m.upvote_ratio, m.open_rate, m.click_rate, m.paid_views,
               m.restacks
        FROM posts p
        JOIN post_metrics m ON m.post_id = p.id
        WHERE m.collected_at = (
            SELECT MAX(m2.collected_at) FROM post_metrics m2 WHERE m2.post_id = p.id
        )
        ORDER BY p.platform_id, COALESCE(p.published_at, p.collected_at) DESC
    """)

    snap_counts = rows(conn, """
        SELECT post_id, COUNT(*) AS n FROM post_metrics GROUP BY post_id
    """)
    snap_map = {r["post_id"]: r["n"] for r in snap_counts}

    for p in posts:
        p["platform_label"] = PLATFORM_LABELS.get(p["platform_id"], p["platform_id"])
        p["snapshot_count"] = snap_map.get(p["id"], 1)

    by_platform = {}
    for p in posts:
        by_platform.setdefault(p["platform_id"], []).append(p)

    totals = {}
    for plat, items in by_platform.items():
        t = {"posts": len(items)}
        for f in ("impressions", "views", "likes", "comments", "replies",
                  "shares", "reposts", "clicks"):
            vals = [i[f] for i in items if i.get(f) is not None]
            t[f] = sum(vals) if vals else None
            t[f + "_coverage"] = len(vals)
        totals[plat] = t

    return {
        "generated_at": now_iso(),
        "platforms": [PLATFORM_LABELS.get(p, p) for p in PLATFORM_ORDER
                      if p in by_platform],
        "posts": posts,
        "totals_by_platform": totals,
    }


def export_audience(conn) -> dict:
    """Reader profile and audience size over time."""
    daily = rows(conn, """
        SELECT platform_id, date, followers, subscribers, paid_subs, method, collected_at
        FROM audience_daily ORDER BY platform_id, date
    """)
    for d in daily:
        d["platform_label"] = PLATFORM_LABELS.get(d["platform_id"], d["platform_id"])

    profile_rows = rows(conn, """
        SELECT platform_id, collected_at, dimension, segment, value_pct,
               sample_note, method, source
        FROM reader_profile ORDER BY platform_id, dimension, value_pct DESC
    """)

    latest_by_platform = {}
    for p in profile_rows:
        key = (p["platform_id"], p["dimension"])
        if key not in latest_by_platform or p["collected_at"] > latest_by_platform[key]["collected_at"]:
            latest_by_platform[key] = p

    grouped = {}
    for p in latest_by_platform.values():
        grouped.setdefault(p["platform_id"], {}).setdefault(p["dimension"], []).append(p)

    for plat, dims in grouped.items():
        for dim, items in dims.items():
            items.sort(key=lambda x: -(x["value_pct"] or 0))
            present = [i for i in items if i["value_pct"] is not None]
            total = sum(i["value_pct"] for i in present)
            for i in present:
                i["share_of_known"] = round(i["value_pct"] / total * 100, 1) if total else None

    return {
        "generated_at": now_iso(),
        "daily": daily,
        "profile": {
            PLATFORM_LABELS.get(k, k): v for k, v in grouped.items()
        },
    }


def export_overview(conn, metrics: dict, audience: dict) -> dict:
    plat_rows = rows(conn, "SELECT id, label, api_status, notes FROM platforms")
    coverage = []
    # The table is shown in the order the operation reads in, not in the
    # order rows happened to be inserted.
    by_id = {r["id"]: r for r in plat_rows}
    for pid in PLATFORM_ORDER:
        r = by_id.get(pid)
        if not r:
            continue
        counts = conn.execute(
            "SELECT COUNT(*) FROM posts WHERE platform_id = ?", (r["id"],)
        ).fetchone()[0]
        coverage.append({
            "id": r["id"],
            "label": r["label"],
            "api_status": r["api_status"],
            "notes": r["notes"],
            "posts_tracked": counts,
        })

    total_posts = sum(c["posts_tracked"] for c in coverage)
    manual = conn.execute(
        "SELECT COUNT(*) FROM post_metrics WHERE method = 'manual'"
    ).fetchone()[0]
    api = conn.execute(
        "SELECT COUNT(*) FROM post_metrics WHERE method = 'api'"
    ).fetchone()[0]

    return {
        "generated_at": now_iso(),
        "total_posts": total_posts,
        "metric_rows_api": api,
        "metric_rows_manual": manual,
        "platform_coverage": coverage,
        "platforms_with_api": sum(
            1 for c in coverage if c["api_status"] == "full_api"),
        "platforms_public_read": sum(
            1 for c in coverage if c["api_status"] == "public_read"),
        "platforms_manual_only": sum(
            1 for c in coverage if c["api_status"] == "manual_only"),
    }


def _without_timestamps(value):
    """Strip every generated_at, at any depth.

    The timestamp says when the data was gathered. If nothing was gathered
    differently, rewriting the file with a new timestamp would claim the
    data is fresher than it is, and would leave a diff every time the
    export runs. So an unchanged payload keeps its original timestamps.
    """
    if isinstance(value, dict):
        return {k: _without_timestamps(v) for k, v in value.items()
                if k != "generated_at"}
    if isinstance(value, list):
        return [_without_timestamps(v) for v in value]
    return value


def write_json(name: str, payload: dict) -> str:
    """Write a JSON file, but only if its content actually changed."""
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, name)

    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                old = json.load(fh)
        except (OSError, ValueError):
            old = None
        if isinstance(old, dict) and _without_timestamps(old) == _without_timestamps(payload):
            return path

    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return path


def export_drafts() -> dict:
    """Draft queue, for the dashboard.

    Reads the files the adapter wrote under content/platforms/. This is the
    human-machine handover point, so the status of each draft matters as
    much as its content.
    """
    from drafts import collect
    drafts = collect()
    for d in drafts:
        d.pop("body", None)   # the dashboard shows the queue, not the text
        # A published JSON should not carry the absolute path of the machine
        # that generated it. Keep the path relative to the repo root.
        if d.get("path"):
            d["path"] = os.path.relpath(d["path"], ROOT).replace("\\", "/")
    return {
        "generated_at": now_iso(),
        "drafts": drafts,
        "counts": {
            "total": len(drafts),
            "ready": sum(1 for d in drafts if d["status"] == "ready"),
            "needs_input": sum(1 for d in drafts if d["status"] != "ready"),
            "api_publishable": sum(1 for d in drafts
                                    if d["status"] == "ready"
                                    and d["platform"] in ("threads", "reddit", "linkedin")),
        },
    }


def main() -> int:
    if not os.path.exists(DB_PATH):
        print(f"no database at {DB_PATH} — run `python hub/collect.py` first")
        return 1

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    metrics = export_metrics(conn)
    audience = export_audience(conn)
    overview = export_overview(conn, metrics, audience)
    drafts = export_drafts()
    blueprint = blueprint_rows(conn)

    # Behaviour analysis (L2) and demographics (L1). This is the layer that
    # turns metrics into decisions about what to write next.
    analysis = analyse(conn)
    l3 = analyse_l3(conn)
    analysis["l3"] = l3

    for name, payload in (
        ("metrics.json", metrics),
        ("audience.json", audience),
        ("overview.json", overview),
        ("analysis.json", analysis),
        ("drafts.json", drafts),
        ("blueprint.json", blueprint),
    ):
        path = write_json(name, payload)
        print(f"wrote {path}")

    c = drafts["counts"]
    print(f"\ndrafts: {c['ready']} ready, {c['needs_input']} need input, "
          f"{c['api_publishable']} publishable via API")

    total_dims = sum(len(p["dimensions"]) for p in blueprint["platforms"])
    filled = sum(p["filled"] for p in blueprint["platforms"])
    pending = sum(p["pending"] for p in blueprint["platforms"])
    unavailable = sum(p["unavailable"] for p in blueprint["platforms"])
    print(f"blueprint: {filled}/{total_dims} dimensions have data, "
          f"{pending} pending, {unavailable} permanently unavailable")

    # A query that failed looks exactly like "no data yet" if the error is
    # swallowed. Print it, so an empty framework is never mistaken for an
    # honest one.
    for err in blueprint.get("errors", []):
        print(f"  BLUEPRINT ERROR: {err}")

    l2 = analysis.get("l2", {})
    if l2.get("status") == "ok":
        print(f"\nL2 behaviour: {l2.get('posts')} post(s) analysed")
        for t in l2.get("by_topic", [])[:5]:
            rate = t.get("avg_engagement_rate")
            print(f"  {t['topic']}: {t['posts']} post(s), "
                  f"avg engagement rate "
                  f"{'n/a' if rate is None else str(rate) + '%'}")
        for lim in l2.get("limits", []):
            print(f"  limit: {lim}")
    else:
        print(f"\nL2 behaviour: {l2.get('message', 'no data')}")

    print(f"\nL3 semantic: {l3.get('comments', 0)} comment(s), "
          f"status={l3.get('status')}")
    for cl in l3.get("clusters", [])[:5]:
        print(f"  [{cl['size']} comment(s), {cl['questions']} question(s)] "
              f"{cl['label']}")
    for lim in l3.get("limits", []):
        print(f"  limit: {lim}")

    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
