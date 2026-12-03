# Global Media Hub — Handover (condensed)

The full original handover was supplied as a document on 2026-12-02. This is
the working summary; `docs/RESEARCH.md` holds the source-level detail.

## What this is

A research and content operations system. Six platforms, one research
pipeline, and a dashboard that tracks how each piece performs.

The point is not volume. It is that the same body of research gets read by
six different audiences in six different native forms, and that the
performance of each form is measured rather than guessed.

## Platforms and their jobs

| Platform | Job | Language | Access |
|---|---|---|---|
| Substack | Long-form original analysis, personal writing archive | English | public API + optional cookie |
| LinkedIn | Professional distribution to international business readers | English | publish via API; Pulse article metrics read from public page metadata, feed-post metrics manual |
| X | Short-form cross-post — the argument in one breath | English | public embed endpoint for likes and replies; paid API for the rest |
| Threads | Discussion with Chinese-speaking readers | Simplified + Traditional | full API |
| Reddit | Community conversation — questions, not promotion | English | full API |
| Zhihu | Chinese long-form | Simplified | manual metrics |

## First piece

**The Student AI Economy: Paying for AI, Making Money with AI**
Subtitle: *Are students getting their money's worth, or simply paying for
another monthly subscription?*

Central question: **Are students simply paying for AI, or learning to turn AI
into an economic asset?**

Three linked sub-questions:
1. Why do students pay for AI, and what do those payments return?
2. How do students use AI to create income, and why would anyone pay for
   their services?
3. Should AI companies treat students as a market in their own right rather
   than as low-budget subscribers?

Published on Substack, LinkedIn Pulse and X. Reddit discussion and Zhihu
long-form still to go. The published URLs are recorded in
`content/published.json`, which is the ledger the collectors read to know
what to measure.

## Working principles

1. **Observe, don't perform expertise.** Start from a noticed phenomenon, ask
   a question worth researching, gather evidence, understand the mechanism,
   offer a view, and stay open where the answer is not yet known. A
   speculation must never be packaged as a fact.
2. **News is the entry point, not the content.** The question is never "what
   happened" but "why now, what do the actors want, and what follows".
3. **Facts are graded.** Fact / Data / Interpretation / Inference / Opinion.
   Correlation is not causation. A consumer survey in one country is not a
   global trend. Individual success is not a general rule. No invented
   figures, no invented sources. Every statistic keeps its institution, date,
   sample size, population and methodology.
4. **No AI smell.** No template scaffolding, no "值得注意的是"-style
   transitional phrases, no per-paragraph claim-explain-summarise rhythm, no
   padding. If a sentence adds no information, judgement or explanation, cut
   it.
5. **Research serves the piece.** Three solid sources beat twelve mediocre
   ones. Do not expand a simple question into a sector report.
6. **Completeness is not the goal.** Leaving a question open is legitimate.
   One case can reveal one business model without becoming a universal law.

## Why the Zhihu version failed

The first Chinese draft was rejected as "一坨". The diagnosis:

- **The topic was flattened.** Three linked business questions collapsed into
  generic "can AI help students earn money".
- **Data was listed, not used.** Three figures sitting next to each other do
  not become analysis. Each number has to do work.
- **The language was templated.** Fixed transitions substituting for
  thinking.
- **It was over-finished.** Everything got explained, so nothing stood out.

Rules for the rewrite: 800–1,000 words; keep the original business logic;
start from a real observation; do not translate sentence-by-sentence; fewer
subheads; let data and cases enter naturally; no generic closing summary.

## What was already done

- Long-form direction settled
- First article topic chosen, English original published to Substack and
  LinkedIn
- Threads strategy defined (Simplified + Traditional, not a translation of
  the LinkedIn copy)
- Reddit discussion post drafted
- Zhihu rewrite diagnosed, not yet rewritten

## Pipeline

```
research  →  platform-native drafts  →  publish  →  collect metrics  →  export  →  dashboard
```

- `hub/collect.py` — pulls Substack, X, LinkedIn Pulse articles, Threads and
  Reddit; merges manual snapshots for LinkedIn feed posts, Zhihu and the X
  follower count
- `hub/export.py` — writes `site/data/*.json`
- `site/dashboard.html` — static panel reading that JSON
- `hub/serve.py` — local preview

Dashboard sections, in order: **measurement framework** (what each platform
can and cannot tell us), **reader profile** (who is reading), **draft queue**,
**content performance**, **behaviour**, **reader language**, **method**.

Two dashboard modules, kept apart: **reader profile** (who is reading) and
**content performance** (what is working).

## The measurement framework

`hub/adapters/blueprint.py` holds, per platform: the role it plays, the
audience dimensions it can report using its own vocabulary, where each value
would come from, the caveat next to each number, and the hard constraint on
what can be read at all. It is exported as `site/data/blueprint.json`.

Three states, deliberately distinct:

- `filled` — a real value
- `pending` — the platform will report it; we have not filled it in yet
- `unavailable` — the platform will never give it to a personal account

`unavailable` is not `pending`. One is a wall, the other is a task. See
`docs/RESEARCH.md` §6 for the full table and the database-vocabulary mapping.

## Principles encoded in the schema

Every fact row carries `method` (`api` / `manual` / `import`) and
`collected_at`. NULL means unavailable, never zero. The dashboard shows the
badge, so a hand-transcribed figure is never passed off as machine-pulled.

A missing credential is a gap, not an error: the collector skips that
platform and continues, so `collect && export` never breaks.

Renaming a source draft's slug leaves the old platform draft directory
behind. `hub/adapt.py` writes a `.source` marker into each directory and
prunes orphans by canonical URL; `hub/drafts.py` skips them too.
