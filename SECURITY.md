# Security

## Reporting a problem

Please don't open a public issue for a security problem. Use **Report a vulnerability** on the repo's
[Security tab](https://github.com/baxr6/NFIForge/security), which sends it privately.

Say what version you run (shown under the logo in the sidebar), how you installed it (Docker or pipx) and the
steps to reproduce it. You'll get a reply within a few days.

## Supported versions

Only the latest release gets fixes. Update with `./install.sh --update` (Docker) or `nfiforge update` (pipx).

## How NFIForge is set up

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
- Share links open without an account. Their answer is built from percentages, counts and
  times only. The server checks a hash of the 256-bit code and, when the vault key is owner-only, stores an
  encrypted copy so admins can retrieve the link. A database copy together with the vault key exposes the links.
  Keep the key and database backups separate. Each address gets 60 public requests per minute. Each admin gets
  10 recovery attempts per minute per process. See [deployment and recovery](docs/SHARING.md#1-share-link-results-without-amounts) for
  key permissions, audit coverage and reverse proxy requirements.
