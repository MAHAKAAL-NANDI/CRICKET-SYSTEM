# Cricket Market Monitor

This is a standalone cricket-only repository. It does not call or modify the tennis alert repository.

## Agreed monitor behaviour

- Source: Betfair Exchange API only.
- One displayed number: Match Odds market-level **MarketBook.totalMatched**.
- Maximum two operator-selected matches per day.
- Poll interval: 300 seconds.
- Telegram: send one initial message and edit that same message on later polls.
- Stop when the market status is CLOSED or SETTLED.
- Read-only: the adapter calls only `listMarketBook`; it places no bets.

## Data integrity

The adapter accepts only the explicit market-level `totalMatched` field. It ignores runner-level totals and all available Back/Lay prices. If the market-level field is absent or invalid, the report says N/A; it never estimates or reconstructs a value.

## Current blocker

The Betfair adapter and unit tests are implemented, but the service is **not live**. Betfair API access is restricted for IPs in India, and the project has no verified permitted API session or real market response. Do not use a VPN or a remote runner to evade regional restrictions. A delayed-key documentation inconsistency also means the market-level total field must be verified using a lawful, permitted response before activation.

Required configuration names are `BETFAIR_APP_KEY`, `BETFAIR_SESSION_TOKEN`, `BETFAIR_MARKET_ID`, `BETFAIR_EVENT_NAME`, `CRICKET_TELEGRAM_BOT_TOKEN`, and `CRICKET_TELEGRAM_CHAT_ID`. Never paste secrets into chat or commit them to the repository.

## Status

- Betfair market-book adapter: implemented, not live-tested.
- Market-level total parser: implemented and unit-tested.
- Telegram send/edit client: implemented, not end-to-end tested with market data.
- 5-minute polling orchestration: implemented, not activated.
- Live polling and recurring Telegram market updates: disabled pending lawful API access and source-field validation.

The old Skyfair discovery workflow and Skyfair adapter have been removed because Skyfair is not the selected source.
