# NANDI Cricket — Production Status

**Runtime:** Railway continuous worker on branch `odds-api-production-candidate`.
**Entrypoint:** `python -m cricket_monitor.odds_api_worker`.
**State:** SQLite database at `/data/cricket-monitor.sqlite3` on the persistent Railway volume.
**Provider:** Odds-API.net Betfair REST snapshots.

## Current activation state
The selection file `config/selected_matches.json` is empty by design. The worker remains running and waits safely for:
1. One or two fixtures explicitly supplied by the operator.
2. A valid live-enabled `ODDS_API_KEY`.
3. The cricket Telegram bot token and chat ID.

The worker reloads the selection file during operation. It never auto-selects fixtures.

## Runtime behaviour
- Samples each selected market every 5 seconds.
- Sends the first Telegram report when an exact live market is found.
- Edits the same Telegram message every 5 minutes.
- Uses only exact Betfair Match Odds runner-level `traded_volume`.
- Rejects stale/ambiguous/malformed market data and never substitutes available BACK/LAY liquidity.
- Restarts automatically under Railway's `ALWAYS` restart policy.

## Validation still required
The current deployment can validate image build, configuration, persistent storage, and idle startup. A real live-volume and Telegram send/edit/market-close test cannot pass until the paid API entitlement is active and the operator supplies a fixture that is present on the provider's live board.
