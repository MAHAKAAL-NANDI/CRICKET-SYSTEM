# Cricket Monitor Status

## Agreed reporting configuration
- Preferred source: Betfair Exchange.
- Report one figure only: the Match Odds market-level total matched volume.
- No separate Team A / Team B figures and no Back/Lay split.
- Up to 2 operator-selected cricket matches per day.
- Five-minute polling target.
- Telegram sends one initial message and edits the same message on subsequent updates.
- Entirely separate from the tennis repository.

## Betfair API feasibility
Betfair's current official developer documentation says the Delayed Application Key can provide market-level total matched volume, while total matched volume per selection is unavailable. The Delayed key is delayed and its stream updates are conflated; it is intended for development/testing.

A separate access blocker remains: Betfair lists India among regions restricted from API access. A VPN must not be used to bypass regional restrictions. Account, application key and session token are also required. The Live key is not a general read-only workaround and has a £499 activation fee for personal betting use.

## Implemented project components
- Source-independent snapshot model and reporting safeguards.
- Telegram send-once / edit-same-message client.
- Polling orchestration default set to 300 seconds.
- Previous cricket-only Telegram connection test verified message delivery only.

## Not implemented or verified
- Lawful Betfair API access from the user's region.
- Live Betfair cricket market adapter and parser.
- End-to-end market-to-Telegram test.

## Activation status
Polling is disabled. Recurring Telegram market updates are disabled. Do not activate until lawful Betfair API access is confirmed and a real cricket Match Odds response containing the market-level total matched field has been validated.

## Data integrity
Report only the single market-level total matched value. Never substitute available liquidity, estimates, runner allocations, or inferred Back/Lay values.

## Replacement-provider investigation — 2026-12-05
Sportbex documents a cricket market endpoint with market and per-runner totalMatched fields, but production access requires a paid plan and server-IP whitelisting. It is not configured or approved. Betfair remains the user's preference.
