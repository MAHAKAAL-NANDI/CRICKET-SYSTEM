# Cricket Market Monitor

This repository is separate from the tennis alert system. Agreed operation: up to two cricket matches per day, five-minute checks, and one Telegram message edited on subsequent updates. Reporting is a **single market-level total matched volume** figure only. The project is **not active**.

## Agreed reporting mode

- Source preference: Betfair Exchange.
- Report only the Match Odds market-level total matched amount.
- No separate Team A / Team B figures.
- No Back/Lay matched-volume split.
- Never substitute available liquidity or estimates for matched volume.

## Betfair Exchange feasibility

Betfair's current official developer documentation says the Delayed Application Key can provide market-level total matched volume, but not total matched volume per selection. The Delayed key provides delayed data and its Stream API updates are conflated.

A separate blocker remains: Betfair lists India among IP regions restricted from API access. Do not use a VPN to bypass regional restrictions. API access also requires a Betfair account, application key and session token. The Live key is not a general read-only workaround; personal betting activation requires a £499 fee.

Consequences:
- Keep Betfair as the preferred source.
- Do not claim the API can currently be accessed from the user's region.
- Do not ask the user to pay for Live-key activation.
- Keep polling and recurring Telegram updates disabled until lawful access is confirmed.
- Validate a real cricket Match Odds response and its market-level total matched field before activation.

## Current status

- Reporting mode: single market-level total matched
- Configured source preference: Betfair Exchange
- Market-level total matched: documented as available on Delayed key
- Geographic API access: restricted for India
- Account/API credentials: not configured
- Polling: disabled
- Telegram market updates: disabled
- Previous Telegram connection test: delivery only; not proof of market-data integration

## Replacement-provider investigation (2026-12-05)

Sportbex is a technically promising candidate, but documented production access requires an active paid plan and server public-IP whitelisting. It is not approved or configured. Betfair remains the user's preferred source.
