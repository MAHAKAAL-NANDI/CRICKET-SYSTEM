# Cricket Market Monitor

A read-only cricket Match Odds volume monitor. Skyfair247 remains the original target source; an independent exchange feed is being evaluated as an alternative.

## Reporting modes

When a verified source supplies the required fields, the monitor can report:
- Total market matched volume.
- Team A = Team A BACK matched + Team B LAY matched.
- Team B = Team B BACK matched + Team A LAY matched.

If only runner-level cumulative matched totals are supplied, the monitor can instead report:
- Market total matched.
- Team A runner total matched.
- Team B runner total matched.

**Runner total matched is not the same as Back matched + opposing Lay matched.** The report labels it separately and never pretends it satisfies the original formula. Available Back/Lay ladder sizes are unmatched liquidity and are never reported as traded money.

## Refresh and Telegram behavior

- Target refresh interval: 60 seconds.
- Telegram sends one initial message and edits that same message on subsequent updates.
- Stop when the market is confirmed closed.

## Alternative source evaluation

Sportbex publicly documents a cricket Match Odds endpoint returning market totalMatched, per-runner totalMatched, and a per-price tradedVolume ladder. Its documentation says access is controlled by server IP whitelisting. The documented response is a Betfair-shaped example, not proof that the target event is covered or that the service is already accessible to this repository.

Before enabling a provider:
1. Confirm account/trial access and approved server IP allowlisting.
2. Resolve the target fixture and Match Odds market from that provider's own event/market IDs; do not reuse Skyfair IDs blindly.
3. Capture a real response for the target fixture and validate runner names, currency, market status, and volume fields.
4. Verify that runner totalMatched is cumulative and report it only under that exact label.
5. Keep 60-second polling and Telegram updates disabled until the live integration test passes.

No provider account, payment, API credential, or IP allowlisting has been created by this repository change.

## Current readiness

**NOT LIVE / NOT DEPLOYED.**

The guest-accessible Skyfair247 source has not provided a verified live market subscription. The alternative provider is documented but not yet connected or validated against the target event. No recurring market Telegram updates are enabled.

## Telegram

The cricket-only Telegram connection test previously succeeded for chat ID 1834313082. That verifies message delivery only, not live market data.

## Isolation

This repository is cricket-only. It does not share code, workflows, secrets, match lists, logs, or runtime state with the tennis alert repository. It uses only cricket-specific configuration and secrets:
- CRICKET_TELEGRAM_BOT_TOKEN
- CRICKET_TELEGRAM_CHAT_ID

Never commit secrets or paste tokens into chat.

See CRICKET_MONITOR_STATUS.md for diagnostic findings and production gates.

## Free server preparation

A cricket-only Oracle Cloud Always Free VM preparation guide and fail-closed preflight script are in [`deploy/oracle-free/`](deploy/oracle-free/README.md). These files do not start polling. Live deployment remains blocked until a real market-data provider response and adapter are verified.
