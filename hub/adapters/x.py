"""X collector — the public half.

X's official API stopped being free to read. The legacy Basic tier was
deprecated after 2026-06-01 and the Pro tier after 2026-09-01, and the
pay-per-use model that replaced them charges per resource — a read of a
post you own costs about $0.001. A personal account without credits
cannot read its own posts back.

But X still serves the endpoint every website on the internet uses to
embed a tweet, and it answers with the engagement counters:

    GET https://cdn.syndication.twimg.com/tweet-result?id=<id>&token=a

    { "favorite_count": 0, "conversation_count": 0,
      "created_at": "2026-12-02T06:43:39.000Z", "text": "...", "lang": "en" }

No credential, no application, no review. And it is the same data the
embed widget shows a reader, which is exactly why it is the right thing
to publish: it is what the page displays, not a private number.

Retweets, quotes, bookmarks, impressions and link clicks are not in that
response. The official API will hand them over, but only for money, so
they stay pending — a task with a price on it, not a wall.

The one thing this collector cannot do is ask X "what have I posted?". The
public endpoints answer for a post id you already hold. The public profile
page does list the ids of the posts it shows, so that is used as well —
merged with the ledger in content/published.json, where every entry is a
live public URL. Either source alone would do; both together mean a new
post is measured even before the ledger catches up, and the ledger still
works if the profile page changes shape.
"""

from __future__ import annotations

import re

from .common import (empty_result, http_get, load_config, load_published,
                     now_iso, write_cache)

STATUS_ID = re.compile(r"/status(?:es)?/(\d+)")
PROFILE_URL = re.compile(r"https?://(?:www\.)?x\.com/([A-Za-z0-9_]+)")


def _tweet_id(entry: dict) -> str:
    """The post id, from the URL or the ledger's external id."""
    m = STATUS_ID.search(entry.get("url") or "")
    if m:
        return m.group(1)
    ext = str(entry.get("external_id") or "")
    return ext if ext.isdigit() else ""


def _handle(entries: list) -> str:
    """The account handle, taken from the ledger's URLs or the config."""
    cfg = load_config().get("x") or {}
    if cfg.get("handle"):
        return cfg["handle"]
    for e in entries:
        m = PROFILE_URL.search(e.get("url") or "")
        if m:
            return m.group(1)
    return ""


def _discover(handle: str) -> list:
    """Post ids listed on the public profile page.

    The syndication endpoint only answers for an id you already hold, but
    the profile page carries the ids of the posts it shows — so the
    collector can find a new post without anyone remembering to update a
    file. It is a rendered page and may stop working; when it does, the
    ledger still carries the posts that matter, so a failure here is
    reported as a gap rather than a crash.
    """
    if not handle:
        return []
    html = http_get(f"https://x.com/{handle}",
                    headers={"Accept": "text/html"}, raw=True
                    ).decode("utf-8", errors="replace")
    seen = []
    for m in STATUS_ID.finditer(html):
        tid = m.group(1)
        if tid not in seen:
            seen.append(tid)
    return seen


def collect():
    result = empty_result()

    entries = load_published("x")
    if not entries:
        result["errors"].append({
            "platform_id": "x", "scope": "ledger",
            "error": "no published X entries in content/published.json",
            "at": now_iso()})
        return result

    # The ledger is the record of what was published; the profile page is
    # where new posts show up. Merge them, so neither has to be perfect.
    by_id = {}
    for e in entries:
        tid = _tweet_id(e)
        if tid:
            by_id[tid] = e

    handle = _handle(entries)
    try:
        for tid in _discover(handle):
            by_id.setdefault(tid, {"external_id": tid})
    except Exception as exc:
        result["errors"].append({
            "platform_id": "x", "scope": f"profile:{handle}",
            "error": f"profile enumeration failed ({exc!r}); the ledger "
                     f"entries are still collected",
            "at": now_iso()})

    cached = []
    for tid, entry in by_id.items():
        endpoint = (f"https://cdn.syndication.twimg.com/tweet-result"
                    f"?id={tid}&token=a")
        try:
            data = http_get(endpoint)
        except Exception as exc:
            result["errors"].append({
                "platform_id": "x", "scope": tid,
                "error": repr(exc), "at": now_iso()})
            continue

        cached.append(data)
        external_id = str(data.get("id_str") or tid)

        text = (data.get("text") or "").strip()
        result["posts"].append({
            "platform_id": "x",
            "external_id": external_id,
            "url": entry.get("url") or f"https://x.com/i/status/{tid}",
            # A short post has no title. The ledger carries a one-line
            # summary of it, which is what the post table can show; the
            # full text is the post.
            "title": entry.get("title") or text[:120],
            "format": entry.get("format") or "short",
            "language": data.get("lang") or entry.get("language") or "en",
            "topic": entry.get("topic"),
            "published_at": data.get("created_at") or entry.get("published_at"),
            "method": "api",
            "notes": entry.get("notes"),
        })

        result["metrics"].append({
            "external_id": external_id,
            "collected_at": now_iso(),
            "method": "api",
            "likes": data.get("favorite_count"),
            "comments": data.get("conversation_count"),
        })

    if cached:
        write_cache("x_tweet_result", cached)

    return result
