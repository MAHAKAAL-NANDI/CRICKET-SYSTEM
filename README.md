# Cricket Market Monitor

This repository is separate from the tennis alert system. Intended operation remains up to two cricket matches per day, five-minute checks, and one Telegram message edited on subsequent updates. The project is **not active**.

## Betfair Exchange feasibility check

Betfair's official developer documentation currently lists India among restricted IP regions for API access. API requests from restricted IP regions are automatically blocked. The official documentation also states that the Delayed Application Key does not return total matched volume per selection, and that Live App Key access is not generally permitted for read-only use. Live-key activation for personal betting requires a £499 fee and is not an appropriate assumption for this read-only monitor.

Consequences:
- Do not create a Betfair account solely for this monitor.
- Do not attempt to bypass geographic restrictions.
- Do not claim Betfair API polling is possible from the user's current region.
- Do not claim runner-level matched volume is available from the Delayed key.
- Keep polling and recurring Telegram updates disabled.

## Data integrity rules

Never substitute available Back/Lay liquidity, estimates, or equal allocations for matched volume. Never label runner totals as the requested cross-side calculations:
- Team A = A Back + B Lay
- Team B = B Back + A Lay

Only report a value when the provider explicitly supplies the required matched-volume field.

## Current status

- Configured source preference: Betfair Exchange
- Geographic API access: documented as restricted for India
- Betfair account/API credentials: not configured
- Runner matched volume on Delayed key: unavailable
- Polling: disabled
- Telegram market updates: disabled
- Previous Telegram connection test: delivery only; not proof of market-data integration

## Next decision

A different data provider with documented cricket market-volume access from India must be selected and tested before implementing or activating a replacement adapter. No source should be substituted without the user's approval.
