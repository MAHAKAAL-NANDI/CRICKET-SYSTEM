"""Single-value market-level matched-volume report."""
from .models import MarketSnapshot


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


def format_report(snapshot: MarketSnapshot, team_a: str = "", team_b: str = "",
                  previous: MarketSnapshot | None = None) -> str:
    """Display only market-level totalMatched; never show runner or price liquidity."""
    title = snapshot.event_name or "Cricket Match Odds"
    lines = [
        f"🏏 {title}",
        "",
        f"{team_a or 'Team A'} matched volume: NOT PROVIDED BY SKYFAIR",
        f"{team_b or 'Team B'} matched volume: NOT PROVIDED BY SKYFAIR",
        "",
        f"MARKET TOTAL MATCHED: {_money(snapshot.total_matched, snapshot.currency)}"
        f"{_movement(snapshot.total_matched, previous.total_matched if previous else None)}",
        f"Market status: {snapshot.market_status}",
    ]
    if snapshot.observed_at:
        lines.append(f"Updated: {snapshot.observed_at}")
    return "\n".join(lines)
