# Cricket Monitor Status

**Status: NOT LIVE — Telegram connection verified; Skyfair247 data contract and operator-selected match list remain outstanding.**

## Fixed / verified
- Active launcher is Skyfair247-only; it does not fall back to the legacy Betfair adapter.
- config/selected_matches.json is the explicit operator allowlist and remains empty until the operator supplies a match.
- Maximum two operator-selected matches per day; no feed auto-selection or alerts for unselected matches.
- Poll interval is configured to 300 seconds; read-only mode remains enabled.
- The Skyfair247 frontend JavaScript confirms that the event-data call is POST https://sky.api247.live/api8/getEventData, filters records by marketName === Match Odds, and maps totalMatched as a field. However, the GitHub Actions probe returned HTTP 404, so the live response and actual market-level value have not been verified.
- Cricket Telegram secret CRICKET_TELEGRAM_BOT_TOKEN is present (masked in Actions logs), and a real test message was accepted by Telegram for chat ID 1834313082. Test run: https://github.com/mantydas6-8016773981/cricket-market-monitor/actions/runs/47543716351
- Core tests passed on the same push: https://github.com/mantydas6-8016773981/cricket-market-monitor/actions/runs/47543716375

## Remaining blockers
1. Skyfair247 API: endpoint route is identified from the site's own JavaScript, but direct API access from the GitHub runner returned HTTP 404. The response schema and market-level totalMatched are not verified. Live polling stays disabled; no runner-volume sum or inferred total is allowed.
2. Match selection: config/selected_matches.json is intentionally empty. The operator must provide one or two cricket event links to monitor. No other matches will be auto-selected.

## Intended operating behaviour
- Source: Skyfair247 cricket Match Odds.
- Only operator-selected matches (maximum two per day).
- Poll every 300 seconds after the source is verified.
- One initial Telegram message per selected match, then edit that same message.
- Stop when market status is CLOSED/SETTLED.
- Display only an explicit market-level matched total.
- Read-only; no bet placement.

## Separation
All changes are confined to cricket-market-monitor. The tennis alert repository, workflows, and secrets remain untouched.
