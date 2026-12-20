#!/usr/bin/env bash
# gathers the docs site's pages into .docs-build/ for mkdocs (mkdocs.yml). docs/ itself is left as it is:
# docs/HELP.md is also built into the app, so its links stay as they are on GitHub and are fixed here, in the copy
set -euo pipefail
cd "$(dirname "$0")/.."
out=.docs-build
rm -rf "$out" && mkdir -p "$out"

cp -r docs/. "$out/"
cp frontend/public/favicon.png frontend/public/logo.png "$out/"

# home page: the README, with links that point into docs/ made relative to the site and deploy/ links sent to GitHub
sed -e 's#](docs/#](#g' \
    -e 's#src="docs/#src="#g' \
    -e 's#](CHANGELOG.md)#](changelog.md)#g' \
    -e 's#](deploy/#](https://github.com/baxr6/NFIForge/blob/main/deploy/#g' \
    -e 's#^<details>$#<details markdown="1">#' \
    README.md > "$out/index.md"

cp CHANGELOG.md "$out/changelog.md"

# docs that link back up to the README or the changelog
for f in "$out"/*.md; do
  sed -i -e 's#](\.\./README\.md#](index.md#g' -e 's#](\.\./CHANGELOG\.md#](changelog.md#g' "$f"
done

# search titles and descriptions, kept here so the files stay plain on GitHub and in the app (overrides/main.html)
front() {
  printf -- '---\nseo_title: "%s"\ndescription: "%s"\n---\n\n' "$2" "$3" | cat - "$out/$1" > "$out/$1.tmp"
  mv "$out/$1.tmp" "$out/$1"
}
front index.md "NFIForge: self-hosted dashboard for freqtrade bots" \
  "Monitor all your freqtrade bots on one screen: positions, P&L, risk, funding, signal radar and phone alerts. Self-hosted."
front HELP.md "NFIForge help: using the freqtrade dashboard" \
  "How to use NFIForge page by page: bots, positions, analytics, alerts, settings and BTCGate."
front BTCGATE.md "BTCGate market monitor in NFIForge" \
  "BTCGate labels every coin your freqtrade bots trade: turbulence, trend, volume and open interest spikes."
front ORDERFLOW.md "Order flow page: footprint and order book - NFIForge" \
  "The NFIForge order flow page: footprint chart and order book for one pair, from free exchange data."
front SHARING.md "Sharing, viewer access and CSV export - NFIForge" \
  "NFIForge share links without amounts, viewer accounts, and CSV or Excel export."
front MULTI_BOT.md "Monitor several freqtrade bots on one screen - NFIForge" \
  "One dashboard for all your freqtrade bots: a tab per bot, risk, funding and alerts, local or on other machines."
front PHONE_ALERTS.md "Phone alerts for freqtrade bots: down, stuck, liquidation - NFIForge" \
  "Push alerts to your phone when a freqtrade bot goes down, gets stuck or a trade nears liquidation, even with the app closed."
front FREQUI.md "NFIForge and FreqUI: freqtrade dashboards compared" \
  "What FreqUI, FTUI and NFIForge each do, and when to use which. NFIForge runs next to FreqUI on the same REST API."
front changelog.md "NFIForge changelog" \
  "Every NFIForge release and what changed in it."
