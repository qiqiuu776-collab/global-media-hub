#!/usr/bin/env bash
# Publish site/ to the gh-pages branch, which is what GitHub Pages serves.
#
#   bash publish.sh
#
# GitHub Pages can only publish a branch's root or its /docs folder, and the
# site lives in site/ because the pipeline writes there. So the site is split
# out into its own branch, at the root, and Pages is pointed at that branch.
#
# This uses git subtree rather than a GitHub Actions workflow: no runner, no
# workflow YAML to keep valid, and publishing is one command.
#
# After the first run, enable it once in the repo settings:
#   Settings -> Pages -> Source: Deploy from a branch
#   Branch: gh-pages, folder: / (root)

set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -d site ]]; then
  echo "site/ not found — run this from the repo root" >&2
  exit 1
fi

echo "-> regenerating site/data/*.json"
python hub/export.py >/dev/null

echo "-> splitting site/ into the gh-pages branch"
git subtree split --prefix=site -b gh-pages

echo "-> pushing gh-pages"
git push origin gh-pages --force

echo
echo "Published. If this is the first run, set Pages source to branch"
echo "'gh-pages' with folder '/ (root)' in the repository settings."
