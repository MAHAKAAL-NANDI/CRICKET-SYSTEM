# Cricket Market Monitor — Betfair Exchange Design

## User workflow
Use Betfair Exchange as the sole data provider. Monitor up to two operator-selected cricket matches per day. Discover event and market identifiers from Betfair itself; never reuse Skyfair or Betwatch identifiers.

## Polling and Telegram
- Check selected markets every 300 seconds (5 minutes).
- Send one initial Telegram message and edit the same message on later polls.
- Stop when the market is confirmed closed or settled.
- Keep polling and recurring Telegram updates disabled until account access and a real cricket Match Odds response are verified.

## Authentication and latency
Betfair API requests require an Application Key and session token. A Delayed key is available for development and returns data with variable delay (1–180 seconds); delayed Stream API messages are conflated to a three-minute interval. A Live key is inactive by default and requires account verification plus a one-off £499 activation fee, per Betfair's official developer guidance. Do not claim live/real-time service until the user's key mode is confirmed.

## Data contract
Use Betfair's explicit market-level tv for total market traded volume and runner-level tv / EX_TRADED_VOL for each selection's cumulative traded volume. Label runner values as runner total matched.

The user's desired cross-side calculations:
- Team A = A Back + B Lay
- Team B = B Back + A Lay

must not be fabricated from the aggregate market stream. They are unavailable unless four explicit side-specific aggregate matched values are supplied. Available back/lay liquidity is not matched money and must never be substituted.

## Activation gate
Keep polling and Telegram market updates disabled until:
1. API credentials are available securely.
2. The account key mode and actual delay are verified.
3. A real cricket Match Odds market is discovered from Betfair.
4. Market and runner traded-volume fields are parsed and tested.
5. Telegram end-to-end updates pass.
