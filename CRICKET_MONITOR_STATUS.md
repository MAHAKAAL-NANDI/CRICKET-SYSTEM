# Cricket Monitor Status

**Status: CODE IMPLEMENTED; LIVE ACCESS BLOCKED.**

## Implemented
- Betfair Exchange read-only `listMarketBook` adapter.
- Strict parser for the single market-level `MarketBook.totalMatched` field.
- One-number Telegram report; runner totals and Back/Lay liquidity are excluded.
- Two-match runner with a hard maximum of two configured market slots.
- Five-minute minimum polling interval.
- Existing polling loop sends once, edits the same Telegram message, and stops on CLOSED/SETTLED.
- Unit tests for parser validation, missing/invalid values, request shape, and report output.

## Not activated
- No verified permitted Betfair API session.
- Betfair restricts API access from India; no VPN or remote-runner workaround will be used.
- No real market-book response has verified that the required market-level total is returned for the available key.
- No end-to-end Betfair-to-Telegram test has been run.
- Recurring polling and market-update Telegram messages remain disabled.

## Separation
All work is confined to `cricket-market-monitor`. The tennis repository and its secrets/workflows are untouched.
