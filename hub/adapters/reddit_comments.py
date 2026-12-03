"""Reddit comment collector.

The one place where reader language is available through a documented API
without touching a session cookie. Reddit exposes your own comments, and the
comments on your own submissions, through standard OAuth endpoints.

This is the practical source for L3 (semantic reader analysis). Substack has
no public comment API, LinkedIn has no read API at all, and Zhihu exposes
none — so Reddit carries the qualitative signal unless a session cookie is
supplied for Substack.

Note on scope: we read comments and store them. We do not reply, vote, or
message. Reddit's API terms are explicit that using a second account to
interact with content you created is a route to a ban.
"""

from __future__ import annotations

import datetime as dt
import json
import urllib.parse
import urllib.request

from .common import empty_result, http_get, load_config, now_iso, post_id, write_cache

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
API = "https://oauth.reddit.com"
USER_AGENT = "global-media-hub/1.0 (personal content pipeline)"


def _token(cfg: dict) -> str:
    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    mgr.add_password("https://www.reddit.com", cfg["client_id"], cfg["client_secret"])
    opener = urllib.request.build_opener(urllib.request.HTTPBasicAuthHandler(mgr))
    data = urllib.parse.urlencode({
        "grant_type": "password",
        "username": cfg["username"],
        "password": cfg["password"],
    }).encode()
    req = urllib.request.Request(
        TOKEN_URL, data=data, headers={"User-Agent": USER_AGENT}
    )
    with opener.open(req, timeout=25) as resp:
        return json.loads(resp.read().decode())["access_token"]


def _epoch(v):
    if v is None:
        return None
    return dt.datetime.fromtimestamp(v, dt.timezone.utc).isoformat(timespec="seconds")


def collect():
    cfg = load_config().get("reddit") or {}
    required = ("client_id", "client_secret", "username", "password")
    missing = [k for k in required if not cfg.get(k)]
    if missing:
        return {
            "posts": [], "metrics": [], "audience": [], "profile": [],
            "comments": [],
            "errors": [{"platform_id": "reddit",
                        "error": f"reddit config missing: {', '.join(missing)}",
                        "at": now_iso()}],
        }

    result = empty_result()
    result["comments"] = []

    try:
        token = _token(cfg)
    except Exception as exc:
        result["errors"].append({"platform_id": "reddit", "scope": "auth",
                                 "error": repr(exc), "at": now_iso()})
        return result

    headers = {"Authorization": f"bearer {token}"}

    # --- comments on my own submissions -----------------------------------
    try:
        listing = http_get(
            f"{API}/user/{cfg['username']}/submitted?limit=100&sort=new",
            headers=headers,
        )
        write_cache("reddit_submitted", listing)
        children = listing.get("data", {}).get("children", [])
    except Exception as exc:
        result["errors"].append({"platform_id": "reddit", "scope": "submissions",
                                 "error": repr(exc), "at": now_iso()})
        return result

    for child in children:
        d = child.get("data", {})
        pid = post_id("reddit", d.get("id"))

        try:
            thread = http_get(
                f"{API}/comments/{d.get('id')}?limit=100&depth=10&sort=top",
                headers=headers,
            )
            write_cache(f"reddit_comments_{d.get('id')}", thread)
            for c in _flatten_comments(thread):
                result["comments"].append({
                    "platform_id": "reddit",
                    "post_id": pid,
                    "external_id": c.get("id"),
                    "author": c.get("author"),
                    "text": c.get("body"),
                    "kind": "comment",
                    "observed_at": _epoch(c.get("created_utc")) or now_iso(),
                    "score": c.get("score"),
                    "method": "api",
                })
        except Exception as exc:
            result["errors"].append({
                "platform_id": "reddit",
                "scope": f"comments:{d.get('id')}",
                "error": repr(exc), "at": now_iso()})

    # --- comments I wrote myself ------------------------------------------
    try:
        mine = http_get(
            f"{API}/user/{cfg['username']}/comments?limit=100&sort=new",
            headers=headers,
        )
        write_cache("reddit_my_comments", mine)
        for child in mine.get("data", {}).get("children", []):
            d = child.get("data", {})
            link_id = (d.get("link_id") or "").split("_")[-1]
            result["comments"].append({
                "platform_id": "reddit",
                "post_id": post_id("reddit", link_id) if link_id else None,
                "external_id": d.get("id"),
                "author": d.get("author"),
                "text": d.get("body"),
                "kind": "reply",
                "observed_at": _epoch(d.get("created_utc")) or now_iso(),
                "score": d.get("score"),
                "method": "api",
            })
    except Exception as exc:
        result["errors"].append({"platform_id": "reddit", "scope": "my_comments",
                                 "error": repr(exc), "at": now_iso()})

    return result


def _flatten_comments(thread: dict) -> list:
    """Reddit returns a comment tree; this flattens it to a list."""
    out = []

    def walk(children):
        for child in children or []:
            if child.get("kind") != "t1":
                continue
            d = child.get("data", {})
            if d.get("body"):
                out.append(d)
            replies = d.get("replies")
            if isinstance(replies, dict):
                walk(replies.get("data", {}).get("children", []))

    for listing in thread.get("data", {}).get("children", []):
        if listing.get("kind") != "t1":
            continue
        d = listing.get("data", {})
        if d.get("body"):
            out.append(d)
        replies = d.get("replies")
        if isinstance(replies, dict):
            walk(replies.get("data", {}).get("children", []))

    return out
