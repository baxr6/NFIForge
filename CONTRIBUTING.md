# Contributing

Bug reports, ideas and pull requests are welcome. For a security problem, see [SECURITY.md](SECURITY.md) instead.

## Reporting a bug

Open an issue with the **Bug report** form. The version (under the logo in the sidebar), how you installed it and the
steps to reproduce it save a lot of back and forth. Leave out api passwords, `.env` contents and anything with your
balances in it.

## Setting up

Backend:

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
cp config.example.yaml config.yaml          # edit bot URLs / usernames
.venv/bin/nfiforge --config config.yaml
```

Frontend (Node 22):

```bash
cd frontend && npm install
npm run dev                                  # http://127.0.0.1:5173, proxies to the backend on :8880
```

No real bot needed: `python scripts/demo_bot.py` runs a demo freqtrade on :18080 with made-up trades. Point a bot in
`config.yaml` at `http://127.0.0.1:18080`, username `freqtrader`, password `s3cret`.

## Before you open a pull request

```bash
.venv/bin/ruff check backend && .venv/bin/pytest -q
cd frontend && npm run build                 # type check + build
npx playwright install --only-shell chromium # once per browser version, from frontend/
npm run test:live                          # built /live with synthetic API responses
```

- One change per pull request, on its own branch, against `main`.
- Match the style of the code around it. Comments are short, one line where possible.
- Add a test when you fix a bug or add backend behaviour. Tests run against `backend/tests/fake_freqtrade.py`.
- Add a line to the top of [CHANGELOG.md](CHANGELOG.md) for anything a user would notice.
- Screenshots use the demo bot, never real trades.
- NFIForge stays read-only towards bots unless trade actions are switched on. A change that sends anything to a bot
  must go through that switch.
