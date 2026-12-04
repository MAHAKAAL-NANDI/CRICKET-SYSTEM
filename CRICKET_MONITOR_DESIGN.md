# Cricket Market Monitor — Design

## User workflow
The operator supplies the two team names once at the start of a live match. The monitor resolves the exact event and Match Odds market from Skyfair247, then polls every 60 seconds until the market is confirmed closed.

## Telegram behavior
- Send one initial message.
- Edit that same message for each subsequent poll.
- Include total market matched volume and movement since the previous poll.
- Include each team's cumulative matched volume only if the feed exposes explicit runner-level traded volume.
- Send a final status and stop when the market is confirmed closed.

## Data contract
A normalized snapshot contains event identity, market identity, market status, event/team names, market-level total matched volume, optional runner-level matched volume, currency, and observation timestamp.

Back/lay odds and available sizes are liquidity fields. They must never be mapped to matched-volume fields.

## Source discovery gate
Before the Skyfair adapter is written, capture actual Skyfair247 cricket responses for:
1. Cricket event list or in-play event discovery.
2. Selected event's available markets.
3. Exact Match Odds market book.

Verify endpoint paths, authentication requirements, field names, status semantics, currency units, and update cadence from those responses. Do not guess any of them.
