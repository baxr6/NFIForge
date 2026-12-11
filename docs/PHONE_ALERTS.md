# Phone alerts for freqtrade bots

freqtrade's Telegram messages come from the bot itself. If the bot crashes, hangs or its server runs out of memory,
those messages stop and nothing tells you. NFIForge watches the bots from the outside and sends a push alert to your
phone when something needs attention, with the app closed.

## What it alerts on

| alert | when (default) |
|---|---|
| bot API down | the bot doesn't answer for 60 s |
| bot not running | the bot is stopped or paused |
| bot stuck | no bot loop for 10 minutes |
| live stream down | fills and exits arrive late |
| close to liquidation | an open trade within 15 % of its liquidation price |
| drawdown | the bot's current drawdown above 10 % |
| disk full | server disk above 90 % |
| RAM | server RAM above 92 % |
| container memory | a container above 90 % of its memory limit |
| container killed or restarted | an out-of-memory kill or a restart |

Change the levels on **Settings → Alerts**. Alerts also show on the **Notifications** page and, while a tab is open,
as desktop pop-ups.

## Set up push on a phone

Push needs the dashboard on https. [Tailscale](https://tailscale.com/) gives that for free, and the phone then works
away from home:

1. In the Tailscale admin console: **DNS → HTTPS Certificates → Enable** (once per tailnet).
2. On the machine running NFIForge: `sudo tailscale serve --bg 8880` (the dashboard's port). The dashboard is then at
   `https://<machine>.<tailnet>.ts.net`, only on your tailnet.
3. Open that address on the phone. On an iPhone: **Share → Add to Home Screen**, then open NFIForge from the home
   screen (iOS only allows push for home-screen apps).
4. **Settings → Phone alerts → Alerts on this device**, then **Send a test**.

To sign a phone in without typing a password: `./install.sh --phone` (Docker) or `nfiforge pair NAME --link` (pipx)
prints a one-time link and QR code.

Each device turns alerts on for itself. The push services (Apple, Google, Mozilla, Microsoft) only see encrypted
messages.

## Telegram and NFIForge together

Keep freqtrade's Telegram for trade messages and commands. NFIForge adds the alerts Telegram can't send: the bot being
down, stuck or out of memory, and risk across all bots at once.

More: [Help: alerts](HELP.md#alerts-and-notifications) · [Monitor several bots](MULTI_BOT.md) ·
[NFIForge and FreqUI](FREQUI.md)
