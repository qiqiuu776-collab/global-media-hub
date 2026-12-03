"""Platform blueprint — what each platform can measure, in its own words.

Why this exists: an empty dashboard is not obviously an unfinished project.
It looks like a broken one. Enterprise analytics products solve this by
shipping a *framework* — for every connected account, the dimensions that
account can report, the metric vocabulary that platform actually uses, and
the current value of each. The framework is useful before any data arrives;
the numbers fill in behind it.

So this module defines, per platform:
  - the role it plays in the operation
  - the audience dimensions it exposes, with our current value and where
    that value would come from
  - the platform's own metric vocabulary, so the dashboard speaks each
    platform's language instead of inventing one
  - the traffic and attribution sources it reports
  - the hard constraint on what can be read at all

Every figure here about a platform's capabilities was checked against
documentation on 2026-12-02. Every *value* comes from the database, and a
dimension with no value yet says so rather than showing zero.

An important distinction this file keeps straight: a dimension the platform
does not expose is not the same as a dimension we have not filled in yet.
The first is a permanent limitation; the second is a pending task. They are
rendered differently on purpose.
"""

from __future__ import annotations

# Each dimension carries:
#   key        — identifier used in the database
#   db_key     — the column the value actually lives in, when it differs
#   label      — the platform's own term for it, where it has one
#   source     — where the value comes from
#   note       — the caveat that belongs next to the number
#   permanent  — True when the platform will never expose this to us
#
# `key` is the platform-facing name; `db_key` is where the number is stored.
# They differ because the database uses one metric vocabulary for every
# platform, while each platform names its own metrics differently. The
# dashboard shows the platform's words; the join uses the database's.

BLUEPRINT = [
    {
        "id": "substack",
        "name": "Substack",
        "role": "Long-form English analysis and the writing archive",
        "access": "partial_api",
        "access_label": "Partial API",
        "home": "https://yuelyndraliu.substack.com",
        "summary": (
            "The canonical version of every piece. The post list and public "
            "engagement are open endpoints; subscriber count, impressions and "
            "open rate sit behind a session cookie."
        ),
        "dimensions": [
            {"key": "subscribers", "label": "Total subscribers (free + paid)",
             "source": "Stats → Home → subscriber card",
             "note": "needs a session cookie; the public endpoint refuses",
             "permanent": False},
            {"key": "paid_subscribers", "label": "Paid subscribers",
             "source": "Stats → Home",
             "note": "only meaningful on a paid publication",
             "permanent": False},
            {"key": "net_growth_30d", "label": "Net growth, 30 days",
             "source": "Stats → Home → subscriber card",
             "note": "new subs minus unsubscribes",
             "permanent": False},
            {"key": "open_rate", "label": "Open rate",
             "source": "Stats → Posts → email table",
             "note": "Apple Mail Privacy Protection pre-loads images, so many "
                     "opens are Apple servers rather than readers. Treat as a "
                     "trend, not a measurement.",
             "permanent": False},
            {"key": "delivery_rate", "label": "Delivery rate",
             "source": "Stats → Posts → email table",
             "note": "reported separately from open rate",
             "permanent": False},
            {"key": "impressions", "label": "Impressions",
             "source": "Stats → Posts",
             "note": "needs a session cookie",
             "permanent": False},
            {"key": "paid_views", "label": "Paid views",
             "source": "Stats → Posts",
             "note": "paywall views; zero on a free publication",
             "permanent": False},
            {"key": "reaction_count", "label": "Likes / reactions",
             "source": "public API", "note": "", "permanent": False},
            {"key": "comment_count", "label": "Comments",
             "source": "public API", "note": "the only reader-language signal "
             "Substack exposes, and only with a cookie",
             "permanent": False},
            {"key": "restack_count", "label": "Restacks",
             "source": "public API", "note": "", "permanent": False},
            {"key": "traffic_sources", "label": "Traffic sources",
             "source": "Stats → Traffic",
             "note": "search, social, network, direct — the attribution layer "
                     "that says which platform a reader actually came from",
             "permanent": False},
            {"key": "subscriber_geography", "label": "Subscriber geography",
             "source": "not exposed by Substack",
             "note": "country-level subscriber location is not in the native "
                     "dashboard. Inferring it from email domains is a guess, "
                     "and a guess would look like data in this panel.",
             "permanent": True},
        ],
        "metrics_vocabulary": {
            "Visitors": "unique people on any page",
            "Views": "repeat views included",
            "Engagement rate": "each engaging subscriber counted once",
            "Restacks": "shares to other Substack publications",
            "Free subs / Paid subs": "conversion attributed to that email",
        },
        "constraint": (
            "No public write API. The official developer API exposes only "
            "public creator profile data, and the official MCP server is "
            "read-only and limited to Bestseller administrators. Publishing "
            "requires either a session cookie against undocumented internal "
            "endpoints — which carries account-takeover risk — or a human "
            "pasting the draft. This project does the latter."
        ),
        "vocab_note": (
            "A further consequence: 60–80% of a post's reach is invisible if "
            "it is cross-posted to LinkedIn or X, because those platforms do "
            "not report back to Substack."
        ),
    },
    {
        "id": "linkedin",
        "name": "LinkedIn",
        "role": "Professional distribution to international business readers",
        "access": "public_read",
        "access_label": "Public read",
        "home": "https://www.linkedin.com",
        "summary": (
            "The platform where the official write permission is open and "
            "the official read permission is not. But a Pulse article is a "
            "web page, and the page carries schema.org metadata with the "
            "article's own comment and like counts. Those are read "
            "automatically. Feed-post analytics still come from the app, "
            "by hand."
        ),
        "dimensions": [
            {"key": "impressions", "label": "Impressions",
             "source": "post analytics (app)",
             "note": "feed posts only; a Pulse article exposes no "
                     "impressions publicly — transcribed manually",
             "permanent": False},
            {"key": "members_reached", "label": "Members reached",
             "source": "post analytics",
             "note": "distinct members, not impressions",
             "permanent": False},
            {"key": "reaction_count", "label": "Reactions",
             "source": "public metadata on the Pulse article",
             "note": "the article's own LikeAction counter; a feed post "
                     "still needs the app",
             "permanent": False},
            {"key": "comment_count", "label": "Comments",
             "source": "public metadata on the Pulse article",
             "note": "the article's commentCount; a feed post still needs "
                     "the app",
             "permanent": False},
            {"key": "share_count", "label": "Shares / reposts",
             "source": "post analytics", "note": "", "permanent": False},
            {"key": "click_count", "label": "Link clicks",
             "source": "post analytics",
             "note": "the clearest signal of whether the argument was useful "
                     "enough to act on",
             "permanent": False},
            {"key": "follower_count", "label": "Followers",
             "source": "public metadata on the Pulse article",
             "note": "the page reports the author's follower count, but "
                     "renders 0 where it has none or will not disclose "
                     "one, and the two cannot be told apart — so a zero "
                     "is not stored as a measurement",
             "permanent": False},
            {"key": "follower_demographics", "label": "Follower demographics",
             "source": "not exposed to a personal account",
             "note": "job function, seniority, industry and company size are "
                     "organization-level features. A personal account cannot "
                     "read them.",
             "permanent": True},
        ],
        "metrics_vocabulary": {
            "Impressions": "times the post was rendered",
            "Members reached": "distinct members who saw it",
            "Engagement rate": "engagements over impressions",
            "Follower type": "how a viewer relates to the poster",
        },
        "constraint": (
            "LinkedIn closed `r_member_social` — the permission to read your "
            "own posts — to new applications in 2025. Member-level analytics "
            "(`r_member_postAnalytics`) sits behind the Community Management "
            "API, which requires a registered company, a verified business "
            "email and a Page administrator vouching for the application. "
            "Publishing under `w_member_social` remains open self-serve. The "
            "public schema.org metadata on a published Pulse article is the "
            "one read path that survives all of that, and it covers the "
            "article's own engagement and nothing else."
        ),
        "vocab_note": (
            "This asymmetry is the clearest example in the project of why the "
            "method column in the database exists: the platform knows the "
            "answer and will not hand it over. It is also why the platform's "
            "access label is split — a Pulse article is measured, a feed post "
            "is transcribed, and the label says which."
        ),
    },
    {
        "id": "x",
        "name": "X",
        "role": "Short-form English cross-post — the argument in one breath",
        "access": "public_read",
        "access_label": "Public read",
        "home": "https://x.com/qiqiuu77",
        "summary": (
            "The cheapest platform in the set to measure and the most "
            "expensive one to read in full. The public embed endpoint that "
            "every website uses to show a post returns the like and reply "
            "counts with no credential. Everything else — reposts, quotes, "
            "bookmarks, impressions, clicks — sits behind a paid API."
        ),
        "dimensions": [
            {"key": "likes", "label": "Likes",
             "source": "public embed endpoint",
             "note": "the counter the embed widget shows a reader",
             "permanent": False},
            {"key": "replies", "label": "Replies",
             "source": "public embed endpoint",
             "note": "conversation_count, which counts direct replies",
             "permanent": False},
            {"key": "reposts", "label": "Reposts",
             "source": "official API",
             "note": "a task with a price on it — about $0.001 per read",
             "permanent": False},
            {"key": "quotes", "label": "Quotes",
             "source": "official API", "note": "", "permanent": False},
            {"key": "bookmarks", "label": "Bookmarks",
             "source": "official API",
             "note": "the strongest intent signal X records — a reader who "
                     "bookmarks intends to come back to it",
             "permanent": False},
            {"key": "impressions", "label": "Impressions",
             "source": "official API", "note": "", "permanent": False},
            {"key": "link_clicks", "label": "Link clicks",
             "source": "account-level, paid tier",
             "note": "not reported per post",
             "permanent": False},
            {"key": "followers", "label": "Followers",
             "source": "profile page or a paid tier",
             "note": "X stopped exposing follower counts through the "
                     "self-serve API tiers in April 2026, and the profile "
                     "page renders them in the browser rather than in its "
                     "HTML — so this one is read by hand",
             "permanent": False},
            {"key": "follower_demographics", "label": "Follower demographics",
             "source": "not exposed to a personal account",
             "note": "X publishes no follower breakdown at all — not to "
                     "individuals, not to advertisers. There is nothing to "
                     "read, so there is nothing to wait for.",
             "permanent": True},
        ],
        "metrics_vocabulary": {
            "Likes": "favorites on the post",
            "Replies": "direct replies to the post",
            "Reposts": "posts forwarded, including the facade type",
            "Quotes": "posts quoting this one with commentary",
            "Bookmarks": "private saves",
            "Impressions": "times the post was served",
        },
        "constraint": (
            "The legacy Basic tier was deprecated after 2026-06-01 and Pro "
            "after 2026-09-01; the pay-per-use model that replaced them "
            "charges per resource, with a read of a post you own at about "
            "$0.001. So the official API is available and affordable, but "
            "not free — and the public embed endpoint covers exactly the "
            "two counters that are worth having for free."
        ),
        "vocab_note": (
            "X's conversation_count counts direct replies only, so a reply "
            "that itself gets replies is counted once at the top. The "
            "figure is smaller than the same number on Threads, where the "
            "root post's reply count includes the whole thread."
        ),
    },
    {
        "id": "threads",
        "name": "Threads",
        "role": "Chinese-language discussion, simplified and traditional",
        "access": "full_api",
        "access_label": "Full API",
        "home": "https://www.threads.net",
        "summary": (
            "The most open platform in the set. Reading your own account needs "
            "no app review, and it is the only one here that returns follower "
            "demographics programmatically."
        ),
        "dimensions": [
            {"key": "followers_count", "label": "Followers",
             "source": "API", "note": "", "permanent": False},
            {"key": "views", "label": "Views",
             "source": "API",
             "note": "marked 'in development' by Meta, so gaps are expected",
             "permanent": False},
            {"key": "likes", "label": "Likes",
             "source": "API", "note": "", "permanent": False},
            {"key": "replies", "label": "Replies",
             "source": "API",
             "note": "root post replies count the whole thread; a reply's "
                     "replies count only direct children",
             "permanent": False},
            {"key": "reposts", "label": "Reposts",
             "source": "API", "note": "", "permanent": False},
            {"key": "quotes", "label": "Quotes",
             "source": "API", "note": "", "permanent": False},
            {"key": "shares", "label": "Shares",
             "source": "API", "note": "", "permanent": False},
            {"key": "clicks", "label": "Link clicks",
             "source": "account-level API only",
             "note": "not available per post",
             "permanent": False},
            {"key": "follower_country", "label": "Follower country",
             "source": "API",
             "note": "one dimension per request; the full breakdown needs "
                     "four calls",
             "permanent": False},
            {"key": "follower_city", "label": "Follower city",
             "source": "API", "note": "", "permanent": False},
            {"key": "follower_age_band", "label": "Follower age band",
             "source": "API", "note": "", "permanent": False},
            {"key": "follower_gender", "label": "Follower gender",
             "source": "API", "note": "", "permanent": False},
            {"key": "reach", "label": "Reach / impressions",
             "source": "not exposed",
             "note": "Threads has no reach, no impressions and no saves. "
                     "Views and profile views are the closest available.",
             "permanent": True},
        ],
        "metrics_vocabulary": {
            "Views": "post views; account-level views mean profile views",
            "Likes": "likes on the post",
            "Replies": "comments; root posts count the whole thread",
            "Reposts": "posts forwarded, including the facade type",
            "Quotes": "posts quoting this one with commentary",
            "Follower demographics": "country, city, age band or gender",
        },
        "constraint": (
            "Reading your own account needs only `threads_basic` and "
            "`threads_manage_insights`, with no app review — unlike Instagram, "
            "which requires a professional account and a Facebook Page. "
            "`follower_demographics` additionally requires the account to pass "
            "100 followers, and returns one dimension per call. There is no "
            "reach or impressions metric at all."
        ),
        "vocab_note": (
            "Note the ambiguity in the API: account-level 'views' means "
            "profile views, and account-level replies count only top-level "
            "replies. Third-party tools routinely disagree with the native "
            "app because of exactly these two definitions."
        ),
    },
    {
        "id": "reddit",
        "name": "Reddit",
        "role": "Community conversation — a question, not a link",
        "access": "full_api",
        "access_label": "Full API",
        "home": "https://www.reddit.com",
        "summary": (
            "The most mature personal-account API in the set, and the only "
            "source of reader language that needs no extra credential — which "
            "makes it the practical input to the semantic analysis layer."
        ),
        "dimensions": [
            {"key": "score", "label": "Score",
             "source": "API", "note": "net upvotes minus downvotes", "permanent": False},
            {"key": "upvote_ratio", "label": "Upvote ratio",
             "source": "API", "note": "", "permanent": False},
            {"key": "num_comments", "label": "Comments",
             "source": "API", "note": "", "permanent": False},
            {"key": "comment_depth", "label": "Reply depth",
             "source": "API",
             "note": "a thread that keeps talking is a different signal from "
                     "a thread that stopped at one reply",
             "permanent": False},
            {"key": "total_karma", "label": "Total karma",
             "source": "API",
             "note": "an account-level standing measure, not a follower count",
             "permanent": False},
            {"key": "subreddit_members", "label": "Subreddit members",
             "source": "API",
             "note": "the size of the room you are speaking in, which is the "
                     "denominator a post score means nothing without",
             "permanent": False},
            {"key": "comment_text", "label": "Comment text",
             "source": "API",
             "note": "the richest reader-language signal in the whole system",
             "permanent": False},
            {"key": "impressions", "label": "Impressions",
             "source": "not exposed to non-advertisers",
             "note": "Reddit sells impressions as an advertising product. A "
                     "personal account cannot read its own impressions.",
             "permanent": True},
        ],
        "metrics_vocabulary": {
            "Score": "net upvotes",
            "Upvote ratio": "share of votes that were up",
            "Hot / New / Top": "ranking modes, not metrics",
            "Comments": "direct replies only; a thread's replies are nested",
        },
        "constraint": (
            "Script apps are rate limited to 100 requests per minute. More "
            "importantly, Reddit's API terms do not permit using a second "
            "account to interact with content you created — voting, replying "
            "and messaging on someone else's behalf are the documented route "
            "to a ban. This collector reads comments and posts as you; it "
            "never votes, replies or messages."
        ),
        "vocab_note": (
            "A score without the subreddit's member count is a number with no "
            "meaning. 200 upvotes in a sub of 20,000 and in a sub of 200 are "
            "different results entirely, and the dashboard carries both."
        ),
    },
    {
        "id": "zhihu",
        "name": "Zhihu",
        "role": "Chinese long-form — the deeper cuts",
        "access": "manual_only",
        "access_label": "Manual metrics",
        "home": "https://www.zhihu.com",
        "summary": (
            "The developer platform launched in May 2026 and exposes content "
            "and search, but not creator reading metrics. The creator centre "
            "does hold a genuine follower profile, which is transcribed by "
            "hand."
        ),
        "dimensions": [
            {"key": "views", "label": "阅读量 (views)",
             "source": "创作中心 → 数据中心",
             "note": "transcribed manually", "permanent": False},
            {"key": "upvotes", "label": "赞同 (upvotes)",
             "source": "创作中心", "note": "", "permanent": False},
            {"key": "saves", "label": "收藏 (saves)",
             "source": "创作中心",
             "note": "the strongest intent signal Zhihu records — a reader "
                     "who saves intends to return",
             "permanent": False},
            {"key": "comments", "label": "评论 (comments)",
             "source": "创作中心", "note": "", "permanent": False},
            {"key": "follower_gender", "label": "粉丝性别分布",
             "source": "创作中心 → 粉丝分析", "note": "", "permanent": False},
            {"key": "follower_age", "label": "粉丝年龄分布",
             "source": "创作中心 → 粉丝分析", "note": "", "permanent": False},
            {"key": "follower_region", "label": "粉丝地域分布",
             "source": "创作中心 → 粉丝分析", "note": "", "permanent": False},
            {"key": "follower_occupation", "label": "粉丝职业分布",
             "source": "创作中心 → 粉丝分析",
             "note": "present for some accounts and absent for others",
             "permanent": False},
            {"key": "follower_interest", "label": "粉丝兴趣分布",
             "source": "创作中心 → 粉丝分析",
             "note": "the closest thing Zhihu has to an interest profile",
             "permanent": False},
            {"key": "active_hours", "label": "活跃时段分布",
             "source": "创作中心",
             "note": "when the audience is actually awake — directly "
                     "comparable to the posting-time analysis on the "
                     "behaviour layer",
             "permanent": False},
            {"key": "traffic_sources", "label": "流量来源",
             "source": "创作中心",
             "note": "推荐 / 搜索 / 关注 / 外部",
             "permanent": False},
        ],
        "metrics_vocabulary": {
            "阅读量": "views",
            "赞同": "upvotes",
            "收藏": "saves",
            "评论": "comments",
            "涨粉": "follower growth",
            "推荐 / 搜索 / 关注": "traffic sources",
        },
        "constraint": (
            "The official platform (developer.zhihu.com, launched May 2026) "
            "offers `user/contents` for a user's own work plus search and "
            "hot-list endpoints, at a daily free quota of around a thousand "
            "search calls. Creator reading metrics are not part of it. The "
            "follower profile in the creator centre is visible to the account "
            "owner, which makes it a manual input rather than an "
            "impossibility."
        ),
        "vocab_note": (
            "Zhihu's traffic-source split is unusually useful: it separates "
            "推荐 (recommendation) from 搜索 (search), which tells you whether "
            "a piece was pushed by the algorithm or found by someone already "
            "looking for it."
        ),
    },
]


# ---------------------------------------------------------------
# The database stores one metric vocabulary for every platform:
#
#   post_metrics    impressions views reach likes comments replies
#                   shares reposts quotes clicks saves bookmarks score
#                   upvote_ratio open_rate paid_views restacks
#   audience_daily  followers subscribers paid_subs
#   reader_profile  dimension (country|city|age_band|gender|occupation|
#                   interest|region) → segment → value_pct
#
# Each platform names the same measurement differently, so the blueprint
# keeps the platform's word in `label` and the database's word here.
#
# A key mapped to None lives nowhere in the database — it is a dimension we
# would have to record by hand, in a separate file, not one we can read back.

DB_KEYS = {
    "substack": {
        "subscribers": "subscribers",
        "paid_subscribers": "paid_subs",
        "open_rate": "open_rate",
        "impressions": "impressions",
        "paid_views": "paid_views",
        "reaction_count": "likes",
        "comment_count": "comments",
        "restack_count": "restacks",
        "net_growth_30d": None,
        "delivery_rate": None,
        "traffic_sources": None,
    },
    "linkedin": {
        "impressions": "impressions",
        "members_reached": "reach",
        "reaction_count": "likes",
        "comment_count": "comments",
        "share_count": "shares",
        "click_count": "clicks",
        "follower_count": "followers",
        "follower_demographics": None,
    },
    "x": {
        "likes": "likes",
        "replies": "comments",
        "reposts": "reposts",
        "quotes": "quotes",
        "bookmarks": "bookmarks",
        "impressions": "impressions",
        "link_clicks": "clicks",
        "followers": "followers",
        "follower_demographics": None,
    },
    "threads": {
        "followers_count": "followers",
        "views": "views",
        "likes": "likes",
        "replies": "comments",
        "reposts": "reposts",
        "quotes": "quotes",
        "shares": "shares",
        "clicks": "clicks",
        "follower_country": "country",
        "follower_city": "city",
        "follower_age_band": "age_band",
        "follower_gender": "gender",
    },
    "reddit": {
        "score": "score",
        "upvote_ratio": "upvote_ratio",
        "num_comments": "comments",
        "comment_depth": None,
        "total_karma": None,
        "subreddit_members": None,
        "comment_text": None,
    },
    "zhihu": {
        "views": "views",
        "upvotes": "likes",
        "saves": "saves",
        "comments": "comments",
        "follower_gender": "gender",
        "follower_age": "age_band",
        "follower_region": "region",
        "follower_occupation": "occupation",
        "follower_interest": "interest",
        "active_hours": None,
        "traffic_sources": None,
    },
}

# Metrics whose value is a percentage rather than a count. The dashboard
# needs to know which is which, or 45% renders as "45" and reads like a score.
#
# Two different scales are in play:
#   PERCENT_METRICS  already stored as 0–100 (open rate, click rate)
#   RATIO_METRICS    stored as 0–1 (Reddit's upvote ratio)
PERCENT_METRICS = {"open_rate", "click_rate"}
RATIO_METRICS = {"upvote_ratio"}

# Averages across posts rather than sums, because a percentage summed across
# posts is a meaningless number.
RATE_METRICS = PERCENT_METRICS | RATIO_METRICS


def blueprint_rows(db=None) -> dict:
    """Join the blueprint with whatever values the database currently holds.

    A dimension with no value is reported as pending, not as zero. A
    dimension the platform will never expose is reported as unavailable.
    The difference matters: one is a task, the other is a wall.
    """
    from .common import now_iso

    values = {}
    errors = []
    if db is not None:
        import sqlite3
        conn = db

        # Post-level metrics. A platform dimension like "views" means the
        # total across everything published, so counts are summed and rates
        # are averaged. Per-post detail stays in metrics.json.
        #
        # `m` is post_metrics, which has no `id` column — the correlation
        # has to be on `m.post_id`. Getting that wrong raised an
        # OperationalError that a bare `except` turned into "no data", and
        # the framework came out with every dimension pending. The error is
        # reported now rather than swallowed.
        try:
            rows = conn.execute("""
                SELECT m.post_id, m.impressions, m.views, m.reach, m.likes,
                       m.comments, m.replies, m.shares, m.reposts, m.quotes,
                       m.clicks, m.saves, m.bookmarks, m.score, m.upvote_ratio,
                       m.open_rate, m.click_rate, m.paid_views, m.restacks,
                       p.platform_id
                FROM post_metrics m JOIN posts p ON p.id = m.post_id
                WHERE m.collected_at = (
                    SELECT MAX(m2.collected_at) FROM post_metrics m2
                    WHERE m2.post_id = m.post_id)
            """).fetchall()
        except sqlite3.Error as exc:
            rows = []
            errors.append(f"post metrics query failed: {exc}")

        totals = {}    # platform → metric → list of values
        for r in rows:
            d = dict(r)
            plat = d.pop("platform_id")
            d.pop("post_id", None)
            slot = totals.setdefault(plat, {})
            for k, v in d.items():
                if v is None:
                    continue
                slot.setdefault(k, []).append(v)

        for plat, metrics in totals.items():
            slot = values.setdefault(plat, {})
            for k, vals in metrics.items():
                if k in RATE_METRICS:
                    slot[k] = round(sum(vals) / len(vals), 2)
                else:
                    slot[k] = sum(vals)

        # audience-level
        try:
            for r in conn.execute("""
                SELECT platform_id, followers, subscribers, paid_subs, date
                FROM audience_daily
                WHERE date = (SELECT MAX(date) FROM audience_daily a2
                              WHERE a2.platform_id = audience_daily.platform_id)
            """).fetchall():
                d = dict(r)
                plat = d.pop("platform_id")
                d.pop("date", None)
                slot = values.setdefault(plat, {})
                for k, v in d.items():
                    if v is not None:
                        slot[k] = v
        except sqlite3.Error as exc:
            errors.append(f"audience query failed: {exc}")

        # demographics
        try:
            for r in conn.execute("""
                SELECT platform_id, dimension, segment, value_pct
                FROM reader_profile
            """).fetchall():
                d = dict(r)
                plat = d.pop("platform_id")
                dim = d.pop("dimension")
                seg = d.pop("segment")
                pct = d.pop("value_pct")
                slot = values.setdefault(plat, {})
                slot.setdefault(dim, {})[seg] = pct
        except sqlite3.Error as exc:
            errors.append(f"reader profile query failed: {exc}")

    out = []
    for plat in BLUEPRINT:
        entry = dict(plat)
        plat_values = values.get(plat["id"], {})
        key_map = DB_KEYS.get(plat["id"], {})
        dims = []
        for dim in plat["dimensions"]:
            d = dict(dim)
            db_key = key_map.get(dim["key"], dim["key"])
            v = plat_values.get(db_key) if db_key else None

            if dim.get("permanent"):
                # A wall stays a wall even if a number was transcribed by
                # hand. The label says the platform will not expose it.
                d["state"] = "unavailable"
            elif isinstance(v, dict):
                d["segments"] = v
                d["state"] = "filled"
            elif v is not None:
                d["value"] = v
                if db_key in PERCENT_METRICS:
                    d["percent"] = True
                elif db_key in RATIO_METRICS:
                    d["ratio"] = True
                d["state"] = "filled"
            else:
                d["state"] = "pending"
            dims.append(d)
        entry["dimensions"] = dims
        entry["filled"] = sum(1 for d in dims if d["state"] == "filled")
        entry["pending"] = sum(1 for d in dims if d["state"] == "pending")
        entry["unavailable"] = sum(1 for d in dims if d["state"] == "unavailable")
        out.append(entry)

    return {
        "generated_at": now_iso(),
        "platforms": out,
        "errors": errors,
    }
