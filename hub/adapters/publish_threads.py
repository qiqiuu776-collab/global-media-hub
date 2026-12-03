"""Threads publisher — official Meta publishing API.

Two-step flow, exactly as Meta documents it:
  1. POST /{user_id}/threads          -> creates a container, returns media id
  2. wait, then POST /{user_id}/threads_publish -> publishes that container

Meta asks you to wait roughly 30 seconds between the two calls, or to poll
the container status. We poll, which is faster and does not depend on a
fixed sleep.

Scopes needed: threads_basic, threads_content_publish.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from .common import load_config, now_iso

API = "https://graph.threads.net/v1.0"
TOKEN_URL = "https://graph.threads.net/oauth/access_token"


def _token(cfg: dict) -> str:
    if cfg.get("refresh_token") and cfg.get("app_id") and cfg.get("app_secret"):
        data = urllib.parse.urlencode({
            "grant_type": "th_refresh_token",
            "client_secret": cfg["app_secret"],
            "refresh_token": cfg["refresh_token"],
        }).encode()
        req = urllib.request.Request(TOKEN_URL, data=data)
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode())["access_token"]
        except Exception:
            pass
    if cfg.get("access_token"):
        return cfg["access_token"]
    raise RuntimeError("threads: no usable token")


def _post(url: str, payload: dict, headers: dict) -> dict:
    data = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode() or "{}")


def _get(url: str, headers: dict) -> dict:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode() or "{}")


def publish(text: str, body: str = "", subreddit: str = "") -> dict:
    cfg = load_config().get("threads") or {}
    if not cfg:
        raise RuntimeError("threads: not configured — see docs/CREDENTIALS.md")

    token = _token(cfg)
    headers = {"Authorization": f"Bearer {token}"}

    # Who am I?
    me = _get(f"{API}/me?fields=id,username", headers)
    user_id = me.get("id")
    if not user_id:
        raise RuntimeError(f"threads: could not resolve account id ({me})")

    content = (text or body or "").strip()
    if not content:
        raise RuntimeError("threads: nothing to publish")

    # Meta counts text posts in UTF-8 bytes against the 500 character cap.
    if len(content.encode("utf-8")) > 500:
        raise RuntimeError(
            f"threads: post is {len(content.encode('utf-8'))} bytes, limit is 500. "
            f"Shorten it — emoji cost more than one byte each."
        )

    # Step 1: create the container.
    container = _post(
        f"{API}/{user_id}/threads",
        {"media_type": "TEXT", "text": content, "access_token": token},
        {"Content-Type": "application/x-www-form-urlencoded"},
    )
    media_id = container.get("id")
    if not media_id:
        raise RuntimeError(f"threads: container creation failed ({container})")

    # Step 2: poll until the container is ready, then publish.
    ready = False
    for _ in range(20):
        time.sleep(3)
        status = _get(f"{API}/{media_id}?fields=status_code", headers)
        code = status.get("status_code")
        if code == "FINISHED":
            ready = True
            break
        if code == "ERROR" or code == "EXPIRED":
            raise RuntimeError(f"threads: container failed ({status})")

    if not ready:
        raise RuntimeError("threads: container did not become ready in time")

    published = _post(
        f"{API}/{user_id}/threads_publish",
        {"creation_id": media_id, "access_token": token},
        {"Content-Type": "application/x-www-form-urlencoded"},
    )

    return {
        "platform": "threads",
        "status": "published",
        "media_id": media_id,
        "permalink": published.get("permalink"),
        "published_at": now_iso(),
    }
