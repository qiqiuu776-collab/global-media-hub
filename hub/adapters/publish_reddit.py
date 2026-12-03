"""Reddit publisher — official OAuth.

Posts a self-text submission. Two things this deliberately does not do:
  - it never votes, comments or messages. Those endpoints get accounts banned
    and the API terms discourage it.
  - it does not cross-post. One draft, one subreddit. r/college and
    r/artificial have different rules about self-promotion, and the right
    answer is usually to be a participant, not a distributor.

Reddit rate limits a script app to 100 requests per minute. We make two
requests and sleep between them.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from .common import load_config, now_iso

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


def _post(url: str, payload: dict, token: str) -> dict:
    data = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(
        url, data=data,
        headers={
            "Authorization": f"bearer {token}",
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode()
    return json.loads(raw) if raw else {}


def publish(text: str, body: str = "", subreddit: str = "college") -> dict:
    cfg = load_config().get("reddit") or {}
    required = ("client_id", "client_secret", "username", "password")
    missing = [k for k in required if not cfg.get(k)]
    if missing:
        raise RuntimeError(
            f"reddit: not configured — missing {', '.join(missing)}. "
            f"See docs/CREDENTIALS.md"
        )

    title = (text or "").strip()
    content = (body or "").strip()
    if not title:
        raise RuntimeError("reddit: a submission needs a title")

    sub = (subreddit or "college").strip()
    if sub.startswith("r/"):
        sub = sub[2:]
    if "/" in sub:
        raise RuntimeError(f"reddit: '{sub}' is not a single subreddit")

    token = _token(cfg)
    time.sleep(2)  # stay well inside the rate limit

    resp = _post(
        f"{API}/api/submit",
        {
            "sr": sub,
            "title": title,
            "kind": "self",
            "text": content,
            "api_type": "json",
            "resubmit": "true",
        },
        token,
    )

    errors = resp.get("json", {}).get("errors") or []
    if errors:
        raise RuntimeError(f"reddit rejected the post: {errors}")

    data = resp.get("json", {}).get("data", {})
    url = data.get("url")
    if not url:
        # Reddit sometimes returns an empty body for a successful post.
        url = f"https://www.reddit.com/r/{sub}/comments/{data.get('id', '')}/"

    return {
        "platform": "reddit",
        "status": "published",
        "subreddit": sub,
        "id": data.get("id"),
        "url": url,
        "published_at": now_iso(),
        "reminder": "check that the post title and framing follow the "
                    "subreddit's current rules — rules change, and "
                    "self-promotion is restricted in most of them",
    }
