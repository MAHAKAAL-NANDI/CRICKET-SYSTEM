# Cricket Market Monitor

A read-only live cricket Match Odds volume monitor using Skyfair247 as the intended source.

## Intended operation
1. The operator supplies the two team names at the start of a live match.
2. The monitor resolves one exact Skyfair247 event and its Match Odds market.
3. It polls once every 60 seconds.
4. Telegram receives one initial message; later updates edit the same message.
5. A final update is sent and monitoring stops only after the market is confirmed closed.

## Volume integrity
- TOTAL VOLUME is the market-level cumulative matched amount.
- Team amounts appear only when Skyfair247 explicitly supplies cumulative matched/traded volume for each runner.
- Back/lay ladder sizes are available liquidity, not matched volume.
- Never divide market total between teams or infer allocations.

## Current readiness
NOT LIVE / NOT DEPLOYED. The Skyfair247 cricket event-list and market-book endpoints and their response schemas have not been verified. The tennis feed endpoint is not a cricket endpoint; changing its sport ID is not an acceptable substitute.

This repository contains the tested source-independent monitor core, a strict parser for a captured Betfair-shaped market-book object, and a manual cricket-only Telegram connection-test workflow. It does not yet contain a verified Skyfair247 HTTP adapter, live event resolver, scheduled runtime, or verified Telegram delivery.

No scheduled monitoring workflow is enabled. This prevents an unverified monitor from appearing operational.

## Test the cricket Telegram connection
1. Open [Cricket Telegram connection test](https://github.com/mantydas6-8016773981/cricket-market-monitor/actions/workflows/cricket-telegram-test.yml).
2. Tap **Run workflow**, then tap the green **Run workflow** button.
3. Wait for the run to finish. A successful run sends one message labelled "Cricket Market Monitor" to the configured chat.
4. If it fails because a secret is missing, check the repository's Actions secrets. The required names are listed below.

This test sends only one message. It does not start the market monitor.

## Isolation
This repository is cricket-only. It uses no tennis code, tennis Telegram bot, tennis secrets, or tennis workflow. Runtime configuration uses separate secrets:
- `CRICKET_TELEGRAM_BOT_TOKEN`
- `CRICKET_TELEGRAM_CHAT_ID`

Never commit secrets or paste tokens into chat.

See CRICKET_MONITOR_STATUS.md for exact implementation and deployment gates.
