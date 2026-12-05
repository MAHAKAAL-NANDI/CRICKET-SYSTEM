# Cricket Monitor Status

**Status: NOT LIVE — fail-closed safety guards added; Skyfair247 API still unverified.**

## Fixed in the repository
- Removed the legacy Betfair adapter from the active launcher. The launcher no longer requests Betfair credentials or starts Betfair monitoring.
- Added `config/selected_matches.json` as the explicit operator allowlist. It is empty by default.
- The launcher refuses to start when no match is selected, more than two matches are selected, required match identifiers are missing, or duplicate event/market selections are present.
- The launcher refuses to start until Skyfair247's API endpoint and response schema are verified.
- Unselected feed matches cannot be auto-added to the Telegram alert list.
- Existing read-only / market-level-only data rules remain in force.

## Remaining hard blocker
The public event page and full-market page load, and the site's JavaScript references `POST https://sky.api247.live/api8/getEventData`. However, a direct request from the GitHub Actions runner returned **HTTP 404**. Therefore the API response structure and market-level `totalMatched` value have not been verified. No Skyfair adapter has been enabled, and no polling or Telegram market alerts are running.

## Intended operating behaviour
- Source: Skyfair247 cricket Match Odds.
- Only operator-selected matches (maximum two per day).
- Poll every 300 seconds after the source is verified.
- One initial Telegram message per selected match, then edit that same message.
- Stop when market status is CLOSED/SETTLED.
- Display only an explicit market-level matched total; never sum runner totals or infer volume.
- Read-only; no bet placement.

## Telegram
The Telegram client code exists, but a successful end-to-end delivery test and the cricket-specific GitHub secret configuration are not yet confirmed. Never put bot tokens in source files or chat.

## Separation
All changes are confined to `cricket-market-monitor`. The tennis alert repository, workflows, and secrets remain untouched.
