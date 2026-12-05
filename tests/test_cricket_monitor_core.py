from cricket_monitor.models import MarketSnapshot, RunnerVolume, team_volume
from cricket_monitor.report import format_report


def test_market_total_is_reported_but_required_side_totals_are_not_inferred():
    snap = MarketSnapshot("A v B", "OPEN", 850000, (RunnerVolume("A"), RunnerVolume("B")))
    text = format_report(snap, "A", "B")
    assert "TOTAL MATCHED VOLUME = ₹850,000.00" in text
    assert "TEAM A (A BACK + B LAY) = NOT AVAILABLE FROM VERIFIED SOURCE" in text
    assert "TEAM B (B BACK + A LAY) = NOT AVAILABLE FROM VERIFIED SOURCE" in text
    assert "A = ₹425" not in text


def test_runner_totals_are_not_mislabelled_as_back_lay_team_totals():
    previous = MarketSnapshot("A v B", "OPEN", 800, (RunnerVolume("A", 350), RunnerVolume("B", 450)))
    current = MarketSnapshot("A v B", "OPEN", 900, (RunnerVolume("A", 400), RunnerVolume("B", 500)))
    text = format_report(current, "A", "B", previous)
    assert "TOTAL MATCHED VOLUME = ₹900.00 ↑" in text
    assert "TEAM A (A BACK + B LAY) = NOT AVAILABLE FROM VERIFIED SOURCE" in text
    assert "TEAM B (B BACK + A LAY) = NOT AVAILABLE FROM VERIFIED SOURCE" in text
    assert "A = ₹400.00" not in text
    assert "B = ₹500.00" not in text


def test_runner_name_match_is_exact_case_insensitive():
    snap = MarketSnapshot("A v B", "OPEN", 10, (RunnerVolume("Team A", 4),))
    assert team_volume(snap, "team a") == 4
    assert team_volume(snap, "A") is None


def test_missing_total_is_not_fabricated():
    snap = MarketSnapshot("A v B", "OPEN", None, ())
    assert "TOTAL MATCHED VOLUME = N/A" in format_report(snap, "A", "B")
