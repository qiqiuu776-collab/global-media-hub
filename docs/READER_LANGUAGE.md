# Reader language (L3)

What readers actually said. This is the layer that turns a comment thread
into a list of candidate follow-up pieces.

## Where the text comes from

| Platform | Access | Notes |
|---|---|---|
| **Reddit** | official OAuth — full comment access | comments on your own submissions, plus your own replies. The practical source today. |
| **Substack** | session cookie required | no public comment API. The paths are undocumented and move. Without a cookie this contributes nothing and says so. |
| **LinkedIn** | public page metadata for the counts; no comment text | `r_member_social` is closed to new applications, so no API reads a comment. A Pulse article's own comment count is readable from the page's metadata, but the text behind it is not. Paste comments manually. |
| **X** | none | the public embed endpoint returns reply *counts*, not reply text. Paste manually. |
| **Zhihu** | none | the developer platform does not expose creator reading data. Paste manually. |

## How themes are derived

Three routes, in order of confidence:

1. **Human-tagged.** A `theme` set by hand in a snapshot file. Highest
   confidence — a person read the comment and decided what it is about.
2. **Inferred clusters.** TF-IDF over unigrams and bigrams, cosine
   similarity, greedy agglomerative clustering, threshold 0.22. Runs
   locally in about a second, costs nothing, and does not send reader text
   to any third party.
3. **Nothing.** Fewer than three comments and the layer reports that instead
   of manufacturing a theme out of two sentences.

Method 2 is not state of the art and does not pretend to be. It is
reproducible, free, offline, and good enough to answer "are people asking
about the same three things?" — which is the question that matters when
deciding what to write next.

## Manual import

```bash
python hub/collect.py --import manual_snapshots/linkedin-comments-2026-12-02.json
```

Template: `manual_snapshots/linkedin-comments-example.json`.

## What the layer refuses to do

- It will not cluster fewer than three comments.
- It does not report a cluster as a finding when every comment comes from
  one platform — that describes that platform's commenters, not your
  audience.
- Inferred themes and human-confirmed themes are kept separate, so a
  confirmed observation is never blurred together with a guess.
- Every limit the layer detects is written into the dashboard **before** the
  conclusions, not in a footnote after them.
