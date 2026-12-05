# Cricket Market Monitor

A read-only cricket Match Odds volume monitor. Skyfair247 remains the original target source; a second exchange feed is being evaluated only if it can be used without paid hosting or a paid data plan.

## Reporting modes

When a verified source supplies the required fields, the monitor can report:
- Total market matched volume.
- Team A = Team A BACK matched + Team B LAY matched.
- Team B = Team B BACK matched + Team A LAY matched.

If only runner-level cumulative matched totals are supplied, the monitor can instead report market total matched and each team's runner total matched.

**Runner total matched is not the same as Back matched + opposing Lay matched.** The report labels it separately. Available Back/Lay ladder sizes are unmatched liquidity and are never reported as traded money.

## Refresh and Telegram behavior

- Desired refresh interval: 60 seconds.
- Telegram should send one initial message and edit that same message on subsequent updates.
- Stop when the market is confirmed closed.
- These behaviors exist in the core monitor, but no live market source is currently connected.

## Free-only deployment decision

Oracle Cloud setup is not required and is no longer part of the deployment plan.

GitHub-hosted Actions is the only no-account/no-server execution path currently available in this repository, but it cannot satisfy the full requirement:
- GitHub scheduled workflows have a minimum schedule interval of 5 minutes, not 60 seconds.
- Standard hosted runners use changing/shared outbound IP addresses; they are unsuitable where a provider requires one fixed whitelisted server IP.
- A long-running workflow is not a dependable substitute for a continuously supervised 60-second service.

Sportbex is **not an approved free solution**. Its documentation says production API access requires an active plan and explicit server-IP whitelisting. Its trial panel is a separate environment and does not establish that this repository can make unattended production API calls for free. We will not add a paid plan, invent credentials, or reuse Skyfair event IDs as Sportbex IDs.

References:
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onschedule
- https://docs.sportbex.com/getting-started/access

## Provider acceptance gates

A source can be enabled only after all of these are true:
1. It offers a no-cost, unattended API path that does not require a fixed server IP or paid account.
2. It demonstrably covers the target cricket fixture and Match Odds market.
3. A real response validates runner names, currency, market status, and actual matched-volume fields.
4. Output is labelled accurately. Runner total matched must never be described as a Back/Lay split.
5. Polling and Telegram update behavior are tested end-to-end before activation.

Until then, live polling and recurring Telegram market updates remain disabled. No dummy values, available liquidity, estimates, or fabricated side allocations are permitted.

## Current readiness

**NOT LIVE / NOT DEPLOYED.** The guest-accessible Skyfair247 source has not provided a verified live market subscription. No alternative provider has passed the free-access and live-data gates. No recurring market Telegram updates are enabled.

## Telegram

The cricket-only Telegram connection test previously succeeded for chat ID 1834313082. That verifies message delivery only, not live market data.

## Isolation

This repository is cricket-only. It does not share code, workflows, secrets, match lists, logs, or runtime state with the tennis alert repository. It uses only cricket-specific configuration and secrets:
- CRICKET_TELEGRAM_BOT_TOKEN
- CRICKET_TELEGRAM_CHAT_ID

Never commit secrets or paste tokens into chat.

See CRICKET_MONITOR_STATUS.md for diagnostic findings and production gates.

## Archived Oracle preparation

The old deploy/oracle-free/ files are retained only as inactive notes. Do not create an Oracle account or VM for this setup.
