"""End-to-end pipeline test with the network stubbed out.

    python hub/_e2e.py

Runs the real code path — collect, analyse, export — against a fixture
database, and asserts the things that broke during development:

  - a borrowed connection is not closed by the analysis layer
  - a collector that reports a gap does not abort the run
  - the exported JSON has the shape the dashboard reads
  - a metric the platform did not expose stays absent, never zero
"""

import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import adapters.common as common  # noqa: E402

FIXTURE_POST = {
    "id": 227466728,
    "title": "Are students getting their money's worth?",
    "canonical_url": "https://x.substack.com/p/are-students",
    "post_date": "2026-12-02T06:21:30.977Z",
    "reaction_count": 3,
    "comment_count": 0,
    "restack_count": 1,
}

FIXTURE_COMMENTS = {
    "comments": [
        {"id": "c1", "body": "Which survey was this? I cannot find the Alberta one.",
         "createdAt": "2026-12-02T10:00:00Z", "author": {"name": "Jane"},
         "replies": []},
        {"id": "c2", "body": "The Alberta survey is a good read. The paywalled version has the sample size.",
         "createdAt": "2026-12-02T11:00:00Z", "author": {"name": "Bob"},
         "replies": []},
        {"id": "c3", "body": "Which survey did they use for the retention numbers?",
         "createdAt": "2026-12-02T12:00:00Z", "author": {"name": "Cara"},
         "replies": []},
        {"id": "c4", "body": "Great piece. The Maverick case really landed for me.",
         "createdAt": "2026-12-02T13:00:00Z", "author": {"name": "Dan"},
         "replies": []},
    ]
}

# A published Pulse article carries its engagement counters in the page's
# own schema.org metadata. This is what the public half of LinkedIn reads.
FIXTURE_PULSE_HTML = """<html><head>
<script type="application/ld+json">
{"@context":"http://schema.org","@type":"Article",
 "name":"Are students getting your money's worth from AI?",
 "commentCount":4,
 "interactionStatistic":[
   {"@type":"InteractionCounter",
    "interactionType":"http://schema.org/LikeAction",
    "userInteractionCount":11},
   {"@type":"InteractionCounter",
    "interactionType":"http://schema.org/CommentAction",
    "userInteractionCount":4}],
 "datePublished":"2026-12-02T06:36:31.000+00:00",
 "author":{"@type":"Person","name":"Lyndra Liu",
   "interactionStatistic":{"@type":"InteractionCounter",
     "interactionType":"https://schema.org/FollowAction","name":"Followers",
     "userInteractionCount":0}}}
</script></head><body>article</body></html>"""

FIXTURE_TWEET = {
    "__typename": "Tweet",
    "favorite_count": 2,
    "conversation_count": 1,
    "created_at": "2026-12-02T06:43:39.000Z",
    "lang": "en",
    "id_str": "2128017233020645645",
    "text": "Are students actually getting value from AI subscriptions?",
    "user": {"id_str": "1973206711956807681", "name": "Lyndra Liu",
             "screen_name": "qiqiuu77"},
}

failures = []


def check(label, condition, detail=""):
    if condition:
        print(f"  ok    {label}")
    else:
        failures.append(label)
        print(f"  FAIL  {label} {detail}")


def fake_get(url, headers=None, timeout=25, raw=False):
    if "linkedin.com/pulse" in url:
        return FIXTURE_PULSE_HTML.encode("utf-8")
    if "syndication.twimg.com" in url:
        return FIXTURE_TWEET
    if "x.com/qiqiuu77" in url:
        return (b'<html><a href="/qiqiuu77/status/2128017233020645645">'
                b'post</a></html>')
    if "publication" in url:
        return {"subscriber_count": 42, "paid_subscriber_count": 0}
    if "/comments" in url:
        return FIXTURE_COMMENTS
    return {"posts": [FIXTURE_POST]}


def main():
    tmp = tempfile.mkdtemp(prefix="gmh-e2e-")
    try:
        return run(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(tmp):
    common.http_get = fake_get
    import analyse as analyse_mod
    import collect as collect_mod
    import export as export_mod
    import l3_semantic

    collect_mod.DB_PATH = os.path.join(tmp, "hub.db")
    export_mod.DB_PATH = os.path.join(tmp, "hub.db")
    analyse_mod.DB_PATH = os.path.join(tmp, "hub.db")
    l3_semantic.DB_PATH = os.path.join(tmp, "hub.db")
    export_mod.DATA_DIR = os.path.join(tmp, "data")

    # --- collect ---------------------------------------------------------
    print("\ncollect")
    conn = collect_mod.connect()
    conn.close()
    check("schema applied", os.path.exists(collect_mod.DB_PATH))

    # Insert a post and a metric directly, the way a collector would.
    conn = collect_mod.connect()
    pid = collect_mod.upsert_post(conn, {
        "platform_id": "substack", "external_id": "227466728",
        "url": FIXTURE_POST["canonical_url"], "title": FIXTURE_POST["title"],
        "format": "longform", "language": "en", "topic": "ai-economy",
        "published_at": FIXTURE_POST["post_date"], "method": "api",
    })
    collect_mod.insert_metrics(conn, [{
        "post_id": pid, "collected_at": "2026-12-02T22:00:00Z", "method": "api",
        "likes": 3, "comments": 0, "restacks": 1,
        # impressions deliberately absent — the platform did not expose it
    }], {})
    n = collect_mod.insert_comments(conn, [{
        "platform_id": "substack", "post_id": pid, "author": "Jane",
        "text": "Which survey was this?", "kind": "comment",
        "observed_at": "2026-12-02T22:00:00Z", "method": "api",
    }])
    conn.commit()
    check("comment stored", n == 1, f"got {n}")
    conn.close()

    # --- borrowed connection must survive the analysis layer -------------
    print("\nanalyse")
    conn = collect_mod.connect()
    result = analyse_mod.analyse(conn)
    check("analyse did not close the borrowed connection",
          conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0] == 1)
    check("l2 status ok", result["l2"]["status"] == "ok", result["l2"].get("message"))

    l3 = l3_semantic.analyse_l3(conn)
    check("l3 does not close the borrowed connection",
          conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0] == 1)
    conn.close()

    # --- a gap must not be an error ---------------------------------------
    print("\ngap handling")
    gap = {"error": "reddit config missing: client_id, client_secret"}
    check("missing config is a gap", collect_mod._is_gap(gap))
    check("cookie refusal is a gap",
          collect_mod._is_gap({"error": "subscriber count is behind a session cookie"}))
    check("a real failure is not a gap",
          not collect_mod._is_gap({"error": "HTTPError 400: Bad Request"}))

    # --- topic lookup joins the API half to the source half ---------------
    print("\ntopic lookup")
    from adapters.common import lookup_topic, topic_map
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "..", "content", "source")
    src = os.path.normpath(src)
    real_map = topic_map()
    check("source drafts expose a topic map", isinstance(real_map, dict),
          f"got {type(real_map)}")
    if real_map:
        sample_url = ("https://yuelyndraliu.substack.com/p/"
                      "are-students-getting-their-moneys")
        check("a published URL resolves to its topic",
              lookup_topic(sample_url) == "ai-economy",
              f"got {lookup_topic(sample_url)!r}")
        check("a slug resolves to its topic",
              lookup_topic(None, "are-students-getting-their-moneys")
              == "ai-economy")

    # --- the credential-free collectors ----------------------------------
    # Two platforms are measured from their own public endpoints, with no
    # credential at all. The parsing is the part that can break, so it is
    # tested here rather than discovered live.
    print("\npublic collectors")
    from adapters import linkedin_public
    from adapters import x as x_adapter

    li = linkedin_public.collect()
    check("the Pulse collector finds the published article",
          len(li["posts"]) == 1, f"got {len(li['posts'])}")
    if li["posts"]:
        check("the live title wins over the ledger's copy",
              li["posts"][0]["title"]
              == "Are students getting your money's worth from AI?",
              f"got {li['posts'][0]['title']!r}")
    check("the like count is read from the public metadata",
          bool(li["metrics"]) and li["metrics"][0].get("likes") == 11,
          f"got {li['metrics']}")
    check("the comment count is read from the public metadata",
          bool(li["metrics"]) and li["metrics"][0].get("comments") == 4,
          f"got {li['metrics']}")
    # The page renders 0 for a follower count it will not disclose, and a
    # zero that might mean "not disclosed" must not be stored as a number.
    check("a zero follower count is not stored as a measurement",
          not li["audience"], f"got {li['audience']}")

    xt = x_adapter.collect()
    check("the X collector finds the published post",
          len(xt["posts"]) == 1, f"got {len(xt['posts'])}")
    check("the like count is read from the embed endpoint",
          bool(xt["metrics"]) and xt["metrics"][0].get("likes") == 2,
          f"got {xt['metrics']}")
    check("the reply count is read from the embed endpoint",
          bool(xt["metrics"]) and xt["metrics"][0].get("comments") == 1,
          f"got {xt['metrics']}")
    check("a collector that cannot reach its endpoint says so",
          all("error" in e for e in xt["errors"]) if xt["errors"] else True)

    # --- export -----------------------------------------------------------
    print("\nexport")
    rc = export_mod.main()
    check("export exited cleanly", rc == 0, f"rc={rc}")

    for fname in ("metrics.json", "audience.json", "overview.json",
                  "analysis.json", "drafts.json", "blueprint.json"):
        path = os.path.join(export_mod.DATA_DIR, fname)
        check(f"{fname} written", os.path.exists(path))
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                json.load(fh)   # must parse

    # --- the shape the dashboard reads ------------------------------------
    with open(os.path.join(export_mod.DATA_DIR, "metrics.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    check("metrics has posts list", isinstance(m.get("posts"), list))
    check("metrics has totals_by_platform", "totals_by_platform" in m)
    if m.get("posts"):
        post = m["posts"][0]
        for key in ("platform_label", "snapshot_count", "impressions", "likes"):
            check(f"post row has '{key}'", key in post)
        check("unexposed metric is null, not zero",
              post.get("impressions") is None,
              f"got {post.get('impressions')!r}")

    with open(os.path.join(export_mod.DATA_DIR, "analysis.json"), encoding="utf-8") as fh:
        a = json.load(fh)
    check("analysis has l2", "l2" in a)
    check("analysis has l3", "l3" in a)
    check("l2 lists its limits", isinstance(a["l2"].get("limits"), list))
    check("l2 names the missing impression data",
          any("impression" in s for s in a["l2"].get("limits", [])))

    # --- blueprint ---------------------------------------------------------
    with open(os.path.join(export_mod.DATA_DIR, "blueprint.json"), encoding="utf-8") as fh:
        bp = json.load(fh)
    plats = bp.get("platforms", [])
    check("blueprint covers all six platforms", len(plats) == 6,
          f"got {len(plats)}")
    check("every platform states its access level",
          all(p.get("access") for p in plats))
    check("every platform names its metric vocabulary",
          all(p.get("metrics_vocabulary") for p in plats))
    check("every platform states its constraint",
          all(p.get("constraint") for p in plats))
    check("LinkedIn is measured from public metadata, not only by hand",
          any(p["id"] == "linkedin" and p["access"] == "public_read"
              for p in plats))
    check("X is measured from a public endpoint",
          any(p["id"] == "x" and p["access"] == "public_read" for p in plats))

    states = set()
    for p in plats:
        for d in p.get("dimensions", []):
            states.add(d.get("state"))
    check("dimension states are only the three known ones",
          states <= {"filled", "pending", "unavailable"},
          f"got {states}")

    # The three states must mean three different things, and a wall must
    # never be reported as merely pending.
    sub = next((p for p in plats if p["id"] == "substack"), None)
    if sub:
        dims = {d["key"]: d for d in sub["dimensions"]}
        check("a dimension the platform will never expose is 'unavailable'",
              dims.get("subscriber_geography", {}).get("state")
              == "unavailable")
        check("a dimension we could fill is 'pending', not 'unavailable'",
              dims.get("subscribers", {}).get("state") == "pending")
    check("no dimension is left without a state",
          all(d.get("state") for p in plats for d in p.get("dimensions", [])))
    check("filled + pending + unavailable equals the dimension count",
          all(p["filled"] + p["pending"] + p["unavailable"]
              == len(p["dimensions"]) for p in plats))

    # A query that fails must say so. The first version of this query
    # referenced post_metrics.id, which does not exist, and a bare
    # `except sqlite3.Error` turned the failure into "every dimension is
    # pending" — indistinguishable from an honest empty framework.
    check("blueprint reports no query errors",
          not bp.get("errors"), f"got {bp.get('errors')}")

    # The fixture stored likes=3, comments=0 and restacks=1 on a Substack
    # post. Those three dimensions must come back as filled with their
    # real values — a zero is a measurement, not a gap.
    if sub:
        dims = {d["key"]: d for d in sub["dimensions"]}
        check("a stored metric comes back as filled",
              dims.get("reaction_count", {}).get("state") == "filled",
              f"got {dims.get('reaction_count', {}).get('state')}")
        check("the filled dimension carries its real value",
              dims.get("reaction_count", {}).get("value") == 3,
              f"got {dims.get('reaction_count', {}).get('value')}")
        check("a zero is a measurement, not a gap",
              dims.get("comment_count", {}).get("state") == "filled",
              f"got {dims.get('comment_count', {}).get('state')}")
        check("a dimension with no data stays pending",
              dims.get("open_rate", {}).get("state") == "pending")
    check("the framework is not empty when the database has data",
          any(p["filled"] > 0 for p in plats),
          f"filled counts: {[p['filled'] for p in plats]}")

    # --- L3 clustering -----------------------------------------------------
    print("\nL3 clustering")
    l3_rows = [{
        "text": "Which survey was this?",
        "author": "a", "platform_id": "substack", "post_title": "t",
        "observed_at": "2026-12-02T22:00:00Z", "theme": None,
    } for _ in range(4)]
    clusters = l3_semantic.cluster_comments(l3_rows)
    check("four similar comments form one cluster", len(clusters) == 1,
          f"got {len(clusters)}")
    check("fewer than three comments yields no clusters",
          l3_semantic.cluster_comments(l3_rows[:2]) == [])
    check("question detection works",
          l3_semantic.is_question("Which survey was this?")
          and not l3_semantic.is_question("Great piece."))

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
