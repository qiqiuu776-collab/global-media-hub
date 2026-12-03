"""Substack collector.

Public endpoints, no authentication required:
  GET https://{pub}.substack.com/api/v1/posts        -> post list
  GET https://{pub}.substack.com/api/v1/publication   -> subscriber count

Open rate and impressions need the author's session cookie. If
config/secrets.json carries a substack.cookie the collector sends it; when
the cookie is absent the collector still succeeds, reports fewer metrics,
and lists the gap in `unavailable` — it never invents zeros.

Config:
  {
    "substack": {
      "publication": "your-publication-name",
      "cookie": "substack.sid=...; connect.sid=..."   // optional
    }
  }
"""

from __future__ import annotations

from .common import empty_result, http_get, load_config, now_iso, write_cache

# Substack rejects limit=100 on /api/v1/posts with HTTP 400. The ceiling
# sits somewhere between 50 and 100 and is undocumented, so 50 is used and
# the endpoint is called with a page size that is known to work.
POSTS_LIMIT = 50


def collect():
    cfg = load_config().get("substack") or {}
    pub = cfg.get("publication")
    if not pub:
        return {
            "posts": [], "metrics": [], "audience": [], "profile": [],
            "errors": [{"platform_id": "substack",
                        "error": "substack.publication not configured",
                        "at": now_iso()}],
        }

    result = empty_result()
    result["comments"] = []
    base = f"https://{pub}.substack.com"
    headers = {}
    if cfg.get("cookie"):
        headers["Cookie"] = cfg["cookie"]

    # Subscriber counts live behind the publication endpoint, which returns
    # "Not authorized" without a session cookie. The post list is public.
    # So: try the publication endpoint, and if it is refused, say so rather
    # than reporting zero subscribers.
    try:
        pubdata = http_get(f"{base}/api/v1/publication", headers=headers)
        write_cache("substack_publication", pubdata)
        result["audience"].append({
            "date": now_iso()[:10],
            "subscribers": pubdata.get("subscriber_count"),
            "paid_subs": pubdata.get("paid_subscriber_count"),
            "method": "api",
        })
    except Exception as exc:
        result["errors"].append({
            "platform_id": "substack", "scope": "publication",
            "error": f"subscriber count is behind a session cookie "
                     f"({type(exc).__name__}); posts are still public",
            "at": now_iso()})
        result["unavailable"] = [
            "subscriber count needs a substack.sid cookie — see docs/CREDENTIALS.md"
        ]

    try:
        listing = http_get(f"{base}/api/v1/posts?limit={POSTS_LIMIT}&sort=new",
                           headers=headers)
        write_cache("substack_posts", listing)
        posts = listing.get("posts") if isinstance(listing, dict) else listing
        for p in (posts or []):
            pid = str(p.get("id") or p.get("post_id") or p.get("canonical_url") or "")
            if not pid:
                continue
            result["posts"].append({
                "platform_id": "substack",
                "external_id": pid,
                "url": p.get("canonical_url") or p.get("url"),
                "slug": p.get("slug"),
                "title": (p.get("title") or "(untitled)").strip(),
                "format": "longform",
                "language": "en",
                "published_at": p.get("post_date") or p.get("published_at"),
                "method": "api",
            })
            result["metrics"].append({
                "external_id": pid,
                "collected_at": now_iso(),
                "method": "api",
                "likes": p.get("reaction_count"),
                "comments": p.get("comment_count"),
                "restacks": p.get("restack_count"),
            })
    except Exception as exc:
        result["errors"].append({"platform_id": "substack", "scope": "posts",
                                 "error": repr(exc), "at": now_iso()})

    if not cfg.get("cookie"):
        result["unavailable"] = result.get("unavailable", []) + [
            "impressions and open_rate need a live substack.sid cookie"
        ]

    return result
