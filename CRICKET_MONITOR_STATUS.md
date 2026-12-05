# Cricket Monitor Status

## Intended configuration
- Up to 2 operator-selected cricket matches per day.
- Five-minute polling target.
- Telegram sends one initial message and edits the same message on subsequent updates.
- Entirely separate from the tennis repository.

## Betfair feasibility blocker
Official Betfair developer documentation currently lists India among IP regions restricted from Betfair API access. The Delayed Application Key does not return total matched volume per selection. Betfair's Live Application Key is not generally available for unrestricted read-only monitoring and carries a £499 activation fee for personal betting use.

This makes Betfair API unsuitable for the intended read-only runner-volume monitor from the user's current region. Do not ask the user to create an account solely for this setup and do not attempt to bypass regional restrictions.

## Implemented project components
- Source-independent snapshot model and reporting safeguards.
- Telegram send-once / edit-same-message client.
- Polling orchestration default set to 300 seconds.
- Previous cricket-only Telegram connection test verified message delivery only.

## Not implemented or verified
- A usable cricket market-data source with runner-level matched volume accessible from India.
- Live source adapter and cricket market parser.
- End-to-end market-to-Telegram test.

## Activation status
Polling is disabled. Recurring Telegram market updates are disabled. A replacement source must be selected by the user and its cricket market-volume fields verified before activation.

## Data integrity
Never use available liquidity or estimates as matched volume. Never infer Team A = A Back + B Lay or Team B = B Back + A Lay from aggregate runner totals.


## Replacement-provider investigation — 2026-12-05
Sportbex documents a cricket market endpoint with market and per-runner `totalMatched` fields. This is technically compatible with runner-total fallback reporting, but production access requires a paid plan and server-IP whitelisting. Its trial panel is separate and does not prove free unattended polling access. No adapter was added and no source was activated. No free provider has yet been verified against all requirements (live matched volume, India access, unattended polling, no paid server/account dependency).
