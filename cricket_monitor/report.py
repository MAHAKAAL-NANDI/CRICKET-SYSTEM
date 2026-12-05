"""Team-level and market-level matched-volume reporting."""
from .models import MarketSnapshot, team_volume


def _money(value, currency):
    if value is None:
        return "N/A (field not supplied by source)"
    symbol = "₹" if currency.upper() == "INR" else f"{currency} "
    return f"{symbol}{value:,.2f}"


def _movement(current, previous):
    if current is None or previous is None:
        return ""
    if current > previous:
        return " ↑"
    if current < previous:
        return " ↓"
    return " →"


def _team_delta(current, previous, currency):
    if current is None:
        return "N/A (Skyfair did not supply runner volume)"
    if previous is None:
        return "baseline (first report)"
    if current < previous:
        return "N/A (cumulative runner counter decreased)"
    return _money(current - previous, currency)


def format_report(snapshot: MarketSnapshot, team_a: str = "", team_b: str = "",
                  previous: MarketSnapshot | None = None) -> str:
    """Report each runner only from its own cumulative matched field."""
    title = snapshot.event_name or "Cricket Match Odds"
    current_a = team_volume(snapshot, team_a) if team_a else None
    current_b = team_volume(snapshot, team_b) if team_b else None
    previous_a = team_volume(previous, team_a) if previous and team_a else None
    previous_b = team_volume(previous, team_b) if previous and team_b else None

    lines = [
        f"🏏 {title}",
        "",
        f"{team_a or 'Team A'} matched volume: {_money(current_a, snapshot.currency) if current_a is not None else 'NOT PROVIDED BY SKYFAIR'}",
        f"{team_a or 'Team A'} increase since previous report: {_team_delta(current_a, previous_a, snapshot.currency)}",
        f"{team_b or 'Team B'} matched volume: {_money(current_b, snapshot.currency) if current_b is not None else 'NOT PROVIDED BY SKYFAIR'}",
        f"{team_b or 'Team B'} increase since previous report: {_team_delta(current_b, previous_b, snapshot.currency)}",
        "",
        f"MARKET TOTAL MATCHED: {_money(snapshot.total_matched, snapshot.currency)}"
        f"{_movement(snapshot.total_matched, previous.total_matched if previous else None)}",
        f"Market status: {snapshot.market_status}",
    ]
    if snapshot.observed_at:
        lines.append(f"Updated: {snapshot.observed_at}")
    return "\n".join(lines)
