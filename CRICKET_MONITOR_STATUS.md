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
- Manual cricket-only Telegram connection-test workflow at `.github/workflows/cricket-telegram-test.yml`; it reads `CRICKET_TELEGRAM_BOT_TOKEN` from Actions secrets and uses the operator-confirmed chat ID, without printing the token.

## Not yet implemented or verified
- Actual Skyfair247 cricket event-list URL and response schema.
- Actual Skyfair247 Match Odds market-book URL and response schema.
- Exact event-to-market resolution against live Skyfair247 cricket data.
- Whether Skyfair247 exposes cumulative matched volume per runner.
- Source-specific HTTP adapter and live integration tests.
- Whether the cricket Telegram secrets exist and are valid; the test workflow has not yet been run.
- Scheduled 60-second runtime, persistent Telegram message ID, and end-to-end live market test.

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
Obtain a documented or directly observable Skyfair247 cricket response for (a) event discovery and (b) this event's Match Odds market book. Only then implement the HTTP adapter and test the actual response. Do not enable scheduled polling before this gate passes.

## Upcoming-match preconfiguration (2026-12-05)
- Added `config/target_event.json` with the operator-supplied Skyfair247 event ID, Match Odds market ID, event name, sport type, and 60-second polling target.
- The configuration is read-only and encodes the strict volume policy: explicit market total only; explicit per-runner traded totals only; never infer team allocations from ladder sizes or split the market total.
- The core test workflow for commit `61d5a72da05341fee9020cf0880064b9facdb187` completed successfully (GitHub Actions run `47421414687`, conclusion `success`).
- This is target preconfiguration, not live monitoring. No source adapter or scheduled poller has been enabled because the page does not expose a verified machine-readable market-book endpoint in the accessible response.

## Separation and Telegram test (2026-12-05)
- Cricket repository remains separate from the tennis project.
- Added a manual workflow named **Cricket Telegram connection test**. It sends one clearly labelled test message using only the cricket-specific repository secrets.
- The workflow must be manually run from GitHub Actions. This connector can inspect repository files and workflow runs but cannot dispatch a new workflow run, so no test message has been sent or confirmed from this chat.
- Do not paste bot tokens into chat. If the workflow succeeds, Telegram delivery is verified; if it reports missing secrets, add the two cricket-specific secrets in repository Settings → Secrets and variables → Actions.
- No recurring Telegram messages or live monitoring are enabled until the Skyfair247 source gate is passed.


## Latest operator target update (2026-12-05)
- Updated `config/target_event.json` to the latest supplied Skyfair247 URL: https://skyfair247.live/event?type=4&id=36382960&market=1.266484568
- Configured sport type `4`, event ID `36382960`, market ID `1.266484568`, and the 60-second polling target.
- Cleared the previous event's team names rather than carrying them over to a different event without verification.
- The target is configured, but the live source adapter remains unimplemented. The event page could not be inspected through the available browser access, so no team names, live status, matched-volume fields, or feed endpoint are claimed as verified.
- No scheduled polling or automated Telegram market updates are enabled. The manual Telegram test workflow remains separate.


## Operator confirmation (2026-12-05)
- Operator states the separate Cricket Telegram setup is ready. Treat Telegram configuration as operator-provided and do not ask for bot token or chat ID again.
- The repository's Telegram client and manual test workflow are present. This chat's GitHub connection is read-only for Actions execution and cannot inspect secret values or dispatch the manual Telegram test, so successful delivery is not independently confirmed here.
- The remaining production blocker is the Skyfair247 cricket source contract: actual event/market HTTP endpoints, authentication (if any), response schema, and explicit matched-volume fields are not verified.
- Do not substitute an unrelated third-party Betfair-shaped API. Do not enable recurring polling until the Skyfair247 endpoint and payload are captured and parsed successfully.


## Telegram test diagnostic correction (2026-12-05)
- Inspected the previous failed manual Telegram run (GitHub Actions run 47438343605). The job reached Telegram but failed with a generic `HTTPError`; the old workflow hid Telegram's response body, so it did not identify whether the API rejected the token or chat.
- Updated `.github/workflows/cricket-telegram-test.yml` to report Telegram's HTTP status and API description while never printing the bot token or request URL.
- Operator now confirms Telegram is ready. The latest diagnostic workflow has not yet been manually dispatched, so delivery is still operator-confirmed rather than independently tested by this chat.


## Telegram connection-test secret fix (2026-12-05)
- Fixed a configuration mismatch: the manual Telegram test previously hardcoded the chat ID despite the project specifying a separate cricket chat-ID secret.
- The previous run `47487612224` completed successfully and its job log confirms Telegram accepted chat ID `1834313082` and returned message ID `6`.
- Kept that verified chat ID in the workflow rather than introducing a second secret that had not been verified. The bot token remains a repository Actions secret.
- This confirms the Telegram bot can deliver to the configured chat. It does not provide the missing Skyfair247 market feed.


## Telegram delivery verification (2026-12-05)
- Verified the manual Telegram connection-test run `47487612224`: conclusion `success`; Telegram API returned `ok`, accepted the configured chat ID, and returned message ID `6`.
- The connection test proves bot-to-chat delivery for the cricket bot. It is not evidence that live market updates are running.


## Latest supplied market URL (2026-12-05, 15:27 IST)
- Updated `config/target_event.json` to the operator's latest URL: https://www.faire247.live/d/dash/fullmarket/4/36394714/1.266451025
- Configured event `36394714`, market `1.266451025`, Match Odds, and 60-second polling target.
- The event identity is Sydney Sixers W v Perth Scorchers W, as previously identified from this event page.
- This is target configuration only. The Skyfair247 cricket market-book HTTP endpoint and response schema remain unverified; no live polling is enabled and no market/team volume is claimed.
- Next gate: obtain and validate the page's actual market-book response, including explicit cumulative market matched volume and any explicit per-runner matched volume. Do not infer team amounts from Back/Lay available liquidity.

## Public-page source discovery workflow (2026-12-05)
- Added `.github/workflows/skyfair-source-discovery.yml`, a manual GitHub Actions diagnostic.
- It fetches the two operator-supplied public event/market pages from a GitHub-hosted runner, inspects referenced public JavaScript bundles, and reports candidate API route paths while omitting query strings.
- Candidate routes are explicitly unverified and must not be used as an API contract until the actual response is captured and validated.
- The workflow has not yet been run. This chat connection cannot dispatch GitHub Actions runs.
- This avoids asking the operator to create or upload a HAR file. One manual workflow run is the remaining diagnostic step available without browser DevTools access.


## Corrective integrity update (2026-12-05)
- Guest-source discovery run `47514868464` completed successfully. The unauthenticated Socket.IO probe connected to the public server but received zero `clientEvent` and zero `guestEvent` messages during the observation window.
- The inspected page code obtains a socket endpoint with a session token and joins an event room. This confirms that merely opening a guest socket is not enough to receive the target market stream.
- The source evidence shows market-level `totalMatched` and runner price/status fields, but does not establish the four separate matched-side values needed for the operator's formula.
- Corrected `cricket_monitor/report.py`: it no longer labels aggregate runner totals as Team A/Team B side-specific matched money. It reports the market total when explicitly present and labels both required team formulas unavailable from the verified source.
- Updated `tests/test_cricket_monitor_core.py` to enforce that runner totals cannot be presented as the required back-plus-opponent-lay totals.
- Updated `config/target_event.json` to mark the target as `BLOCKED_NO_VERIFIED_GUEST_MATCHED_SIDE_FEED`, with both polling and recurring Telegram market updates explicitly disabled.
- Updated README with the exact required formulas and the source limitation.
- No tennis repository, tennis workflow, tennis bot, or tennis configuration was accessed or changed.
- GitHub Actions core test run triggered by these changes: `47515416398`; result must be checked before calling the code changes test-passing.

## Remaining hard blocker
The current guest-accessible Skyfair247 source does not provide a verified event subscription plus separate matched Back and Lay values per runner. The user has no Skyfair/BETFAIR account and does not want to supply credentials. Therefore the requested exact team formulas cannot currently be populated from the verified guest feed. Do not turn on scheduled polling or send fabricated team numbers. A supported public feed exposing the four matched-side amounts, or a provider-approved guest subscription mechanism, is required to complete live operation.


## Final verification correction (2026-12-05)
- The earlier historical note saying the source-discovery workflow had not run is superseded: it completed as run `47514868464`, and its guest socket probe received zero subscribed market events.
- Cricket core test run `47515416398` completed with conclusion `success`. Both module compilation and the cricket-only pytest suite passed.
- The current canonical target is the value in `config/target_event.json`: event `36394714`, market `1.266451025`, Sydney Sixers W v Perth Scorchers W. An older entry in this status file referring to event `36382960` is historical and is not the current configuration.
- Telegram delivery is verified independently by run `47487612224`; this does not mean market polling is active.
- Production remains deliberately disabled: `polling_enabled=false` and `telegram_market_updates_enabled=false`. No scheduled cricket market workflow is enabled.
- No changes were made to `tennis-live-alerts`. The cricket project remains isolated.
- Next technical gate is a Skyfair-approved public/guest subscription or documented market-book response containing the exact matched-side data required by the configured formulas. Do not reuse generic Betfair API examples as proof of Skyfair support.


## Additional market-data capability check (2026-12-05)
- Checked the official Betfair Exchange API documentation for the data fields available from a standard market-book request. It distinguishes available Back/Lay offers from the EX_TRADED ladder and documents market/runner traded volume; it does not document a public guest field containing the four requested cross-team Back/Lay totals.
- This matters because a runner's aggregate `totalMatched` is not itself the requested Back-versus-opposing-Lay split, and available ladder sizes are unmatched liquidity.
- The Skyfair page's observed public code exposes `totalMatched` plus runner price/status updates. Its market socket subscription requires session-derived connection details and an event-room join; an unauthenticated guest socket received no subscribed events.
- Therefore no honest code-only change can make the required exact team figures appear from the current guest source. The safe implementation remains fail-closed: no invented team split, no recurring poller, and no false Telegram market updates.
- Reopen the source gate only when a Skyfair-approved public feed or provider payload is available that contains the actual traded ladder / matched-side data needed to calculate the operator's formulas. Validate a real cricket Match Odds payload before enabling anything.
- Core tests verified successful in run `47515416398`. Telegram delivery was separately verified in run `47487612224`. These do not establish live market data.


## Alternative reporting path and provider evaluation (2026-12-05)
- Operator accepted a fallback report showing actual per-runner cumulative matched totals separately for each team, in addition to market total matched.
- Updated cricket report output to label these values "RUNNER TOTAL MATCHED (not Back/Lay split)" and show movement since the previous poll.
- The original Team A = A Back + B Lay and Team B = B Back + A Lay formulas remain explicitly unavailable unless the source supplies the four side-specific values.
- Added tests for runner totals, movement arrows, missing values, and strict non-mislabeling.
- Sportbex documentation confirms a cricket Match Odds endpoint with market totalMatched and runner totalMatched, plus a tradedVolume ladder. The documented values are examples, not a live response for the configured target event.
- Sportbex access is described as server-IP-whitelisted; no account, subscription, payment, or IP allowlisting has been created. GitHub-hosted runner access and event coverage remain unverified.
- No recurring polling or Telegram market updates have been enabled. Tennis repository remains untouched.


## Betwatch selected as sole source (2026-12-05)
- Operator selected Betwatch as the only intended source.
- Updated `config/target_event.json` to remove the old Skyfair event and market identifiers. They must not be reused as Betwatch identifiers.
- Configured cricket, a maximum of two operator-selected matches per day, and a 300-second polling interval.
- Betwatch's official API page documents REST access and a football live endpoint example, but the exact cricket endpoint, authentication contract, and cricket payload schema have not been verified in this repository.
- The API trial is temporary (14 days / 1,000 requests); the published API pricing page lists API access from €100/month. This does not provide a permanent free live API.
- No Betwatch API key is configured in the repository, no real cricket API response has been tested, and no Betwatch adapter exists yet.
- Therefore `polling_enabled=false` and `telegram_market_updates_enabled=false` remain intentional. Telegram delivery is separately verified, but live market updates are not active.
- Next gate: verify the exact Betwatch cricket endpoint/authentication and inspect a real Match Odds payload before implementing an adapter. Do not guess endpoints or invent matched-volume values.
