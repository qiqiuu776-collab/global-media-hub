# Global Media Hub — Global Media Intelligence & Content Operations

Personal research, analysis and content operations infrastructure. A static
site plus a data pipeline that measures how published work actually performs.

**Live site:** https://qiqiuu776-collab.github.io/global-media-hub/
**Dashboard:** https://qiqiuu776-collab.github.io/global-media-hub/dashboard.html

## What this is

Six platforms, one research pipeline, and a dashboard that tracks results
rather than guesses them. The same body of research becomes six
platform-native pieces — never the same post twice — and every metric keeps
its provenance.

- **Site** — `site/index.html`
- **Dashboard** — `site/dashboard.html`
- **Pipeline** — `hub/`

## Decisions

See `docs/DECISIONS.md`. Headlines:

| Decision | Outcome |
|---|---|
| Platforms | Substack, LinkedIn, X, Threads, Reddit, Zhihu |
| Collection | Official API where one exists, public page metadata where one is left open, manual snapshot otherwise |
| Dashboard | Static-generated: collector → `site/data/*.json` → static page |
| Modules | Reader profile and content performance, kept separate |
| Site language | English |

## Layout

```
global-media-hub/
├── docs/
│   ├── HANDOVER.md          # Working summary of the project
│   ├── RESEARCH.md          # Sources, figures, verification status
│   └── DECISIONS.md
├── site/
│   ├── index.html           # Personal site
│   ├── dashboard.html       # Analytics panel
│   ├── assets/style.css
│   └── data/                # Generated JSON (metrics / audience / overview)
├── hub/
│   ├── adapters/            # One module per platform
│   │   ├── common.py
│   │   ├── substack.py
│   │   ├── linkedin_public.py   # Pulse article metadata, no credential
│   │   ├── x.py                 # public embed endpoint, no credential
│   │   ├── threads.py
│   │   ├── reddit.py
│   │   └── manual.py
│   ├── db/schema.sql
│   ├── collect.py
│   ├── export.py
│   └── serve.py
├── config/secrets.example.json
├── manual_snapshots/        # Template files for manual entry
└── content/
    ├── source/              # One draft per piece
    ├── platforms/           # Generated per-platform versions
    └── published.json       # Ledger of what was actually published
```

## Setup

```bash
cp config/secrets.example.json config/secrets.json
# fill in whichever platforms you have credentials for
```

`config/secrets.json` is gitignored. Every collector degrades gracefully when
its own credentials are absent — it reports the gap and the other platforms
still run.

## Daily loop

```bash
python hub/collect.py                        # pull everything available
python hub/collect.py --only reddit threads  # selected platforms
python hub/collect.py --import manual_snapshots/linkedin-2026-12-02.json
python hub/export.py                         # regenerate site/data/*.json
python hub/serve.py                          # preview at http://localhost:8000
```

## Deploying the site

The site is pure static HTML/CSS/JS — no build step, no framework.

**GitHub Pages** — this is how the live site is published:

```bash
bash publish.sh
```

That regenerates `site/data/*.json`, splits `site/` into the `gh-pages`
branch, and pushes it. Pages serves that branch at the repository root.

It uses `git subtree` rather than a GitHub Actions workflow on purpose: no
runner, no workflow YAML to keep valid, and publishing is one command.

The dashboard reads `site/data/*.json` with `fetch()`, so it needs to be
served over HTTP — opening `dashboard.html` from the filesystem shows an
empty panel, because `file://` blocks the request.

**Cloudflare Pages** — push the repo, then:

- Build command: leave empty
- Build output directory: `site`

**Vercel** — from the repo root:

```bash
npx vercel --prod
```

then set the output directory to `site` when prompted, or add a
`vercel.json`:

```json
{
  "outputDirectory": "site",
  "framework": null,
  "buildCommand": null
}
```

To keep the dashboard current on Vercel or Cloudflare, re-run
`python hub/export.py` and commit the updated `site/data/*.json`.

## Platform API reality (checked 2026-12-02, re-checked 2026-12-03)

| Platform | Read | Write | Status |
|---|---|---|---|
| Substack | public endpoints; cookie for impressions | email-to-post | partial |
| X | public embed endpoint for likes and replies; paid API for the rest | paid API | public read |
| Threads | official API, no app review for own account | official API | full |
| Reddit | official OAuth | official OAuth | full |
| LinkedIn | official read API closed; a Pulse article's own metadata is public | `w_member_social` open | public read for Pulse, manual for feed posts |
| Zhihu | developer.zhihu.com (2026-05), `user/contents` | not exposed | manual for metrics |

Two of these do not need a credential at all, which is worth knowing before
concluding a platform cannot be measured:

- **A LinkedIn Pulse article is a web page.** The page embeds schema.org
  metadata carrying the article's comment count, its like count and the
  author's follower count. `hub/adapters/linkedin_public.py` reads it.
- **X still serves the embed endpoint** every website uses to show a post,
  and it returns the like and reply counts. `hub/adapters/x.py` reads it.

Both were verified against a third-party post with non-zero engagement, so
the counters are known to carry real values rather than reading zero.

Full detail and sources: `docs/RESEARCH.md`.

## Operating principles

- Facts, data, interpretation, inference and opinion stay distinct and labelled.
- No fabricated figures or sources. Every collector stamps `source` and
  `collected_at`.
- Manually entered snapshots carry `method = "manual"` and render with a
  `manual` badge in the dashboard.
- Missing is recorded as missing. NULL never means zero.
