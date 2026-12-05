"""Human-readable report that never confuses runner totals with side-specific flow."""
from .models import MarketSnapshot


def _money(value, currency):
    if value is None:
        return "N/A"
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


def format_report(snapshot: MarketSnapshot, team_a: str, team_b: str,
                  previous: MarketSnapshot | None = None) -> str:
    """Report market total only; runner totals cannot satisfy back+opponent-lay."""
    currency = snapshot.currency
    previous_total = previous.total_matched if previous else None
    lines = [
        f"🏏 {team_a} vs {team_b}",
        "",
        f"TOTAL MATCHED VOLUME = {_money(snapshot.total_matched, currency)}"
        f"{_movement(snapshot.total_matched, previous_total)}",
        "",
        "TEAM A (A BACK + B LAY) = NOT AVAILABLE FROM VERIFIED SOURCE",
        "TEAM B (B BACK + A LAY) = NOT AVAILABLE FROM VERIFIED SOURCE",
    ]
    if snapshot.observed_at:
        lines.extend(["", f"Updated: {snapshot.observed_at}"])
    return "\n".join(lines)
