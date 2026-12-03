"""L3 — semantic reader analysis.

What readers actually said, clustered into themes.

This is the layer that answers "what should I write next", and it works on a
different kind of evidence from the metric layers: not counts, but language.
A thousand impressions say a piece was seen. A comment says what was wrong
with it.

Why it matters for topic selection: the questions readers ask in comments
are the questions the piece did not answer. Clustering them turns a comment
thread into a list of candidate follow-up pieces.

How themes are derived, in order of preference:
  1. Explicit tagging. A human or a review pass sets `theme` on a comment.
     Highest confidence, no guessing.
  2. Unsupervised clustering over comment text. Works with no labels, no
     API key, no cost. Themes are named from the most distinctive terms in
     each cluster.
  3. Nothing. If there are fewer than three comments, the layer reports
     that rather than inventing a theme from two sentences.

Method 2 is deliberately simple and deliberately local: TF-IDF over unigrams
and bigrams, cosine similarity, greedy agglomerative clustering. It is not
state of the art, and it does not pretend to be. It is reproducible, runs in
a second, costs nothing, and does not send reader text to a third party.
"""

from __future__ import annotations

import math
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapters.common import ROOT, now_iso  # noqa: E402

DB_PATH = os.path.join(ROOT, "hub", "data", "hub.db")

STOPWORDS = set("""
a about after all also an and any are as at be because been before being but by
can could did do does doing done down each even every few for from further
had has have having he her here hers him his how i if in into is it its itself
just me more most my no nor not now of off on once only or other our ours out
over own same she so some such than that the their theirs them then there these
they this those through to too under until up very was we were what when where
which while who whom why will with would you your yours
one two three like really think know say said get got make made want thing
things lot going good great bad also much many people time way see look use
used using try trying new old first last right well back still even
""".split())

# Words that are common in this project's subject matter and would otherwise
# dominate every cluster, making the clusters indistinguishable from each
# other.
DOMAIN_STOP = set("""
ai student students subscription subscribe price cost money pay paid free
chatgpt claude gemini openai model models tool tools platform platforms
""".split())

TOKEN_RE = re.compile(r"[a-z][a-z'-]{1,}")
QUESTION_RE = re.compile(r"\?\s*$")


def tokenize(text: str) -> list:
    text = (text or "").lower()
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    toks = TOKEN_RE.findall(text)
    return [t for t in toks
            if t not in STOPWORDS and t not in DOMAIN_STOP and len(t) > 2]


def tokenize_with_bigrams(text: str) -> list:
    toks = tokenize(text)
    grams = list(toks)
    grams.extend(f"{a} {b}" for a, b in zip(toks, toks[1:]))
    return grams


def is_question(text: str) -> bool:
    return bool(QUESTION_RE.search((text or "").strip()))


def load_comments(conn) -> list:
    rows = conn.execute("""
        SELECT e.id, e.platform_id, e.post_id, e.observed_at, e.author,
               e.text, e.kind, e.sentiment, e.theme, e.method,
               p.title AS post_title, p.platform_id AS post_platform
        FROM engagement_log e
        LEFT JOIN posts p ON p.id = e.post_id
        ORDER BY e.observed_at
    """).fetchall()
    return [dict(r) for r in rows]


def cluster_comments(comments: list, threshold: float = 0.22,
                     max_clusters: int = 8) -> list:
    """Greedy agglomerative clustering over TF-IDF cosine similarity.

    Comments are vectors of tf-idf weights over unigrams and bigrams.
    Two comments join a cluster when their cosine similarity clears the
    threshold. The threshold is the only tunable knob; 0.22 puts comments
    about the same specific thing together while keeping comments about
    different things apart.
    """
    if len(comments) < 3:
        return []

    docs = [tokenize_with_bigrams(c["text"]) for c in comments]
    df = Counter()
    for doc in docs:
        df.update(set(doc))
    n = len(docs)

    def vec(doc):
        tf = Counter(doc)
        return {t: (count / len(doc)) * math.log(n / (1 + df[t]))
                for t, count in tf.items() if df[t] > 0}

    vectors = [vec(d) for d in docs]

    def cosine(a, b):
        if len(a) > len(b):
            a, b = b, a
        dot = sum(v * b.get(k, 0.0) for k, v in a.items())
        if not dot:
            return 0.0
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    clusters = []  # list of (centroid, [indices])
    for idx, v in enumerate(vectors):
        best, best_score = None, threshold
        for ci, (centroid, members) in enumerate(clusters):
            score = cosine(v, centroid)
            if score > best_score:
                best, best_score = ci, score
        if best is None:
            clusters.append((dict(v), [idx]))
        else:
            centroid, members = clusters[best]
            members.append(idx)
            # Recompute centroid as the mean of member vectors.
            keys = set(centroid) | set(v)
            merged = {k: (centroid.get(k, 0.0) * (len(members) - 1)
                          + v.get(k, 0.0)) / len(members) for k in keys}
            clusters[best] = (merged, members)

    out = []
    for centroid, members in clusters:
        # Name the cluster by its most distinctive terms: highest tf-idf among
        # the member documents, weighted by how often the term appears
        # across members (so a term in every member is more likely to be what
        # the cluster is about).
        weights = defaultdict(float)
        for i in members:
            for term, val in vectors[i].items():
                weights[term] += val
        terms = sorted(weights.items(), key=lambda kv: -kv[1])
        terms = [t for t, _ in terms if " " not in t][:6]
        label = ", ".join(terms[:3]) if terms else "(no distinctive terms)"

        member_comments = [comments[i] for i in members]
        questions = [c for c in member_comments if is_question(c["text"])]
        out.append({
            "label": label,
            "terms": terms,
            "size": len(members),
            "questions": len(questions),
            "question_ratio": (round(len(questions) / len(member_comments) * 100, 1)
                               if member_comments else None),
            "members": [{
                "author": c.get("author"),
                "text": c["text"],
                "post_title": c.get("post_title"),
                "platform_id": c.get("platform_id"),
                "observed_at": c.get("observed_at"),
                "is_question": is_question(c["text"]),
                "theme": c.get("theme"),
            } for c in member_comments],
        })

    out.sort(key=lambda c: -c["size"])
    return out[:max_clusters]


def l3_semantic(conn) -> dict:
    comments = load_comments(conn)
    if not comments:
        return {
            "generated_at": now_iso(),
            "status": "no_data",
            "message": "no reader comments collected yet",
            "comments": 0,
            "sources": {
                "substack": "no public comment API — needs a session cookie, "
                            "or paste comments into a manual snapshot",
                "reddit": "official API — full comment access",
                "linkedin": "no read API — paste comments manually",
            },
        }

    tagged = [c for c in comments if c.get("theme")]
    untagged = [c for c in comments if not c.get("theme")]

    clusters = cluster_comments(untagged)

    # Themes the reader asked about but nobody answered, aggregated across
    # clusters. This is the part that points at the next piece.
    open_questions = []
    for c in comments:
        if is_question(c["text"]):
            open_questions.append({
                "author": c.get("author"),
                "text": c["text"],
                "post_title": c.get("post_title"),
                "platform_id": c.get("platform_id"),
                "observed_at": c.get("observed_at"),
                "theme": c.get("theme"),
            })

    by_platform = Counter(c.get("platform_id") for c in comments)
    question_rate = (round(len(open_questions) / len(comments) * 100, 1)
                     if comments else None)

    return {
        "generated_at": now_iso(),
        "status": "ok" if len(comments) >= 3 else "insufficient",
        "comments": len(comments),
        "tagged": len(tagged),
        "untagged": len(untagged),
        "by_platform": dict(by_platform),
        "question_rate_pct": question_rate,
        "open_questions": open_questions,
        "clusters": clusters,
        "limits": _limits(comments, clusters),
    }


def _limits(comments: list, clusters: list) -> list:
    limits = []
    n = len(comments)
    if n < 3:
        limits.append(f"only {n} comment(s) — too few to find themes. "
                      f"Themes need at least three.")
    elif n < 10:
        limits.append(f"{n} comments is a small sample. Clusters are a "
                      f"starting point, not a finding.")
    platforms = set(c.get("platform_id") for c in comments)
    if len(platforms) < 2:
        limits.append("comments come from a single platform — this describes "
                      "that platform's commenters, not your whole audience")
    if not clusters:
        limits.append("no cluster formed: the comments do not converge on a "
                      "shared subject")
    if not any(c.get("theme") for c in comments):
        limits.append("no comments are manually tagged, so every theme here "
                      "is inferred from word patterns rather than confirmed")
    return limits


def analyse_l3(conn=None) -> dict:
    """A connection passed in belongs to the caller and is not closed here."""
    owned = conn is None
    if owned:
        if not os.path.exists(DB_PATH):
            return {"status": "no_database", "message": f"no database at {DB_PATH}"}
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
    result = l3_semantic(conn)
    if owned:
        conn.close()
    return result


if __name__ == "__main__":
    import json
    print(json.dumps(analyse_l3(), ensure_ascii=False, indent=2))
