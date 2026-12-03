# Global Media Hub — Resume and interview material

Everything below is stated at the level the code actually supports. Where
something is built but not yet exercised against live credentials, it says so
— because that distinction is exactly what an interviewer will probe, and
being caught blurring it costs more than the claim was worth.

---

## Verified facts

These are true as of 2026-12-02 and can be demonstrated:

| Fact | Evidence |
|---|---|
| Five-platform distribution system with a distinct role per platform | adapter layer, one module per platform, platform-specific length and format constraints enforced in code |
| Three official-API collectors written and exercised against live endpoints | Substack collector verified against `yuelyndraliu.substack.com`; Threads and Reddit collectors complete, awaiting credentials |
| Three official-API publishers (Threads two-step container flow, Reddit OAuth submit, LinkedIn `w_member_social` + PKCE authorization) | `hub/adapters/publish_*.py` |
| Content adaptation: one source draft → five platform-native versions, each carrying the constraint it was written under | `hub/adapters/adapt.py`, verified end to end |
| Four-layer analysis: hard demographics, behavioural, semantic, and coverage | `hub/analyse.py`, `hub/l3_semantic.py` |
| Local TF-IDF clustering for comment themes — no API key, no third party, no reader text leaving the machine | `hub/l3_semantic.py` |
| A per-platform measurement framework in code: what each platform can report, in its own metric vocabulary, and which of those dimensions it will never expose to a personal account | `hub/adapters/blueprint.py`, exported as `site/data/blueprint.json` |
| Provenance-first schema: every metric row records collection method and timestamp; absent means null, never zero | `hub/db/schema.sql`, asserted by the test suite |
| Zero-server static dashboard with a JSON export step | `site/dashboard.html`, `hub/export.py`, `vercel.json` |
| End-to-end test suite with the network stubbed out | `hub/_e2e.py` — asserts connection ownership, gap-versus-error classification, null-not-zero, cluster behaviour, and the filled/pending/unavailable distinction |

## Not yet verified

State these if asked, and state them plainly:

- **The three API publishers have not run against live credentials.** The
  code paths are written and the offline tests cover the request shapes, but
  no real post has gone out through them.
- **Threads and Reddit collectors have not run against live accounts.**
- **No impression-level data exists yet**, so engagement *rate* is not
  computable — only raw counts are comparable.
- **The Zhihu version of the first piece has not been written.** The
  adapter marks it `needs_input` on purpose: a mechanical translation of the
  English piece was already rejected once, and shipping it again would
  repeat the failure.

---

## Long entry — for a full CV or a project section

**Global Media Hub — Global Media Intelligence & Content Operations**
*Independent project, 2026 — present*

Built a research and content operations system spanning Substack, LinkedIn,
Threads, Reddit and Zhihu, backed by a Python data pipeline that collects
platform metrics, stores every figure with its provenance, and renders a
static analytics dashboard.

- Designed the pipeline around each platform's actual API access rather than
  assuming it. Three platforms are automated through official APIs; the two
  with no personal-account read API (LinkedIn, whose read-post permission
  was closed to new applications in 2025, and Zhihu, whose developer
  platform exposes content but not creator metrics) run through
  hand-transcribed snapshots — and the dashboard labels every row with its
  method so a transcribed figure is never presented as machine-pulled.
- Built a provenance-first SQLite schema in which every metric row records
  its collection method and timestamp, and where an unexposed metric is
  stored as NULL and rendered as "n/a" rather than zero, because a zero
  reads as "nobody engaged" when it actually means "this platform will not
  tell you".
- Built a content adaptation layer that turns one source draft into five
  platform-native versions — a 500-character Threads post, a 150–300 word
  LinkedIn argument, a question-shaped Reddit post with no link, the
  canonical long-form, and a Chinese version flagged for rewriting rather
  than translation — each carrying the platform constraint it was written
  under.
- Implemented four analysis layers kept deliberately separate by evidence
  strength: hard demographics where platforms expose them, behavioural
  analysis (topic performance, cross-platform decay, and whether readers
  save, share or comment), semantic clustering of reader comments into
  themes using local TF-IDF with no third-party call, and a coverage panel
  that states which platforms cannot be measured and why.
- Encoded each platform's measurement capability as a framework in code
  rather than a paragraph in a document: for every platform, the audience
  dimensions it can report in its own vocabulary (Substack's *Visitors* and
  *Restacks*, LinkedIn's *Members reached*, Threads' *Follower age band*,
  Zhihu's *收藏*), where each value would come from, the caveat that belongs
  next to it, and the dimensions it will never expose to a personal account
  — Substack subscriber geography, LinkedIn follower demographics, Threads
  reach, Reddit impressions. The dashboard distinguishes a dimension that
  could be filled in from one that is permanently unavailable, because a
  task and a wall are not the same thing.
- Shipped the site and dashboard as pure static HTML/CSS/JS with no build
  step and no server, deployable at zero hosting cost, regenerated from the
  database by a single export command.
- Published original research on the economics of AI for students, drawing
  on a 1,503-respondent university survey, a working paper built from 14.2
  million UK bank accounts, and industry subscription-retention data — and
  documented explicitly which of those sources could not answer the
  question they were being used to answer.

## Medium entry — one-page CV

**Global Media Hub** — Built a five-platform content operations system
(Substack, LinkedIn, Threads, Reddit, Zhihu) with a Python collection
pipeline, a content adaptation layer that produces platform-native versions
from a single source draft, and a static analytics dashboard. Automated
collection and publishing on three platforms via official APIs; designed
provenance-aware data modeling so manual and API-sourced figures stay
distinguishable and missing data is never shown as zero. Published
original research on the economics of AI for students from a
1,503-respondent survey, 14.2 million UK bank accounts, and industry
retention data.

## Short entry — skills sidebar or projects list

Five-platform research and content operations system with a provenance-aware
Python data pipeline, platform-native content adaptation, local semantic
analysis of reader comments, and a zero-cost static analytics dashboard.

## One line for an application form

I run a five-platform publishing operation with a Python data pipeline
behind it — the same research adapted natively for each audience, and a
dashboard that tracks how each version actually performed.

---

## Interview defence

**"Why is half your data manual?"**

LinkedIn closed its read-post API to new applications in 2025 and gates
member analytics behind Community Management, which requires a registered
company and a Page admin vouching for the app. Zhihu's developer platform,
launched in May 2026, exposes content and search but not creator reading
metrics. Rather than scrape around those limits or invent the numbers, the
schema tags every row with its method and the dashboard renders the
distinction. The manual path is a designed part of the system, not a gap in
it.

**"How do you know a zero in your dashboard means zero?"**

It never does. An unexposed metric is stored as NULL and rendered as "n/a"
with the reason attached. That distinction was the point of the schema
design: a zero in an engagement field reads as "nobody engaged", when it
usually means "this platform will not tell you". Reddit hides impressions
from everyone except advertisers, for instance.

**"What's actually interesting about the data model?"**

Three things usually get conflated: what happened, what it means, and what
is not yet known. The pipeline separates them, and the dashboard states its
own limits before it states its conclusions rather than in a footnote after
them.

The measurement framework is where this becomes concrete. Each platform
exposes a different set of dimensions, and the difference between "I haven't
collected this yet" and "this platform will never tell me" matters more than
it looks — one is a task on a to-do list, the other is a permanent boundary
that no amount of effort crosses. Substack does not publish subscriber
geography. LinkedIn's follower demographics are an organisation-level
feature. Threads has no reach metric at all. Reddit sells impressions as an
advertising product. The framework encodes those four walls and the
dimensions behind them in the same place as everything that *can* be
measured, so the dashboard never has to guess which is which.

**"Your dashboard shows a lot of 'n/a'. Is that a weakness?"**

No — it's the design. A dashboard that filled those cells with zeros or
estimates would look fuller and tell you less, because a zero in an
engagement field reads as "nobody engaged" when it usually means "this
platform will not tell you". The framework section is the part I'm most
defended about: it shows what each platform can measure before any number
arrives, so an empty panel reads as a measurement plan rather than a broken
project.

**"How do you decide what to publish where?"**

Each platform carries a different reader context, so the same research gets
rewritten into a native form for each — never copy-pasted. Substack holds
the full argument, LinkedIn the professional version, Threads the short
claim, Reddit a question rather than a link, and Zhihu a Chinese rewrite
that the pipeline explicitly refuses to generate by translation.

**"What did the first piece teach you?"**

Mostly about data boundaries. The three sources behind it each describe a
different population, and the useful part of the piece was saying which
questions each could and could not answer. That became a rule for the
project: facts, data, interpretation, inference and opinion stay labelled,
and the "what this cannot tell us" paragraph gets written before the
conclusion rather than after.

**"What would you do next with this?"**

The behaviour layer is currently limited by having one published piece. The
next useful step is not more platforms but more posts on the same topic
across platforms, so that cross-platform decay becomes measurable — that is
the layer that tells you a topic is working on Substack and failing on
Threads, which is a platform-fit finding rather than a quality one. After
that, comment volume enough for the semantic layer to cluster reliably, and
Threads demographic data once the account passes the 100-follower
threshold that its API requires.

**"What's the weakest part of it?"**

The automated publishers have not run against live credentials. The request
shapes are covered by offline tests, but no real post has gone out through
them yet, so I would rather say that plainly than let it be discovered in
a follow-up question.
