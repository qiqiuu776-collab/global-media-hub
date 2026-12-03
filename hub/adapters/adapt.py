"""Content adapter — one source draft, six platform-native versions.

The problem this solves: the same research cannot be pasted into six
platforms. A Substack post wants 1,500 words with citations. A LinkedIn
post wants 200 words that make a professional claim. An X post wants 280
characters and one idea. A Reddit thread wants a genuine question with no
link. A Threads post wants 400 characters. A Zhihu article wants 1,000
Chinese characters with a different argument framing.

So each source draft declares its facts once, and each platform adapter
decides how to express them within that platform's constraints.

Source format (Markdown with a YAML-ish front block):

    ---
    title: The Student AI Economy
    slug: student-ai-economy
    topic: ai-economy
    language: en
    canonical: https://your-name.substack.com/p/the-student-ai-economy
    ---

    # The Student AI Economy

    Body text, with references to sources by key:

    The Alberta survey found that 19% had paid access [alberta].
    Retention for AI apps sits at 21.1% [revenuecat].

    ## Sources

    [alberta]: University of Alberta Students' Union, Student AI Priorities
    Survey Winter 2026, n=1503. https://...
    [revenuecat]: RevenueCat, State of Subscription Apps 2026.
    https://...

The adapter then emits per-platform files under content/platforms/.

Design rules:
  - The adapter never invents a fact. It can only move, trim, or re-frame
    what is in the source.
  - Every platform file records the constraints it was written under, so a
    human reviewer can see why it is shaped the way it is.
  - A platform that cannot be satisfied from the source (too little material,
    or a language the source does not cover) produces a file marked
    `needs_input` rather than a hollow draft.
"""

from __future__ import annotations

import os
import re
import textwrap

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CONTENT_DIR = os.path.join(ROOT, "content")
PLATFORMS_DIR = os.path.join(CONTENT_DIR, "platforms")

# Character limits and structural rules, taken from each platform's actual
# constraints as of 2026-12. These are the rules the adapter enforces.
LIMITS = {
    "threads": {
        "chars": 500,          # Meta: text posts capped at 500 characters
        "langs": ["zh-Hans", "zh-Hant", "en"],
        "note": "500 characters, UTF-8 bytes counted by Meta — emoji cost more",
    },
    "x": {
        "chars": 280,          # free accounts: 280 characters, weighted
        "langs": ["en"],
        "note": "280 characters on the free tier; long posts are a paid "
                "feature, and every character is read on a phone",
    },
    "linkedin": {
        "chars": 3000,         # generous; the real limit is attention
        "langs": ["en"],
        "note": "aim for 150–300 words; the first two lines carry the click",
    },
    "reddit": {
        "chars": 40000,
        "langs": ["en"],
        "note": "no link in the body; lead with a question, not a pitch",
    },
    "substack": {
        "chars": 100000,
        "langs": ["en"],
        "note": "long-form; the argument carries the piece",
    },
    "zhihu": {
        "chars": 100000,
        "langs": ["zh-Hans"],
        "note": "800–1000 Chinese characters; rewrite, do not translate",
    },
}


def parse_front_matter(text: str) -> tuple[dict, str]:
    """Split a leading `---` block from the body.

    Deliberately not a YAML parser — the front block is a flat key: value
    list, and pulling in a dependency for six keys is not worth it.
    """
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    block = text[3:end]
    body = text[end + 4:].lstrip("\n")
    meta = {}
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        meta[key.strip()] = val.strip().strip('"').strip("'")
    return meta, body


def parse_sources(body: str) -> tuple[str, dict]:
    """Pull the trailing `## Sources` block out of the body."""
    match = re.search(r"^##\s+Sources\s*$(.*)$", body, re.MULTILINE | re.DOTALL)
    if not match:
        return body, {}
    content = body[: match.start()].rstrip()
    block = match.group(1)
    sources = {}
    for line in block.splitlines():
        m = re.match(r"^\[([^\]]+)\]:\s*(.+)$", line.strip())
        if m:
            sources[m.group(1)] = m.group(2).strip()
    return content, sources


def _clean_inline(chunk: str) -> str:
    """Remove markdown inline syntax from one paragraph.

    Bare reference markers like [alberta] point at the Sources block. On a
    short post there is no Sources block, so the marker would just be noise.
    Drop it; the long-form version keeps the full list.
    """
    chunk = re.sub(r"\*\*(.+?)\*\*", r"\1", chunk)
    chunk = re.sub(r"\*(.+?)\*", r"\1", chunk)
    chunk = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", chunk)
    chunk = re.sub(r"\s*\[[a-z0-9_-]+\]", "", chunk, flags=re.IGNORECASE)
    chunk = re.sub(r"^\s*[-*]\s+", "", chunk)
    return chunk.strip()


def prose_paragraphs(markdown_body: str) -> list:
    """Paragraphs of actual prose, with headings removed.

    Headings are identified structurally (a line starting with #) rather than
    by guessing from length. Guessing breaks the moment a real paragraph is
    short, and it silently swallowed the title on the first run — which
    produced drafts that were nothing but the title.

    Hard line wrapping is undone here too. A paragraph is a semantic unit;
    the line breaks in the source are typesetting, and carrying them into a
    500-character post would break words across lines.
    """
    lines = []
    for line in markdown_body.splitlines():
        if re.match(r"^\s*#{1,6}\s", line):
            continue
        lines.append(line)

    blocks = re.split(r"\n\s*\n", "\n".join(lines))
    paras = []
    for block in blocks:
        chunk = " ".join(ln.strip() for ln in block.splitlines() if ln.strip())
        chunk = _clean_inline(chunk)
        if chunk:
            paras.append(chunk)
    return paras


def count_chars(text: str) -> int:
    return len(text.strip())


def fits(text: str, platform: str) -> bool:
    return count_chars(text) <= LIMITS[platform]["chars"]


def build_drafts(source_path: str) -> dict:
    """Produce a platform draft for every platform the source can support."""
    with open(source_path, "r", encoding="utf-8") as fh:
        raw = fh.read()

    meta, body = parse_front_matter(raw)
    content, sources = parse_sources(body)

    title = meta.get("title", "Untitled")
    lang = meta.get("language", "en")

    drafts = {}

    for platform, rules in LIMITS.items():
        # Zhihu is the exception to the language gate. The source is in
        # English and the Zhihu piece will be in Chinese, but that is the
        # point: the adapter hands the writer the argument skeleton and
        # marks the file as needing a real rewrite. Without the exception
        # the Zhihu brief would be empty, which is useless.
        if lang not in rules["langs"] and platform != "zhihu":
            drafts[platform] = {
                "status": "needs_input",
                "reason": f"source language '{lang}' is not supported here "
                          f"(this platform wants {'/'.join(rules['langs'])})",
                "title": title,
            }
            continue

        if platform == "threads":
            drafts[platform] = _threads_draft(title, content, meta)
        elif platform == "linkedin":
            drafts[platform] = _linkedin_draft(title, content, meta)
        elif platform == "x":
            drafts[platform] = _x_draft(title, content, meta)
        elif platform == "reddit":
            drafts[platform] = _reddit_draft(title, content, meta)
        elif platform == "substack":
            drafts[platform] = _substack_draft(title, content, meta, sources)
        elif platform == "zhihu":
            drafts[platform] = _zhihu_draft(title, content, meta)

    return drafts


def _header(platform: str, meta: dict, title: str, status: str = "ready") -> str:
    rules = LIMITS[platform]
    return textwrap.dedent(f"""\
        ---
        platform: {platform}
        status: {status}
        title: {title}
        topic: {meta.get('topic', '')}
        language: {meta.get('language', 'en')}
        canonical: {meta.get('canonical', '')}
        char_limit: {rules['chars']}
        constraint: {rules['note']}
        ---
        """)


def _threads_draft(title: str, content: str, meta: dict) -> dict:
    """Threads: 500 characters, no room for structure. One claim, one hook.

    A Threads post that tries to cover everything says nothing, so we take the
    opening claim and enough following prose to make it worth reading — not
    a summary, and not a bare question with no substance under it.
    """
    paras = prose_paragraphs(content)
    if not paras:
        return {"status": "needs_input", "title": title,
                "reason": "source has no prose paragraphs to draw from"}

    limit = LIMITS["threads"]["chars"]
    parts = [paras[0]]
    used = len(paras[0])
    for p in paras[1:]:
        # Leave room for an ellipsis and a little breathing space.
        if used + len(p) + 2 > limit - 40:
            break
        parts.append(p)
        used += len(p) + 2

    candidate = "\n\n".join(parts)
    if len(candidate) > limit:
        candidate = candidate[: limit - 1].rsplit(" ", 1)[0] + "…"

    return {
        "status": "ready" if fits(candidate, "threads") else "needs_trim",
        "title": title,
        "text": candidate,
        "chars": count_chars(candidate),
    }


def _x_draft(title: str, content: str, meta: dict) -> dict:
    """X: 280 characters, one idea, no room to qualify anything.

    A post that tries to carry the whole argument ends up carrying none of
    it, and the qualification is what makes the piece worth reading — so
    the question becomes the post. The body is dropped entirely and the
    claim stands on its own, because that is the format a reader on a
    phone can actually absorb.

    The published version of this piece shows the shape: the question
    first, three short lines of context, no link, no source list. The
    sources live in the Substack post; the link goes in a reply.
    """
    paras = prose_paragraphs(content)
    if not paras:
        return {"status": "needs_input", "title": title,
                "reason": "source has no prose paragraphs to draw from"}

    question = meta.get("question") or title
    limit = LIMITS["x"]["chars"]

    # The opening claim is the hook; the second paragraph is usually the
    # qualification that makes it interesting. Two paragraphs is usually
    # already over 280 characters, so they are fitted and trimmed.
    parts = [question]
    used = len(question)
    for p in paras[:2]:
        if used + len(p) + 2 > limit - 20:
            break
        parts.append(p)
        used += len(p) + 2

    candidate = "\n\n".join(parts)
    if len(candidate) > limit:
        candidate = candidate[: limit - 1].rsplit(" ", 1)[0] + "…"

    return {
        "status": "ready" if fits(candidate, "x") else "needs_trim",
        "title": question,
        "text": candidate,
        "chars": count_chars(candidate),
        "note": "no link in the body — put it in the first reply, and keep "
                "the sources in the Substack version",
    }


def _linkedin_draft(title: str, content: str, meta: dict) -> dict:
    """LinkedIn: professional audience, one argument, data as support.

    The first two lines are what shows before "see more", so the opening
    must carry the claim by itself. The opening paragraph is used once, not
    repeated as both hook and body.
    """
    paras = prose_paragraphs(content)
    if not paras:
        return {"status": "needs_input", "title": title,
                "reason": "source has no prose paragraphs to draw from"}

    opening = paras[0]
    body = paras[1:4]
    candidate = "\n\n".join([opening] + body)
    if count_chars(candidate) > LIMITS["linkedin"]["chars"]:
        candidate = candidate[: LIMITS["linkedin"]["chars"] - 1].rsplit(" ", 1)[0] + "…"
    return {
        "status": "ready" if fits(candidate, "linkedin") else "needs_trim",
        "title": title,
        "text": candidate,
        "chars": count_chars(candidate),
    }


def _reddit_draft(title: str, content: str, meta: dict) -> dict:
    """Reddit: a question, not a link.

    The handover doc is explicit that Reddit is for participating, not
    distributing. So the title becomes a genuine question drawn from the
    piece's own claim, and the body gives context plus a real ask. No
    canonical link in the body.
    """
    paras = prose_paragraphs(content)
    if not paras:
        return {"status": "needs_input", "title": title,
                "reason": "source has no prose paragraphs to draw from"}

    # Turn the title into an actual question. "Title — what do you think?"
    # reads like a template; a question drawn from the claim reads like a
    # person asking something.
    core = title.split(":")[0].strip()
    question = meta.get("question")
    if not question:
        question = f"{core} — worth paying for, or not?"

    context = paras[0]
    if len(paras) > 1:
        context += "\n\n" + paras[1]

    return {
        "status": "ready",
        "title": question,
        "text": context,
        "chars": count_chars(context),
        "note": "no link in body — check subreddit rules before posting",
    }


def _substack_draft(title: str, content: str, meta: dict, sources: dict) -> dict:
    """Substack: the canonical version. Nothing to adapt."""
    src = ""
    if sources:
        src = "\n\n## Sources\n\n" + "\n".join(
            f"[{k}]: {v}" for k, v in sources.items()
        )
    return {
        "status": "ready",
        "title": title,
        "text": content + src,
        "chars": count_chars(content),
        "note": "canonical version — publish this one",
    }


def _zhihu_draft(title: str, content: str, meta: dict) -> dict:
    """Zhihu: rewrite, do not translate.

    The adapter cannot translate. What it can do is hand the Chinese writer
    the facts, the boundary notes and the argument skeleton, and mark the
    draft as needing a real Chinese rewrite. Doing that honestly is better
    than shipping a mechanical translation.

    The brief is deliberately left in English. A Zhihu piece is not a
    translation of the English one — it is a different argument for a
    different reader, and the writer needs the substance, not a word-for-word
    rendering they would be tempted to paste.
    """
    return {
        "status": "needs_input",
        "title": title,
        "reason": "Zhihu version must be rewritten in Chinese, not translated. "
                  "Use the argument skeleton below as the brief.",
        "skeleton": "\n\n".join(prose_paragraphs(content)),
        "note": LIMITS["zhihu"]["note"],
    }


def write_drafts(source_path: str, out_dir: str = PLATFORMS_DIR) -> dict:
    """Write one file per platform under content/platforms/<slug>/."""
    meta, _ = parse_front_matter(open(source_path, encoding="utf-8").read())
    slug = meta.get("slug") or re.sub(r"[^a-z0-9]+", "-", meta.get("title", "draft").lower())
    target = os.path.join(out_dir, slug)
    os.makedirs(target, exist_ok=True)

    drafts = build_drafts(source_path)
    written = {}
    for platform, d in drafts.items():
        if d["status"] == "needs_input":
            content = _header(platform, meta, d["title"], d["status"]) + \
                "\n".join([
                    f"REASON: {d.get('reason', '')}",
                    "",
                    "BRIEF:",
                    d.get("skeleton", d.get("text", "")),
                    "",
                    "---",
                    f"NOTE: {d.get('note', '')}",
                ])
        else:
            content = _header(platform, meta, d["title"], d["status"]) + \
                d.get("text", "")
        path = os.path.join(target, f"{platform}.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        written[platform] = path

    # Record which source produced this directory. Without it, renaming a
    # source's slug leaves the old directory behind as an orphan, and the
    # draft queue then shows two versions of the same piece.
    with open(os.path.join(target, ".source"), "w", encoding="utf-8") as fh:
        fh.write(os.path.basename(source_path) + "\n")

    return {"slug": slug, "dir": target, "files": written}


def prune_orphans(out_dir: str = PLATFORMS_DIR, source_dir: str = None) -> list:
    """Remove platform directories left behind by a renamed or deleted source.

    A directory is an orphan when it records a source file that no longer
    exists, or when that source now publishes under a different slug. A
    directory written before the `.source` marker existed is judged by its
    canonical URL instead: if no live source claims that URL, nothing owns
    the directory and it is stale.
    """
    if source_dir is None:
        source_dir = os.path.join(CONTENT_DIR, "source")
    if not os.path.isdir(out_dir):
        return []

    live = {}          # source filename → slug
    live_canonicals = set()
    if os.path.isdir(source_dir):
        for fname in os.listdir(source_dir):
            if not fname.endswith(".md"):
                continue
            path = os.path.join(source_dir, fname)
            meta, _ = parse_front_matter(open(path, encoding="utf-8").read())
            slug = meta.get("slug") or re.sub(
                r"[^a-z0-9]+", "-", meta.get("title", "draft").lower())
            live[fname] = slug
            if meta.get("canonical"):
                live_canonicals.add(meta["canonical"].rstrip("/"))

    import shutil
    removed = []
    for dirname in sorted(os.listdir(out_dir)):
        d = os.path.join(out_dir, dirname)
        if not os.path.isdir(d):
            continue

        marker = os.path.join(d, ".source")
        if os.path.exists(marker):
            fname = open(marker, encoding="utf-8").read().strip()
            if fname not in live or live[fname] != dirname:
                shutil.rmtree(d)
                removed.append(dirname)
            continue

        # No marker — an older directory. Judge it by its canonical URL.
        canonicals = set()
        for fname in os.listdir(d):
            if not fname.endswith(".md"):
                continue
            try:
                meta, _ = parse_front_matter(
                    open(os.path.join(d, fname), encoding="utf-8").read())
            except OSError:
                continue
            if meta.get("canonical"):
                canonicals.add(meta["canonical"].rstrip("/"))
        if canonicals and not (canonicals & live_canonicals):
            shutil.rmtree(d)
            removed.append(dirname)
    return removed
