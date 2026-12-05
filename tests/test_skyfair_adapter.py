from decimal import Decimal

import pytest

from cricket_monitor.skyfair_adapter import SkyfairDataError, parse_market_snapshot


TEAMS = ("Abu Dhabi Knight Riders", "Gulf Giants")
VALUE = Decimal("8750884088.10")


def valid_payload():
    return {"match": [
        {"name": TEAMS[0], "matched": float(VALUE), "back": [[2.9, 100]], "lay": [[3.0, 100]]},
        {"name": TEAMS[1], "matched": float(VALUE), "back": [[1.5, 100]], "lay": [[1.6, 100]]},
    ]}


def test_reads_repeated_market_total_once_and_cross_checks_ui():
    snapshot = parse_market_snapshot(valid_payload(), "Match Odds In-Play MatchedINR 8,750,884,088.10", *TEAMS)
    assert snapshot.total_matched == float(VALUE)
    assert snapshot.currency == "INR"
    assert snapshot.market_status == "IN-PLAY"
    assert len(snapshot.runners) == 2
    assert all(r.total_matched is None for r in snapshot.runners)


def test_rejects_mismatched_selection_values():
    payload = valid_payload()
    payload["match"][1]["matched"] += 1
    with pytest.raises(SkyfairDataError, match="consistent"):
        parse_market_snapshot(payload, "MatchedINR 8,750,884,088.10", *TEAMS)


def test_rejects_wrong_teams():
    payload = valid_payload()
    payload["match"][1]["name"] = "Other Team"
    with pytest.raises(SkyfairDataError, match="do not match"):
        parse_market_snapshot(payload, "MatchedINR 8,750,884,088.10", *TEAMS)


def test_rejects_ui_api_disagreement():
    with pytest.raises(SkyfairDataError, match="does not equal"):
        parse_market_snapshot(valid_payload(), "MatchedINR 8,750,884,088.11", *TEAMS)


def test_rejects_missing_market_total_label():
    with pytest.raises(SkyfairDataError, match="label was not found"):
        parse_market_snapshot(valid_payload(), "Match Odds In-Play", *TEAMS)


def test_report_does_not_mislabel_market_total_as_team_volumes():
    from cricket_monitor.report import format_report
    snapshot = parse_market_snapshot(valid_payload(), "Match Odds In-Play MatchedINR 8,750,884,088.10", *TEAMS)
    report = format_report(snapshot, *TEAMS)
    assert f"{TEAMS[0]} matched volume: NOT PROVIDED BY SKYFAIR" in report
    assert f"{TEAMS[1]} matched volume: NOT PROVIDED BY SKYFAIR" in report
    assert "MARKET TOTAL MATCHED: ₹8,750,884,088.10" in report


def test_parses_each_teams_back_and_lay_available_sizes():
    payload = valid_payload()
    payload["match"][0]["back"] = [[2.9, 100], [2.88, 50]]
    payload["match"][0]["lay"] = [[3.0, 40]]
    payload["match"][1]["back"] = [[1.5, 70]]
    payload["match"][1]["lay"] = [[1.6, 30], [1.62, 20]]
    snapshot = parse_market_snapshot(payload, "Match Odds In-Play MatchedINR 8,750,884,088.10", *TEAMS)
    assert snapshot.liquidity[0].back_available == 150
    assert snapshot.liquidity[0].lay_available == 40
    assert snapshot.liquidity[1].back_available == 70
    assert snapshot.liquidity[1].lay_available == 50


def test_rejects_unknown_ladder_shape_instead_of_guessing():
    payload = valid_payload()
    payload["match"][0]["back"] = [{"price": 2.9}]
    with pytest.raises(SkyfairDataError, match="no recognised size"):
        parse_market_snapshot(payload, "Match Odds In-Play MatchedINR 8,750,884,088.10", *TEAMS)


def test_cross_team_liquidity_formula_and_report_delta():
    from dataclasses import replace
    from cricket_monitor.report import format_liquidity_report

    payload = valid_payload()
    payload["match"][0]["back"] = [[2.9, 100]]
    payload["match"][0]["lay"] = [[3.0, 40]]
    payload["match"][1]["back"] = [[1.5, 70]]
    payload["match"][1]["lay"] = [[1.6, 30]]
    current = parse_market_snapshot(payload, "Match Odds In-Play MatchedINR 8,750,884,088.10", *TEAMS)

    previous_payload = valid_payload()
    previous_payload["match"][0]["back"] = [[2.9, 80]]
    previous_payload["match"][0]["lay"] = [[3.0, 20]]
    previous_payload["match"][1]["back"] = [[1.5, 50]]
    previous_payload["match"][1]["lay"] = [[1.6, 10]]
    previous = parse_market_snapshot(previous_payload, "Match Odds In-Play MatchedINR 8,750,884,088.10", *TEAMS)

    report = format_liquidity_report(current, *TEAMS, previous)
    assert "TEAM A COMBINED (Back A + Lay B): ₹130.00" in report
    assert "TEAM B COMBINED (Back B + Lay A): ₹110.00" in report
    assert "Change since last report: +₹40.00" in report
    assert "Change since last report: +₹40.00" in report
    assert "NOT matched/traded money" in report
