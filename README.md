# Cricket Market Monitor

Standalone cricket-only project. It does not call or modify the tennis alert repository.

## Required behaviour
- Source: Skyfair247 only. No fallback to Betfair, Bet Angel, or another provider.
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

## Core code now prepared
- The in-process monitor engine now separates one-second source sampling from five-minute Telegram reporting.
- It compensates for fetch latency to maintain a one-second sampling cadence, calculates runner-level increases from the previous report baseline, edits the same Telegram message, and stops on CLOSED/SETTLED.
- It refuses to send any report unless both selected runners have actual cumulative matched-volume fields.
- The report formatter displays each team's own cumulative volume and delta; market total remains a separate field.
- Automated test runs for the latest sampler changes are pending. This core engine is not yet connected to a continuously running deployment.

## Current status: BLOCKED — NOT RUNNING
- The old Abu Dhabi Knight Riders v Gulf Giants match (event `36395133`, market `1.266438012`) has been removed from the active selection list because the match ended. Historical state was retained and marked disabled.
- The active match allowlist is currently empty.
- The scheduled GitHub Actions workflow skips diagnostics, browser setup, polling, and state writes when no match is selected.
- GitHub Actions currently has a five-minute schedule and performs one snapshot per run; it is not the required continuously running one-second worker.
- The runner fails closed unless Skyfair team-level volume, one-second sampling, and five-minute Telegram editing are all explicitly verified.

Do not treat market total matched as either team's matched money. Do not divide the market total, infer team shares, or substitute Back/Lay available liquidity.

## Activation requirements
1. Skyfair confirms an authorized read-only API/socket route and schema for each selection's traded volume.
2. A continuously running worker is deployed with permission to use that Skyfair route.
3. One-second sampling, per-team deltas, five-minute same-message Telegram edits, and closed-market shutdown pass live integration tests.

Until all three requirements are verified, this project must not be described as ready or active.

## Separation and secrets
All code and configuration remain in this repository, separate from `tennis-live-alerts`. Keep `CRICKET_TELEGRAM_BOT_TOKEN` in GitHub Actions secrets; never paste tokens or session credentials into chat or commit them.


## Back/Lay liquidity monitor (requested alternative)

The separate liquidity calculation is implemented as:
- Team A indicator = Team A Back available size + Team B Lay available size.
- Team B indicator = Team B Back available size + Team A Lay available size.

Each ladder's available sizes are summed across its displayed price levels. The monitor samples these values every second and has a separate five-minute Telegram edit loop using one message per match. Each report shows the two components, combined indicator, change since the previous report, market-wide matched total separately, market status, and timestamp.

**Interpretation:** these combined figures represent available order-book liquidity, not bets already matched. They can rise or fall as orders are added, cancelled, matched, or repriced. They must never be described as actual team-specific traded volume. The adapter rejects unrecognised ladder shapes rather than guessing.

The liquidity parser, report formatter, and continuous monitor loop are code additions only. The production runner/deployment has not yet been switched to this mode or live-tested against a current event. Active selections remain empty and no worker is running.
