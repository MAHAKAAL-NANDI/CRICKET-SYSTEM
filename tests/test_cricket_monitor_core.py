from cricket_monitor.models import MarketSnapshot, RunnerVolume, team_volume
from cricket_monitor.report import format_report


def test_market_and_runner_totals_are_reported_with_clear_labels():
    snap = MarketSnapshot("A v B", "OPEN", 850000, (RunnerVolume("A", 510000), RunnerVolume("B", 340000)))
    text = format_report(snap, "A", "B")
    assert "MARKET TOTAL MATCHED = ₹850,000.00" in text
    assert "RUNNER TOTAL MATCHED (not Back/Lay split):" in text
    assert "A = ₹510,000.00" in text
    assert "B = ₹340,000.00" in text
    assert "Team A = A Back + B Lay: NOT AVAILABLE FROM THIS DATA" in text
    assert "Team B = B Back + A Lay: NOT AVAILABLE FROM THIS DATA" in text


def test_runner_totals_show_movement_but_are_never_mislabelled_as_back_lay():
    previous = MarketSnapshot("A v B", "OPEN", 800, (RunnerVolume("A", 350), RunnerVolume("B", 450)))
    current = MarketSnapshot("A v B", "OPEN", 900, (RunnerVolume("A", 400), RunnerVolume("B", 500)))
    text = format_report(current, "A", "B", previous)
    assert "MARKET TOTAL MATCHED = ₹900.00 ↑" in text
    assert "A = ₹400.00 ↑" in text
    assert "B = ₹500.00 ↑" in text
    assert "Team A = A Back + B Lay: NOT AVAILABLE FROM THIS DATA" in text
    assert "Team B = B Back + A Lay: NOT AVAILABLE FROM THIS DATA" in text


def test_runner_name_match_is_exact_case_insensitive():
    snap = MarketSnapshot("A v B", "OPEN", 10, (RunnerVolume("Team A", 4),))
    assert team_volume(snap, "team a") == 4
    assert team_volume(snap, "A") is None


def test_missing_runner_or_market_totals_are_not_fabricated():
    snap = MarketSnapshot("A v B", "OPEN", None, ())
    text = format_report(snap, "A", "B")
    assert "MARKET TOTAL MATCHED = N/A" in text
    assert "A = N/A" in text
    assert "B = N/A" in text
