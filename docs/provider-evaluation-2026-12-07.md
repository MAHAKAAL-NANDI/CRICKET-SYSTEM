# Alternative data-source evaluation — 2026-12-07

## Leading candidate: Betfair Odds API

Documentation: https://betfair-odds.com/docs
Product page: https://betfair-odds.com/

### Why it is a genuine candidate

The provider documents all of the required data primitives:

- Live sports feed includes cricket.
- Each market is represented as separate runner rows.
- `marketType` identifies Match Odds as `MATCH_ODDS`.
- Each runner row has a `matched` field, documented as the cumulative amount matched on that runner, passed through from Betfair's `totalMatched`.
- The field is explicitly stated to be in the exchange's currency; it is not Back/Lay available size and not the market total.
- Live WebSocket feed relays exchange market changes. The provider documents a per-change live stream and a one-second coalesced full-update mode; delta mode sends changed runner rows.
- No Betfair account, app key, or exchange session is required; the provider issues its own API key.

### Access and cost constraints

The documentation lists a free trial with 100 REST requests/day and no WebSocket access. Paid REST plans start at USD 99 per 30 days. WebSocket access is included in Pro + WS (USD 149 per 30 days) or Scale (USD 199 per 30 days), or can be added to Pro for USD 99 per 30 days.

The free REST trial is not sufficient for continuous one-second polling. The intended implementation should use one WebSocket connection and process pushed changes, not poll REST every second. Before paying, request a temporary WebSocket trial and verify live cricket Match Odds coverage.

### Not yet verified — do not activate

The public documentation is promising but does not prove that a specific live cricket Match Odds event is currently present or that this account's feed will expose both expected team rows. The following checks remain mandatory:

1. Obtain a trial API key and confirm `/betfair/v1/me` reports live REST capability.
2. Ask the provider for a short WebSocket trial or written confirmation of trial access to the live WebSocket.
3. Find a live cricket event and identify exactly one `MATCH_ODDS` market.
4. Verify the two team runner names and distinct `matched` values, keyed by `marketId + runnerId + handicap`.
5. Confirm the currency actually used for cricket market values (the docs say exchange currency but do not name the currency for our account).
6. Verify the event/market status and closure signal.
7. Compare two or more updates to establish cumulative semantics and update cadence.

### Production decision

**Candidate only — production remains disabled.** Do not change `config/target_event.json`, enable polling, or send Telegram reports until the checks above pass. Never substitute market-level totals, Back/Lay liquidity, or inferred values for runner-level `matched`.

### Rejected/secondary lead

Diamond Exch API advertises cricket Match Odds and traded-volume data without requiring a Betfair account, but the public page inspected did not document an explicit per-runner cumulative matched field or its units. It is therefore a weaker lead until its provider supplies a sample payload and confirms runner-level semantics.

Reference: https://diamondexchapi.live/betfair-api-provider
