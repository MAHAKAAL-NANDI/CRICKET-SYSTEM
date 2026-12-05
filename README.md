# Cricket Market Monitor

Standalone cricket-only project. It does not call or modify the tennis alert repository.

## Agreed behaviour
- Source: Skyfair247 cricket Match Odds.
- One displayed figure: explicit market-level matched total only.
- Maximum two operator-selected matches per day.
- Poll every 300 seconds (5 minutes).
- Telegram sends one initial message and edits the same message on subsequent polls.
- Stop when the market closes or settles.
- Read-only monitoring; no bet placement.

## Source discovery
The public Skyfair247 event page displays a Match Odds market-level "Matched" amount. Known page patterns:

- Event: `https://skyfair247.live/event?type=4&id={event_id}&market={market_id}`
- Full market: `https://www.faire247.live/d/dash/fullmarket/4/{event_id}/{market_id}`

The underlying API endpoint and JSON response contract still need to be verified. A manual GitHub Actions workflow is being added to inspect publicly accessible HTML and JavaScript only. It will not use login cookies, session tokens, or private credentials.

## Data integrity
Only an explicit market-level matched field is acceptable. Never derive the figure from runner totals or available Back/Lay liquidity. If the API response does not expose an explicit market-level value, report N/A.

## Activation status
Not live yet. Polling and Telegram market updates remain disabled until the API endpoint, response schema, status mapping, and a real market response are verified.

## Separation
All code and configuration remain in this repository. The tennis alert repository and its secrets/workflows are not to be modified.
