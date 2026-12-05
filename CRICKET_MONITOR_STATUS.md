# Cricket Monitor Status

**Status: Skyfair source verified; first scheduled polling cycle pending.**

## Verified source contract
- Source: Skyfair247 public event page, read-only GET requests.
- Endpoint: `GET /market-data` on the event page.
- For event `36395133`, market `1.266438012`, the response contained exactly two Match Odds selections: Abu Dhabi Knight Riders and Gulf Giants.
- Each selection carried the same `matched` value. The public page independently displayed `Matched INR 8,750,884,088.10`, equal to that value. The adapter accepts the value once only after both selection names match and both values agree with the page label.
- Back/lay liquidity, bookmaker/fancy markets, runner summation, and estimates are excluded.
- Browser verification run: https://github.com/mantydas6-8016773981/cricket-market-monitor/actions/runs/47544818460

## Selected match
- Abu Dhabi Knight Riders v Gulf Giants
- Event ID: `36395133`
- Match Odds market ID: `1.266438012`
- Explicit allowlist only; maximum two matches per day. No feed auto-selection.

## Runtime behaviour
- GitHub Actions schedule: every five minutes (UTC cron; queue/start latency may add delay).
- One initial Telegram message per match, then edit that same message when the report changes.
- Stop updating after Skyfair reports the market closed/settled.
- Read-only; no bet placement.
- State is persisted in `config/monitor_state.json` between Actions runs.
- Telegram secret: `CRICKET_TELEGRAM_BOT_TOKEN`; chat ID: `1834313082`.

## Separation
All changes are confined to `cricket-market-monitor`. Tennis alert repository and workflows are untouched.
