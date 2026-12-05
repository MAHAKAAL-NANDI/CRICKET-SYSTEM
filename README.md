# Cricket Market Monitor

This repository is completely separate from the tennis alert system. Intended operation: up to two cricket matches per day, five-minute checks, and one Telegram message edited on subsequent updates. Reporting is one market-level total matched figure only. The project is **not live**.

## Agreed reporting mode

- Preferred source: Betfair Exchange.
- Report only one Match Odds market-level total matched amount.
- No separate Team A / Team B figures.
- No Back/Lay matched-volume split.
- Never substitute available liquidity or estimates for matched volume.

## Betfair Exchange blockers

Betfair's current developer documentation lists India among IP regions restricted from API access. Do not use a VPN to bypass regional restrictions.

There is a documentation inconsistency that must be resolved with an actual permitted API response: one official application-key overview table says market-level total matched is available with a Delayed key, while the same page's detailed text says the Delayed key does not return traded-volume data through listMarketBook. Therefore this project does not assume the market total field is available until a real response verifies it.

Betfair API use also requires an account, application key and session token. A Live key is not a general read-only workaround; personal betting activation has a £499 fee and read-only use is restricted.

## Implementation status

- Generic polling orchestration: present (300-second default; sends once and edits the same Telegram message).
- Telegram client: present.
- Betfair source adapter: **not implemented**.
- Betfair credentials: not configured.
- Actual Betfair market response: not validated.
- End-to-end market-data-to-Telegram test: not run.
- Core unit/compile test workflow: latest run succeeded.

## Activation status

Polling and recurring Telegram market updates remain disabled. Do not enable them until lawful Betfair API access is confirmed, a real cricket Match Odds response verifies the market-level total matched field, and the Betfair adapter passes tests.

## Strict separation

This cricket repository owns its own configuration, workflow, secrets and Telegram state. Do not modify or call the tennis repository or its workflows.

## Data integrity

Report only the single market-level total matched value when the source explicitly provides it. Never substitute available liquidity, estimates, runner allocations or inferred Back/Lay values.
