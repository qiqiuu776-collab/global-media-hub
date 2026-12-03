"""Substack comment collector.

Substack has no public comment API. The reader's words live behind the
publication's own endpoints, which need the author's session cookie — the
same cookie that carries `substack.sid` and `connect.sid`.

Two consequences worth being explicit about:
  - Without a cookie, this collector reports a gap and contributes nothing.
    That is the normal state, and the L3 layer says so rather than showing
    an empty cluster as a finding.
  - With a cookie, the endpoint is undocumented and can change without
    notice. The collector records that it used a cookie so the provenance
    stays visible in the database.

The cookie grants full access to the publication. It is treated like a
password: read from config, never written to logs, never committed.

Config:
  {
    "substack": {
      "publication": "your-publication-name",
      "cookie": "substack.sid=...; connect.sid=..."
    }
  }
"""

from __future__ import annotations

from .common import empty_result, http_get, load_config, now_iso, post_id, write_cache

# /api/v1/posts rejects limit=100 with HTTP 400. 50 is known to work.
POSTS_LIMIT = 50

# Candidate paths for the comment thread. Substack has moved these before,
# so we try them in order and take the first that returns JSON.
COMMENT_PATHS = [
    "/api/v1/comments/{post_id}",
    "/api/v1/post/{post_id}/comments",
    "/api/v1/posts/{post_id}/comments",
]


def collect():
    cfg = load_config().get("substack") or {}
    pub = cfg.get("publication")
    cookie = cfg.get("cookie")

    result = empty_result()
    result["comments"] = []

    if not pub:
        result["errors"].append({"platform_id": "substack",
                                 "error": "substack.publication not configured",
                                 "at": now_iso()})
        return result

    if not cookie:
        result["errors"].append({
            "platform_id": "substack", "scope": "comments",
            "error": "substack cookie not configured — comments are not "
                     "publicly accessible, so reader text cannot be collected "
                     "without it",
            "at": now_iso()})
        result["unavailable"] = [
            "reader comments (needs a substack.sid session cookie; "
            "see docs/CREDENTIALS.md)"
        ]
        return result

    base = f"https://{pub}.substack.com"
    headers = {"Cookie": cookie}

    # --- posts (needed to know which threads to read) ----------------------
    try:
        listing = http_get(f"{base}/api/v1/posts?limit={POSTS_LIMIT}&sort=new",
                            headers=headers)
        write_cache("substack_posts", listing)
        posts = listing.get("posts") if isinstance(listing, dict) else listing
    except Exception as exc:
        result["errors"].append({"platform_id": "substack", "scope": "posts",
                                 "error": repr(exc), "at": now_iso()})
        return result

    for p in (posts or []):
        pid = str(p.get("id") or "")
        if not pid:
            continue
        result["posts"].append({
            "platform_id": "substack",
            "external_id": pid,
            "url": p.get("canonical_url") or p.get("url"),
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

        # --- comments on this post ----------------------------------------
        for template in COMMENT_PATHS:
            path = template.format(post_id=pid)
            try:
                data = http_get(f"{base}{path}", headers=headers)
            except Exception:
                continue
            if not isinstance(data, (dict, list)):
                continue
            write_cache(f"substack_comments_{pid}", data)
            for c in _flatten(data):
                result["comments"].append({
                    "platform_id": "substack",
                    "post_id": post_id("substack", pid),
                    "external_id": c.get("id"),
                    "author": c.get("author"),
                    "text": c.get("body") or c.get("bodyHtml") or "",
                    "kind": "comment",
                    "observed_at": c.get("createdAt") or now_iso(),
                    "method": "api",
                })
            break

    return result


def _flatten(data) -> list:
    """Comment threads come back in several shapes; this finds the list of
    comment dicts wherever it is nested."""
    out = []

    def walk(obj):
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, dict) and ("body" in item or "bodyHtml" in item):
                    out.append(item)
                walk(item)
        elif isinstance(obj, dict):
            for v in obj.values():
                walk(v)

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and ("body" in item or "bodyHtml" in item):
                out.append(item)
            walk(item)
    else:
        walk(data)

    seen = set()
    unique = []
    for c in out:
        key = c.get("id") or id(c)
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    return unique
