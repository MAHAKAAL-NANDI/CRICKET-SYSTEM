# Cricket Monitor Status

## Selected source and configuration
- Source: Betfair Exchange only.
- Sport: cricket.
- Daily limit: up to 2 operator-selected matches.
- Poll interval target: 300 seconds (5 minutes).
- Telegram behavior: send one initial message and edit the same message on subsequent updates.
- Tennis project: completely separate; no tennis files, workflows, bot, or secrets are used.

## Implemented
- Source-independent market snapshot model.
- Market-level and runner-level cumulative traded-volume reporting, with runner totals clearly labelled.
- Reporting explicitly refuses to represent runner totals as Back/Lay splits.
- Telegram send-once / edit-same-message client.
- Polling orchestration default set to 300 seconds.
- Cricket-only Telegram connection test previously succeeded; this confirms Telegram delivery only.

## Betfair API facts verified from official documentation
- API requests require an Application Key and session token.
- Delayed key data has a variable delay of 1–180 seconds.
- Delayed Stream API data is conflated to a 3-minute message interval.
- Live key is inactive by default; official guidance states a one-off £499 activation fee after account verification.
- Market-level traded volume is exposed as tv; runner-level traded volume is exposed through EX_TRADED_VOL / runner tv.
- Aggregate market data does not provide the requested cross-side formulas (Team A = A Back + B Lay; Team B = B Back + A Lay). Do not invent those values.

## Not yet implemented or verified
- Betfair authentication/session acquisition and refresh.
- Betfair cricket event and Match Odds market discovery.
- A real cricket market-book response from the user's account.
- Source-specific Betfair adapter and parser integration tests.
- Live API key status and actual data latency for the user's account.
- Scheduled recurring market polling and end-to-end Telegram market update.

## Activation status
Polling is disabled. Recurring Telegram market updates are disabled. Do not claim the monitor is active until account access, the actual cricket market response, parser tests, and an end-to-end Telegram update all pass.

## Security
Never put Betfair passwords, session tokens, application keys, or Telegram tokens in chat or committed files. Use GitHub Actions repository secrets only after the integration is ready.
