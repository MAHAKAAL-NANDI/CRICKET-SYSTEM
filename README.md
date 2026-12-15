# NANDI — Cricket Market Volume Monitor

## Production design
- Provider: Odds-API.net Betfair exchange snapshots (`https://api.odds-api.net/v1`).
- Market: exact two-team Betfair `Match Odds`; runner-level `traded_volume` only.
- Currency: use the provider's explicit market currency; GBP is displayed as £ when supplied.
- Sampling: every 5 seconds.
- Telegram: send one report when a selected live market is first found, then edit the same message every 5 minutes.
- State: SQLite at `/data/cricket-monitor.sqlite3` on the Railway persistent volume.
- Maximum: two operator-selected fixtures; no automatic fixture additions.
- Read-only: no bet placement or order management.

## Activation behaviour
The committed selection file is intentionally empty. The worker stays online but idle until the operator supplies one or two fixtures in `config/selected_matches.json` and a valid `ODDS_API_KEY` is configured. It reloads the selection file while running, so it can be activated by a later deployment without changing the worker code.

Required Railway variables:
- `ODDS_API_KEY`
- `CRICKET_TELEGRAM_BOT_TOKEN`
- `CRICKET_TELEGRAM_CHAT_ID`
- `STATE_DB=/data/cricket-monitor.sqlite3`

Do not put API keys or Telegram credentials in this repository. The old SportBex worker has been removed; production does not call SportBex, SX Bet, OddsPapi, or a WebSocket add-on.

## Safety rules
- Require a unique exact two-runner Betfair Match Odds market for the selected teams.
- Reject ambiguous events/markets, stale snapshots, unknown/suspended statuses, invalid runner values, missing market IDs, and missing currency.
- Never substitute market-level matched totals or available BACK/LAY liquidity for team traded volume.
- Do not report a match unless it is explicitly in the operator selection file.
- Persist Telegram message IDs and reported volume baselines in SQLite to survive restarts.

## Verification limits
A successful Railway build/deployment verifies packaging and startup, not live Odds-API entitlement or Telegram delivery. Live end-to-end validation requires a paid/live API key and an operator-selected fixture that is present on the provider's live board.
