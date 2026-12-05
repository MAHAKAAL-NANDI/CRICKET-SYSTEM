# Cricket Monitor Status

**Status: SKYFAIR247 SELECTED; API DISCOVERY REQUIRED; NOT LIVE.**

## Agreed operating behaviour
- Source: Skyfair247 cricket Match Odds market.
- One displayed figure: explicit market-level matched total shown by the selected Match Odds market.
- Maximum two operator-selected matches per day.
- Poll interval: 300 seconds.
- Telegram: send one initial message and edit that same message on later polls.
- Stop when the market is CLOSED/SETTLED or the source confirms the market is no longer active.
- Read-only monitoring; no bet placement.

## Source evidence and remaining work
- The public event page displays a market-level "Match Odds Matched" value.
- Known page patterns:
  - Event: `https://skyfair247.live/event?type=4&id={event_id}&market={market_id}`
  - Full market: `https://www.faire247.live/d/dash/fullmarket/4/{event_id}/{market_id}`
- The actual API endpoint, request method, response schema, status mapping, and update cadence have not yet been verified.
- A manual GitHub Actions discovery workflow is being added to inspect publicly accessible page HTML and JavaScript bundles. It will not use account cookies, credentials, or private session tokens.
- Do not activate polling or Telegram market updates until a real response is captured and the market-level matched field is validated.

## Data integrity
- Accept only a source field explicitly identified as the Match Odds market-level matched amount.
- Do not sum runner volumes, available Back/Lay sizes, or infer a total.
- If the source does not expose an explicit market-level total, report N/A and stop implementation pending evidence.

## Separation
All changes are confined to `cricket-market-monitor`. The tennis repository, workflows, and secrets are untouched.
