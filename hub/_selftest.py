"""Import-and-call check for every collector, with the network stubbed out.

    python hub/_selftest.py

Runs each collector against a fake HTTP layer so a syntax error, a bad
import, or a shape mismatch shows up immediately instead of after a
network timeout.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapters import common  # noqa: E402

FIXTURES = {
    "substack": {
        "publication": {"subscriber_count": 12, "paid_subscriber_count": 0},
        "posts": {"posts": [{
            "id": 227466728,
            "title": "Are students getting their money's worth?",
            "canonical_url": "https://x.substack.com/p/are-students",
            "post_date": "2026-12-02T06:21:30.977Z",
            "reaction_count": 0,
            "comment_count": 0,
            "restack_count": 0,
        }]},
        "comments": {"comments": [{
            "id": "c1", "body": "Which survey was this?", "createdAt": "2026-12-02T10:00:00Z",
            "author": {"name": "Jane"}, "replies": [],
        }]},
    },
}


def fake_get(url, headers=None, timeout=25, raw=False):
    import adapters.common as c
    if "publication" in url:
        return FIXTURES["substack"]["publication"]
    if "/comments" in url:
        return FIXTURES["substack"]["comments"]
    return FIXTURES["substack"]["posts"]


def main():
    common.http_get = fake_get

    modules = [
        "adapters.common", "adapters.adapt", "adapters.manual",
        "adapters.manual_comments", "adapters.reddit",
        "adapters.reddit_comments", "adapters.substack",
        "adapters.substack_comments", "adapters.threads",
        "adapters.publish_threads", "adapters.publish_reddit",
        "adapters.publish_linkedin",
        "analyse", "l3_semantic", "drafts", "collect", "export",
    ]

    failed = False
    for name in modules:
        try:
            __import__(name)
            print(f"  ok    import {name}")
        except Exception as exc:
            failed = True
            print(f"  FAIL  import {name}: {exc!r}")

    # --- call each collector with the network stubbed --------------------
    for name in ("adapters.substack", "adapters.substack_comments",
                 "adapters.reddit", "adapters.reddit_comments",
                 "adapters.threads"):
        mod = __import__(name, fromlist=["collect"])
        try:
            res = mod.collect()
            shape = {k: len(v) for k, v in res.items() if isinstance(v, list)}
            print(f"  ok    call {name} -> {shape}")
        except Exception as exc:
            failed = True
            print(f"  FAIL  call {name}: {exc!r}")

    print()
    print("FAILED" if failed else "all modules import and call cleanly")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
