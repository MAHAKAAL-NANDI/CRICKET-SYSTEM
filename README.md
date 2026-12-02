# Skyfair247 Tennis Alerts

A free GitHub Actions + Telegram workflow for tracking a manually maintained tennis watchlist.

## Components
- **Resource A:** polls the Skyfair247 live feed during each workflow run and sends one Telegram message when a watched best-of-three match reaches the deciding set.
- **Resource B:** removes only an exact tournament/player pair when the feed explicitly reports a terminal best-of-three set count and the match is not in play.
- **Manifest compiler:** builds and validates independent Resource A and Resource B JSON manifests from `Matches.txt`.

## Required GitHub Actions secrets
In this repository, add:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Never put either value in a committed file or chat message.

## Timing and limitations
Both scheduled workflows use a five-minute GitHub Actions cron. Resource A polls every 10 seconds for up to 280 seconds per run. GitHub Actions is not real-time; queue delays and source-feed refresh delays mean exact-second delivery cannot be guaranteed.

The current source adapter uses the observed Skyfair247 endpoint `https://sky.api247.live/api8/getskyfairallevents/2`. If Skyfair247 omits a fixture from that feed, this code cannot alert on it. Diagnostics record which watchlist rows were not present. No unverified alternate feed endpoint is assumed.

The alert rule currently treats a live scoreboard with one set each and score `(1) 0 - 0 (1)` as the start of set three. This depends on Skyfair247's scoreboard semantics; it should be checked against live feed observations. An explicit `SET_3` status also qualifies.

## Watchlist
`Matches.txt` is the master list. Keep tournament section headings and player pairs. Resource B deletes only confirmed exact matches; missing or ambiguous rows are retained.

## Setup
1. Add the two Telegram secrets under **Settings → Secrets and variables → Actions**.
2. Open **Actions** and enable workflows if GitHub asks.
3. Run **Compile Skyfair247 Resource Inputs** first.
4. Run **Skyfair247 Resource A — Deciding-Set Alerts** manually to verify the feed and Telegram delivery.
5. Check the run log and diagnostics before relying on scheduled alerts.

## Safety
The first alert run is not proof that every match is present in the provider feed. Check `WATCHLIST_ITEM_RESULT` diagnostics and Telegram delivery logs. Never treat a missing match as completed.
