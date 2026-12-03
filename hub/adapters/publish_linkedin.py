"""LinkedIn publisher — official Posts API, w_member_social.

This is the one platform where the write permission is open self-serve while
the read permission is not. We can publish to a personal profile
automatically; we cannot read a feed post's result back through the API.
That asymmetry is a property of LinkedIn's access model, not a limitation of
this code, and it is why feed-post metrics stay manual. A published Pulse
article is the exception: it is a web page, and its own metadata is public —
see `linkedin_public.py`.

Auth: OAuth 2.0 authorization code with PKCE (LinkedIn's current docs do
not advertise PKCE for confidential web apps, so we do not send a
challenge). The user completes the consent step in a browser and pastes the
authorization code; we exchange it for a token and store it.

Setup:
    python hub/adapters/publish_linkedin.py --authorize
    python hub/adapters/publish_linkedin.py --publish "text here"
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import urllib.parse
import urllib.request
import webbrowser

from .common import ROOT, load_config, now_iso

AUTHORIZE_URL = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
POSTS_URL = "https://api.linkedin.com/rest/posts"
SCOPES = "openid profile w_member_social"
REDIRECT = "http://localhost:8080/callback"
STATE_FILE = os.path.join(ROOT, "config", ".linkedin_state.json")


def _cfg() -> dict:
    return load_config().get("linkedin") or {}


def _post_form(url: str, data: dict, headers: dict | None = None) -> dict:
    hdrs = {"Content-Type": "application/x-www-form-urlencoded"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers=hdrs)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode()
    return json.loads(raw) if raw else {}


def _get_json(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "LinkedIn-Version": "202601",
        "X-Restli-Protocol-Version": "2.0.0",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode()
    return json.loads(raw) if raw else {}


def _pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b"=").decode()
    return verifier, challenge


def authorize() -> dict:
    """Open the browser for consent, then exchange the code the user pastes."""
    cfg = _cfg()
    if not cfg.get("client_id") or not cfg.get("client_secret"):
        raise RuntimeError("linkedin: client_id and client_secret are required")

    verifier, challenge = _pkce_pair()
    state = secrets.token_urlsafe(16)
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as fh:
        json.dump({"state": state, "verifier": verifier}, fh)

    url = (
        f"{AUTHORIZE_URL}?response_type=code"
        f"&client_id={cfg['client_id']}"
        f"&redirect_uri={urllib.parse.quote(REDIRECT, safe='')}"
        f"&scope={urllib.parse.quote(SCOPES)}"
        f"&state={state}"
        f"&code_challenge={challenge}&code_challenge_method=S256"
    )
    print("Open this URL in a browser and approve:\n")
    print(url)
    print("\nIt will redirect to a page that does not load. Copy the 'code' "
          "parameter from the address bar and paste it below.")
    try:
        webbrowser.open(url)
    except Exception:
        pass

    code = input("\nauthorization code: ").strip()
    if not code:
        raise RuntimeError("linkedin: no authorization code given")

    with open(STATE_FILE, encoding="utf-8") as fh:
        saved = json.load(fh)

    data = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "redirect_uri": REDIRECT,
        "code_verifier": saved["verifier"],
    }
    resp = _post_form(TOKEN_URL, data)
    if "access_token" not in resp:
        raise RuntimeError(f"linkedin: token exchange failed ({resp})")

    cfg["access_token"] = resp["access_token"]
    if resp.get("refresh_token"):
        cfg["refresh_token"] = resp["refresh_token"]
    if resp.get("expires_in"):
        cfg["expires_at"] = now_iso()

    _save(cfg)
    me = _get_json(USERINFO_URL, cfg["access_token"])
    return {
        "status": "authorized",
        "name": me.get("name"),
        "sub": me.get("sub"),
        "expires_in": resp.get("expires_in"),
    }


def _save(cfg: dict) -> None:
    path = os.path.join(ROOT, "config", "secrets.json")
    full = load_config()
    full["linkedin"] = cfg
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(full, fh, ensure_ascii=False, indent=2)


def _token() -> str:
    cfg = _cfg()
    if cfg.get("access_token"):
        return cfg["access_token"]
    raise RuntimeError(
        "linkedin: not authorized. Run "
        "`python hub/adapters/publish_linkedin.py --authorize` first"
    )


def publish(text: str, body: str = "", subreddit: str = "") -> dict:
    cfg = _cfg()
    token = _token()
    content = (body or text or "").strip()
    if not content:
        raise RuntimeError("linkedin: nothing to publish")

    # LinkedIn posts start with 210 characters visible, then "…see more".
    # Put the claim in the first line rather than burying it.
    me = _get_json(USERINFO_URL, token)
    author = f"urn:li:person:{me['sub']}"
    author_name = me.get("name") or ""
    payload = {
        "author": author,
        "lifecycleState": "PUBLISHED",
        "visibility": "PUBLIC",
        "commentary": content,
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
    }
    resp = _post_form(
        POSTS_URL, payload,
        {
            "Authorization": f"Bearer {token}",
            "LinkedIn-Version": "202601",
            "X-Restli-Protocol-Version": "2.0.0",
        },
    )
    # The new Post API takes JSON, not form encoding. If the form attempt
    # fails we retry with a JSON body, which is what the 2026 endpoint wants.
    if not resp or resp.get("message"):
        req = urllib.request.Request(
            POSTS_URL,
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": f"Bearer {token}",
                "LinkedIn-Version": "202601",
                "X-Restli-Protocol-Version": "2.0.0",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp_obj:
            raw = resp_obj.read().decode()
        resp = json.loads(raw) if raw else {}

    urn = resp.get("id") or resp.get("x-restli-id")
    return {
        "platform": "linkedin",
        "status": "published",
        "author": author,
        "author_name": author_name,
        "urn": urn,
        "published_at": now_iso(),
        "note": "feed-post metrics are not available through the API — read "
                "them in the LinkedIn app and record them in a manual "
                "snapshot. A Pulse article's own counts are public.",
    }


if __name__ == "__main__":
    import sys
    if "--authorize" in sys.argv:
        print(json.dumps(authorize(), indent=2))
    else:
        text = " ".join(a for a in sys.argv[1:] if not a.startswith("--"))
        print(json.dumps(publish(text), indent=2))
