# Cricket Market Monitor

Standalone cricket-only project. It does not call or modify any other monitoring repository.

## Required behaviour
- Operator-selected cricket Match Odds markets only; maximum two matches per day.
- Read-only. No bet placement or order management.
- Track actual cumulative traded/matched money separately for each team.
- Sample every second, calculate each team's increment, and edit one Telegram message per match every five minutes.
- Stop updates when the market is confirmed closed or settled.

## Verified source findings
- Skyfair247 public `/market-data` repeats the same market-level matched value on both selection records. It is not two team-level totals.
- Skyfair Back/Lay available sizes are liquidity, not traded money.
- The anonymous Skyfair full-market socket configuration requires account ID/token; no authentication bypass is used.
- OddsPapi documents `exchangeMeta` as exchange metadata (including liquidity/lay-price examples), but does not guarantee a per-selection `tradedVolume` field or document its units/semantics.
- The OddsPapi manual diagnostic discovers live cricket fixtures with the documented `statusId=1` filter first, then checks Betfair Exchange odds per fixture. Fixture discovery is deliberately independent of `hasOdds=true` so suspended in-play markets do not hide live matches. The diagnostic inspects Match Odds/Match Winner metadata and never changes the operator-selected match list.

## Current status: BLOCKED — SELECTED FIXTURE NOT PRESENT / END-TO-END UNVERIFIED
- Current operator-selected fixture: Sharjah Warriors v Abu Dhabi Knight Riders. The latest production WebSocket snapshot did not contain this fixture, so no runner volumes or Telegram report were produced.
- The Railway worker now runs the continuous Betfair WebSocket implementation; it authenticated and subscribed to both live and prematch cricket feeds.
- Exact two-runner Match Odds identity checks remain mandatory. The explicit Sharjah Warriors / Sharjah Warriorz franchise-name alias is covered by tests; abbreviations and prefix matches remain rejected.
- The one-second sampling and five-minute same-message Telegram edit loops are implemented, but their complete live data-to-Telegram behaviour remains unverified until the selected fixture appears with valid runner data.

Do not treat market total matched as either team's matched money. Do not divide the market total, infer team shares, or substitute Back/Lay available liquidity.

## Activation requirements
1. Verify distinct cumulative traded/matched values for both selections from an authorized source.
2. Verify units, currency, cumulative semantics, source timestamps, and update cadence.
3. Integrate and test a production adapter that maps the two runner values correctly.
4. Deploy a continuously running worker with persistent state and restart recovery.
5. Pass live tests for one-second sampling, per-team deltas, five-minute same-message Telegram edits, and shutdown on market close.

Until all requirements pass, this project must remain disabled and must not be described as ready or active.

## Betfair Odds API evaluation (2026-12-07)
- The provider confirmed that each runner row in live and prematch feeds carries `matched`, representing that runner's cumulative Betfair `totalMatched`, in GBP. This is actual matched money, not available Back/Lay liquidity or a market-wide total.
- The provider documents `MATCH_ODDS` rows and a WebSocket feed. Full mode coalesces changed events to at most one update per second; live stream changes carry market status and Betfair publish timestamps.
- A manual workflow, `.github/workflows/betfair-odds-api-probe.yml`, checks the API key entitlement and searches the selected fixture on live and prematch cricket feeds. It prints only the two selected teams' runner-level matched values and safe account capabilities.
- The existing selected event/market IDs are Skyfair identifiers; the new provider must resolve its own event and Match Odds market IDs by exact team names. The diagnostic does not rewrite the allowlist.
- Do not activate production until the provider has enabled WebSocket access and a real selected cricket market has passed runner mapping, GBP, status, update, reconnect, and Telegram tests.

## Secrets
Keep `BETFAIR_ODDS_API_KEY`, `ODDSPAPI_API_KEY` (legacy diagnostic only, if still needed), and `CRICKET_TELEGRAM_BOT_TOKEN` in GitHub Actions secrets. Never paste credentials into chat, logs, or committed files.


- The previous diagnostic run found live fixtures, but the `/odds` request failed with HTTP 403 because the request explicitly supplied `bookmakers=betfair-ex`. OddsPapi documents that a restricted bookmaker slug can cause the entire request to be rejected. The probe now requests the fixture odds without a bookmaker filter and checks the returned `bookmakerOdds` map for `betfair-ex`; this avoids failing the whole request before determining whether the key has access to that exchange.


## Betfair Pro + WebSocket demo verification
- Support activated the Pro + WebSocket demo through 2026-12-10 06:18 (dashboard time), as shown in the user-provided dashboard screenshot.
- The manual workflow `.github/workflows/betfair-live-probe.yml` runs `scripts/betfair_live_probe.py`.
- It checks account entitlements, scans the live cricket board for exact two-runner `MATCH_ODDS` markets with numeric runner-level `matched` values, and performs a WebSocket authentication/subscription/snapshot check.
- It is diagnostic only: it does not send Telegram messages, alter the selected matches, or enable production.
- Run it from GitHub Actions → “Betfair live cricket matched-volume and WebSocket verification” → Run workflow. Review `PROBE_RESULT` and the `WS_AUTHENTICATED` / `WS_SUBSCRIBED` lines.
- The result must be a live cricket sample with both runner values before any production worker is enabled. If no live cricket fixture is on the board during the run, repeat during a live match.


## Continuous Betfair worker
The continuous worker is implemented in `cricket_monitor/betfair_worker.py` and packaged by the root `Dockerfile`. It uses the dedicated live WebSocket endpoint in `delta` mode, resolves only the exact team names in `config/selected_matches.json`, and reports separate per-runner cumulative matched GBP values. It does not auto-add matches.

The worker needs a persistent Railway volume mounted at `/data`, plus Railway service variables `BETFAIR_ODDS_API_KEY` and `CRICKET_TELEGRAM_BOT_TOKEN`. Telegram chat ID defaults to the configured `1834313082`. It must run as a continuous service with restart policy ALWAYS, not as a cron job.

**Deployment status (2026-12-10):** Railway's latest deployment completed successfully with the Betfair WebSocket worker, persistent `/data` volume, and restart policy configured. Runtime authentication succeeded and the worker subscribed to both live and prematch cricket feeds. The latest live snapshot contained no events and the prematch snapshot contained 26 events, but the configured Sharjah Warriors v Abu Dhabi Knight Riders fixture was not among the matched markets. No runner volumes or Telegram message were produced during this check; production alerting remains blocked for this selected fixture until it appears and passes exact runner validation.


## Live ladder and calculation trial
- The current provider exposes up to three available-to-back and three available-to-lay levels per Match Odds runner, with price and available size at each level.
- The worker displays those three levels for both selected teams. It also shows two paired-liquidity totals: Team A BACK + Team B LAY, and Team B BACK + Team A LAY. These are explicitly labelled **available liquidity, not traded money**.
- Once the selected Match Odds market appears on the provider's `live` feed with status `OPEN`, the worker starts recording one observation per second to the persistent SQLite volume. Each observation stores both runners' cumulative matched values and all four three-level ladders. Observations are retained for seven days.
- The Telegram report is refreshed immediately when live monitoring starts, then edited every five minutes in the same message. This preserves the no-repeat-notification behaviour.
- The provider does **not** expose market-wide BACK-initiated versus LAY-initiated matched amounts, full depth beyond three levels, or the full traded-by-price ladder. The worker must not label available sizes as traded amounts or claim an exact BACK/LAY traded split. The live trial records observable data so the calculation method can be assessed without inventing unavailable fields.
