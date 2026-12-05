# Cricket Market Monitor

A read-only cricket Match Odds volume monitor. Skyfair247 is the intended source.

## Required output
- Total market matched volume.
- Team A = Team A BACK matched + Team B LAY matched.
- Team B = Team B BACK matched + Team A LAY matched.
- Refresh target: every 60 seconds.
- Telegram should send one initial message and edit that same message on subsequent updates.
- Stop when the market is confirmed closed.

## Volume integrity
- Available Back/Lay ladder sizes are liquidity, not matched volume.
- A runner's aggregate totalMatched does not reveal the separate Back and Lay matched amounts.
- Market totalMatched cannot be split into the requested four side-specific components.
- Never divide the market total, estimate side allocations, or label runner totals as the requested team totals.
- If the source does not expose the four required matched-side values, show them as unavailable.

## Current readiness
**BLOCKED — NOT LIVE / NOT DEPLOYED.**

The public Skyfair247 page identifies the configured event and Match Odds market, but the guest-accessible source has not provided live market socket events or a verified response containing the required four side-specific matched amounts. The public socket connection test connected successfully but received zero market events without an account session. The inspected page JavaScript indicates that the market socket obtains a session endpoint/token and joins an event room.

No source adapter, scheduled polling, or recurring market Telegram updates are enabled. This is intentional: enabling the monitor without the required source fields would produce misleading output.

## Telegram
The cricket-only Telegram connection test succeeded previously for chat ID 1834313082. That verifies message delivery only, not live market data.

## Isolation
This repository is cricket-only. It does not share code, workflows, secrets, match lists, logs, or runtime state with the tennis alert repository. It uses only cricket-specific configuration and secrets:
- `CRICKET_TELEGRAM_BOT_TOKEN`
- `CRICKET_TELEGRAM_CHAT_ID`

Never commit secrets or paste tokens into chat.

See `CRICKET_MONITOR_STATUS.md` for diagnostic findings and production gates.
