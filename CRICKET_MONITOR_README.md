# Cricket Market Monitor

This branch is a development workspace only. The repository still contains the tennis application; do not deploy this branch as a cricket service.

## Current behavior in the core

- User-provided team names are intended to identify one exact Match Odds event.
- The normalized market model supports market-level total matched volume and per-runner cumulative matched volume.
- Reports show team allocations only when the source provides explicit runner-level `totalMatched` values.
- Available Back/Lay sizes are never treated as traded money.
- The Telegram client sends once and edits the same message on later polls.
- The monitor polls at 60-second intervals and stops only when the market status is CLOSED or SETTLED.

## Source adapter status

`cricket_monitor/skyfair_adapter.py` parses a captured Betfair-shaped market-book response and fails closed if the requested teams are missing, duplicated, or the market is not Match Odds.

**It is not yet connected to Skyfair247.** The tennis endpoint `/api8/getskyfairallevents/2` is not a verified cricket endpoint. Do not substitute `/4` without a live response proving the endpoint and schema. The event-list schema, market-detail URL, authentication requirements, and runner matched-volume availability still need a real Skyfair cricket sample.

## Separate deployment requirements

Before enabling any workflow:

1. Move the cricket-only files into the dedicated `cricket-market-monitor` repository.
2. Verify and capture the Skyfair cricket event-list and Match Odds market-book responses.
3. Implement the source-specific event resolver and market fetcher against those captured responses.
4. Create a separate Telegram bot and use separate secrets:
   - `CRICKET_TELEGRAM_BOT_TOKEN`
   - `CRICKET_TELEGRAM_CHAT_ID`
5. Add a scheduled runner and persistent state only in the dedicated cricket repository.
6. Test a full live match read-only before relying on updates.

No tennis secrets or bot token are used by this project.
