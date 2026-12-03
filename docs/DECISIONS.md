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

## 2026-12-03

| # | Decision | Choice | Why |
|---|---|---|---|
| 9 | Platforms in scope | Added X, making six | A post was published on X. A framework that does not measure a platform we publish to would be the exact failure the project is meant to avoid — and X turned out to be one of the two cheapest platforms to read, because it still serves a public embed endpoint. |
| 10 | LinkedIn access level | `public_read`, not `manual_only` | The official read API really is closed, but a Pulse article is a web page, and the page carries schema.org metadata with the article's own comment and like counts. "Manual only" would have been wrong from the moment the first article was published. Feed-post analytics stay manual. |
| 11 | Finding what was published | `content/published.json` as the ledger, plus X profile enumeration | Most platforms can be enumerated by their own API. LinkedIn's profile and activity pages refuse programmatic reads (HTTP 999) and X's public endpoints answer only for an id you already hold, so a ledger of live public URLs is the honest answer for LinkedIn. For X the profile page also enumerates post ids, so both are used and neither has to be perfect. |
| 12 | A follower count of zero | Not stored | The LinkedIn Pulse page renders 0 where it has no follower count or will not disclose one, and the two cannot be told apart from the page. Storing 0 would publish a number that might be wrong; storing NULL would look like a gap. Neither is acceptable, so the value is left unset and the dimension says why. |
| 13 | X bookmarks | A real column, `post_metrics.bookmarks` | X's bookmark is a private save — the same "I intend to come back to this" signal that Zhihu's 收藏 is, and the strongest intent signal each of those platforms records. It needs the paid API, so it is pending, but the column exists so it can be filled when there is a reason to pay. |
| 14 | Publishing mechanism | `git subtree split`, not GitHub Actions | A workflow YAML format mistake and an unusable runner cost an afternoon earlier; a subtree split is one command and has no runner to depend on. |

## Open items

- [ ] Substack session cookie — needed for impressions and open rate
- [ ] Threads Instagram account + Meta developer app credentials — needed for the only automated audience data
- [ ] Reddit script app client id/secret and account credentials
- [ ] LinkedIn manual snapshot source — which app screen the numbers will be read from
- [ ] X follower count — read by hand from the profile, since the API tiers stopped exposing it
- [ ] Domain name
- [ ] Deployment target (Cloudflare Pages vs Vercel)
