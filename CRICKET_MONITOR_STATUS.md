# Cricket Monitor Status

**Status: BLOCKED — not running.**

## Source findings
- Source remains Skyfair247 only.
- Public `/market-data` repeats the same market-level matched value on both selection records.
- Public event data has odds/status metadata but no verified per-runner traded-volume field.
- Anonymous full-market socket configuration returned no socket endpoint; it requires account ID/token.
- No account/session credential is requested or bypassed.

## Selected match
- Abu Dhabi Knight Riders v Gulf Giants (event `36395133`, market `1.266438012`) was removed from `config/selected_matches.json` after the user confirmed the match ended.
- Historical state is retained and marked `disabled`; the old match cannot silently restart if it is accidentally reselected.
- Current active selection list is empty.

## Core implementation
- The in-process monitor engine now supports one-second sampling, a separate five-minute Telegram edit interval, per-runner deltas, stable sampling cadence despite fetch latency, and stop-on-close behaviour.
- The report formatter uses only each runner's own cumulative matched field; it keeps market-wide total separate.
- It fails closed when either runner volume is missing.
- Latest automated test run for the sampler changes is pending; no successful live integration test has been completed.

## Deployment and safety
- The old GitHub Actions workflow ran one snapshot per five-minute schedule; it was not a continuous one-second sampler.
- The scheduled workflow skips diagnostics, browser setup, polling and state persistence when the active selection list is empty.
- The live runner requires explicit verification of team-level traded volume, continuous one-second sampling, and five-minute same-message Telegram editing.
- No bet-placement routes are used.

## Remaining activation requirements
1. Skyfair supplies an authorized read-only per-selection traded-volume feed.
2. A suitable continuously running worker is deployed.
3. Live tests verify one-second sampling, per-team deltas, five-minute Telegram edits, and shutdown on market close.

No live market monitor is currently running.
