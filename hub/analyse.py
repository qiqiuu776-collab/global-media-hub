"""Behaviour analysis — the layer that turns metrics into decisions.

Three tiers, kept apart because they rest on different evidence:

  L1  Hard demographics    gender / region / age from the platform itself
                           (Threads API, Zhihu creator centre)
  L2  Behaviour           what actually happened: which topics get saved
                           versus shared versus answered, how performance
                           decays across platforms, what the posting-time
                           pattern looks like
  L3  Semantic             what readers said, clustered into themes

L2 is the one that runs today, on whatever data already exists, and the one
that changes what gets written next. L1 is sparse — only two platforms
expose it. L3 needs comment text.

Everything here works on the SQLite store directly and degrades honestly:
if there is one post, it says so rather than drawing a trend line.
"""

from __future__ import annotations

import os
import sqlite3
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapters.common import ROOT, now_iso  # noqa: E402

DB_PATH = os.path.join(ROOT, "hub", "data", "hub.db")

# Interaction types and what each one signals about the reader.
#
#   save   → they intend to come back to this. Private endorsement.
#   share  → they want their own audience to see it. Public endorsement.
#   comment→ they want to talk about it. This is the only signal that
#            reveals what the reader thinks the argument is missing.
#
# Treating them as one "engagement" number throws away the most useful
# distinction in the whole dataset.
SIGNALS = {
    "saves": "intent to return",
    "shares": "public endorsement",
    "comments": "argument response",
    "likes": "acknowledgement only",
}


def _latest_metrics(conn):
    rows = conn.execute("""
        SELECT p.id, p.platform_id, p.title, p.topic, p.language, p.format,
               p.published_at, p.url, p.method AS post_method,
               m.collected_at, m.method AS metric_method,
               m.impressions, m.views, m.likes, m.comments, m.replies,
               m.shares, m.reposts, m.quotes, m.clicks, m.saves, m.score,
               m.upvote_ratio, m.open_rate, m.click_rate, m.restacks
        FROM posts p
        JOIN post_metrics m ON m.post_id = p.id
        WHERE m.collected_at = (
            SELECT MAX(m2.collected_at) FROM post_metrics m2 WHERE m2.post_id = p.id
        )
    """).fetchall()
    return [dict(r) for r in rows]


def _value(row, *keys):
    """First non-null value among keys. Platforms name the same thing
    differently — Threads says views, Reddit says score."""
    for k in keys:
        v = row.get(k)
        if v is not None:
            return v
    return None


def _reach(row):
    """The closest thing to a denominator this platform offers.

    impressions (Substack, LinkedIn) > views (Threads) > score (Reddit).
    When there is none, the row has no rate — only raw counts.
    """
    return _value(row, "impressions", "views")


def l2_behaviour(conn) -> dict:
    posts = _latest_metrics(conn)
    if not posts:
        return {
            "generated_at": now_iso(),
            "status": "no_data",
            "message": "no metric rows yet — run collect.py and export.py",
            "posts": 0,
        }

    # --- per-post normalised rates ---------------------------------------
    for p in posts:
        reach = _reach(p)
        p["reach"] = reach
        p["reach_metric"] = ("impressions" if p.get("impressions") is not None
                              else "views" if p.get("views") is not None
                              else "score" if p.get("score") is not None
                              else None)
        p["saves"] = _value(p, "saves")
        p["shares"] = _value(p, "shares", "reposts")
        p["comments"] = _value(p, "comments", "replies")

        engagement = sum(v for v in (p["likes"], p["saves"], p["shares"],
                                     p["comments"]) if v is not None)
        p["engagement"] = engagement
        p["engagement_rate"] = (round(engagement / reach * 100, 2)
                                if reach else None)
        # Which single signal dominated — this is the reader-intent read.
        sigs = {"saves": p["saves"], "shares": p["shares"], "comments": p["comments"]}
        present = {k: v for k, v in sigs.items() if v is not None}
        p["dominant_signal"] = max(present, key=present.get) if present else None

    # --- by topic ---------------------------------------------------------
    by_topic = defaultdict(list)
    for p in posts:
        by_topic[p.get("topic") or "(untagged)"].append(p)

    topics = []
    for name, items in by_topic.items():
        rates = [i["engagement_rate"] for i in items if i["engagement_rate"] is not None]
        topics.append({
            "topic": name,
            "posts": len(items),
            "reach_total": sum(i["reach"] for i in items if i["reach"] is not None),
            "engagement_total": sum(i["engagement"] for i in items),
            "avg_engagement_rate": round(sum(rates) / len(rates), 2) if rates else None,
            "rate_coverage": len(rates),
            "avg_saves": _avg(items, "saves"),
            "avg_shares": _avg(items, "shares"),
            "avg_comments": _avg(items, "comments"),
        })
    topics.sort(key=lambda t: (t["avg_engagement_rate"] is None,
                                -(t["avg_engagement_rate"] or 0)))

    # --- by platform ------------------------------------------------------
    by_plat = defaultdict(list)
    for p in posts:
        by_plat[p["platform_id"]].append(p)

    platforms = []
    for name, items in by_plat.items():
        rates = [i["engagement_rate"] for i in items if i["engagement_rate"] is not None]
        platforms.append({
            "platform": name,
            "posts": len(items),
            "reach_total": sum(i["reach"] for i in items if i["reach"] is not None),
            "reach_metric": items[0]["reach_metric"],
            "engagement_total": sum(i["engagement"] for i in items),
            "avg_engagement_rate": round(sum(rates) / len(rates), 2) if rates else None,
            "rate_coverage": len(rates),
        })
    platforms.sort(key=lambda p: -(p["reach_total"] or 0))

    # --- by format --------------------------------------------------------
    by_format = defaultdict(list)
    for p in posts:
        by_format[p.get("format") or "(unknown)"].append(p)
    formats = [{
        "format": name,
        "posts": len(items),
        "avg_engagement_rate": _avg([i for i in items if i["engagement_rate"] is not None],
                                     "engagement_rate"),
        "avg_comments": _avg(items, "comments"),
    } for name, items in by_format.items()]

    # --- signal mix -------------------------------------------------------
    signal_totals = defaultdict(int)
    for p in posts:
        for key in ("saves", "shares", "comments", "likes"):
            v = p.get(key)
            if v is not None:
                signal_totals[key] += v

    signal_total = sum(signal_totals.values())
    signal_mix = [{
        "signal": k,
        "label": SIGNALS.get(k, k),
        "count": signal_totals.get(k, 0),
        "share_pct": (round(signal_totals.get(k, 0) / signal_total * 100, 1)
                      if signal_total else None),
    } for k in ("saves", "shares", "comments", "likes")]

    # --- language ---------------------------------------------------------
    by_lang = defaultdict(list)
    for p in posts:
        by_lang[p.get("language") or "(unknown)"].append(p)
    languages = [{
        "language": name,
        "posts": len(items),
        "avg_engagement_rate": _avg([i for i in items if i["engagement_rate"] is not None],
                                     "engagement_rate"),
    } for name, items in by_lang.items()]

    # --- posting time -----------------------------------------------------
    hours = defaultdict(lambda: {"posts": 0, "engagement": 0, "rates": []})
    for p in posts:
        ts = p.get("published_at")
        if not ts or "T" not in str(ts):
            continue
        try:
            hour = int(str(ts).split("T")[1][:2])
        except (ValueError, IndexError):
            continue
        hours[hour]["posts"] += 1
        hours[hour]["engagement"] += p["engagement"]
        if p["engagement_rate"] is not None:
            hours[hour]["rates"].append(p["engagement_rate"])

    by_hour = [{
        "hour": h,
        "posts": v["posts"],
        "avg_engagement": round(v["engagement"] / v["posts"], 1),
        "avg_engagement_rate": (round(sum(v["rates"]) / len(v["rates"]), 2)
                                if v["rates"] else None),
    } for h, v in sorted(hours.items())]

    # --- decay across platforms ------------------------------------------
    # If one topic performs on Substack and dies on Threads, that is a
    # platform-fit finding, not a quality finding.
    decay = []
    for name, items in by_topic.items():
        if len(items) < 2:
            continue
        plat_rates = {}
        for i in items:
            if i["engagement_rate"] is not None:
                plat_rates.setdefault(i["platform_id"], []).append(i["engagement_rate"])
        if len(plat_rates) < 2:
            continue
        best = max(plat_rates.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))
        worst = min(plat_rates.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))
        decay.append({
            "topic": name,
            "best_platform": best[0],
            "best_rate": round(sum(best[1]) / len(best[1]), 2),
            "worst_platform": worst[0],
            "worst_rate": round(sum(worst[1]) / len(worst[1]), 2),
            "spread": round(sum(best[1]) / len(best[1])
                            - sum(worst[1]) / len(worst[1]), 2),
        })
    decay.sort(key=lambda d: -d["spread"])

    # --- what we cannot say ----------------------------------------------
    limits = []
    if len(posts) < 3:
        limits.append(f"only {len(posts)} post(s) with metrics — patterns are "
                      f"anecdotal, not trends")
    if not any(p["reach_metric"] == "impressions" for p in posts):
        limits.append("no impression data on any platform, so engagement rate "
                      "is unavailable and only raw counts are comparable")
    if len(by_plat) < 2:
        limits.append("only one platform has data, so cross-platform decay "
                      "cannot be measured")
    if not signal_totals.get("saves"):
        limits.append("no save metric exposed by these platforms — reader "
                      "intent cannot be separated from passive engagement")
    if not signal_totals.get("comments"):
        limits.append("no comment data collected yet — the richest signal for "
                      "topic selection is missing")

    return {
        "generated_at": now_iso(),
        "status": "ok",
        "posts": len(posts),
        "by_topic": topics,
        "by_platform": platforms,
        "by_format": formats,
        "by_language": languages,
        "signal_mix": signal_mix,
        "by_hour": by_hour,
        "decay": decay,
        "post_rows": posts,
        "limits": limits,
    }


def _avg(items, key):
    vals = [i.get(key) for i in items if i.get(key) is not None]
    return round(sum(vals) / len(vals), 2) if vals else None


def l1_demographics(conn) -> dict:
    """Hard demographics. Only Threads API and Zhihu creator centre supply
    these, so this section is small by nature and says so."""
    rows = conn.execute("""
        SELECT platform_id, dimension, segment, value_pct, sample_note,
               method, source, collected_at
        FROM reader_profile
        ORDER BY platform_id, dimension, collected_at DESC, value_pct DESC
    """).fetchall()

    by_platform = defaultdict(lambda: defaultdict(list))
    for r in rows:
        d = dict(r)
        by_platform[d["platform_id"]][d["dimension"]].append(d)

    out = {}
    for plat, dims in by_platform.items():
        entry = {}
        for dim, items in dims.items():
            latest = max(i["collected_at"] for i in items)
            current = [i for i in items if i["collected_at"] == latest]
            total = sum(i["value_pct"] for i in current if i["value_pct"] is not None)
            for i in current:
                i["share_of_known"] = (round(i["value_pct"] / total * 100, 1)
                                       if total else None)
            entry[dim] = {
                "items": current,
                "collected_at": latest,
                "source": current[0]["source"] if current else None,
                "method": current[0]["method"] if current else None,
            }
        out[plat] = entry

    return {
        "generated_at": now_iso(),
        "status": "ok" if out else "no_data",
        "platforms": out,
        "note": "only Threads (API) and Zhihu (creator centre) expose follower "
                "demographics; LinkedIn and Substack do not",
    }


def analyse(conn=None) -> dict:
    """Run the analysis layers.

    A connection passed in belongs to the caller — this function does not
    close it. Closing a borrowed connection broke the export step, which
    reuses the same connection for the next layer.
    """
    owned = conn is None
    if owned:
        if not os.path.exists(DB_PATH):
            return {"status": "no_database",
                    "message": f"no database at {DB_PATH}"}
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
    result = {"generated_at": now_iso(), "l2": l2_behaviour(conn),
              "l1": l1_demographics(conn)}
    if owned:
        conn.close()
    return result


if __name__ == "__main__":
    import json
    print(json.dumps(analyse(), ensure_ascii=False, indent=2))
