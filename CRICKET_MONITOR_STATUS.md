# Cricket Monitor Status

## Implemented and tested
- Source-independent market snapshot model.
- Market-level cumulative matched-volume reporting.
- Runner-level matched-volume reporting only when explicit per-runner values exist.
- Per-minute movement arrows against the previous snapshot.
- Telegram send-once / edit-same-message client.
- 60-second polling orchestration with bounded consecutive-error handling.
- Strict Match Odds parser for a captured Betfair-shaped market-book response.
- Tests reject non-Match-Odds markets, ambiguous runners, invalid volumes, and attempts to treat Back/Lay ladder sizes as matched money.

## Not yet implemented or verified
- Actual Skyfair247 cricket event-list URL and response schema.
- Actual Skyfair247 Match Odds market-book URL and response schema.
- Exact event-to-market resolution against live Skyfair247 cricket data.
- Whether Skyfair247 exposes cumulative matched volume per runner.
- Source-specific HTTP adapter and live integration tests.
- Dedicated cricket Telegram bot and repository secrets.
- Scheduled 60-second runtime, persistent Telegram message ID, and end-to-end live test.

## Hard correctness gates
1. Do not infer a cricket endpoint by changing the tennis endpoint sport ID.
2. Do not claim the monitor is live until a real Skyfair247 cricket event and Match Odds payload have been captured and parsed.
3. Do not split market total matched volume between teams.
4. Do not use available Back/Lay sizes as traded volume.
5. Do not enable scheduled polling until source parsing and Telegram delivery pass an end-to-end test.
