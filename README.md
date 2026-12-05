# Cricket Market Monitor

A read-only cricket market-volume monitor. **Betwatch is the selected and only intended data source.** This project is separate from the tennis alert repository and uses its own Telegram integration.

## Intended operation

- Monitor up to 2 operator-selected cricket matches per day.
- Poll every 5 minutes (300 seconds).
- Send one initial Telegram message and edit that same message on later polls.
- Stop updates when the market is confirmed closed or settled.
- Report market-level and runner-level matched volume only when those exact values are present in a verified Betwatch response.
- Never label runner total matched as a Back/Lay split. The original cross-side formulas require explicit matched Back and matched Lay values from the provider.

## Betwatch integration status

Betwatch is selected in `config/target_event.json`, but the live adapter is **not yet implemented or enabled**.

The official API page documents REST access, a 14-day trial with 1,000 requests, and an example football live endpoint. It also describes refresh rates and per-endpoint limits. The public documentation available to this project does not yet establish the exact cricket endpoint, authentication header, cricket response schema, or whether the trial exposes the target cricket fixtures with the required matched-volume fields. We will not guess these details or reuse Skyfair event/market IDs.

The API is a separate product from Betwatch's website plans. The published pricing page lists API access from €100/month; the free API trial is temporary, not a permanent free live-data service. The website's free tier is delayed and football-only, so it is not a substitute for a live cricket API.

## Activation gates

Polling and recurring Telegram market updates remain disabled until all of the following are verified:

1. A valid Betwatch API access method is available.
2. The actual documented cricket live/event endpoint is confirmed.
3. A real cricket Match Odds response is captured and parsed, including event identity, runner names, market status, currency, and matched-volume fields.
4. The two intended matches can be resolved without reusing Skyfair identifiers.
5. Tests and a Telegram end-to-end update pass.

## Current configuration

- Source: Betwatch only
- Sport: Cricket
- Daily match limit: 2
- Poll interval: 5 minutes
- Polling: disabled pending verified API access and schema
- Telegram market updates: disabled pending successful live-source test

Telegram delivery was independently verified earlier for the cricket-only bot. That does not prove Betwatch market polling is active.

## Isolation and secrets

No tennis repository, tennis workflow, tennis bot, or tennis configuration is used. Never commit or paste API keys or Telegram tokens. The cricket Telegram bot remains separate.

No paid server or Oracle account is required or being requested.
