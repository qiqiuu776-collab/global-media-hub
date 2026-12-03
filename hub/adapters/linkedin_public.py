"""LinkedIn collector — the public half.

LinkedIn's official read permission is shut. `r_member_social` no longer
admits new applications, and member-level analytics sit behind a Community
Management review that wants a registered company and a Page administrator
to vouch for you. The project was built around that fact: LinkedIn was the
one platform where publishing is automated and reading back is not.

That is still true of *feed posts*. It stopped being true of *Pulse
articles*, because a Pulse article is a web page, and a web page carries
schema.org metadata that LinkedIn itself renders into it:

    <script type="application/ld+json">
      { "@type": "Article",
        "commentCount": 0,
        "interactionStatistic": [
          { "@type": "InteractionCounter",
            "interactionType": ".../LikeAction",
            "userInteractionCount": 0 },
          { "@type": "InteractionCounter",
            "interactionType": ".../CommentAction",
            "userInteractionCount": 0 } ] }
    </script>

and the author node carries a FollowAction counter. No credential, no
application, no review. Verified 2026-12-03 against a third-party article
(116 comments, 1133 likes, 5302 followers) to confirm the counters carry
real values and are not decorative zeroes.

So LinkedIn splits three ways, and the blueprint says so:

  - Pulse article engagement   → read automatically from public metadata
  - feed post impressions,     → typed in by hand from the app
    members reached, clicks
  - follower demographics      → a wall; a personal account never gets them

Which is why the platform's access level is "public read" and not "manual
only" — the manual-only label would have been wrong the moment the first
Pulse article was published, and the whole point of this framework is that
a label is a claim about a platform's behaviour, not about our setup.
"""

from __future__ import annotations

import json
import re

from .common import empty_result, http_get, load_published, now_iso, write_cache

LD_JSON = re.compile(
    r"""<script[^>]*type=["']application/ld\+json["'][^>]*>(.*?)</script>""",
    re.S | re.I,
)


def _articles(html: str) -> list:
    """Every schema.org Article object embedded in the page."""
    out = []
    for m in LD_JSON.finditer(html):
        try:
            data = json.loads(m.group(1).strip())
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Article":
            out.append(data)
    return out


def _counter(article: dict, interaction: str) -> int | None:
    """The userInteractionCount for one interaction type.

    Returns None when the type is absent, so an absent counter stays
    absent rather than becoming a zero.
    """
    stats = article.get("interactionStatistic") or []
    if isinstance(stats, dict):
        stats = [stats]
    for s in stats:
        if not isinstance(s, dict):
            continue
        itype = (s.get("interactionType") or "").rsplit("/", 1)[-1]
        if itype == interaction:
            value = s.get("userInteractionCount")
            return value if isinstance(value, int) else None
    return None


def _followers(article: dict) -> int | None:
    """The author's follower count, as the article page reports it.

    A zero here is not a measurement. The page renders 0 for the author
    when the account has no disclosed follower count, and this account's
    own Pulse article renders 0 while a third-party article renders a
    real number. "Genuinely zero followers" and "not disclosed" cannot be
    told apart from the page alone, so a zero is left unset rather than
    published as a number. That is the difference between a wall and a
    measurement, applied to a field that can be either.
    """
    author = article.get("author") or {}
    stat = author.get("interactionStatistic") or {}
    if isinstance(stat, list):
        stat = stat[0] if stat else {}
    if not isinstance(stat, dict):
        return None
    value = stat.get("userInteractionCount")
    if isinstance(value, int) and value > 0:
        return value
    return None


def collect():
    result = empty_result()

    entries = load_published("linkedin")
    if not entries:
        result["errors"].append({
            "platform_id": "linkedin", "scope": "ledger",
            "error": "no published LinkedIn entries in content/published.json",
            "at": now_iso()})
        return result

    cached = []
    for entry in entries:
        url = entry.get("url")
        if not url:
            continue

        try:
            html = http_get(url, headers={"Accept": "text/html"},
                            raw=True).decode("utf-8", errors="replace")
        except Exception as exc:
            result["errors"].append({
                "platform_id": "linkedin", "scope": url,
                "error": repr(exc), "at": now_iso()})
            continue

        articles = _articles(html)
        if not articles:
            result["errors"].append({
                "platform_id": "linkedin", "scope": url,
                "error": "no schema.org Article metadata on the page — the "
                         "article may have been unpublished, or the page "
                         "shape has changed",
                "at": now_iso()})
            continue

        article = articles[0]
        cached.append(article)

        external_id = entry.get("external_id") or url.rstrip("/").split("/pulse/")[-1]

        result["posts"].append({
            "platform_id": "linkedin",
            "external_id": external_id,
            "url": url,
            # The live title wins over the ledger's copy: the ledger can
            # go stale, the page cannot.
            "title": article.get("name") or entry.get("title"),
            "format": entry.get("format") or "longform",
            "language": entry.get("language") or "en",
            "topic": entry.get("topic"),
            "published_at": (article.get("datePublished")
                             or entry.get("published_at")),
            "method": "api",
            "notes": entry.get("notes"),
        })

        comments = article.get("commentCount")
        if not isinstance(comments, int):
            comments = _counter(article, "CommentAction")

        result["metrics"].append({
            "external_id": external_id,
            "collected_at": now_iso(),
            "method": "api",
            "likes": _counter(article, "LikeAction"),
            "comments": comments,
        })

        followers = _followers(article)
        if followers is not None:
            result["audience"].append({
                "date": now_iso()[:10],
                "followers": followers,
                "method": "api",
            })

    if cached:
        write_cache("linkedin_pulse", cached)

    return result
