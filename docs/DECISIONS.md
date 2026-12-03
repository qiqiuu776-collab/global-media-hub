# Global Media Hub — Decisions

## 2026-12-02

| # | Decision | Choice | Why |
|---|---|---|---|
| 1 | Order of work | Backend and site together, backend first | The site's "Projects" and "Writing" sections read from the backend. Building the site first means rewriting those sections once the backend exists. |
| 2 | Platforms in scope | Substack, LinkedIn, Threads, Reddit, Zhihu | Five platforms, one per reader context. |
| 3 | Collection strategy | API where the API exists, manual snapshot elsewhere | Two of five platforms have no usable read API for a personal account. Faking automation there would be the exact failure mode this project is meant to avoid. |
| 4 | Dashboard architecture | Static-generated: collector → `site/data/*.json` → static page | One deployment, zero server cost, no secrets on a server. The cost is that data refreshes on rebuild rather than live. |
| 5 | Dashboard modules | Reader profile and content performance, separate | Different questions, different sources, different failure modes. Merging them would let a strong metric hide a weak dataset. |
| 6 | Site language | English | Target readers are international business and tech readers, and the Substack/LinkedIn audience already overlaps with that. |
| 7 | Site build | Hand-written static HTML/CSS, user deploys | No build step, no framework, deployable to Cloudflare Pages or Vercel in two commands. |
| 8 | Project location | `C:\Users\liu\Documents\GlobalMediaHub` | Chosen because write access to `D:\` was blocked by the tool sandbox during the build; `C:\Users\liu` was writable. |

## Open items

- [ ] Substack publication name and URL — needed to activate the collector
- [ ] Substack session cookie — needed for impressions and open rate
- [ ] Threads Instagram account + Meta developer app credentials — needed for the only automated audience data
- [ ] Reddit script app client id/secret and account credentials
- [ ] LinkedIn manual snapshot source — which app screen the numbers will be read from
- [ ] Domain name
- [ ] Deployment target (Cloudflare Pages vs Vercel)
