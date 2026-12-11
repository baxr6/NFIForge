# NFIForge and FreqUI

[FreqUI](https://github.com/freqtrade/frequi) is freqtrade's own web UI. NFIForge is not a replacement for it: it
reads the same REST API and runs next to it. Use FreqUI to run and control bots, backtest and plot strategies; use
NFIForge to watch every bot, its risk and its health from one screen, including on a phone.

| | FreqUI | FTUI | NFIForge |
|---|---|---|---|
| What it is | freqtrade's own web UI, built into the bot | terminal UI (Linux) | self-hosted web dashboard, runs on its own |
| Several bots | yes | yes | yes, a tab per bot plus combined pages |
| Bot control (enter / exit trades, start / stop) | yes | no, monitoring only | off by default, opt-in |
| Backtesting and strategy plots | yes | no | no |
| NFI grind levels and custom trade data | no | no | yes |
| Risk panel: liquidation distance, open book at ±5 to 30 % | no | no | yes |
| Signal radar: why a signal did or didn't trade | no | no | yes |
| Phone push alerts (bot down, close to liquidation, drawdown) | no (freqtrade itself has Telegram) | no | yes |
| Server and container health | no | no | yes |
| Viewer accounts that hide balances | no | no | yes |

Grafana setups need a metrics exporter and dashboards you build yourself. NFIForge needs only the bots' API logins.

## When to use which

- **Running a backtest, plotting a strategy, changing a bot:** FreqUI.
- **Several bots, or leveraged futures:** NFIForge shows every bot's risk, liquidation distance and funding on one
  page.
- **Knowing when something breaks:** NFIForge alerts when a bot is down or stuck, which the bot can't report itself
  (see [Phone alerts](PHONE_ALERTS.md)).
- **Showing results to others:** NFIForge viewer accounts and share links show results in percent, without balances
  (see [Sharing](SHARING.md)).

## Install

If FreqUI already works for a bot, its API is already on and NFIForge can read it. Install NFIForge with Docker or
pipx: see [Install](../README.md#install).

More: [Monitor several bots](MULTI_BOT.md) · [Help](HELP.md)
