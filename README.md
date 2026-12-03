# Global Media Hub — Global Media Intelligence & Content Operations

Personal research, analysis and content operations infrastructure. A static
site plus a data pipeline that measures how published work actually performs.

**Live site:** https://qiqiuu776-collab.github.io/global-media-hub/
**Dashboard:** https://qiqiuu776-collab.github.io/global-media-hub/dashboard.html

## What this is

Five platforms, one research pipeline, and a dashboard that tracks results
rather than guesses them. The same body of research becomes five
platform-native pieces — never the same post twice — and every metric keeps
its provenance.

- **Site** — `site/index.html`
- **Dashboard** — `site/dashboard.html`
- **Pipeline** — `hub/`

## Decisions

See `docs/DECISIONS.md`. Headlines:

| Decision | Outcome |
|---|---|
| Platforms | Substack, LinkedIn, Threads, Reddit, Zhihu |
| Collection | API where one exists, manual snapshot elsewhere |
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

## Platform API reality (checked 2026-12-02)

| Platform | Read | Write | Status |
|---|---|---|---|
| Substack | public endpoints; cookie for impressions | email-to-post | partial |
| Threads | official API, no app review for own account | official API | full |
| Reddit | official OAuth | official OAuth | full |
| LinkedIn | `r_member_social` closed to new apps; analytics gated | `w_member_social` open | manual for metrics |
| Zhihu | developer.zhihu.com (2026-05), `user/contents` | not exposed | manual for metrics |

Full detail and sources: `docs/RESEARCH.md`.

## Operating principles

- Facts, data, interpretation, inference and opinion stay distinct and labelled.
- No fabricated figures or sources. Every collector stamps `source` and
  `collected_at`.
- Manually entered snapshots carry `method = "manual"` and render with a
  `manual` badge in the dashboard.
- Missing is recorded as missing. NULL never means zero.
