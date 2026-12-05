from cricket_monitor.models import MarketSnapshot
from cricket_monitor.report import format_report


def test_report_contains_only_market_level_total_matched():
    snap = MarketSnapshot("A v B", "OPEN", 850000, ())
    text = format_report(snap, "A", "B")
    assert "MARKET TOTAL MATCHED: ₹850,000.00" in text
    assert "Market status: OPEN" in text
    assert "RUNNER" not in text
    assert "BACK" not in text
    assert "LAY" not in text
    assert "A =" not in text
    assert "B =" not in text


def test_missing_market_total_is_reported_as_unavailable():
    snap = MarketSnapshot("A v B", "OPEN", None, ())
    text = format_report(snap, "A", "B")
    assert "N/A (field not supplied by source)" in text
    assert "0.00" not in text


def test_closed_and_settled_statuses_are_terminal():
    assert MarketSnapshot("A v B", "CLOSED", 10, ()).is_closed
    assert MarketSnapshot("A v B", "SETTLED", 10, ()).is_closed
    assert not MarketSnapshot("A v B", "OPEN", 10, ()).is_closed
