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

This repository currently contains the tested source-independent monitor core and a strict parser for a captured Betfair-shaped market-book object. It does not yet contain a verified Skyfair247 HTTP adapter, live event resolver, scheduled runtime, or configured Telegram bot.

No scheduled workflow is enabled. This prevents an unverified monitor from appearing operational.

## Isolation
This repository is cricket-only. It uses no tennis code, tennis Telegram bot, tennis secrets, or tennis workflow. Runtime configuration must use separate secrets:
- CRICKET_TELEGRAM_BOT_TOKEN
- CRICKET_TELEGRAM_CHAT_ID

Never commit secrets or paste tokens into chat.

See CRICKET_MONITOR_STATUS.md for exact implementation and deployment gates.
