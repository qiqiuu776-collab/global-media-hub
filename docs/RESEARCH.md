# Sources, figures, and verification status

Verification date: 2026-12-02. Every entry below was checked against the
original source during that session, not carried over from memory.

Status legend:
- **verified** — opened the source and read the figure
- **confirmed via mirror** — the primary host refused automated access, a
  syndicated copy carried the same text
- **unverified** — link resolves, contents not yet parsed

---

## 1. University of Alberta Students' Union

**Student AI Priorities Survey — Winter 2026** (published May 2026)

- Landing page: https://su.ualberta.ca/about-uasu/uasu-advocacy/advocacy/public-research/
- PDF: `Student_AI_Priorities_Survey_Winter_2026.pdf` (served from S3 with a
  signed URL; the plain path returns a 302 to a presigned link)

Figures used in "The Student AI Economy":

| Figure | Value |
|---|---|
| Main survey sample | n = 1,503 |
| Paid-access subsample | n = 1,416 |
| Share with paid AI access | 19% |
| Faculty mix | business / engineering / pharmacy ≈ 25–33%; several other faculties ≈ 10% |

**Boundary that must be preserved.** "Paid access" includes personal accounts
*and* family-shared accounts. It does **not** mean 19% of students paid with
their own money. Writing it that way is a factual error and the survey's own
framing makes the distinction visible.

Status: **verified** — landing page and PDF both reachable; figures read from
the PDF.

---

## 2. Warwick CAGE

**Who Pays for AI?** (2026-11-05) — working paper wp828.2026

- PDF: https://warwick.ac.uk/fac/soc/economics/research/centres/cage/manage/publications/wp828.2026.pdf
- 65 pages, PDF 1.7. Content is in compressed streams, so a plain text fetch
  cannot read it — parse locally.

Figures:

| Figure | Value |
|---|---|
| UK bank and card accounts covered | ≈ 14.2 million |
| Observation window | 2022 → August 2026 |
| Active paid AI subscriptions, June 2026 | 5.1% of UK adults ≈ 2.8 million people |
| Growth driver | subscriber count, not spend per subscriber |

**Boundaries that must be preserved.**
1. This is British *adults*, not students.
2. It tracks standalone consumer AI products. AI bundled inside Microsoft 365,
   Canva or Adobe is not counted.
3. It is a banking-transaction dataset — no survey self-reporting.

Status: **verified** (PDF downloads; cover-page metadata and body confirmed
via local parsing).

---

## 3. RevenueCat

**State of Subscription Apps 2026** (2026 report, mostly 2025 performance data)

- https://www.revenuecat.com/state-of-subscription-apps/

Retention figures (12-month retention):

| Subscription type | AI apps | Non-AI apps |
|---|---|---|
| Annual | 21.1% | 30.7% |
| Monthly | 6.1% | 9.5% |

Headline framing from the report: AI apps generate 41% more revenue per payer
while churning roughly 30% faster.

**Boundaries.** This is the whole app-subscription market, not students. It is
not the cancellation rate for ChatGPT, Claude or any specific product — it is
a median across thousands of apps.

Status: **verified** — both retention figures read directly from the report.

---

## 4. Maverick Maltin case

**Business Insider — "I left college to be an AI content creator for older
adults. Now I make six figures a month from brand deals"**

- https://www.businessinsider.com/college-dropout-ai-content-creator-strategy-2026-7
  — businessinsider.com blocks automated fetches.
- Mirror carrying the same text:
  https://finance.yahoo.com/technology/ai/articles/left-college-ai-content-creator-093101676.html

Facts:

| Fact | Value |
|---|---|
| Age | 19 |
| Left Arizona State University | May 2025, after his first year |
| Audience niche | practical AI tips for middle-aged Americans, ages 30–65 |
| First brand deal | $2,400 for two videos |
| Current revenue | ~six figures per month |
| Revenue source | 100% brand deals |
| Follower trajectory | 100k (Jan 2026) → 500k (Apr) → 1M on Instagram (Jul 2026) |

**Boundaries that must be preserved.**
1. He is **not** a student — he left. He cannot be described as a college
   student earning money with AI.
2. He does **not** monetise by mass-generating content. The brands buy his
   audience, his ability to explain AI plainly, his production skill, and the
   trust that comes with it.
3. One success is not a typical student income. It is a case study in how
   creator monetisation works, nothing more.

Status: **confirmed via mirror** — key sentences quoted verbatim from the
Yahoo Finance syndication of the Business Insider piece.

---

## 5. Platform API reality (checked 2026-12-02, re-checked 2026-12-03)

This table governs what the dashboard can honestly show.

| Platform | Read access | Write access | Verdict |
|---|---|---|---|
| **Substack** | `GET /api/v1/posts` and `/api/v1/publication` are public. Impressions, open rate and CTR need the author's `substack.sid` session cookie. | Email-to-post; unofficial endpoints exist | **partial** — cookies can be pasted in |
| **X** | The official API is pay-per-use (about $0.001 per read of a post you own; the legacy Basic and Pro tiers are deprecated). But the public embed endpoint every website uses still answers: `cdn.syndication.twimg.com/tweet-result?id=<id>&token=a` returns `favorite_count`, `conversation_count`, `created_at` and `text` with no credential. | Paid API (about $0.015 per post, $0.20 with a link) | **public read** for likes and replies; paid for the rest |
| **Threads** | `threads_basic` + `threads_manage_insights`. Reading your own account needs **no app review**. `followers_demographics` (country / city / age band / gender) needs ≥100 followers and returns one dimension per request. | Official two-step publishing API | **full** — the best case here |
| **Reddit** | Official OAuth for script apps. Own submissions, score, comment count, upvote ratio, subreddit metadata. Impressions are advertiser-only. | Official API | **full** for everything except impressions |
| **LinkedIn** | `w_member_social` (publishing) is open self-serve. `r_member_social` (reading own posts) has been **closed to new applications**. Member analytics (`r_member_postAnalytics`) sits behind Community Management, which needs a registered company, verified business email and a Page-admin vouch. **But a published Pulse article is a web page**, and it embeds schema.org metadata with the article's own comment count, like count and the author's follower count. | Official API | **public read** for Pulse articles; **manual** for feed posts |
| **Zhihu** | `developer.zhihu.com`, launched May 2026. `user/contents` returns the account's own work; search and hot-list endpoints available. Creator reading metrics are not exposed. | Not exposed | **manual for metrics** |

### The two credential-free read paths (verified 2026-12-03)

Both were found by asking a narrower question than "does this platform have
an API": *what does the platform publish about my own post anyway?*

**LinkedIn Pulse — schema.org metadata.** A Pulse article page returns
HTTP 200 (unlike profile and activity pages, which return HTTP 999) and
embeds:

```html
<script type="application/ld+json">
{"@type": "Article",
 "name": "…the article title…",
 "commentCount": 0,
 "interactionStatistic": [
   {"@type": "InteractionCounter",
    "interactionType": "http://schema.org/LikeAction",
    "userInteractionCount": 0},
   {"@type": "InteractionCounter",
    "interactionType": "http://schema.org/CommentAction",
    "userInteractionCount": 0}],
 "datePublished": "2026-12-02T06:36:31.000+00:00",
 "author": {"@type": "Person",
   "interactionStatistic": {"@type": "InteractionCounter",
     "interactionType": "https://schema.org/FollowAction",
     "name": "Followers", "userInteractionCount": 0}}}
</script>
```

Verified against a third-party article (116 comments, 1133 likes, 5302
followers) so the counters are known to carry real values rather than
reading zero. Two caveats are handled in the collector:

- A follower count of `0` is not stored. The page renders 0 where it has
  none or will not disclose one, and the two cannot be told apart from the
  page alone — so it is left unset rather than published as a number.
- Impressions, members reached, link clicks and follower demographics are
  absent from that metadata and stay manual or unavailable.

**X — the syndication endpoint.** `https://cdn.syndication.twimg.com/tweet-result?id=<id>&token=a`
answers without a credential:

```json
{"favorite_count": 0, "conversation_count": 0,
 "created_at": "2026-12-02T06:43:39.000Z", "lang": "en",
 "id_str": "2128017233020645645", "text": "…",
 "user": {"id_str": "…", "name": "…", "screen_name": "…"}}
```

Verified against a post with 325,656 likes, so the counters are known to be
real. Retweets, quotes, bookmarks, impressions and link clicks are not in
that response and stay pending — a task with a price on it, not a wall.

### What still needs a credential

- **Reddit** — every public endpoint returns HTTP 403 to an unauthenticated
  client, including `www.reddit.com/user/*/submitted.json`, `api.reddit.com`
  and `old.reddit.com`. OAuth is the only way in.
- **Substack** — `GET /api/v1/publication` returns 403 "Not authorized", and
  `GET /api/v1/post/<id>/comments` returns 200 with an empty list even for a
  post that has comments. Both need the session cookie.
- **LinkedIn feed posts** — impressions, members reached, shares and clicks
  are in the app only.
- **X follower count** — X stopped exposing follower counts through the
  self-serve API tiers in April 2026, and the public profile page renders
  them in the browser rather than in its HTML, so this one is read by hand.

### Consequences for the pipeline

- Genuinely automated: **Threads, Reddit, Substack (public tier), X, and
  LinkedIn Pulse articles**.
- Manual snapshot entry: **LinkedIn feed posts, Zhihu, X follower count**.
- Every row in the database carries `method`, and the dashboard renders an
  `api` / `manual` badge per row. A manual figure is never presented as
  machine-pulled, and a missing figure is never rendered as zero.
- `method = "api"` means the number was pulled by the pipeline without a
  human in the loop. It does **not** mean the platform's official API was
  used — the coverage table's access level says which.

### Sources for the API findings

- Threads Insights API — https://developers.facebook.com/docs/threads/insights/
- Threads API guide 2026 — https://www.postzen.dev/blog/threads-api
- LinkedIn member post statistics — https://learn.microsoft.com/en-us/linkedin/marketing/community-management/members/post-statistics
- LinkedIn API overview 2026 — https://www.breakreach.com/developers/linkedin-api
- Substack unofficial API reference — https://github.com/AnthonyDavidAdams/substack-api-reference
- Zhihu developer platform — https://developer.zhihu.com/
- X API pricing and pay-per-use model — https://docs.x.com/x-api/getting-started/pricing
- schema.org `interactionStatistic` — https://schema.org/InteractionCounter

---

## 6. The measurement framework (added 2026-12-02)

`hub/adapters/blueprint.py` encodes the table above as a per-platform
framework rather than leaving it as prose in a document. Each platform
declares:

- the role it plays in the operation
- the audience dimensions it can report, with the platform's own name for
  each one (`Visitor` vs `Member` vs `Follower` vs `粉丝`)
- where each value would come from
- the caveat that belongs next to the number
- the platform's own metric vocabulary
- the hard constraint on what can be read at all

Three states, kept deliberately distinct:

| State | Meaning | Example |
|---|---|---|
| `filled` | we have a real value | Substack reaction count |
| `pending` | the platform will report it; we have not filled it in | LinkedIn link clicks |
| `unavailable` | the platform will never give it to a personal account | Substack subscriber geography |

`unavailable` is not `pending`. One is a wall; the other is a task. The
dashboard renders them differently, and the e2e test asserts the difference
holds.

### The dimensions each platform can never give us

| Platform | Dimension | Why |
|---|---|---|
| Substack | Subscriber geography | country-level subscriber location is not in the native dashboard. Inferring it from email domains would be a guess, and a guess in this panel would look like data. |
| LinkedIn | Follower demographics | job function, seniority, industry and company size are organisation-level features |
| X | Follower demographics | X publishes no follower breakdown at all — not to individuals, not to advertisers. There is nothing to wait for. |
| Threads | Reach / impressions | Threads has no reach, no impressions and no saves at all |
| Reddit | Impressions | Reddit sells impressions as an advertising product |

### Database vocabulary

The database stores one metric vocabulary for every platform, while each
platform names its own metrics differently. `DB_KEYS` in `blueprint.py` maps
between them — the dashboard shows the platform's words, the join uses the
database's.

| Platform term | Database column |
|---|---|
| Substack `reaction_count` | `post_metrics.likes` |
| Threads `replies` | `post_metrics.comments` |
| Reddit `num_comments` | `post_metrics.comments` |
| Zhihu `赞同` | `post_metrics.likes` |
| Threads `Followers` | `audience_daily.followers` |
| Substack `Total subscribers` | `audience_daily.subscribers` |
| Threads `Follower country` | `reader_profile` dimension `country` |

Percentages are stored on two different scales, and the blueprint says which
is which: `open_rate` and `click_rate` are 0–100; `upvote_ratio` is 0–1.

