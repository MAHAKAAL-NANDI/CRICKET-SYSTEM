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

## Verified implementation
- A GitHub Actions polling cycle can read the selected Skyfair market and update the configured Telegram message.
- Telegram message IDs and last reports are persisted in the repository.
- The workflow is scheduled every five minutes, but GitHub Actions scheduling is not an always-on or exact-time service.
- The public Skyfair `/market-data` response repeats the same market-level `matched` value for both selections. It is not two team-level totals.
- The public event-data endpoint exposes odds/status fields but no verified per-runner traded-volume field.
- A fresh scan of the public full-market JavaScript confirmed the Market Depth panel hard-codes `Selection Volume` and `Last price` as `–`; its own source comment says the public feed supplies market total matched and best three Back/Lay prices with available amounts, but no selection volume, last traded price, price history, or traded amounts.
- Skyfair's frontend requests a socket endpoint using an account ID and token. The unauthenticated configuration probe returned no socket endpoint.

## Current status: BLOCKED
The requested team-by-team matched-money calculation cannot be implemented accurately until Skyfair provides an authorized endpoint/feed exposing selection-level traded volume. The current workflow is not the requested continuous one-second sampler and five-minute reporting loop.

Do not treat market total matched as either team's matched money. Do not divide the market total, infer team shares, or substitute Back/Lay available liquidity.

## Activation requirements
1. Skyfair confirms an authorized read-only API/socket route and schema for each selection's traded volume.
2. A continuously running worker is deployed with permission to use that Skyfair route.
3. One-second sampling, per-team deltas, five-minute same-message Telegram edits, and closed-market shutdown pass live integration tests.

Until all three requirements are verified, this project must not be described as fully ready or active.

## Separation and secrets
All code and configuration remain in this repository, separate from `tennis-live-alerts`. Keep `CRICKET_TELEGRAM_BOT_TOKEN` in GitHub Actions secrets; never paste tokens or session credentials into chat or commit them.
