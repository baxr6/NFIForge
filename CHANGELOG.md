# Changelog

Newest first. Versions follow `major.minor.patch`: patch = fixes, minor = new features.
Update an install with `./install.sh --update`.

## 1.7.4 (2026-12-30)

- Updating no longer fails with `403 rate limit exceeded`. GitHub's API takes 60 calls an hour from one internet connection, whichever program makes them, and once they were used up `nfiforge update` and **update now** stopped, and the note about a new version stayed away. NFIForge now reads GitHub's release page, which isn't counted.

## 1.7.3 (2026-12-30)

- BTCGate 2.40.5: coin locks now end. Before, a delisting or an Upbit warning locked a coin for good, so LTC was still locked by a warning from 2022. A delisting now locks for 14 days, an Upbit warning until Upbit lifts it or for 35 days after its last notice.
- BTCGate 2.40.5: coins that got Binance's monitoring tag in a notice that also removes tags are now locked. Before, they were missed, WIF among them. pipx: `nfiforge update` updates BTCGate too.

## 1.7.2 (2026-12-29)

Fixes from a full read of the code.

- Trade actions: an add goes to the trade its form was opened from. Before, when that trade closed while the form was open, the same **send** opened a new trade on the pair instead. A new trade on a pair the bot already holds is refused, since Freqtrade would turn it into an add.
- Trade actions: when the bot gives no answer in time, NFIForge says the action may have gone through and keeps **send** off. Before, it said the action failed, so sending it again could order twice. It also waits longer for the answer (45 s), because Freqtrade first finishes its current loop.
- Trade actions: switching to another bot on the Pairs page drops a lock or blacklist change waiting to be confirmed. Before, the change moved along to the other bot, without its name on screen. Every confirm step now names the bot, and the trade's number where there is one.
- Trade actions: when a trade closes while its details are open, they show the closed trade instead of the buttons for the open one.
- Pages opened a second time follow along again. Before, switching bots on Pairs or the time range on Server loaded nothing, and **Open alerts** on Notifications stayed as it was at the first visit, so it could say nothing was open while alerts were.
- Trade History and Analytics show new closes without a reload, and the date filter uses the time zone set in Settings instead of always UTC.
- Live numbers: a connection that died without a word (a phone waking up, another network) is noticed within about a minute and made again. Before, old numbers could stay on screen under "backend live". A tab signed out from another device shows the sign-in page.
- After an update, tabs that were already open load the new version by themselves. Before, their menu stopped working for pages not opened yet.
- Switching bot, pair or time range quickly no longer shows the last one's data under the new name (charts, prices in the trade forms, logs, equity, radar, timeline, order flow).
- Settings: a change made while another one was being saved is no longer lost, one that couldn't be saved because NFIForge was away is saved once it is back, and a tab that slept no longer undoes changes made on another device.
- Charts: one failed request for the strategy's indicators was kept as "no indicators" until a reset. The Timeline can be zoomed, as the help says.
- Notifications: older pages follow the newest ones without missing rows. Pairs lists every lock that holds a pair, including the ones on all pairs. Order flow times follow the time zone setting.
- Alerts: RAM, disk and drawdown alerts close after 5 minutes back within the level instead of at once, so a value around the level doesn't raise the same alert again and again. A stopped bot no longer counts as stuck too.
- Phone alerts: a device signed out from another one gets its alerts back when it signs in again. Before, the switch said on and nothing came. Changing your own password keeps this device's alerts, and one device with a broken registration no longer holds up the others.
- Log: one warning per outage of a bot instead of several a second, and no line for every request to a bot (about 650,000 a day with four bots). `--log-level debug` brings those back.
- A bot that is down gives a readable message instead of HTTP 500, coins listed after the start are found, and a full disk no longer stops equity, server history or the radar until a restart.
- Starting up: a settings value this version doesn't know gets its default, and an unreadable `settings.json` is kept as `settings.json.damaged`. Before, NFIForge didn't start. Problems in `bots.json` are explained.
- `install.sh`: works with a `config.yaml` without a `port:` line, with quotes in a bot's name, and with a username that is only digits. `nfiforge service install` handles spaces in paths and restarts a running service on the new config.
- Security: Starlette 1.3.1 or newer is required, older ones have known holes. Sign-in guesses sent at the same moment all count towards the limit, and changes that crash are in the audit log too.
- Order flow and BTCGate: Binance history no longer stops at the first quiet hour, missing book files are asked for again later, a damaged candle file is fetched again, and settings saved before the worker's first start keep the short coin list.

## 1.7.1 (2026-12-27)

- Trade actions: a grind buy whose tag has extra text after the level, such as `grind_1_entry g28`, now counts as an open grind. Before, it was missing from **or one grind** and the Grind buys table, and the partial-exit warning didn't show.

## 1.7.0 (2026-12-26)

- Theme system: pick a theme under Settings, General, Appearance, with light, dark or follow the device. NFIForge Light and NFIForge High Contrast come built in next to the standard look. Admins can add their own themes: colours, plus a logo, background picture (a second one for the dark look) and browser tab icon if wanted, as a `.zip` of a theme folder or a single `.json`. Any theme can be downloaded to start one, and Help, Themes has an example with pictures, Paper. A theme holds only colours and pictures that NFIForge serves itself, so it can't run code or load anything from the internet. Gauges follow the theme too, warn and danger zones included. Sign-in and the trade confirm step keep the standard look.
- Charts now redraw when the colours change, including the colour-blind switch, instead of on the next reload.

## 1.6.2 (2026-12-25)

- Gauges: a fourth look, **Ring** (Settings, Gauges). The number sits on a solid disc inside a thick ring that fills clockwise from the top, like a percentage circle. Ring and disc take the zone colour (green, amber, red), and warn and danger levels show as ticks across the ring.

## 1.6.1 (2026-12-24)

- Gauges: a third look, **Trend**, next to Analog and Digital (Settings, Gauges). It shows the number with a small chart of the last hour and how much it moved, such as `+0.4 in 23m`, so you can see drawdown or loop time creeping up. Warn and danger levels show as dashed lines. The chart is kept in the browser: it starts again after a reload, and time the page was closed shows as a gap.

## 1.6.0 (2026-12-24)

- Settings: the page is split into tabs (General, Alerts, Gauges, Sharing, Account, Order flow) instead of one long page. Each tab has its own address, such as `/settings/alerts`, so links and the back button land on it. On a phone the tabs swipe sideways.

## 1.5.0 (2026-12-22)

- Sharing: admins can copy or open a saved share link again from Settings, with **Copy link** and **Open in new tab** next to Revoke. New links keep a copy of their code encrypted with the bot password key, so this only works when that key is readable by NFIForge alone (mode 600). Links made before this, or while the key is readable by others, still work but stay one-time: save them when made.

## 1.4.4 (2026-12-21)

- Security: the server log no longer shows share link codes. Before, every visit to a share link wrote its full address, code included, to NFIForge's log (`journalctl` or `docker logs`), so anyone who could read the log could open the link. If you have share links, revoke them and make new ones.

## 1.4.3 (2026-12-20)

- Trading: with many bots, the bot tabs swipe sideways on a phone instead of being squeezed until names and the LIVE badge were cut off.

## 1.4.2 (2026-12-20)

- Help explains the public dashboard: turning it on, publishing, who can open it, and what to do when a bot shows no results.

## 1.4.1 (2026-12-20)

- A bot can have a **starting balance** (Manage Bots, or `starting_balance:` under the bot in config.yaml): the public dashboard and share links work their percentages out from it. Before, they showed no results when freqtrade's own figure was zero or negative, which happens after profits are withdrawn. The preview now says when a bot has no usable starting balance.

## 1.4.0 (2026-12-20)

- Enable `dashboard.enabled` (off by default) to preview and publish selected bots at `/live` with custom names, descriptions, themes and sections. The dashboard refreshes every minute from existing trade history and includes a profit calendar, performance charts and bot comparisons.
- Publication changes are audited. Admins can delay results by up to 24 hours. Stale results are hidden after three minutes, and detected bot replacements suspend publication.
- When the dashboard is enabled, NFIForge checks for duplicate API workers sharing a data directory. Leave `WEB_CONCURRENCY` unset or set it to `1`.
- With freqtrade 2026.9 or older, NFI's trade data (the trade view, and `grind_1` of `system_v4_1` trades) no longer stays missing until a restart after the bot had no open trades for a moment.

## 1.3.9 (2026-12-20)

- The trade view lists NFI's **grind buys**: level, coins, price, profit, and the reason NFI bought (its `g0` to `g27` entry conditions). NFI only writes the reason to the bot's log, so NFIForge keeps it from there as it reads it. A – means no reason was seen: an add by hand, or a buy from before this version.
- Grinds are called `grind_1` everywhere, as in NFI's order tags and Telegram messages. Positions said `g1`, which is also the name of one of NFI's entry conditions.
- The Docker build tries the BTCGate download 3 times.

## 1.3.8 (2026-12-19)

- The **or one grind** exit buttons show each grind's own profit: worked out like NFI's "Grind profit" (buy price against the live price, no fees, no leverage). Green when that grind is in profit.
- **or one grind** now lists each level's coins the way NFI keeps them. A de-risk that sells only a level's oldest entries (NFI's default `oldest` mode) no longer hides the rest of that level, and `derisk_global` closes every level. Before, the button could sell too few coins and show the wrong buy price. Checked against NFI's own bookkeeping on 1,857 points in real trade histories. Rebuy and buyback 2 and 3 levels are listed too.
- A picked grind sells exactly its coins. If NFI sells or adds to that grind between review and send, nothing is sent.

## 1.3.7 (2026-12-17)

- `/docs` and `/openapi.json` are gone. They answered without signing in and listed the whole API.
- Every answer tells browsers not to show NFIForge inside another site's frame (`X-Frame-Options`, CSP `frame-ancestors`) and not to guess content types (`nosniff`). A hidden frame could otherwise trick a signed-in admin into clicking.

## 1.3.6 (2026-12-12)

- Security: NFIForge no longer loads `orjson`, which ccxt installs and which has unpatched vulnerabilities (CVE-2026-111182, CVE-2026-111186, CVE-2026-111189, CVE-2026-120506). ccxt uses Python's own `json` instead.

## 1.3.5 (2026-12-08)

- The equity card uses the bot's `available_capital` as its starting capital when the config sets it, like freqtrade does. Without it the card says **start (derived)**, with a tooltip on how it differs from Telegram's Starting capital.
- "since start" and "True net" are now **Trading P&L**, freqtrade's own profit figure.
- The equity card shows freqtrade's **available to bot** (Telegram's Bot Owned) and when the chart's last snapshot was taken.

## 1.3.4 (2026-12-07)

- Admins can update a pipx install from the page: **update now** in the sidebar's new-release note runs `nfiforge update`, then the page reloads on the new version, or shows the update's output if it failed. Docker installs still show the installer command.
- The Data card shows "Stream down" when the bot's message websocket is not connected. It used to show "Waiting for candle" for good, which looked like warm-up.

## 1.3.3 (2026-12-07)

- The Server page monitor keeps running after a failed sample (for example a disk path that went away) and logs the error. It used to stop for good, freezing server gauges and alerts until a restart.
- A bot removed or renamed for 30 days has its kept data (equity, MFE / MAE, radar, loop history) dropped at startup. It used to stay in the database for good.
- Each user has their own notifications read marker. A viewer marking notes read no longer marks them read for everyone.
- Server alerts and BTCGate signals follow the Server and BTCGate page access. They used to be checked against the viewer's bot list instead.
- BTC pulse and slot price lines are right for bots on timeframes other than 5m. A 1h bot's "15m" change used to cover 3 hours.
- Sign-in and password changes no longer pause the server for the password check (about 50 ms each).
- Sessions record when they were last used (at most one write every 5 minutes). The time stayed at sign-in before.
- Bots named like built-in object properties (for example "constructor" or "toString") work in the live view. Their state was written to the wrong place.
- The Logs page also masks JSON-style secrets, Bearer tokens and telegram bot tokens in URLs. Only name=value secrets were masked before.

## 1.3.2 (2026-12-07)

- Container memory leaves out page cache the kernel can drop, matching `docker stats`. Memory gauges and alerts no longer count cache as used.
- Docker `./install.sh --update` keeps only the newest update backup and removes older ones. Each holds the whole data folder, so they used to pile up by gigabytes.

## 1.3.1 (2026-12-07)

- Liquidation-distance and container-memory alerts resolve only after staying clear for 5 minutes. A price wobbling around the line no longer raises and resolves the alert every check.
- A bot reporting "stopped" alerts only after 3 minutes. Restarts (nfi-updater restarts on every NFI commit) no longer raise and resolve "bot is stopped".
- Bots added on the Manage Bots page keep their container link after a save.
- Chart time axes and crosshair labels follow the "Times shown in" setting instead of always showing UTC.
- The Today panel starts its day from the "Trading day starts at" setting (00:00 UTC, which is freqtrade's day, or local midnight). The setting was saved but never used.
- While a bot's API is unreachable, its other alerts (liquidation distance, drawdown, stuck) stay open instead of being marked resolved.
- A failed `./install.sh --update` puts the previous image, config and data back. It used to report the old version as running while the broken new one was.
- Docker bridge mode with the port on 127.0.0.1 only: bots can be added and edited from this machine (new `local_via_docker` option, set by install.sh). The app saw docker's gateway address and refused.

## 1.3.0 (2026-12-06)

- Settings offers ISO 4217 display currencies. Trading equity shows the converted amount with its currency symbol and code, plus the reference date when using an estimated rate.

## 1.2.10 (2026-12-06)

- `./install.sh --update` removes the image the old container ran, so updates no longer leave an unused image behind each time. Other images on the machine are not touched.

## 1.2.9 (2026-12-05)

- Signal Radar: a signal row lists only its own side's guards (a long no longer shows "short protections" off). Candles with no signal still list every guard that is off.

## 1.2.8 (2026-12-05)

- Signal Radar: signals skipped because the bot filled its last slots in the same candle now show "all N slots full" instead of "no reason found".

## 1.2.7 (2026-12-05)

- Pause entries warning now says grind buys are paused too (exits, de-risk and stops still run).

## 1.2.6 (2026-12-05)

- On phones, the More menu opens from the right and has a close button.

## 1.2.5 (2026-12-02)

- New logo: glowing glass candles on a dark blue tile, in the sidebar, sign-in page, browser tab, phone app icon
  and docs site

## 1.2.4 (2026-12-01)

- Lighter in the browser: chart line ends pulse only after new data instead of nonstop, and the dot on empty slots
  no longer pulses. Both redrew the Trading page every frame, heavy on a machine without a graphics card (a VPS)

## 1.2.3 (2026-12-01)

- BTCGate worker: candle files of coins that left the list more than 3 days ago are deleted (they built up, ~1,400
  files and 165 MB for ~150 coins in use)

## 1.2.2 (2026-11-30)

- BTCGate 2.40.4: the worker reads only new rows from its stores each 5m pass, about 40 % less CPU on ~150 coins
  (uses about 120 MB more memory). pipx: `nfiforge update` updates BTCGate too
- The Exchange and Loop gauges and the status strip's API round trip now update live; before they only changed on a
  page reload
- Lighter on the machine: logs are read 100 lines at a time (the whole buffer only when that isn't enough), state
  that hasn't changed isn't re-sent to the browser, and the equity clean-up no longer reads the whole table every
  minute
- Analytics and Trade History load every bot's trades at once instead of one bot after another

## 1.2.1 (2026-11-30)

- Gauges moved to where they belong: Trading keeps the risk gauges and BTC RSI, the bot's round trip and loop time
  go to Bot Health, and the machine's (CPU, RAM, disk...) stay on Server only. Want them on Trading too? Add the
  Server gauges panel there with Edit layout

## 1.2.0 (2026-11-30)

**Note:** this version encrypts the bots' passwords on its first start, and older versions can't read them. After
updating, back up the new `secret.key` (`~/nfiforge/secret.key`, or `~/.config/nfiforge/secret.key` for pipx):
without it the passwords have to be typed in again.

- Bot api passwords are stored encrypted in `.env`, `config.yaml` and `bots.json`, with the key in its own owner-only
  `secret.key` (kept out of `data/` and `backups/`). Docker: `./install.sh --update` makes the key, mounts it and
  encrypts the passwords already in `.env`. pipx: the key is made next to `config.yaml` and plain passwords there are
  encrypted on the next start. Plain passwords keep working. Versions before this one can't read them: before going
  back, `echo 'enc:...' | nfiforge decrypt` prints each one
- Audit log (Settings → Audit log, admins): every change made through NFIForge, with who, when, the result and the
  address. Sign-ins (failed ones too), users, bots, settings, share links, trade actions, bot control and the
  `nfiforge user` commands. Passwords are never recorded
- Analytics: new **Bot comparison** panel, one row per bot: trades, win rate, profit and % of that bot's account,
  profit factor, max drawdown, time held, funding and best entry tag, on the side and range picked
- The "new version" note shows within a few hours of a release instead of up to a day and a half: NFIForge asks
  GitHub every 6 hours (was once a day) and the page asks NFIForge every hour (was every 6)

## 1.1.11 (2026-11-29)

- Releases now also go to PyPI: `pipx install nfiforge`. The `btcgate` extra is gone (PyPI refuses git links in a
  package's requirements); BTCGate is still added with the same `pipx inject` command, and the Docker image still
  includes it

## 1.1.10 (2026-11-29)

- Trade exit: on NFI trades, **or one grind** lists the grind levels still holding coins (amount, buy price); picking one
  exits exactly those coins. NFI doesn't count it as that level's exit (manual exits are tagged `force_exit`); the
  confirm step says so

## 1.1.9 (2026-11-29)

- pipx: `nfiforge update` now also updates an injected BTCGate to the version the release pins (pipx kept the old one).
  It reads the pin from the new install, so updating from 1.1.8 runs the old update first: run `nfiforge update` once
  more afterwards and it updates BTCGate and restarts
- BTCGate page: a note with the exact command when the installed BTCGate is older than this NFIForge pins

## 1.1.8 (2026-11-29)

- BTCGate 2.40.3: the worker uses far less CPU (about 25 % of one core instead of 67 % on the Full list of ~150
  coins). Docker: `./install.sh --update`. pipx: `nfiforge update` keeps the btcgate you injected, so also run
  `pipx inject --force nfiforge TA-Lib 'btcgate @ git+https://github.com/baxr6/BTCGate.git@060a6e1b742a3b113059ddad3769035d71532b0f'`
  and restart NFIForge
- BTCGate's coin list starts on **Bots' coins** for new installs (only what your bots trade, plus BTC): much lighter on
  a small VPS. Installs that already run BTCGate keep Full; switch in BTCGate → Settings → Coin list

## 1.1.7 (2026-11-23)

- Update notice: admins only (viewers can't update), and an amber dot on the phone tab bar's **More** when a newer
  release is out

## 1.1.6 (2026-11-23)

- Web ui file paths: same folder check, written the way GitHub code scanning recognises. No behaviour change

## 1.1.5 (2026-11-23)

- Security tidy-ups from GitHub code scanning: web ui file paths are checked before the file is read, the CI token is
  read-only, live updates ignore a `__proto__` bot name. No behaviour change

## 1.1.4 (2026-11-22)

- `nfiforge update` (pipx installs): downloads the newest release, installs it over this one (BTCGate is kept) and
  restarts the service. This version still has to be installed by hand once

## 1.1.3 (2026-11-22)

- Docker image includes BTCGate (still off until `btcgate: {enabled: true}` in config.yaml)

## 1.1.2 (2026-11-22)

- BTCGate install command points at the public BTCGate repo (the old pinned commit no longer exists)

## 1.1.1 (2026-11-22)

- Bot card: the container name has its own line again, so `last loop … ago` shows instead of being cut off

## 1.1.0 (2026-11-22)

- Bot card: **slots used** next to the state, e.g. `Running · 5/10` (open trades / `max_open_trades`; `5 open` when there
  is no limit)
- Bot card: the bot's **docker container** name, from a new optional per-bot setting `container` (Manage Bots → edit, or
  `container:` under the bot in `config.yaml`). Only shown, so you know what to `docker restart`; NFIForge never talks to
  docker

## 1.0.1 (2026-11-15)

- Trading page: a bot with more than 20 slots shows **all its slot boxes** (up to 60). They stopped at 20

## 1.0.0 (2026-11-15)

- First public release: live positions, equity, grinding and protections for freqtrade bots, with NostalgiaForInfinity
  support, trade actions behind admin accounts, order flow, BTCGate market regime, phone alerts and share links. See
  README.md
