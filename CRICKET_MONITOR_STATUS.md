# Cricket Monitor Status

**Status: IMPLEMENTED, NOT YET DEPLOYED OR LIVE (per the last recorded deployment check).** The continuous Betfair worker is in this repository. The earlier Railway connection attempt used a former private repository path; the current source repository is `MAHAKAAL-NANDI/CRICKET-SYSTEM`. The present Railway service state has not been independently verified here.

## Provider contract verified
- Provider support confirmed each Match Odds runner has its own cumulative `matched` value, equal to Betfair `totalMatched`, denominated in GBP.
- Official provider docs specify the live WebSocket endpoint, authentication, subscribe acknowledgement, snapshots, delta frames, runner row identity, market status, ping/pong and stale frames.
- The user's dashboard screenshot shows Pro + WebSocket demo active through 10 December 2026, 06:18 (dashboard time).

## Implemented in repository
- `cricket_monitor/betfair_worker.py`: persistent async worker using the dedicated in-play WebSocket endpoint and `delta` mode; exact team-name allowlist; Match Odds row mapping; per-runner GBP matched amounts; independent one-second sampling loop; five-minute Telegram message edits; persistent SQLite message state; close-on-market-CLOSED; stale-feed guard; reconnect with exponential backoff.
- `Dockerfile` and `requirements.txt`: Railway container build.
- `config/selected_matches.json`: operator allowlist stores team names only; old Skyfair event/market IDs removed. The worker resolves the current Betfair event and market from the live cricket feed; it never auto-adds fixtures.
- `tests/test_betfair_worker.py`: tests for separate runner mapping, exact two-runner Match Odds, status mapping and handicap identity.
- `.github/workflows/betfair-live-probe.yml`: separate read-only provider probe.

## Important implementation safeguards
- No report is sent until the exact selected fixture and Match Odds market resolve uniquely, both team runner rows carry numeric matched values, and the market status is authoritative OPEN or CLOSED.
- Markets with extra runner rows or ambiguous exact fixture matches are refused.
- Back/Lay sizes, market-level totals and inferred splits are never used.
- One persistent SQLite record per selected fixture stores the Telegram message id and report baseline.
- The worker starts from a fresh snapshot after every reconnect and answers provider JSON ping frames with the required action=pong.
- The stream's quiet periods are sampled from the local book every second; sampling does not require a market-change frame every second.

## Historical deployment note
The initial Railway service-creation attempt used a former private repository path and reported that the Railway GitHub App could not access it. The current source repository is `MAHAKAAL-NANDI/CRICKET-SYSTEM`. Confirm the current Railway GitHub App repository access and service state in Railway before treating deployment as complete.

After the service exists:
1. Attach a persistent volume at `/data` for SQLite state.
2. Add Railway service variables `BETFAIR_ODDS_API_KEY` and `CRICKET_TELEGRAM_BOT_TOKEN` using the existing secret values (never commit or paste them into chat). Telegram chat id defaults to the already configured `1834313082`.
3. Set restart policy to ALWAYS and keep the service continuous (no cron schedule).
4. Deploy and verify logs show authenticated, subscribed, fresh live feed and exact runner mapping.
5. Verify one real selected match end-to-end: initial Telegram message, one five-minute edit to the same message, and a confirmed CLOSED market final update.

## Still not verified
- New worker tests have been committed but the latest GitHub Actions run is still in progress.
- Railway service deployment has not occurred.
- No live WebSocket snapshot or delta from this account has been observed by the production worker.
- No end-to-end Telegram send/edit/close test has passed.

**Do not describe the system as running or ready until the deployment and live end-to-end checks pass.**
