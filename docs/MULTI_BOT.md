# Monitor several freqtrade bots on one screen

Running more than one freqtrade bot usually means one FreqUI login or Telegram chat per bot. NFIForge puts every bot in
one dashboard: a tab per bot, plus pages that look across all of them.

## What you get per bot

- status, loop time and API response time
- equity, today's P&L and the open trades, one card per slot
- risk: stake and slots used, drawdown, distance to liquidation
- funding per open trade
- alerts when the bot goes down, stops, gets stuck or a trade gets close to liquidation

**Analytics** compares bots side by side. **Server** shows the host's and each container's memory, CPU and restarts.

## 1. Turn on each bot's API

NFIForge reads each bot through freqtrade's REST API, the same one FreqUI uses. In every bot's config, `api_server`
must be on with a username and password (see [Install](../README.md#install)).

Bots on the same machine each need their own port, for example 8080, 8081 and 8082. With Docker, publish each bot's
port, or put NFIForge on the bots' Docker network; the installer asks which.

## 2. Add the bots

The installer asks for each bot's API address, username and password and tests every login before saving. Add more
later in **Manage Bots → + add bot**, or with `./install.sh --add-bot`. A new bot shows up straight away.

Give each bot a clear name (for example "Bybit live" and "Binance dry"): it is the tab's title.

## 3. Bots on other machines

NFIForge only needs to reach each bot's API address. For a bot on a VPS or another computer:

- Best: put both machines on [Tailscale](https://tailscale.com/) (or another private network) and use the bot's
  private address, for example `http://100.x.y.z:8080`.
- Don't open a bot's API port to the internet. The API can start and stop the bot and, with trade actions on, place
  orders.

## Read-only by default

NFIForge only reads from the bots. Entering or exiting trades, starting and stopping bots, locks and blacklist edits
stay off until you switch them on per bot (`trading` in Manage Bots, and `write_actions: true` in `config.yaml`).

More: [Help](HELP.md) · [Phone alerts](PHONE_ALERTS.md) · [NFIForge and FreqUI](FREQUI.md)
