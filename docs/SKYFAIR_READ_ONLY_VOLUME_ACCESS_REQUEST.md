# Skyfair247 read-only traded-volume access request

We need an authorised, read-only data interface for the Cricket **Match Odds** market.

## Required data

For each market update, please provide:

- Event ID and Match Odds market ID
- Market status (OPEN / IN-PLAY / CLOSED / SETTLED)
- Observation timestamp
- Currency
- For each selection/runner:
  - selection ID
  - selection name
  - cumulative matched/traded amount for that selection (not market total)
- Market-level cumulative matched amount

The per-selection amount must represent actual matched/traded money, not available Back/Lay liquidity, odds, stake limits, or a market-wide total repeated on both selections.

## Required behaviour

Our client will:
- Read only; it will never place, amend, or cancel bets.
- Poll the authorised feed once per second.
- Calculate each selection's increment as current cumulative matched amount minus the previous cumulative amount.
- Display both teams' current cumulative matched amounts, each team's increase, and the market's cumulative total.
- Edit one Telegram message per selected match every five minutes.
- Stop when the market is closed or settled.

## Questions

1. Does Skyfair247 provide an authorised API or WebSocket feed with cumulative matched/traded volume per Match Odds selection?
2. What are the supported endpoint, authentication method, rate limits, and data schema?
3. Can read-only access be enabled without bet-placement permissions?
4. Please provide a redacted sample payload for a two-selection Match Odds market.

We do not request or need customer passwords, browser cookies, private session tokens, or bet-placement access. Please provide an official integration method and a least-privilege read-only credential/process if authentication is required.
