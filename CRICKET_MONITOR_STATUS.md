# Cricket Monitor Status

**Status: BLOCKED — not running.**

## Current selection
- `config/selected_matches.json` currently contains MI Emirates v Sharjah Warriors (Skyfair event `36399289`, market `1.266474344`).
- The OddsPapi diagnostic previously resolved the corresponding upcoming fixture but received `hasOdds: false` and no Betfair Exchange odds.
- The selection file is not changed by the diagnostic. A probe of a different fixture is diagnostic only and must never auto-add that fixture to the operator allowlist.

## Data-source findings
- Skyfair247 public `/market-data` repeats the same market-level matched value on both selections. It does not provide verified per-runner traded volume.
- Skyfair Back/Lay ladder sizes are available liquidity, not completed trades.
- The anonymous Skyfair full-market socket configuration requires account ID/token and returns no socket endpoint without them. No authentication bypass is used.
- OddsPapi documentation describes `exchangeMeta` as exchange-specific metadata (for example liquidity and lay price), but does not document `exchangeMeta.tradedVolume` as a guaranteed field or specify its currency/semantics.
- The manual OddsPapi diagnostic now discovers live cricket fixtures using the documented numeric `statusId=1` filter, without applying `hasOdds=true` or a bookmaker filter to fixture discovery. It then requests Betfair Exchange odds per live fixture and inspects exact Match Odds/Match Winner markets. This avoids dropping an in-play fixture merely because its exchange market is suspended or has no currently available odds. The diagnostic does not modify the selected-match allowlist or assume a currency.
- The previous discovery failures (17 fixtures returned, zero accepted as live Betfair Exchange fixtures) were caused by combining live-fixture discovery with the `hasOdds=true&bookmakers=betfair-ex` filter and relying only on the human-readable status label. The workflow has been changed to use `statusId=1` first, then inspect the exchange board separately. This code change is committed but still needs a fresh manual Actions run against an actually live cricket fixture.
- Latest repeated-sample run (GitHub Actions run `47693210205`, 2026-12-06 19:43 UTC) passed only the structural/non-decreasing check on the pregame fixture Auckland Aces v Wellington Firebirds: Match Winner market `271`, outcome `1` mapped to Auckland Aces at `9.57`, outcome `2` mapped to Wellington Firebirds at `0.0`, unchanged across three samples about five seconds apart. The run explicitly reported currency/unit `NOT_DOCUMENTED` and cumulative semantics `NOT_CONFIRMED_BY_PROVIDER`. This is not live-volume validation. The diagnostic has now been tightened to reject pregame fixtures and require an in-play fixture.

## Core implementation
- The in-process monitor engine supports one-second source sampling, a separate five-minute Telegram edit interval, per-runner deltas, cadence compensation, and stop-on-close behaviour.
- The runner fails closed unless both selected teams have separate verified cumulative traded-volume values.
- The public Skyfair adapter currently has no accepted runner-volume field, so the production runner cannot pass its volume gate.
- No OddsPapi production adapter is integrated yet.

## Deployment and safety
- The existing scheduled GitHub Actions workflow is a five-minute one-snapshot job, not a continuously running one-second worker.
- No continuously running worker is deployed.
- No live integration test has verified per-team traded volume, one-second sampling, five-minute Telegram editing, and shutdown on market close.
- No bet-placement routes are used; the project remains read-only.

## Activation requirements
1. Verify an authorized source response with a distinct cumulative traded amount for each of the two Match Odds selections.
2. Confirm currency/unit, cumulative semantics, timestamps, and update cadence from documentation and repeated live samples.
3. Implement and test a production adapter using only those verified fields.
4. Deploy a continuously running worker with persistent per-match state and safe restart behaviour.
5. Pass live tests for one-second sampling, per-team deltas, one five-minute Telegram edit loop per match, and stop-on-close.

Until all requirements pass, the monitor must remain disabled and must not be described as active or ready.


- The previous diagnostic run found live fixtures, but the `/odds` request failed with HTTP 403 because the request explicitly supplied `bookmakers=betfair-ex`. OddsPapi documents that a restricted bookmaker slug can cause the entire request to be rejected. The probe now requests the fixture odds without a bookmaker filter and checks the returned `bookmakerOdds` map for `betfair-ex`; this avoids failing the whole request before determining whether the key has access to that exchange.
