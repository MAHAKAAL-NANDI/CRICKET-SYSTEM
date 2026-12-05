# Cricket Market Monitor

Standalone cricket-only project. It does not call or modify the tennis alert repository.

## Required behaviour
- Source: Skyfair247 only. Skyfair may be powered by Betfair, but this monitor does not connect to Betfair or Bet Angel.
- Only operator-selected cricket matches are monitored; no automatic feed selection.
- Maximum two selected matches per day.
- Match Odds market only.
- Read-only; no bet placement.
- Required target: sample actual matched/traded money for each team every second, calculate each team's incremental matched money, and edit one Telegram message per match every five minutes.
- Stop updates when the market is closed or settled.

## Verified facts
- The public Skyfair `/market-data` response repeats the same market-level `matched` value for both selections. It is not two team-level totals.
- The public event-data endpoint exposes odds/status fields but no verified per-runner traded-volume field.
- The anonymous full-market page shows Selection Volume and Last price as unavailable.
- The full-market socket configuration request requires account ID/token and returns no socket endpoint without them. No authentication bypass is used.
- Telegram connectivity was tested, but that does not prove market-data reporting works.

## Current status: BLOCKED — NOT RUNNING
- The old Abu Dhabi Knight Riders v Gulf Giants match (event `36395133`, market `1.266438012`) has been removed from the active selection list because the match ended. Historical state was retained.
- The active match allowlist is currently empty.
- The scheduled GitHub Actions workflow now skips its data-diagnostic, browser-install, polling, and state-write steps when no match is selected.
- The current workflow used to run one snapshot per five-minute scheduled invocation. It was not a continuous one-second sampler and did not implement the required five-minute reporting loop.
- The runner now fails closed unless Skyfair team-level volume, one-second sampling, and five-minute Telegram editing are all explicitly verified. It also refuses to send/edit if either team's actual volume is missing.

Do not treat market total matched as either team's matched money. Do not divide the market total, infer team shares, or substitute Back/Lay available liquidity.

## Activation requirements
1. Skyfair confirms an authorized read-only API/socket route and schema for each selection's traded volume.
2. A continuously running worker is deployed with permission to use that Skyfair route.
3. One-second sampling, per-team deltas, five-minute same-message Telegram edits, and closed-market shutdown pass live integration tests.

Until all three requirements are verified, this project must not be described as ready or active.

## Separation and secrets
All code and configuration remain in this repository, separate from `tennis-live-alerts`. Keep `CRICKET_TELEGRAM_BOT_TOKEN` in GitHub Actions secrets; never paste tokens or session credentials into chat or commit them.
