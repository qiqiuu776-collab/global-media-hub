"""Manual comment snapshot importer.

LinkedIn and Zhihu expose no read API for comments. So do the comments that
matter most on Substack if you would rather not paste a session cookie.

This lets you paste the comments you can see into a JSON file and have them
folded into the same L3 layer as the ones pulled by API.

Input file:

    {
      "platform": "linkedin",
      "captured_at": "2026-12-02T22:30:00+08:00",
      "source_label": "LinkedIn app — post comments",
      "post_title": "Students are paying for AI...",
      "comments": [
        {
          "author": "Jane D.",
          "text": "Which survey was this? I can't find the Alberta one.",
          "observed_at": "2026-12-02T21:10:00+08:00",
          "theme": "source-verification"   // optional, sets a confirmed theme
        }
      ]
    }

Setting `theme` is the highest-confidence signal the L3 layer has. When a
theme is set by a human, the layer reports it separately from the themes it
infers, so a confirmed observation is never blurred together with a guess.

Usage:
    python hub/collect.py --import manual_snapshots/linkedin-comments-2026-12-02.json
"""

from __future__ import annotations

import json
import os

from .common import now_iso


def collect(snapshot_paths: list) -> dict:
    """Merge manual comment snapshots into collector-shaped output."""
    result = {"posts": [], "metrics": [], "audience": [], "profile": [],
              "comments": [], "errors": []}

    for path in snapshot_paths:
        if not os.path.exists(path):
            result["errors"].append({"platform_id": "manual",
                                     "error": f"snapshot not found: {path}",
                                     "at": now_iso()})
            continue
        try:
            with open(path, "r", encoding="utf-8") as fh:
                snap = json.load(fh)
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
        post_title = snap.get("post_title") or ""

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
                "notes": post_title,
            })

    return result
