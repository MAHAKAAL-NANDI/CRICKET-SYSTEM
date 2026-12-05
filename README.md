# Cricket Market Monitor

A read-only cricket market-volume monitor. **Betfair Exchange is the selected data source.** This project is separate from the tennis alert repository and uses its own Telegram integration.

## Intended operation

- Monitor up to 2 operator-selected cricket matches per day.
- Check for updates every 5 minutes (300 seconds).
- Send one initial Telegram message and edit that same message on later polls.
- Stop updates when the market is confirmed closed or settled.
- Report market-level and runner-level traded volume only from Betfair's explicit traded-volume fields.
- Never label runner total matched as a Back/Lay split. The original cross-side formulas require side-specific aggregate matched data, which the public market stream does not expose as a Back/Lay breakdown.

## Betfair API contract

The official Exchange API provides listMarketBook dynamic market data, including traded volume. Stream API market data fields include EX_TRADED_VOL (market and runner traded volume) and market-level tv (total matched across the market). The Exchange Stream API endpoint is stream-api.betfair.com:443.

For market-wide aggregate activity, report:
- Market total: market tv.
- Each team: that runner's tv / EX_TRADED_VOL, explicitly labelled runner total matched.

These values are not the requested cross-side formulas:
- Team A = A Back + B Lay
- Team B = B Back + A Lay

Those formulas must remain unavailable unless Betfair explicitly supplies the four side-specific aggregate values. Do not infer them from traded ladders, available liquidity, or runner totals.

## Access and delay

A Betfair account, Application Key, and session token are required for API requests. Betfair creates a Delayed key for development and a Live key that is inactive by default. The official developer guidance states:
- Delayed data has a variable delay of 1–180 seconds.
- Delayed Stream API updates are conflated and delivered in a single message every 3 minutes.
- Live-key activation requires account verification and a one-off £499 activation fee.

Therefore this project does not claim free real-time access. The Live API has not been activated or tested for the user's account. See the official [Betfair API getting-started guide](https://support.developer.betfair.com/hc/en-us/articles/115003864651-How-do-I-get-started), [delayed vs live key guide](https://support.developer.betfair.com/hc/en-us/articles/360009638032-When-should-I-use-the-Delayed-or-Live-Application-Key), and [Stream API documentation](https://betfair-developer-docs.atlassian.net/wiki/spaces/1smk3cen4v3lu3yomq5qye0ni/pages/2687396).

## Activation gates

Polling and recurring Telegram market updates remain disabled until all of the following are verified:

1. Betfair account API access and credentials are available securely.
2. The account's key mode (Delayed or Live) is confirmed and its delay is acceptable.
3. A real cricket Match Odds market is discovered through Betfair, with event and market IDs verified from Betfair itself.
4. Market status, runner names, market-level tv, runner-level tv, currency, and timestamps are parsed correctly.
5. Tests and a Telegram end-to-end update pass.

## Current configuration

- Source: Betfair Exchange only
- Sport: Cricket
- Daily match limit: 2
- Poll interval: 5 minutes
- API credentials: not configured
- Live key: not verified/activated
- Polling: disabled
- Telegram market updates: disabled pending source test

Telegram delivery was independently verified earlier for the cricket-only bot. That does not prove Betfair market polling is active.

## Isolation and secrets

No tennis repository, tennis workflow, tennis bot, or tennis configuration is used. Never commit or paste API keys, session tokens, passwords, or Telegram tokens. Store credentials only in the cricket repository's GitHub Actions secrets after the integration is ready.

No paid server or Oracle account is required or being requested.
