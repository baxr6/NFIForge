# Share links, viewer access and CSV export

## Public dashboard

The module is off by default. To enable it, add this to `config.yaml` and restart NFIForge.

```yaml
dashboard:
  enabled: true
```

With the module off, the server registers no dashboard API routes, runs no publication
checks and takes no dashboard lock. Turning it off preserves saved settings. Unpublish
first if results should stay private after re-enabling.

Under **Settings → Public dashboard**, choose the bots, their display order, public names,
descriptions, theme and sections. Preview privately, check each trading mode, then publish.
A changed selection or a new server session requires a fresh preview. Keep account details out
of public names and descriptions. The optional **Public URL** sets the admin shortcut after
publication. Enter an HTTPS URL ending in `/live` (HTTP is allowed on loopback), or leave it
blank for the current host. Configure the public proxy separately.

Publication is bound to each bot’s configured URL, username, container, reported name, exchange,
trading mode and simulation flags. Saving unchanged settings keeps the selection and publication.
After a connector restart, results wait for identity verification and a successful history sync.
A local rename preserves the public alias. Deleting a bot removes it from the selection.
A changed identity, missing bot, detected database replacement or manual data reset suspends
publication. Settings shows the reason. Resolve any database warning and review the selection before publishing again.
Removing a bot suspends a comparison-only publication if fewer than two bots remain.
At startup, verified bots can show results while others await their first sync. If one bot’s
calculation fails, its results stay hidden until a successful refresh. Identity mismatches
still suspend the whole publication.
Older publications without a binding or explicit sections also require review. New sections
require explicit permission. The bot API has no permanent database identifier. A replacement
reporting identical metadata may be indistinguishable until a full history check detects a reset.
Unpublish before replacing a bot or account.

Visitors at `/live` can override the theme locally. The page reads a cached `/api/live` snapshot once
a minute while visible. The server uses existing closed trades. Concurrent requests share a single
refresh. After two minutes without a successful history sync, the page warns visitors. At three
minutes it hides that bot’s results and drops it from comparisons. Reporting delay does not affect
these timers. If calculation fails, the server flags the cached snapshot and stops serving it when
the oldest displayed history or the snapshot itself reaches three minutes. Visitors see results
again on the next successful refresh with fresh data.
Unpublishing invalidates the cache immediately. Downloaded copies may still exist.

The audit log records previews, publication, updates and unpublishing, including rejected admin
requests. Automatic removals and suspensions appear as system events. Dashboard descriptions
and preview tokens are excluded from these events.

The calendar publishes each UTC date, return and count. A single close can reveal its account
impact. Disable the calendar if this is sensitive. Daily win/loss counts and average holding time
are independent opt-ins. Each needs at least three closes, and holding time needs three valid durations.
Long/short groups with fewer than three closes are omitted. Aggregates can still reveal activity
through changes over time. Delay results by 0–1440 minutes to shift the cutoff for all calculations.
Connection status and the last history sync time remain current.

Comparison appears when two or more published bots have data. Its chart starts at 100 on a common
date when the equity chart is enabled. The figures below cover each bot’s selected period.
Periods include the cutoff day in UTC. Returns, expectancy and direction contributions use realised
equity at the period start. The calendar follows close dates independently of the period selector.
It includes up to 365 days of detail. Monthly and annual returns cover available history and use
opening equity for each month or year. Charts sample daily closes. Drawdown calculations use every
close, combining trades closed in the same second. Open P&L and external transfers are excluded.

### Starting balance

Every percentage is worked out from what the account started with. Freqtrade doesn't store that: without
`available_capital` it takes the wallet minus closed profit, so withdrawals lower it and deposits raise it. At zero or
below there are no percentages, and the page shows no results for that bot.

Set what you first put in, in the stake currency: **Starting balance** in Manage Bots, or for a bot in config.yaml
`starting_balance: 100` under it, then restart NFIForge. The dashboard and share links then show profit on that amount,
as if nothing was moved in or out. The amount itself is never in their answer, and nothing is sent to the bot. Don't set
`available_capital` in the bot's config for this: it changes how much the bot trades with.

### Dedicated public hostname

Keep the authenticated app on a private hostname. Bind NFIForge to loopback and run one API process.
With the dashboard enabled, use the NFIForge entry point with `WEB_CONCURRENCY` unset or set to `1`. Startup takes an
exclusive lock on `.nfiforge.lock` in the data directory before connecting to bots. The file
remains after shutdown, but the OS releases the lock when the worker exits. Do not delete
the file while running. Keep ASGI lifespan enabled and use a local filesystem supporting
`flock`. If locking is unsupported, startup logs a warning and continues. In that case, enforce
one worker in your deployment. Separate replicas with independent storage cannot coordinate this lock.

Never expose the Vite development server. For nginx on the same host, use
`deploy/live.conf.example` in the nginx http context and install `deploy/live-locations.conf`
at the include path in that example. Set the domain, certificate paths and static root. Build
with `cd frontend && npm run build` and deploy only the contents of `frontend/dist` to that root.
Load nginx’s standard MIME types. Test with `nginx -t` before reloading.

Only GET requests for `/api/live` are forwarded. The proxy discards incoming headers, including
cookies and authorization, and supplies the direct client IP. Set `FORWARDED_ALLOW_IPS=127.0.0.1`
for the loopback proxy. If using a CDN, configure nginx to trust client IP information only
from that CDN’s verified proxy addresses. The example limits reads per IP and disables caching.
Verify that the page and snapshot load over HTTPS, and that `/settings`, `/api/manage/live` and
`/ws` return 404 on the public hostname. Keep public and admin sessions on separate hostnames.

### Docker and client addresses

The dashboard allows 600 reads per minute per client address. Visitors refresh once a minute
and share the same cached calculation. Sign-in and share links keep their existing limits.
A proxy that hides client addresses can put all visitors in one bucket. Keep the per-client
limit at the public nginx edge and configure the API to trust only the immediate proxy.

- **Host network** — With `network_mode: host` as in `docker-compose.example.yml` and nginx
  on the host, use `host: 127.0.0.1`, `proxy_pass http://127.0.0.1:8880/api/live` and
  `FORWARDED_ALLOW_IPS=127.0.0.1` in the NFIForge container.
- **Bridge network, nginx on the host** — Set `host: 0.0.0.0` inside the container and publish
  only `127.0.0.1:8880:8880`. Use the same nginx upstream. Check the source address seen by
  Uvicorn. Docker may translate it to the bridge gateway. Trust that exact gateway address
  only if all traffic from it comes from trusted proxies.
- **Both in Docker** — Put nginx and NFIForge on a private network, publish only nginx's
  web ports and point the live proxy at `http://nfiforge:8880/api/live`. Set
  `FORWARDED_ALLOW_IPS` to nginx's stable private IP in the NFIForge container.

Keep nginx's replacement of `X-Forwarded-For` with the direct client IP. Avoid wildcard trust.
Check that requests from two different networks show distinct client addresses in the API
access log. For 429 responses, check the edge limit and the API's `Retry-After` header.

## Share link design notes

Three additions, taken from what nfi-desk offers: a share link that shows results without amounts, per-user access
for viewers, and downloading tables as CSV / Excel. Admins keep full access; nothing changes for existing accounts
until an admin changes it.

---

## 1. Share link (results without amounts)

A read-only page anyone with the link can open, without an account. It shows **percentages only**: no balances, stake,
amounts, prices or profit in USDT, so nothing on it can be used to work out the account size.

**Making a link** (Settings → Share links, admins only)

- Name (for the admin's list), the bots it shows, an optional expiry date.
- What it shows (switches): open positions, recent closed trades, entry tags and exit reasons, bot names. With bot
  names off the bots show as "Bot 1", "Bot 2".
- Use **Copy link** or **Open in new tab** next to Revoke to retrieve an active link, even after leaving Settings.
  The address uses the site you are visiting, so open Settings on the hostname your recipients can reach.
  If the browser blocks clipboard access, select the displayed URL and copy it manually.
- The address is `/s/<code>` with 32 random bytes. The server validates a hash. For new links it also saves a
  copy encrypted with the bot password vault key when its permissions can be verified. Any admin can retrieve
  these links. Keep the key separate from database backups. Anyone with both can read the links. Exclude `/s/` and `/api/share/` from proxy logs.
- Older links and links made without an available vault are still valid until expiry or revocation. Their codes
  cannot be retrieved. Save one-time links when created or make a replacement if lost. If the vault key changes,
  restore the original key to retrieve encrypted links. Copying does not count as a visit.
- Copy and Open share a limit of 10 retrieval attempts per administrator in 60 seconds per API process.
  Failed attempts count. On HTTP 429, wait for the number of seconds in `Retry-After`. This limit is independent
  of the public page limit. The list shows each link's bots, expiry and visits. Revoke stops future access.

**Deployment and recovery**

- The vault key must be a regular file owned by the NFIForge process user on POSIX, with no group or other
  permissions (normally mode `0600` or `0400`). For Docker, verify ownership inside the container (normally
  UID 1000). On older installations check the existing file, since the installer may have used mode `0644`.
  If ownership or permissions cannot be verified, new links are shown once and existing encrypted links
  cannot be retrieved until the original key is available with safe permissions. Public validation still works.
- Back up the original key separately with restricted access. Restore it with its database before creating new
  links on a replacement host. A new key cannot decrypt old links. If the key may have been exposed, revoke and
  replace affected links and rotate bot credentials. Changing file permissions alone cannot undo disclosure.
- The server sends `Referrer-Policy: no-referrer`, `Cache-Control: no-store` and
  `X-Robots-Tag: noindex, nofollow` on the initial `/s/<code>` document. Preserve these headers at the proxy.
  If serving the frontend separately, set the same headers there before serving HTML. Disable caching and
  redact share paths and referrers from proxy logs. Use HTTPS outside localhost.
- Settings records retrieval results, including rate limits, by admin and numeric link ID. Repeated authentication
  or role denials are sampled once per address and username per minute to bound audit writes.

**What the page shows** (per bot, all from one server function that only produces these numbers)

| Part | Shown |
|---|---|
| Summary | profit % today / 7 d / 30 d / all, win rate, trades, profit factor, deepest drawdown %, slots in use / total |
| Equity | growth line starting at 100 (realised, from the closed trades) |
| Daily | calendar of daily profit % |
| Open positions | pair, long / short, leverage, time open, profit %, number of buys (no stake, no prices) |
| Closed trades | last 50: pair, side, open / close time, duration, profit %; tag and exit reason if switched on |

Percent of what: the bot's `starting_balance` when set (see below), else the starting balance freqtrade reports. It refreshes every 30 s; no websocket.

**Safety**

- Share links use `/s/...` and `/api/share/<code>`. The separate opt-in public dashboard uses `/live` and `/api/live`.
- The share answer is built field by field (an allow list), never by removing fields from existing answers. A test
  feeds fake bots through it and fails on any amount-like key (stake, amount, balance, price, abs profit, wallet).
- Wrong or revoked codes get the same 404 with a small delay; 60 requests a minute per address. `noindex`,
  `no-store`, no referrer.
- NFIForge listens on 127.0.0.1 unless set otherwise; for people outside your network to open a link, it has to be
  reachable (reverse proxy or tunnel). The Help page says so; NFIForge opens nothing by itself.

---

## 2. Per-user access (viewers)

Admins see and do everything, as now. For each **viewer** an admin can set (Settings → Accounts → edit):

- **Bots**: all, or a chosen list. Others are left out everywhere: bot tabs, positions, history, charts, pairs, logs,
  order flow, notifications and the live websocket.
- **Pages** with their own data, each on / off: Signal Radar, Order Flow, BTCGate, Logs, Server, Notifications.
  Trading, Positions, Chart, Trade History, Analytics, Pairs, Bot Health and Help share the same bot data, so they
  come with bot access (hiding one of them in the menu would not stop the data being read).
- **Percent only**: the viewer sees only the share page's view of their bots (section 1), with no amounts anywhere.
  Every other page and api answer is refused for them.

How it is enforced: on the server, on every request, from the user's row (changes apply at once; an open
websocket picks them up within 30 s, the way blocking a user does now). The menu hides what the user can't open,
but the server is the check. Stored as one `access` column on the users table: empty = everything (all existing
viewers stay as they are).

Not included: per-viewer trade actions (they stay admin only) and roles beyond admin / viewer.

---

## 3. Download (CSV / Excel)

A **Download** button on the tables that hold trade data:

| Table | File holds |
|---|---|
| Trade History | the trades that match the current filters (bot, dates, side, tag, ...), every column |
| Positions | the open positions now |
| Analytics | each breakdown table (by tag / exit / pair / time) |
| Trade inspector | that trade's orders |

- **CSV**: one file. **Excel (.xlsx)**: Trade History gets a second sheet with every order of those trades.
- Numbers stay numbers (not text), times in your time zone with the zone in the header, amounts in USDT plus a
  column in your display currency when one is set.
- Made in the browser from the rows already loaded (the history is already loaded whole for filtering), so the file
  matches what the table shows. The .xlsx is written by a small built-in writer (no new library).
- Anyone who can see the table can download it; percent-only viewers and share pages have no download.

---

## Build order

1. Download (smallest, no security impact).
2. Per-user access (server checks + Accounts editor), with tests per page and per bot.
3. Share links (needs the percent-only view, which percent-only viewers then reuse), with the leak test.

---

## As built

- `backend/nfiforge/access.py`: the rules (`Access.refuse` per api path, `.message` per live message, `.note` per
  notification and phone push). Stored as `users.access` (json, empty = everything); admins ignore it.
- `backend/nfiforge/share.py`: `bot_view` builds each bot's answer key by key; account percentages are left out
  (null) when the bot reports no starting capital rather than shown wrong. `shares` keeps a hash and an optional encrypted code.
- Routes: `GET/POST /api/manage/shares`, `POST /api/manage/shares/{id}/link` (retrieve),
  `DELETE /api/manage/shares/{id}` (admins), `GET /api/share/{code}` (no
  account; 60 a minute per address; wrong / revoked / expired all give the same 404), `GET /api/view` (percent-only
  viewers). Percent-only viewers get no websocket (closed with 4403).
- Tests: `tests/test_access.py`, `tests/test_share.py` (walks every answer for amount-like keys and for any amount
  the fake bot reported).
- Frontend: `lib/download.ts` (csv + a small xlsx writer, checked with openpyxl and LibreOffice),
  `lib/tradeSheets.ts`, `components/DownloadButton.vue`, `views/ShareView.vue` (share links and percent viewers),
  `components/settings/SharesSection.vue`, the access editor in `UsersSection.vue`. Host dials on Trading hide
  without the Server page.
