#!/usr/bin/env bash
# gathers the docs site's pages into .docs-build/ for mkdocs (mkdocs.yml). docs/ itself is left as it is:
# docs/HELP.md is also built into the app, so its links stay as they are on GitHub and are fixed here, in the copy
set -euo pipefail
cd "$(dirname "$0")/.."
out=.docs-build
rm -rf "$out" && mkdir -p "$out"

cp -r docs/. "$out/"
cp frontend/public/favicon.png "$out/favicon.png"

# home page: the README, with links that point into docs/ made relative to the site
sed -e 's#](docs/#](#g' \
    -e 's#src="docs/#src="#g' \
    -e 's#](CHANGELOG.md)#](changelog.md)#g' \
    -e 's#^<details>$#<details markdown="1">#' \
    README.md > "$out/index.md"

cp CHANGELOG.md "$out/changelog.md"

# docs that link back up to the README or the changelog
for f in "$out"/*.md; do
  sed -i -e 's#](\.\./README\.md#](index.md#g' -e 's#](\.\./CHANGELOG\.md#](changelog.md#g' "$f"
done
