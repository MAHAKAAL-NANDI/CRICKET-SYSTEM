# Cricket Monitor Status

**Status: BLOCKED — not running.** The provider has activated the Pro + WebSocket demo, but the end-to-end production monitor is not yet deployed or verified.

## Confirmed provider contract
- Betfair Odds API support confirmed that each Match Odds runner has its own `matched` amount, equal to Betfair's cumulative `totalMatched`, in GBP.
- The API documentation describes the WebSocket handshake, `ws_addon` / `ws_live` entitlement checks, cricket sport filter, snapshots, updates, heartbeat, and event/runner row schema.
- The user supplied a dashboard screenshot showing Pro and WebSocket access through 10 December 2026, 06:18 (dashboard time).
- The previous API-key test authenticated successfully but occurred before WebSocket demo activation and used a stale selected fixture. It is not a live-volume test.

## Latest implementation change
- Added `scripts/betfair_live_probe.py` and a manual GitHub Actions workflow `.github/workflows/betfair-live-probe.yml`.
- The new probe checks the account entitlement, reads the live cricket board, verifies two distinct team runner rows within the same `MATCH_ODDS` market, and performs the documented WebSocket authenticate/subscribe/snapshot handshake.
- The probe is discovery-only. It does not change the operator-selected match list or send Telegram messages.
- The operator-selected fixture file still contains MI Emirates v Sharjah Warriors with old Skyfair IDs. Those IDs must not be reused with Betfair Odds API; the provider event and market IDs must be resolved from the live feed by exact team names.

## Still blocked
- The new GitHub Actions workflow has not yet been run; no live runner response has been inspected.
- No Betfair production adapter or continuous worker has been deployed.
- No persistent restart-safe Telegram message state, end-to-end Telegram edit test, reconnect test, or market-close test has passed.
- The existing five-minute GitHub Actions schedule is not a continuous one-second worker.

## Required activation gates
1. Run the new manual Betfair live probe and confirm WebSocket entitlement plus two per-runner `matched` values from a real live cricket Match Odds market.
2. Resolve the operator-selected teams to Betfair event and market IDs from the provider feed; never reuse Skyfair IDs.
3. Implement the continuous WebSocket worker, including snapshot/update book handling, ping/pong, reconnect/resync, and persistent Telegram state.
4. Verify one Telegram message per selected match, edits every five minutes, and stop on confirmed CLOSED/settled status.
5. Only then enable production.

Never substitute market total matched or Back/Lay available liquidity for team-level matched money.
