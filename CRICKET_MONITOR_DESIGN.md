# Cricket Market Monitor — Skyfair247-Only Design

## Source and scope
- Skyfair247 is the sole source. Do not switch to Betfair, Bet Angel, Betwatch, or another provider.
- Operator-selected cricket Match Odds markets only; maximum two matches per day.
- Read-only. No bet placement, order management, or authentication bypass.

## Required data contract
For each selected Match Odds market, Skyfair must provide:
- Event ID and market ID.
- Market status and source timestamp.
- Currency/unit.
- Market-wide cumulative matched amount.
- A separate cumulative traded/matched amount for each runner/selection, keyed by stable selection ID and name.

A market-wide total repeated on both selection records is not runner-level volume. Available Back/Lay sizes and odds movements are not matched money. No inferred or divided values are permitted.

## Sampling and reporting
- Sample source runner totals every second using a continuously running worker.
- Calculate each runner's increment from its previous valid sample.
- Send one Telegram message per match and edit that same message every five minutes.
- Include both teams' cumulative totals, five-minute deltas, market total, and update timestamp.
- Stop on confirmed CLOSED/SETTLED status.
- Keep independent per-match state so one market cannot block another.

## Current implementation status
The public Skyfair feed inspected so far does not expose verified per-runner traded volume. The anonymous socket configuration request is empty without account ID/token. The current GitHub Actions job is a one-snapshot-per-run workflow, not the required continuous worker. Polling and Telegram market updates remain disabled.

## Activation gate
Do not enable the worker until an authorized Skyfair feed exposes distinct per-runner cumulative traded amounts and all live integration tests pass.
