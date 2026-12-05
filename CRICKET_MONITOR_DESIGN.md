# Cricket Market Monitor — Betwatch Design

## User workflow
Use Betwatch as the sole data provider. Monitor up to two operator-selected cricket matches per day. Resolve each match from Betwatch cricket event data; never carry over Skyfair event or market identifiers.

## Polling and Telegram
- Poll every 300 seconds (5 minutes).
- Send one initial Telegram message and edit the same message on later polls.
- Stop when the market is confirmed closed or settled.
- Keep market updates disabled until a real Betwatch cricket response has been verified end-to-end.

## Data contract
Normalize event identity, market identity, market status, team/runner names, market-level matched volume, optional runner-level matched volume, currency, and observation timestamp.

Runner-level cumulative matched volume must be labelled as runner total. It must not be represented as a Back/Lay split. The cross-side formulas require explicit matched Back and matched Lay values for both runners.

## Provider verification gate
The official Betwatch API page shows a football live endpoint example and advertises all-sport API access, but this repository does not yet have a verified cricket endpoint, authentication contract, or cricket payload schema. Do not infer a cricket URL by replacing the sport segment in a football URL. Obtain the actual cricket API contract and a real cricket Match Odds response before implementing the adapter.

## Cost and execution constraints
The API trial is limited to 14 days and 1,000 requests. It is not a permanent free live feed. The published API plan starts at €100/month. Do not create paid subscriptions, fixed-IP hosting, or Oracle resources without explicit approval.

## Activation gate
Keep polling and Telegram market updates disabled until API access, cricket event discovery, market parsing, and Telegram end-to-end behavior have all passed.
