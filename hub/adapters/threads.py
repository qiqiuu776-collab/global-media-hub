"""Threads collector (Meta official API).

Threads is the friendliest platform here: reading your own account's posts
and insights needs only `threads_basic` + `threads_manage_insights`, and
does NOT require app review. It is therefore the only source of genuine
demographic data in this pipeline — `follower_demographics` returns country,
city, age band or gender, one dimension per request, and only once the
account passes 100 followers.

Token handling: access tokens are short-lived. Refresh tokens are stored in
config/secrets.json and exchanged at run time, so the pipeline does not
depend on a token being copied by hand on every run.

Endpoints:
  GET /v1.0/me
  GET /v1.0/me/threads
  GET /v1.0/{media_id}/insights          -> views likes replies reposts quotes
  GET /v1.0/me/threads_insights           -> account level, incl. clicks
  GET /v1.0/me/followers_demographics     -> needs >= 100 followers

Config:
  {
    "threads": {
      "app_id": "...",
      "app_secret": "...",
      "access_token": "...",         // optional, used if refresh fails
      "refresh_token": "..."
    }
  }
"""

from __future__ import annotations

import urllib.parse
import urllib.request

from .common import empty_result, http_get, load_config, now_iso, post_id, write_cache

API = "https://graph.threads.net/v1.0"
TOKEN_URL = "https://graph.threads.net/oauth/access_token"


def _refresh_token(cfg: dict) -> str:
    """Exchange a refresh token for a fresh access token.

    Falls back to a stored access token if the refresh fails, so a
    temporarily broken refresh does not wipe out a working session.
    """
    if cfg.get("refresh_token") and cfg.get("app_id") and cfg.get("app_secret"):
        data = urllib.parse.urlencode({
            "grant_type": "th_refresh_token",
            "client_secret": cfg["app_secret"],
            "refresh_token": cfg["refresh_token"],
        }).encode()
        req = urllib.request.Request(TOKEN_URL, data=data)
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                import json
                return json.loads(resp.read().decode())["access_token"]
        except Exception:
            pass
    if cfg.get("access_token"):
        return cfg["access_token"]
    raise RuntimeError("threads: no usable token (need refresh_token or access_token)")


def collect():
    cfg = load_config().get("threads") or {}
    result = empty_result()

    try:
        token = _refresh_token(cfg)
    except Exception as exc:
        result["errors"].append({"platform_id": "threads", "scope": "auth",
                                 "error": repr(exc), "at": now_iso()})
        return result

    headers = {"Authorization": f"Bearer {token}"}

    # --- my posts ---------------------------------------------------------
    try:
        listing = http_get(
            f"{API}/me/threads?fields=id,caption,permalink,timestamp,media_type&limit=100",
            headers=headers,
        )
        write_cache("threads_posts", listing)
        for p in listing.get("data", []):
            pid = post_id("threads", p.get("id"))
            result["posts"].append({
                "id": pid,
                "platform_id": "threads",
                "external_id": p.get("id"),
                "url": p.get("permalink"),
                "title": (p.get("caption") or "(untitled)")[:120],
                "format": "short",
                "language": "zh-Hans",
                "published_at": p.get("timestamp"),
                "method": "api",
            })
    except Exception as exc:
        result["errors"].append({"platform_id": "threads", "scope": "posts",
                                 "error": repr(exc), "at": now_iso()})

    # --- per-post insights ------------------------------------------------
    fields = "views,likes,replies,reposts,quotes,shares"
    for post in list(result["posts"]):
        try:
            ins = http_get(
                f"{API}/{post['external_id']}/insights?metric={fields}",
                headers=headers,
            )
            write_cache(f"threads_insight_{post['external_id']}", ins)
            vals = {}
            for row in ins.get("data", []):
                for m in row.get("values", []):
                    vals[m.get("name")] = m.get("value")
            result["metrics"].append({
                "post_id": post["id"],
                "collected_at": now_iso(),
                "method": "api",
                "views": vals.get("views"),
                "likes": vals.get("likes"),
                "comments": vals.get("replies"),
                "replies": vals.get("replies"),
                "reposts": vals.get("reposts"),
                "quotes": vals.get("quotes"),
                "shares": vals.get("shares"),
            })
        except Exception as exc:
            result["errors"].append({"platform_id": "threads",
                                     "scope": f"insights:{post['external_id']}",
                                     "error": repr(exc), "at": now_iso()})

    # --- account level ----------------------------------------------------
    try:
        acct = http_get(
            f"{API}/me/threads_insights?metric=views,likes,replies,reposts,quotes,clicks,followers_count",
            headers=headers,
        )
        write_cache("threads_account", acct)
        vals = {}
        for row in acct.get("data", []):
            for m in row.get("values", []):
                vals[m.get("name")] = m.get("value")
        result["audience"].append({
            "date": now_iso()[:10],
            "followers": vals.get("followers_count"),
            "method": "api",
        })
        if vals.get("clicks") is not None:
            result["account_clicks"] = vals["clicks"]
    except Exception as exc:
        result["errors"].append({"platform_id": "threads", "scope": "account",
                                 "error": repr(exc), "at": now_iso()})

    # --- follower demographics (only when the account qualifies) ---------
    try:
        demo = http_get(
            f"{API}/me/followers_demographics?metric=country,age_band,gender",
            headers=headers,
        )
        write_cache("threads_demographics", demo)
        for row in demo.get("data", []):
            for m in row.get("values", []):
                result["profile"].append({
                    "dimension": m.get("name"),
                    "segment": str(m.get("value")),
                    "value_pct": m.get("percentage"),
                    "method": "api",
                    "source": "followers_demographics",
                    "sample_note": "share of followers, platform-reported",
                })
    except Exception as exc:
        result["errors"].append({"platform_id": "threads", "scope": "demographics",
                                 "error": repr(exc), "at": now_iso()})
        result.setdefault("unavailable", []).append(
            "follower_demographics needs >= 100 followers, or the token lacks "
            "threads_manage_insights"
        )

    return result
