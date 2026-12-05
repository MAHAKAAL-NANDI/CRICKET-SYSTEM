# Cricket Market Monitor

Standalone cricket-only project. It does not call or modify the tennis alert repository.

## Agreed behaviour
- Source: Skyfair247 cricket Match Odds.
- **Telegram alerts only for match(es) explicitly selected by the operator.**
- No automatic selection or alerting for other matches found in the Skyfair247 feed.
- An empty selected-match list means no match alerts are sent.
- Maximum two operator-selected matches per day.
- One displayed figure: explicit market-level matched total only.
- Poll every 300 seconds (5 minutes).
- Telegram sends one initial message and edits the same message on subsequent polls.
- Stop when the market closes or settles.
- Read-only monitoring; no bet placement.

## Source discovery
The public Skyfair247 event page displays a Match Odds market-level "Matched" amount. Known page patterns:

- Event: https://skyfair247.live/event?type=4&id={event_id}&market={market_id}
- Full market: https://www.faire247.live/d/dash/fullmarket/4/{event_id}/{market_id}

The API endpoint and JSON response contract still need verification. Polling and Telegram market updates remain disabled until the endpoint, response schema, status mapping, and real market-level matched field are verified.

## Data integrity
Only an explicit market-level matched field is acceptable. Never derive the figure from runner totals or available Back/Lay liquidity. If the API response does not expose an explicit market-level value, report N/A.

## Separation
All code and configuration remain in this repository. The tennis repository and its secrets/workflows are not to be modified.