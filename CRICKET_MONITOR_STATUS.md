# Cricket Monitor Status

**Status: BLOCKED — no active selection; team-level data and continuous worker are not verified.**

## Source findings
- Source remains Skyfair247 only.
- Public `/market-data` repeats the same market-level matched value on both selection records.
- Public event data has odds/status metadata but no verified per-runner traded-volume field.
- Anonymous full-market socket configuration returned no socket endpoint; it requires account ID/token.
- No account/session credential is requested or bypassed.

## Selected match
- The previous Abu Dhabi Knight Riders v Gulf Giants selection (event `36395133`, market `1.266438012`) was removed from `config/selected_matches.json` after the user confirmed the match ended.
- Historical state in `config/monitor_state.json` is retained.
- Current active selection list is empty.

## Runtime and safety
- The old GitHub Actions workflow ran one snapshot per five-minute schedule. It was not a continuous one-second sampler.
- The scheduled workflow now skips diagnostics, browser setup, polling and state persistence when the active selection list is empty.
- The runner requires explicit verification of team-level traded volume, continuous one-second sampling, and five-minute same-message Telegram editing.
- The runner also checks that both configured teams have actual runner-level cumulative volume before any Telegram send/edit.
- No bet-placement routes are used.

## Remaining activation requirements
1. Skyfair supplies an authorized read-only per-selection traded-volume feed.
2. A suitable continuous worker is deployed.
3. Live tests verify one-second sampling, per-team deltas, five-minute Telegram edits, and shutdown on market close.

No live market monitor is currently running.
