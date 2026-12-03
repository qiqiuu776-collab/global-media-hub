"""Manual snapshot importer.

For platforms where no usable API exists — LinkedIn member analytics and
Zhihu reading metrics — the numbers come from the platform's own dashboard,
screenshot or export. This module turns those into the same shape as an API
result, but every row is stamped `method = "manual"` and carries the label
of where the human read it from.

The point is not to hide that the data is manual. The point is that the
dashboard can show, per platform, exactly which figures are machine-pulled
and which are human-transcribed.

Input file: a JSON document of this shape.

    {
      "platform": "linkedin",
      "captured_at": "2026-12-02T21:00:00+08:00",
      "source_label": "LinkedIn app, post analytics",
      "posts": [
        {
          "external_id": "urn:li:share:7325786486870552578",
          "url": "https://www.linkedin.com/feed/update/urn:li:share:7325786486870552578/",
          "title": "Students are paying for AI...",
          "published_at": "2026-11-20T09:00:00+08:00",
          "language": "en",
          "metrics": {"impressions": 3820, "likes": 61, "comments": 9, "reposts": 4}
        }
      ],
      "audience": [{"date": "2026-12-02", "followers": 1240}],
      "profile": [
        {"dimension": "occupation", "segment": "student", "value_pct": 42,
         "sample_note": "self-reported, 38 responses"}
      ]
    }

Usage:
    python hub/collect.py --import manual_snapshots/linkedin-2026-12-02.json

Scales, so that a transcribed number means the same thing as an API one:
  - counts (impressions, views, likes, comments, saves, score) are plain
    integers, as the platform shows them.
  - open_rate and click_rate are percentages, 0–100. Write "45.2" for 45.2%.
  - upvote_ratio is a fraction, 0–1. Write "0.98" for 98%.
  - profile value_pct is a percentage, 0–100.
"""

from __future__ import annotations

import json
import os

from .common import empty_result, now_iso, post_id


def load_snapshot(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def collect(snapshot_paths: list[str]) -> dict:
    """Merge one or more manual snapshot files into collector-shaped output."""
    result = empty_result()
    result["comments"] = []
    for path in snapshot_paths:
        if not os.path.exists(path):
            result["errors"].append({"platform_id": "manual",
                                     "error": f"snapshot not found: {path}",
                                     "at": now_iso()})
            continue
        try:
            snap = load_snapshot(path)
        except Exception as exc:
            result["errors"].append({"platform_id": "manual", "scope": path,
                                     "error": repr(exc), "at": now_iso()})
            continue

        platform = snap.get("platform")
        if not platform:
            result["errors"].append({"platform_id": "manual", "scope": path,
                                     "error": "snapshot missing 'platform'",
                                     "at": now_iso()})
            continue

        captured = snap.get("captured_at") or now_iso()

        for p in snap.get("posts", []):
            ext = p.get("external_id") or p.get("url") or p.get("title")
            if not ext:
                continue
            result["posts"].append({
                "id": post_id(platform, ext),
                "platform_id": platform,
                "external_id": ext,
                "url": p.get("url"),
                "title": p.get("title") or "(untitled)",
                "format": p.get("format") or "short",
                "language": p.get("language") or "en",
                "topic": p.get("topic"),
                "published_at": p.get("published_at"),
                "method": "manual",
                "notes": snap.get("source_label"),
            })
            metrics = dict(p.get("metrics") or {})
            metrics.update({
                "post_id": post_id(platform, ext),
                "collected_at": captured,
                "method": "manual",
            })
            result["metrics"].append(metrics)

        for a in snap.get("audience", []):
            row = dict(a)
            row.update({"date": row.get("date") or captured[:10],
                        "method": "manual",
                        "collected_at": captured,
                        "_platform_id": platform})
            result["audience"].append(row)

        for pr in snap.get("profile", []):
            row = dict(pr)
            row.update({"method": "manual",
                        "source": snap.get("source_label") or "manual snapshot",
                        "collected_at": captured,
                        "_platform_id": platform})
            result["profile"].append(row)

        for c in snap.get("comments", []):
            text = (c.get("text") or "").strip()
            if not text:
                continue
            result["comments"].append({
                "platform_id": platform,
                "post_id": None,
                "author": c.get("author"),
                "text": text,
                "kind": c.get("kind") or "comment",
                "observed_at": c.get("observed_at") or captured,
                "sentiment": c.get("sentiment"),
                "theme": c.get("theme"),
                "method": "manual",
            })

    return result
