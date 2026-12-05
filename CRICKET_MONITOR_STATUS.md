# Cricket Monitor Status

## Agreed configuration
- Preferred source: Betfair Exchange.
- Report one figure only: Match Odds market-level total matched volume.
- No Team A / Team B figures and no Back/Lay split.
- Maximum 2 operator-selected matches per day.
- Five-minute polling target.
- Telegram sends one initial message and edits the same message on subsequent updates.
- Completely separate from the tennis repository.

## Current blockers
1. Betfair's current developer documentation lists India among API-restricted IP regions. Do not use a VPN to bypass regional restrictions.
2. Official Betfair documentation is inconsistent about whether the Delayed Application Key returns market-level total matched: its overview table says yes, but detailed text says the Delayed key does not return traded-volume data through listMarketBook. A real permitted API response must settle this before coding the field parser.
3. No Betfair source adapter exists in this repository.
4. Betfair account credentials, App Key and session token are not configured.
5. No end-to-end market-data-to-Telegram test has been run.

## Existing components
- Generic polling orchestration with 300-second default.
- Telegram send-once / edit-same-message client.
- Core compile and unit-test workflow; latest run succeeded.

## Activation
Polling is disabled. Recurring Telegram updates are disabled. Do not activate until lawful API access, market-total field availability, adapter parsing, and Telegram integration are all verified.

## Separation
Do not modify, invoke, or share configuration, secrets, schedules, workflows, or Telegram message state with the tennis alert repository.

## Data integrity
Never replace matched volume with available liquidity or estimates. Report only the single market-level total matched figure if explicitly returned and validated.
