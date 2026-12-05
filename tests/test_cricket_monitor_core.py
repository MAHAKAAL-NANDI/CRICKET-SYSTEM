from cricket_monitor.models import MarketSnapshot, RunnerVolume
from cricket_monitor.report import format_report


def test_report_contains_only_market_level_total_matched_when_runner_values_missing():
    snap = MarketSnapshot("A v B", "OPEN", 850000, ())
    text = format_report(snap, "A", "B")
    assert "MARKET TOTAL MATCHED: ₹850,000.00" in text
    assert "A matched volume: NOT PROVIDED BY SKYFAIR" in text
    assert "B matched volume: NOT PROVIDED BY SKYFAIR" in text
    assert "Market status: OPEN" in text
    assert "BACK" not in text
    assert "LAY" not in text


def test_report_shows_runner_values_and_report_interval_deltas_only_from_runner_fields():
    previous = MarketSnapshot("A v B", "OPEN", 1000, (
        RunnerVolume("A", 100), RunnerVolume("B", 200)
    ))
    current = MarketSnapshot("A v B", "OPEN", 1500, (
        RunnerVolume("A", 125), RunnerVolume("B", 240)
    ))
    text = format_report(current, "A", "B", previous)
    assert "A matched volume: ₹125.00" in text
    assert "A increase since previous report: ₹25.00" in text
    assert "B matched volume: ₹240.00" in text
    assert "B increase since previous report: ₹40.00" in text
    assert "MARKET TOTAL MATCHED: ₹1,500.00" in text


def test_missing_market_total_is_reported_as_unavailable():
    snap = MarketSnapshot("A v B", "OPEN", None, ())
    text = format_report(snap, "A", "B")
    assert "N/A (field not supplied by source)" in text


def test_closed_and_settled_statuses_are_terminal():
    assert MarketSnapshot("A v B", "CLOSED", 10, ()).is_closed
    assert MarketSnapshot("A v B", "SETTLED", 10, ()).is_closed
    assert not MarketSnapshot("A v B", "OPEN", 10, ()).is_closed
