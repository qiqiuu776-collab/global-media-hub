"""Reddit collector.

Official OAuth API for a script app. Reddit carries the most weight in the
pipeline because it is the only platform here with a mature, documented,
personal-account API.

Obtainable: your own submissions, their score, comment counts, upvote ratio,
and subreddit metadata. Impressions are NOT available to non-advertisers —
they are reported as unavailable, never zero.

Config:
  {
    "reddit": {
      "client_id": "...",
      "client_secret": "...",
      "username": "your-reddit-username",
      "password": "...",
      "subreddits": ["college"]        // optional
    }
  }
"""

from __future__ import annotations

import datetime as dt
import json
import urllib.parse
import urllib.request

from .common import empty_result, http_get, load_config, now_iso, post_id, write_cache

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
API = "https://oauth.reddit.com"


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
        TOKEN_URL, data=data, headers={"User-Agent": "global-media-hub/1.0"}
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
            "errors": [{"platform_id": "reddit",
                        "error": f"reddit config missing: {', '.join(missing)}",
                        "at": now_iso()}],
        }

    result = empty_result()
    try:
        token = _token(cfg)
    except Exception as exc:
        result["errors"].append({"platform_id": "reddit", "scope": "auth",
                                 "error": repr(exc), "at": now_iso()})
        return result

    headers = {"Authorization": f"bearer {token}"}

    try:
        listing = http_get(
            f"{API}/user/{cfg['username']}/submitted?limit=100&sort=new",
            headers=headers,
        )
        write_cache("reddit_submitted", listing)
        for child in listing.get("data", {}).get("children", []):
            d = child.get("data", {})
            pid = post_id("reddit", d.get("id"))
            result["posts"].append({
                "id": pid,
                "platform_id": "reddit",
                "external_id": d.get("id"),
                "url": "https://www.reddit.com" + d.get("permalink", ""),
                "title": d.get("title") or "(untitled)",
                "format": "thread",
                "language": "en",
                "topic": d.get("link_flair_text"),
                "published_at": _epoch(d.get("created_utc")),
                "method": "api",
            })
            result["metrics"].append({
                "post_id": pid,
                "collected_at": now_iso(),
                "method": "api",
                "score": d.get("score"),
                "upvote_ratio": d.get("upvote_ratio"),
                "comments": d.get("num_comments"),
            })
        result["unavailable"] = ["impressions (Reddit exposes these to advertisers only)"]
    except Exception as exc:
        result["errors"].append({"platform_id": "reddit", "scope": "submissions",
                                 "error": repr(exc), "at": now_iso()})

    try:
        about = http_get(f"{API}/user/{cfg['username']}/about", headers=headers)
        write_cache("reddit_about", about)
        d = about.get("data", {})
        result["audience"].append({
            "date": now_iso()[:10],
            "followers": d.get("total_karma"),
            "method": "api",
        })
    except Exception as exc:
        result["errors"].append({"platform_id": "reddit", "scope": "about",
                                 "error": repr(exc), "at": now_iso()})

    return result
