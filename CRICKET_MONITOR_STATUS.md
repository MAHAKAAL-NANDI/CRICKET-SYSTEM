# Cricket monitor implementation status

This branch contains an isolated, source-independent monitoring core under `cricket_monitor/`.

## Implemented
- Normalized market snapshot model.
- Market-total reporting and strict runner-level volume reporting.
- Per-team and total movement arrows compared with the prior snapshot.
- Telegram send-once / edit-same-message client.
- 60-second polling orchestration with bounded consecutive-error handling.
- Tests proving market total is never divided or treated as team-level matched money.

## Not implemented or deployed
- Skyfair247 cricket event discovery and market parser: the cricket endpoint and live response schema have not been verified.
- Event disambiguation against the user's submitted teams.
- GitHub Actions schedule, runtime persistence, and Telegram credentials.
- Live end-to-end test.

## Critical data rule
Only populate team amounts from explicit cumulative runner-level matched/traded-volume fields. Back/lay available sizes are liquidity, not traded volume. If the feed only exposes market total, report team allocation as unavailable.

This branch is in a repository that still contains tennis code. No tennis files, workflows, secrets, or the `main` branch have been changed. Do not deploy this branch as a cricket service until it is moved to a dedicated cricket-only repository and the Skyfair cricket feed is verified.
