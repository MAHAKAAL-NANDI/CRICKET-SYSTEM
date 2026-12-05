# Cricket Market Monitor

Standalone cricket-only project. It does not call or modify the tennis alert repository.

## Intended behaviour
- Source: Skyfair247 cricket Match Odds.
- Telegram alerts only for matches explicitly selected by the operator.
- No automatic selection or alerting for other matches in the feed.
- Maximum two selected matches per day.
- Poll every 300 seconds after source verification.
- Send one initial Telegram message and edit that same message on subsequent polls.
- Stop when the market closes or settles.
- Read-only; no bet placement.

## Match selection and safety
The explicit allowlist is `config/selected_matches.json`. It is empty by default. The launcher refuses to run with an empty selection, more than two selections, malformed/duplicate selections, or an unverified source. It does not fall back to Betfair.

## Current activation status
**Not live.** The public event pages load and the site's JavaScript references `POST https://sky.api247.live/api8/getEventData`, but the direct probe returned HTTP 404. The API response schema and market-level `totalMatched` field are not verified. Therefore no Skyfair adapter, scheduled polling, or Telegram market alerts are enabled.

Telegram client code is present, but cricket-specific secret configuration and an end-to-end delivery test remain unconfirmed. Do not paste bot tokens into chat or commit them to the repository.

## Data integrity
Only an explicit market-level matched field is acceptable. Never derive the figure from runner totals or available Back/Lay liquidity. If the source does not provide an explicit market-wide total, report N/A.

## Separation
All code and configuration remain in this repository. The tennis repository and its secrets/workflows are not to be modified.
