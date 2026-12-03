"""Publisher — official APIs only.

Scope, deliberately narrow:

  Threads    official publishing API (create container, publish)
  Reddit     official OAuth, submit to a subreddit
  LinkedIn   w_member_social, member post
  Substack   NOT automated. No official write API exists and the internal
             endpoints need a session cookie equivalent to a password.
             Output goes to a draft file for manual paste.
  Zhihu      NOT automated. No public write API.

The rule: we never touch a session cookie and never drive a browser to
publish. What the API permits, we use; what it does not, we hand back as a
draft file.

Usage:
    python hub/publish.py --draft content/platforms/<slug>/threads.md
    python hub/publish.py --draft .../reddit.md --subreddit college
    python hub/publish.py --plan-only
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapters.common import ROOT, load_config, now_iso  # noqa: E402

PUBLISHERS = {
    "threads": "adapters.publish_threads",
    "reddit": "adapters.publish_reddit",
    "linkedin": "adapters.publish_linkedin",
}

DRAFT_DIR = os.path.join(ROOT, "content", "platforms")


def parse_draft(path: str) -> tuple[dict, str]:
    """Read a platform draft written by the adapter."""
    with open(path, "r", encoding="utf-8") as fh:
        raw = fh.read()
    if not raw.startswith("---"):
        return {}, raw
    end = raw.find("\n---", 3)
    if end == -1:
        return {}, raw
    meta = {}
    for line in raw[3:end].splitlines():
        line = line.strip()
        if ":" in line and not line.startswith("#"):
            key, _, val = line.partition(":")
            meta[key.strip()] = val.strip()
    return meta, raw[end + 4:].lstrip("\n")


def list_drafts() -> list:
    out = []
    if not os.path.isdir(DRAFT_DIR):
        return out
    for slug in sorted(os.listdir(DRAFT_DIR)):
        d = os.path.join(DRAFT_DIR, slug)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.endswith(".md"):
                out.append(os.path.join(d, f))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Publish platform drafts")
    ap.add_argument("--draft", help="path to a platform draft file")
    ap.add_argument("--subreddit", default="college", help="target subreddit")
    ap.add_argument("--plan-only", action="store_true",
                    help="show what would be published, publish nothing")
    args = ap.parse_args()

    if args.plan_only or not args.draft:
        print("Drafts available:\n")
        for path in list_drafts():
            meta, body = parse_draft(path)
            status = meta.get("status", "?")
            chars = len(body.strip())
            print(f"  [{status:>11}] {path}")
            print(f"                 {meta.get('title', '')} ({chars} chars)")
            if meta.get("constraint"):
                print(f"                 constraint: {meta['constraint']}")
        print("\nPublish one with:")
        print("  python hub/publish.py --draft <file> [--subreddit <name>]")
        return 0

    meta, body = parse_draft(args.draft)
    platform = meta.get("platform")
    if platform not in PUBLISHERS:
        print(f"platform '{platform}' has no API publisher.\n"
              f"Supported: {', '.join(PUBLISHERS)}\n"
              f"Substack and Zhihu are published manually — copy the draft into "
              f"the platform editor.")
        return 1

    if meta.get("status") != "ready":
        print(f"draft status is '{meta.get('status')}' — refusing to publish.")
        print("Drafts marked needs_input or needs_trim are not ready.")
        return 1

    title = meta.get("title", "")
    if platform == "threads":
        text = body.strip()
    elif platform == "reddit":
        text = body.strip()
        title = meta.get("title", "")
    elif platform == "linkedin":
        text = body.strip()
        title = ""
    else:
        text = body.strip()

    if args.plan_only:
        print(f"would publish to {platform}:\n{text[:300]}")
        return 0

    import importlib
    mod = importlib.import_module(PUBLISHERS[platform])
    try:
        result = mod.publish(text=title, body=text, subreddit=args.subreddit)
    except Exception as exc:
        print(f"publish failed: {exc!r}")
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
