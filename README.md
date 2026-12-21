# NFIForge

<img src="https://raw.githubusercontent.com/baxr6/NFIForge/main/docs/screenshots/banner.jpg" alt="NFIForge: every freqtrade bot, one screen" width="920">

[![CI](https://github.com/baxr6/NFIForge/actions/workflows/ci.yml/badge.svg)](https://github.com/baxr6/NFIForge/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/baxr6/NFIForge)](https://github.com/baxr6/NFIForge/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/nfiforge)](https://pypi.org/project/nfiforge/)
[![License: MIT](https://img.shields.io/github/license/baxr6/NFIForge)](https://github.com/baxr6/NFIForge/blob/main/LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://github.com/baxr6/NFIForge/blob/main/pyproject.toml)
[![Docker image](https://img.shields.io/badge/docker-ghcr.io%2Fbaxr6%2Fnfiforge-2496ED?logo=docker&logoColor=white)](https://github.com/users/baxr6/packages/container/package/nfiforge)

Self-hosted, real-time dashboard to monitor all your [freqtrade](https://www.freqtrade.io/) bots on one screen, with
extras for [NostalgiaForInfinity](https://github.com/iterativv/NostalgiaForInfinity) (NFI).

Every bot you run gets its own tab: live positions, equity and today's P&L, risk and distance to liquidation, funding,
NFI grind levels, and why a signal did or didn't trade. It works on a phone as a home-screen app, with push alerts when
a bot goes down or a trade gets close to liquidation.

NFIForge reads your bots through freqtrade's REST API, the same one FreqUI uses, and stays read-only towards them unless
you switch trade actions on. Install it with Docker or pipx.

What works is below, what changed in [CHANGELOG.md](CHANGELOG.md).

How to use it, page by page: [docs/HELP.md](docs/HELP.md) (also in the app under **Help**). Docs site:
https://baxr6.github.io/NFIForge/

Guides: [monitor several freqtrade bots](docs/MULTI_BOT.md) · [phone alerts for freqtrade](docs/PHONE_ALERTS.md) ·
[NFIForge and FreqUI](docs/FREQUI.md)

Quick start (Docker; each bot needs its `api_server` on first, see [Install](#install)):

```bash
git clone https://github.com/baxr6/NFIForge.git
cd NFIForge
./install.sh
```

![NFIForge Trading page: bot status, equity, P&L, gauges for stake, slots, drawdown and liquidation distance, and a card per open trade](docs/screenshots/trading.png)

<details>
<summary>More screenshots</summary>

| | |
|---|---|
| ![NFIForge Analytics page: freqtrade profit over time and breakdowns by tag, exit and pair](docs/screenshots/analytics.png) Analytics | ![NFIForge Chart page: the bot's candles and indicator columns with its trades marked](docs/screenshots/chart.png) Chart |
| ![NFIForge Positions page: open freqtrade trades, one row per trade](docs/screenshots/positions.png) Positions | ![NFIForge Signal Radar: entry signals per pair and candle, and why each did or didn't trade](docs/screenshots/radar.png) Signal Radar |
| ![NFIForge Trade History: closed freqtrade trades with their results](docs/screenshots/history.png) Trade History | <img src="docs/screenshots/trading_phone.png" alt="NFIForge Trading page on a phone, installed as a home-screen app" width="260"> Phone |

Screenshots use the demo bot (`scripts/demo_bot.py`), not real trades.

</details>

## Install

### 1. Before you start: turn on each bot's API

NFIForge reads your bots through freqtrade's REST API, the same one FreqUI uses. In each bot's freqtrade config,
`api_server` must be on with a username and password:

```json
"api_server": {
  "enabled": true,
  "listen_ip_address": "0.0.0.0",
  "listen_port": 8080,
  "username": "freqtrader",
  "password": "pick-a-long-password",
  "jwt_secret_key": "pick-another-long-random-string"
}
```

Restart the bot after changing it. If FreqUI already works for that bot, this is done.

Write down for each bot: the address NFIForge will use (for example `http://127.0.0.1:8080`, the port published by
Docker), the username and the password. The installer asks for them.

### 2. Pick a way to install

| your bots run | use | you need |
|---|---|---|
| in Docker | **Docker** (2a) | Docker with the compose plugin, git |
| straight from a Python venv, or no Docker | **pipx** (2b) | Python 3.11 or newer, pipx |

### 2a. Docker

```bash
git clone https://github.com/baxr6/NFIForge.git
cd NFIForge
./install.sh
```

The installer asks, one question at a time:

1. how NFIForge reaches your bots (same machine, or a Docker network)
2. the dashboard port (8880 by default)
3. who may open it: this computer, this computer + Tailscale, or your whole network
4. each bot's api url, username and password (every login is tested before saving)
5. the first admin account (the login for the dashboard itself)

It writes `config.yaml`, an owner-only `.env` with the passwords encrypted, the `secret.key` that unlocks them and a
`docker-compose.yml` in `~/nfiforge`, and starts the container. Keep the `NFIForge` folder: updates run from it.

### 2b. pipx (no Docker)

```bash
pipx install nfiforge
nfiforge init
```

The same wheel is also under **Assets** on each [GitHub release](https://github.com/baxr6/NFIForge/releases/latest)
(`pipx install ./nfiforge-*.whl`).

`init` asks the same questions as the Docker installer, writes `~/.config/nfiforge/config.yaml` (owner-only: it holds
the bots' api passwords, encrypted with `secret.key` next to it), makes the first admin and offers to start NFIForge now and at every boot as a systemd user
service. Data goes to `~/.local/share/nfiforge`.

- run by hand: `nfiforge` · service: `nfiforge service install | remove | status`, logs `journalctl --user -u nfiforge -f`
- users: Settings → Users, or `nfiforge user add NAME --role viewer`
- phone: `nfiforge pair NAME --link` (link + qr code)

### 3. Open it

Open http://127.0.0.1:8880 (or the port you picked) and sign in with the admin account from the installer. Each bot
shows as a tab at the top. A bot that shows as down: see Troubleshooting in [docs/HELP.md](docs/HELP.md).

## Accounts

Everyone signs in with a username and password. **Admins** change settings, page layouts and bots; **viewers** see
everything but change nothing, or only some bots and pages, or only their results in percent (Settings → Users).
**Share links** (Settings → Share links) show chosen bots' results in percent to anyone with the link, without an
account: no balances or amounts. Add users in **Settings → Users** or with `./install.sh --add-user`; change your own
password or sign out every device in **Settings → Account**. From the command line (inside the container for Docker):
`nfiforge user add|list|password|remove`.
Passwords are stored as scrypt hashes; sessions are HttpOnly cookies (30 days) of which only a hash is stored.

## Add a freqtrade bot

In the dashboard: **Manage Bots → + add bot** (test the login, then add; it shows up straight away). Bots
added there can be edited or removed there; bots from `config.yaml` are listed but locked. By default this only works
from the machine NFIForge runs on (`bot_editing: network` in `config.yaml` allows it from other devices,
`bot_editing: off` turns it off): from a phone the dashboard is plain http, so a typed password would cross the
network unencrypted.

Or from the command line:

```bash
cd NFIForge && ./install.sh --add-bot
```

Asks for the bot's name, api url, username and password, tests the login, adds it to `config.yaml` and `.env`
(old copies go to `~/nfiforge/backups/<date>-add-bot`) and restarts NFIForge. If NFIForge won't start with the new
bot, the old files are put back. By hand: add an entry under `bots:` in `config.yaml`, its password to `.env` as the
`password_env` name (plain is fine: it still works), then `docker compose up -d --force-recreate` in `~/nfiforge`.

## Open it on a phone

```bash
cd NFIForge && ./install.sh --phone
```

Asks which user to sign in as, then prints a link (and a QR code if `qrencode` is installed) that signs a phone or
tablet in without typing a password. The link holds a one-time code: it works once, for 10 minutes. Needs the
dashboard open on Tailscale (recommended: encrypted, and the phone works away from home) or on your network.
When `tailscale serve` forwards to the dashboard (see Phone alerts below), the link uses that https address, so the
phone signs in where it can install the app and get alerts.

On a phone, Positions and Trade History show one card per trade with P&L first; the Trading page puts open trades
near the top, folds the gauges and shows empty slots as one line. Tap a card for the trade inspector.

### Phone alerts (push)

Alerts can reach the phone with the app closed. Push needs the dashboard on https, which Tailscale gives for free:

1. In the Tailscale admin console, **DNS → HTTPS Certificates → Enable** (once per tailnet).
2. On this computer: `sudo tailscale serve --bg 8880` (the dashboard's port). It is then at
   `https://<this computer>.<tailnet>.ts.net`, only on your tailnet. If something else already uses port 443 (a web
   server), use `sudo tailscale serve --bg --https=8443 8880` and add `:8443` to the address.
3. Open that address on the phone. On an iPhone: **Share → Add to Home Screen**, then open NFIForge from the home
   screen (iOS only allows push for apps on the home screen).
4. **Settings → Phone alerts → Alerts on this device**, then **Send a test**.

Each device turns alerts on for itself. Alerts only (the same ones as on the Notifications page), not trade events.
Signing the device out stops them. The push services (Apple, Google, Mozilla, Microsoft) only see encrypted
messages; the signing key is `vapid.pem` in the data folder.

## Security

- Listens on 127.0.0.1 by default. Tailscale is the recommended way in from other devices; "any device on my network"
  is plain http, so passwords and data cross the wifi unencrypted. For https on a network, put a reverse proxy
  (Caddy, nginx) in front and keep NFIForge on 127.0.0.1; cookies are then marked Secure.
- The container is read-only, drops all Linux capabilities and sees only `/proc`, `/sys/fs/cgroup` and the size of
  the root disk from the host: no Docker socket, no host files.
- The bots' api logins are the same ones FreqUI uses: NFIForge only trades on a bot when `write_actions` is on and that
  bot's own `trading` switch is on, but anyone with a login can trade through freqtrade directly. Give freqtrade's api
  server its own password rather than an exchange or system one.
- Those passwords are stored encrypted (AES-GCM) in `.env`, `config.yaml` and `bots.json`, with the key in a separate
  owner-only `secret.key` (`~/nfiforge/secret.key`, or `~/.config/nfiforge/secret.key` for pipx). It isn't in
  `data/` or `backups/`. This protects copies of those files (a backup, a config pasted when asking for help), not
  the machine: anyone who can read the whole install folder can read the passwords, and freqtrade's own config
  usually holds the same password in plain text. Plain passwords from older installs keep working and are encrypted
  by `./install.sh --update` (Docker) or on the next start (pipx). Lose the key and the passwords have to be typed in
  again. Going back to a version before 1.2.0 needs plain passwords: `echo 'enc:...' | nfiforge decrypt` prints one.
- Adding a bot from the UI sends its password to NFIForge: by default only allowed from the machine itself
  (`bot_editing`).
- Failed sign-ins are limited to 5 per 5 minutes per address.
- Every change made through NFIForge (sign-ins, users, bots, settings, share links, trade actions) goes into an
  audit log admins can read in Settings, with who and from which address. Request bodies, and so passwords, are never
  recorded.
- Set `dashboard.enabled: true` in `config.yaml` and restart to enable the optional public dashboard.
  **Settings → Public dashboard** lets an admin select bots, enter public names and descriptions, preview and
  publish at `/live`. Anyone can see these results once enabled. Unpublish to stop serving them. The page refreshes
  every 60 seconds from existing trade history. Use the [dedicated nginx configuration](deploy/live.conf.example)
  and [deployment instructions](docs/SHARING.md#dedicated-public-hostname) for a public domain. Older publications
  require a fresh preview. Daily outcomes and holding times are optional, and results can be delayed by up to 24 hours.
- Share links also open without an account. Their answer is built from percentages, counts and
  times only. The server checks a hash of the 256-bit code and, when the vault is available, stores an encrypted
  copy so admins can retrieve the link. Each address gets 60 requests a minute.

## Update

The sidebar shows a note when a newer release is out (`update_check: false` in config.yaml turns that off). What
changed in each version: [CHANGELOG.md](CHANGELOG.md). Updating keeps your config, accounts, bots and history.

**Docker install:** from the folder you installed from:

```bash
cd NFIForge
./install.sh --update
```

It stops NFIForge, backs up your config and data to `~/nfiforge/backups/<date>-v<old>`, pulls the new version,
rebuilds, restarts with the same config and shows what changed. If anything fails, the previous version is started
again.

**pipx install:**

```bash
nfiforge update
```

It downloads the newest release's `.whl`, installs it over the old one (BTCGate is kept) and restarts the service.
Admins can also press **update now** in the sidebar when a newer release is out.
Versions before 1.1.4 don't have this command: update once by hand with the new `.whl`
(`pipx install --force ./nfiforge-<version>-py3-none-any.whl`, then `systemctl --user restart nfiforge`). Check the
version afterwards: the sidebar shows it, or `pipx list | grep nfiforge`.

## Trade actions

Admins can open a trade, add to one, exit all or part of it, cancel its open order, reload it from the exchange or
delete it, from the trade inspector, Positions (**+ new entry**) or Chart. Off by default, two switches:

- `write_actions: true` in `config.yaml` (only in the file, so a signed-in browser can't turn it on)
- the bot's own switch: **Manage Bots → edit → Allow trade actions and bot control**, or `trading: true` under the bot
  in `config.yaml`

The entry, add and exit forms show the live price (price, bid and ask from the exchange every 3 s while the form is
open). **use** puts the ask (buying) or bid (selling) in the limit price; a limit shows its distance from now and a
warning when it would fill straight away.

Each action shows what will be sent first. On a live bot (`dry_run: false`, asked from the bot each time) the coin has
to be typed to confirm. Actions are sent once, never retried, and logged under **Notifications → actions**.

On NFI bots an add can be given a grind level: NFI then counts it in that level and sells it at that level's target.
Adds need a stake. An exit can sell the coins of one open grind level (picked from a list of the levels still holding
coins), but freqtrade tags every manual exit `force_exit`, so NFI doesn't count it as that level's exit and may still
sell the level again at its own target.

## Bot control

With the same two switches, admins can **pause entries** (exits, de-risk and stops still run; grind buys are paused), **start**, **stop** (open
trades are not managed while stopped) or **reload config** (re-reads the config and strategy files), from Bot Health or
the **control** button on the Trading page's Bot card. On a live bot the bot's name is typed to confirm; every click is
logged with the trade actions.

## Locks and blacklist

With the same two switches, admins can lock a pair (or `*` for every pair) for a set time, on one side or both, and
remove locks, from **Pairs → Locks**; and add or remove blacklist entries (a coin, a pair or a pattern) from **Pairs →
Blacklist**. Open trades are still managed. Locks are kept by the bot; blacklist edits last until the bot restarts or
reloads its config. On a live bot the coin (the bot's name for `*`, the pattern itself for a pattern) is typed to
confirm.

## Signal radar

**Signal Radar** shows, for every whitelisted pair, the strategy's entry signals and guard columns per candle over the
last 24 h, and what happened to each signal: traded, blocked (already in a trade on that pair, all slots full, pair
locked, the reason NFI logged when it cancelled the entry, not enough free balance, or the entry order never filled)
or not taken (no reason found). It answers "why didn't the bot take that move". The reasons come from the bot's log
lines NFIForge has kept since it started, so signals from before a restart can show as not taken. Off by default per bot: **Manage Bots → edit → Signal radar**, or `radar: true` under the bot in `config.yaml`.
After each new candle it asks the bot for the last 3 candles of every pair (about 2 s for 100 pairs); watch the bot's
loop time on **Server** after turning it on.

## BTCGate (optional)

[BTCGate](docs/BTCGATE.md) labels the market for every coin: turbulence, trend, fast volume and open interest spikes,
announcement locks, token unlocks, the chance of a big move, plus a ledger that scores its signals. In NFIForge it runs
as a worker process of its own on Binance futures data (the bots' coins, or about 150 coins picked by volume),
separate from the bots. Off by default; when off nothing of it is loaded.

1. pipx installs only, once (`nfiforge update` keeps it on the pinned version; the Docker image already includes it):
   `pipx inject nfiforge TA-Lib 'btcgate @ git+https://github.com/baxr6/BTCGate.git@892e7e0bb9b132308b3f256cd8f954fa316f37b2'`
2. In `config.yaml`: `btcgate: {enabled: true}` (and `memory_mb`, default 4096: the worker restarts above it), then
   restart NFIForge (Docker: `~/nfiforge/config.yaml`, then `docker compose restart` in `~/nfiforge`)
3. **BTCGate** appears in the menu. The first start loads about 2,500 candles per coin (5-10 minutes), later starts
   about 15 s; labels follow each 5 minute candle by 1-2 minutes

Modules, Telegram alerts and keys are set on **BTCGate → Settings** (admins; the worker restarts by itself). They
are kept in `<data_dir>/btcgate/`: `btcgate.json` (BTCGate's settings, same sections as its own config) and
`btcgate_secret.json` (owner-only: Coinalyze key, Telegram token and chat id). Without a Coinalyze key the direction
label stays empty.

## Features

- **Trading**: a tab per bot with status, money, gauges, slot cards (liquidation distance, grind adds), today's P&L,
  BTC pulse and event stream; panels can be moved, resized and hidden.
- **Positions** and **Trade History**, with a per-trade inspector (chart, orders, grind ladder, MFE / MAE, NFI custom
  data).
- **Risk & exposure** panel: margin used, real leverage, distance to liquidation, and the open book's result if every
  coin moves ±5 to 30 %.
- **Funding** per open trade and over any range of closed trades, and **drawdown** (deepest, longest under water, %
  of the account) on the realised profit curve.
- **Chart**: the bot's own candles with any of its indicator columns, or 15m to 1d from the exchange, trades marked.
- **Signal Radar**: every pair's signals and guards per candle, and why a signal did or didn't trade.
- **Logs**: kept from when NFIForge starts, filtered and grouped. Freqtrade's api holds only its last 1000 lines, so a
  bot run with `-v` (debug) loses lines; the page says so.
- **Notifications**: alerts (bot down or stuck, close to liquidation, drawdown, disk / RAM, container killed or
  restarted) and trade events, with optional desktop pop-ups and phone push alerts.
- **Analytics**: profit over time, daily calendar, bots compared side by side, breakdown by tag / exit / pair / time,
  95 % ranges, best / worst move (MFE / MAE) scatter.
- **Pairs**: why the bot is or isn't trading a pair: whitelist, blacklist, locks, filter reasons; lock / unlock and
  blacklist edits when trade actions are on.
- **Your currency**: equity and P&L also shown in AUD, USD, EUR, GBP, CAD, CHF or JPY at the live USDT market
  rate (Settings → General). Display only; the bots still trade in USDT.
- **Timeline**: equity, events, open slots, server CPU and loop time on one time axis (6 h to 30 d).
- **Server**: host and per-container memory, cpu and restarts, with history. No Docker socket.
- **Manage Bots**, **Bot Health**, **Settings**.
- **Phones**: card layouts, thumb-sized controls, add to the home screen as an app.
- Read-only towards the bots unless trade actions are switched on (above). API tokens in log lines are masked.
- Accounts with admin and viewer roles.

## How it compares to FreqUI and FTUI

NFIForge is not a replacement for [FreqUI](https://github.com/freqtrade/frequi) and runs next to it. It reads the
same REST API.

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

## Run (development)

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
cp config.example.yaml config.yaml          # edit bot URLs / usernames
export LIVE_FT_PASSWORD='your api_server password'
.venv/bin/nfiforge --config config.yaml
curl -s http://127.0.0.1:8880/api/bots
```

## Frontend (development)

```bash
cd frontend && npm install
npm run dev                                  # http://127.0.0.1:5173, proxies to the backend on :8880
NFIFORGE_API=http://127.0.0.1:8890 npm run dev   # point at another backend
```

Try it without a real bot: `python scripts/demo_bot.py` (demo freqtrade on :18080 with ~300 made-up trades, open
positions and signals; `scripts/demo_fake_bot.py` is the bare test fake), then run the backend with a
config whose bot url is `http://127.0.0.1:18080`, username `freqtrader`, password `s3cret`.

## Test

```bash
.venv/bin/ruff check backend && .venv/bin/pytest -q
```

Tests run against a fake freqtrade server (`backend/tests/fake_freqtrade.py`); no real bot needed.

## Licence

MIT
