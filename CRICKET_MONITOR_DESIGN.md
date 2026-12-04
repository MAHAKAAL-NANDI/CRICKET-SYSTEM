# Cricket Market Monitor — Engineering Notes

Status: discovery / bootstrap only. This branch is separate from `main`; no tennis files or workflows have been changed.

## Product behavior

- User supplies the two team names for a live cricket match.
- Resolve the exact Skyfair247 event and Match Odds market from current feed data; never infer IDs from team names.
- Poll once per minute for the duration of the match.
- Send one Telegram message and edit that same message for subsequent snapshots; send a final status and stop when the market is confirmed complete.
- Read-only monitoring. No order placement, bet placement, or account login.
- Keep cricket code, Telegram bot/token, state, logs, and scheduled workflow isolated from the tennis alert system.

## Required snapshot fields

- Event ID, market ID, market status, event status, event/team names.
- Market-level cumulative matched volume and currency.
- Per-runner cumulative traded/matched volume, if the source actually exposes it.
- Back/lay prices and available sizes are separate liquidity fields and must not be reported as matched money.
- Snapshot timestamp and source freshness.

## Important volume rule

Do not split market-level matched volume between teams by guessing. A market total is not the same as runner-level traded volume. If the provider only exposes total market matched volume and current back/lay ladder sizes, report the total and mark team allocations unavailable. If runner-level cumulative traded volume is exposed, use those runner values and document whether their sum reconciles to the market total.

## Source discovery — open questions

- Existing tennis adapter uses `https://sky.api247.live/api8/getskyfairallevents/2`; that sport path is tennis-specific and must not be reused as a cricket endpoint without verification.
- Publicly indexed SkyFair cricket event pages expose a market-level `Matched INR ...` total and runner-specific back/lay quote ladders. The indexed page output does not establish that runner-level cumulative traded volume is exposed.
- Verify the cricket event-list endpoint, market-detail endpoint, response schema, update cadence, authentication requirements, and market/runner traded-volume fields using live observations before implementing the parser.
- Never assume that changing a sport ID in the tennis endpoint is sufficient.

## Isolation and deployment gates

- This is a temporary bootstrap branch in the existing secondary repository so work can begin without changing `main`.
- Do not add a scheduled workflow, Telegram secrets, bot token, or runtime state here. Those must be created in the dedicated cricket repository after the repository is renamed / separated.
- Do not edit or remove any tennis files.
- Before deployment: confirm the dedicated repository, create a new cricket-only Telegram bot, add separate GitHub secrets, test source parsing against captured fixtures, and run a read-only end-to-end test.

## Telegram format target

```text
🏏 TEAM A vs TEAM B

TOTAL VOLUME = ₹...

TEAM A = ₹... ↑
TEAM B = ₹... ↓
```

Only populate team values when supported by per-runner matched/traded-volume data. Otherwise explicitly report that team-level matched allocation is not available; never fabricate a split.
