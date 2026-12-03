"""Turn a source draft into platform-native versions.

    python hub/adapt.py                          # adapt every source draft
    python hub/adapt.py content/source/student-ai-economy.md
    python hub/adapt.py --list

Output lands in content/platforms/<slug>/<platform>.md.

The adapter moves and reframes; it never invents. Where a platform needs a
human (Zhihu needs a real Chinese rewrite), the output says so instead of
shipping something hollow.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from adapters.adapt import CONTENT_DIR, prune_orphans, write_drafts  # noqa: E402
from adapters.common import ROOT  # noqa: E402

SOURCE_DIR = os.path.join(CONTENT_DIR, "source")


def list_sources() -> list:
    if not os.path.isdir(SOURCE_DIR):
        return []
    return [os.path.join(SOURCE_DIR, f) for f in sorted(os.listdir(SOURCE_DIR))
            if f.endswith(".md")]


def main() -> int:
    ap = argparse.ArgumentParser(description="Adapt a source draft per platform")
    ap.add_argument("source", nargs="?", help="source file (default: all)")
    ap.add_argument("--list", action="store_true", help="list source drafts")
    args = ap.parse_args()

    if args.list:
        for p in list_sources():
            print(p)
        return 0

    sources = [args.source] if args.source else list_sources()
    if not sources:
        print(f"no source drafts in {SOURCE_DIR}")
        return 1

    for src in sources:
        if not os.path.exists(src):
            print(f"not found: {src}")
            continue
        result = write_drafts(src)
        print(f"\n{os.path.basename(src)} -> {result['dir']}")
        for platform, path in result["files"].items():
            with open(path, encoding="utf-8") as fh:
                body = fh.read()
            status = "ready"
            for line in body.splitlines()[:12]:
                if line.startswith("status:"):
                    status = line.split(":", 1)[1].strip()
                    break
            print(f"  {platform:>10}  {status:>12}  {path}")

    # Clean up directories left behind by a source that was renamed.
    for dirname in prune_orphans():
        print(f"\nremoved stale draft directory: {dirname}")

    print("\nNext:")
    print("  python hub/publish.py --plan-only")
    print("  python hub/publish.py --draft content/platforms/<slug>/<platform>.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
