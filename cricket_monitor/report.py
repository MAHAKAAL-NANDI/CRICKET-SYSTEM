"""Human-readable report with clearly separated runner and side-specific volumes."""
from .models import MarketSnapshot, team_volume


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
    """Show per-runner totalMatched only as runner volume, never as back/lay split."""
    currency = snapshot.currency
    previous_total = previous.total_matched if previous else None
    a_volume = team_volume(snapshot, team_a)
    b_volume = team_volume(snapshot, team_b)
    previous_a = team_volume(previous, team_a) if previous else None
    previous_b = team_volume(previous, team_b) if previous else None
    lines = [
        f"🏏 {team_a} vs {team_b}",
        "",
        f"MARKET TOTAL MATCHED = {_money(snapshot.total_matched, currency)}"
        f"{_movement(snapshot.total_matched, previous_total)}",
        "",
        "RUNNER TOTAL MATCHED (not Back/Lay split):",
        f"{team_a} = {_money(a_volume, currency)}{_movement(a_volume, previous_a)}",
        f"{team_b} = {_money(b_volume, currency)}{_movement(b_volume, previous_b)}",
        "",
        "ORIGINAL BACK + OPPOSING LAY FORMULAS:",
        "Team A = A Back + B Lay: NOT AVAILABLE FROM THIS DATA",
        "Team B = B Back + A Lay: NOT AVAILABLE FROM THIS DATA",
    ]
    if snapshot.observed_at:
        lines.extend(["", f"Updated: {snapshot.observed_at}"])
    return "\n".join(lines)
