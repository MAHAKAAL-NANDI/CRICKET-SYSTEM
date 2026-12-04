"""Human-readable volume report with movement vs the previous poll."""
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
    currency = snapshot.currency
    lines = [
        f"🏏 {team_a} vs {team_b}",
        "",
        f"TOTAL VOLUME = {_money(snapshot.total_matched, currency)}"
        f"{_movement(snapshot.total_matched, previous.total_matched if previous else None)}",
        "",
    ]
    a_now = team_volume(snapshot, team_a)
    b_now = team_volume(snapshot, team_b)
    a_prev = team_volume(previous, team_a) if previous else None
    b_prev = team_volume(previous, team_b) if previous else None
    if a_now is not None and b_now is not None:
        lines.extend([
            f"{team_a} = {_money(a_now, currency)}{_movement(a_now, a_prev)}",
            f"{team_b} = {_money(b_now, currency)}{_movement(b_now, b_prev)}",
        ])
    else:
        lines.append("TEAM-WISE MATCHED VOLUME = NOT AVAILABLE FROM SOURCE")
    if snapshot.observed_at:
        lines.extend(["", f"Updated: {snapshot.observed_at}"])
    return "\n".join(lines)
