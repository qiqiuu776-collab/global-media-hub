"""Shared helpers for platform collectors.

Every collector returns the same shape so the exporter never has to know
which platform a row came from.

Rules that are not negotiable:
  - A metric the platform did not expose is left absent, never 0.
  - Every row carries `method` ("api" | "manual" | "import") and
    `collected_at` (ISO8601).
  - A collector that fails returns an error entry. It never returns
    partial-looking data with no indication it failed.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def post_id(platform_id: str, external_id: str) -> str:
    raw = f"{platform_id}:{external_id}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:16]


def empty_result() -> dict:
    """The shape every collector returns.

    `comments` is part of the contract, not an optional extra. An earlier
    version left it out of some collectors and out of this helper, and the
    mismatch was invisible until a consumer assumed the key existed.
    """
    return {"posts": [], "metrics": [], "audience": [], "profile": [],
            "comments": [], "errors": []}


def http_get(url, headers=None, timeout=25, raw=False):
    """GET a URL. Returns parsed JSON, or raw bytes when raw=True.

    Raises urllib errors rather than swallowing them — a collector that
    cannot reach the API must report that fact rather than return zeros.
    """
    hdrs = {"User-Agent": UA, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
    if raw:
        return body
    return json.loads(body.decode("utf-8", errors="replace"))


def load_config() -> dict:
    """Read config/secrets.json if present. Absent config is not an error."""
    path = os.path.join(ROOT, "config", "secrets.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def cache_path(platform_id: str) -> str:
    cache_dir = os.path.join(ROOT, "hub", ".cache")
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, f"{platform_id}.json")


def write_cache(platform_id: str, payload) -> str:
    """Persist a raw collector payload.

    Keeping the raw response means a parsing bug can be fixed later without
    re-hitting the API, and the exact bytes that produced a number stay
    inspectable.
    """
    path = cache_path(platform_id)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return path


def load_published(platform_id: str | None = None) -> list:
    """Read the ledger of what was actually published.

    Most platforms can be enumerated by their own API, so a collector
    finds its posts on its own. Two cannot. LinkedIn's profile and
    activity pages refuse programmatic reads outright (HTTP 999), and X's
    public endpoints only answer for a post id you already hold. For those
    two, content/published.json is the list of what exists — and because
    every entry in it is a live public URL, it can be verified rather than
    trusted. A ledger entry that no longer resolves is reported as an
    error, not quietly skipped.
    """
    path = os.path.join(ROOT, "content", "published.json")
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    posts = data.get("posts") or []
    if platform_id:
        posts = [p for p in posts if p.get("platform") == platform_id]
    return posts


def topic_map() -> dict:
    """Map published URLs and slugs to research topics, from the source drafts.

    Without this, a post collected from an API has no topic and the
    behavioural analysis groups everything under "untagged", which makes the
    topic-performance panel useless. The source draft already declares the
    topic — this is how the two halves of the pipeline are joined.

    Returns a dict with two kinds of key: the canonical URL, and the slug
    taken from it. Both are stored, because a collector may hand back
    either form depending on the platform.
    """
    source_dir = os.path.join(ROOT, "content", "source")
    if not os.path.isdir(source_dir):
        return {}

    out = {}
    for fname in sorted(os.listdir(source_dir)):
        if not fname.endswith(".md"):
            continue
        path = os.path.join(source_dir, fname)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = fh.read()
        except OSError:
            continue

        meta = {}
        body = raw
        if raw.startswith("---"):
            end = raw.find("\n---", 3)
            if end != -1:
                for line in raw[3:end].splitlines():
                    if ":" in line and not line.strip().startswith("#"):
                        k, _, v = line.partition(":")
                        meta[k.strip()] = v.strip().strip('"').strip("'")
                body = raw[end + 4:]

        topic = meta.get("topic")
        if not topic:
            continue

        canonical = meta.get("canonical", "")
        if canonical:
            out[canonical.rstrip("/")] = topic
            slug = canonical.rstrip("/").split("/p/")[-1]
            if slug:
                out[slug] = topic
        slug = meta.get("slug")
        if slug:
            out[slug] = topic

    return out


def lookup_topic(url: str | None, slug: str | None = None,
                 external_id: str | None = None) -> str | None:
    """Find the research topic for a published post, if the source declares one."""
    m = topic_map()
    if not m:
        return None
    for candidate in (url, slug, external_id):
        if not candidate:
            continue
        key = candidate.rstrip("/")
        if key in m:
            return m[key]
        tail = key.split("/p/")[-1]
        if tail in m:
            return m[tail]
    return None
