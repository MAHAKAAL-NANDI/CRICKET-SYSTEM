# Cricket Monitor Status

## Implemented and tested
- Source-independent market snapshot model.
- Market-level cumulative matched-volume reporting.
- Runner-level matched-volume reporting only when explicit per-runner values exist.
- Per-minute movement arrows against the previous snapshot.
- Telegram send-once / edit-same-message client.
- 60-second polling orchestration with bounded consecutive-error handling.
- Strict Match Odds parser for a captured Betfair-shaped market-book response.
- Tests reject non-Match-Odds markets, ambiguous runners, invalid volumes, and attempts to treat Back/Lay ladder sizes as matched money.

## Not yet implemented or verified
- Actual Skyfair247 cricket event-list URL and response schema.
- Actual Skyfair247 Match Odds market-book URL and response schema.
- Exact event-to-market resolution against live Skyfair247 cricket data.
- Whether Skyfair247 exposes cumulative matched volume per runner.
- Source-specific HTTP adapter and live integration tests.
- Dedicated cricket Telegram bot and repository secrets.
- Scheduled 60-second runtime, persistent Telegram message ID, and end-to-end live test.

## Hard correctness gates
1. Do not infer a cricket endpoint by changing the tennis endpoint sport ID.
2. Do not claim the monitor is live until a real Skyfair247 cricket event and Match Odds payload have been captured and parsed.
3. Do not split market total matched volume between teams.
4. Do not use available Back/Lay sizes as traded volume.
5. Do not enable scheduled polling until source parsing and Telegram delivery pass an end-to-end test.


## Skyfair247 event-page inspection (2026-12-05)
- Operator-supplied public event page: https://skyfair247.live/event?type=4&id=36394714&market=1.266451025
- Public page resolves to **Sydney Sixers W v Perth Scorchers W**.
- Page navigation identifies the sport as Cricket and the selected market as Match Odds.
- Confirmed page identifiers: event `36394714`, market `1.266451025`, page parameter `type=4`.
- The publicly readable page content exposes the event/market labels and betting-slip shell, but does not expose a machine-readable market-book response, cumulative market matched total, or per-runner traded totals.
- Searches for the exact event/market IDs and public Skyfair247 cricket API documentation did not reveal a verifiable endpoint/schema.
- A public third-party exchange API description is not proof that Skyfair247 uses that API; it must not be substituted as the source contract.
- Therefore this event validates the URL identity and market selection, but does **not** yet validate a polling endpoint or the required volume fields.

### Next source gate
Obtain a documented or directly observable unauthenticated Skyfair247 cricket response for (a) event discovery and (b) this event's Match Odds market book. Only then implement the HTTP adapter and test the actual response. Do not enable scheduled polling before this gate passes.


## Upcoming-match preconfiguration (2026-12-05)
- Added `config/target_event.json` with the operator-supplied Skyfair247 event ID, Match Odds market ID, event name, sport type, and 60-second polling target.
- The configuration is read-only and encodes the strict volume policy: explicit market total only; explicit per-runner traded totals only; never infer team allocations from ladder sizes or split the market total.
- The core test workflow for commit `61d5a72da05341fee9020cf0880064b9facdb187` completed successfully (GitHub Actions run `47421414687`, conclusion `success`).
- This is target preconfiguration, not live monitoring. No source adapter or scheduled poller has been enabled because the page does not expose a verified machine-readable market-book endpoint in the accessible response.


## Source-side ownership boundary (2026-12-05)
- Operator is configuring Telegram separately. This repository work is limited to Skyfair247 event discovery, Match Odds market retrieval, matched-volume parsing, one-minute polling, and source-side tests. Do not create, request, or configure Telegram credentials in this work.
- Exact team identities are now explicit in `config/target_event.json`: Sydney Sixers W and Perth Scorchers W.
- Re-opened the exact Skyfair247 URL. The page confirms the event, Cricket category, and Match Odds market, but its publicly extractable page contains no market prices, market matched total, runner traded totals, or machine-readable endpoint reference.
- Search indexing of the event page does not change that: pre-match identity is visible, but not a usable source payload. Public pages on similarly branded alternate domains are not accepted as proof of the `skyfair247.live` feed contract.
- Source integration remains blocked pending a directly verified response from the exact Skyfair247 host. Do not substitute Betfair API, another domain, guessed paths, or ladder sizes.
