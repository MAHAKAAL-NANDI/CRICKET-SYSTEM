# Cricket Monitor Status

**Current deployment: Railway deployment SUCCESS (9 Dec 2026).** The active service is `cricket-live-volume-worker` in the `cricket-market-monitor` Railway project, production environment, using branch `odds-api-production-candidate` and start command `python -m cricket_monitor.odds_api_worker`.

## Live service and state
- Railway service ID: `03f18a79-6230-431c-b674-9379087cc41c`.
- Latest verified deployment: `a44ff448-3b15-49b6-ba66-c57cc296be21`, status `SUCCESS`.
- Persistent SQLite volume is mounted at `/data`.
- The deployed worker polls the Odds-API.net exchange snapshot every 60 seconds and edits its Telegram report on a 300-second (5-minute) cadence.
- Railway runtime logs after deployment show a fresh exchange snapshot for the selected Sharjah Warriors v Abu Dhabi Knight Riders fixture.
- A successful deployment and source snapshot do **not** by themselves prove Telegram delivery. A real initial Telegram send, five-minute edit, and market-close edit still need end-to-end confirmation.

## Active safeguards
- `cricket_monitor/odds_api_worker.py` resolves only operator-selected fixtures and requires one exact two-runner Betfair Match Odds market.
- The worker rejects mismatched or duplicate runner identities, non-GBP markets, unknown/non-open market states, stale or invalid timestamps, non-finite/negative runner volumes, and runner totals that fail to reconcile with market `total_matched`.
- It does not infer matched volume from BACK/LAY available sizes or select a vaguely similar market.
- Telegram message IDs and report baselines are persisted in SQLite on the Railway volume.
- Five consecutive failed polling cycles cause the process to exit; Railway's `ALWAYS` restart policy is configured to restart it.
- A separate daemon watchdog checks cycle completion. If no polling cycle completes for 360 seconds, it terminates the wedged process so Railway can restart it.
- Successful cycles reset the consecutive-failure counter. Invalid snapshots are not published.

## Automated verification
- The latest GitHub Actions `Cricket core tests` run for the watchdog commit completed successfully.
- The latest Railway deployment for that commit completed successfully.
- Runtime evidence confirms a fresh exchange snapshot was sampled after deployment.
- No live Telegram send/edit/close sequence has yet been verified in this status record.

## Important limits
- Automatic recovery can restart a failed or stalled worker; it cannot repair an upstream provider outage, correct incorrect source data, or guarantee that a provider has published a market for a selected fixture.
- When the exact market or reliable volume data is unavailable, the worker must withhold the volume report rather than invent values.
- The worker does not auto-add or silently replace selected matches.
- Railway and GitHub Actions are best-effort hosted services; no 24/7 system can promise zero outages or exact schedule timing.
