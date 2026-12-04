# Cricket monitor implementation status

## Implemented on this branch
- Source-independent market snapshot and reporting model.
- Explicit market-total and runner-level matched-volume reporting.
- Per-minute movement arrows based on cumulative matched volume.
- Telegram send-once / edit-same-message client.
- 60-second polling orchestration with bounded consecutive-error handling.
- Strict Betfair-shaped Match Odds market-book parser. It requires unique exact runner-name matches and reads only explicit `totalMatched` fields.
- Tests for runner-volume parsing, non-Match-Odds rejection, duplicate/missing runners, and preventing Back/Lay liquidity from being mistaken for matched volume.

## Not yet live / not verified
- Skyfair247 cricket event-list endpoint and response schema.
- Skyfair247 cricket market-book endpoint and response schema.
- Whether the Skyfair public feed exposes cumulative matched volume per runner.
- Source-specific event resolver and live HTTP fetcher.
- Dedicated cricket-only repository, separate Telegram bot, secrets, scheduled workflow, and end-to-end live test.

## Safety rules
- Never guess a split of market total between teams.
- Never use available Back/Lay sizes as matched money.
- Never infer a cricket endpoint by changing the tennis sport ID.
- Never deploy from this mixed tennis/cricket repository.
- Never change the tennis `main` branch as part of this work.
