"""Draft queue — what is ready to publish, and what still needs a human.

    python hub/drafts.py            # list every draft with its status
    python hub/drafts.py --platform threads
    python hub/drafts.py --edit     # print the draft you asked for

This is the human-machine handover point. The pipeline can produce six
platform versions of a piece, but it does not decide that any of them are
good enough to publish. That decision stays with a person, which is why the
status field is a first-class part of every draft file rather than a log
line somewhere.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapters.adapt import PLATFORMS_DIR  # noqa: E402
from adapters.common import ROOT, now_iso  # noqa: E402

# Platforms that can be published through an official API.
API_PUBLISHABLE = {"threads", "reddit", "linkedin"}

# Platforms that need a person. Substack has no write API; Zhihu has no
# public API at all; X's write API exists but is charged per post.
MANUAL_ONLY = {
    "substack": "no official write API — copy the draft into the editor",
    "x": "the write API exists but is paid per post — copy the draft in",
    "zhihu": "no public API — and the version must be rewritten, not translated",
}

SOURCE_DIR = os.path.join(ROOT, "content", "source")


def parse_front_matter(raw: str) -> dict:
    """Read the `---` block of a draft file into a dict."""
    if not raw.startswith("---"):
        return {}
    end = raw.find("\n---", 3)
    if end == -1:
        return {}
    meta = {}
    for line in raw[3:end].splitlines():
        line = line.strip()
        if ":" in line and not line.startswith("#"):
            key, _, val = line.partition(":")
            meta[key.strip()] = val.strip()
    return meta


def live_canonicals() -> set:
    """The canonical URLs the current source drafts claim.

    A platform directory whose drafts point at a canonical URL no source
    claims any more is stale — it survives a source rename and would
    otherwise sit in the queue forever as a duplicate of a piece that has
    already moved. A directory with no canonical at all is treated as
    hand-written and is always kept.
    """
    out = set()
    if not os.path.isdir(SOURCE_DIR):
        return out
    for fname in os.listdir(SOURCE_DIR):
        if not fname.endswith(".md"):
            continue
        try:
            with open(os.path.join(SOURCE_DIR, fname), encoding="utf-8") as fh:
                meta = parse_front_matter(fh.read())
        except OSError:
            continue
        if meta.get("canonical"):
            out.add(meta["canonical"].rstrip("/"))
    return out


def parse_draft(path: str) -> tuple[dict, str]:
    """Read a draft file and split its front matter from its body."""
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


def collect() -> list:
    out = []
    if not os.path.isdir(PLATFORMS_DIR):
        return out
    live = live_canonicals()
    for slug in sorted(os.listdir(PLATFORMS_DIR)):
        d = os.path.join(PLATFORMS_DIR, slug)
        if not os.path.isdir(d):
            continue
        files = sorted(f for f in os.listdir(d) if f.endswith(".md"))
        if not files:
            continue

        # Skip a directory whose canonical no live source claims any more.
        canonicals = set()
        for fname in files:
            meta, _ = parse_draft(os.path.join(d, fname))
            if meta.get("canonical"):
                canonicals.add(meta["canonical"].rstrip("/"))
        if canonicals and live and not (canonicals & live):
            continue

        for fname in files:
            path = os.path.join(d, fname)
            meta, body = parse_draft(path)
            out.append({
                "slug": slug,
                "platform": meta.get("platform", fname[:-3]),
                "status": meta.get("status", "unknown"),
                "title": meta.get("title", ""),
                "topic": meta.get("topic", ""),
                "language": meta.get("language", ""),
                "chars": len(body.strip()),
                "limit": meta.get("char_limit", ""),
                "constraint": meta.get("constraint", ""),
                "path": path,
                "body": body,
            })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Show the draft queue")
    ap.add_argument("--platform", help="filter by platform")
    ap.add_argument("--status", help="filter by status (ready / needs_input)")
    ap.add_argument("--show", help="print the full body of one draft")
    args = ap.parse_args()

    drafts = collect()
    if args.platform:
        drafts = [d for d in drafts if d["platform"] == args.platform]
    if args.status:
        drafts = [d for d in drafts if d["status"] == args.status]

    if args.show:
        for d in drafts:
            if args.show in d["path"]:
                print(f"=== {d['platform']} / {d['slug']} ===")
                print(f"status: {d['status']}")
                print(f"constraint: {d['constraint']}")
                print()
                print(d["body"])
                return 0
        print("no matching draft")
        return 1

    if not drafts:
        print("no drafts yet — run `python hub/adapt.py` first")
        return 0

    by_slug = {}
    for d in drafts:
        by_slug.setdefault(d["slug"], []).append(d)

    print(f"\nDraft queue — {now_iso()}\n")
    for slug, items in by_slug.items():
        print(f"{slug}")
        for d in items:
            route = ("API" if d["platform"] in API_PUBLISHABLE
                     else "MANUAL")
            note = MANUAL_ONLY.get(d["platform"], "")
            flag = "ok " if d["status"] == "ready" else "-- "
            print(f"  {flag}{d['platform']:<10} {d['status']:<12} "
                  f"{d['chars']:>5} chars  via {route}")
            if note:
                print(f"      {note}")
            if d["status"] != "ready":
                print(f"      needs a human before publishing")
        print()

    ready_api = [d for d in drafts
                 if d["status"] == "ready" and d["platform"] in API_PUBLISHABLE]
    if ready_api:
        print("Publishable right now through the official API:\n")
        for d in ready_api:
            print(f"  python hub/publish.py --draft {d['path']}")
        print()
    else:
        print("Nothing is API-publishable yet. Review the drafts marked "
              "'ready' first —\nthe publisher refuses to post anything that "
              "is not reviewed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
