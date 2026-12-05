import math
import pytest
from cricket_monitor.skyfair_adapter import SourceSchemaError, parse_market_book


def market():
    return {"marketName": "Match Odds", "eventName": "Falcons v Tigers", "status": "OPEN",
            "totalMatched": 850000, "currency": "INR", "runners": [
                {"runnerName": "Falcons", "totalMatched": 420000},
                {"runnerName": "Tigers", "totalMatched": 430000}]}


def test_parses_market_and_runner_totals_without_using_ladder_sizes():
    snapshot = parse_market_book(market(), "Falcons", "Tigers")
    assert snapshot.total_matched == 850000
    assert [r.total_matched for r in snapshot.runners] == [420000, 430000]


def test_rejects_non_match_odds_market():
    payload = market(); payload["marketName"] = "Bookmaker"
    with pytest.raises(SourceSchemaError): parse_market_book(payload, "Falcons", "Tigers")


def test_rejects_missing_market_type():
    payload = market(); del payload["marketName"]
    with pytest.raises(SourceSchemaError): parse_market_book(payload, "Falcons", "Tigers")


def test_rejects_missing_or_ambiguous_team_runner():
    payload = market(); payload["runners"].append({"runnerName": "Falcons", "totalMatched": 2})
    with pytest.raises(SourceSchemaError): parse_market_book(payload, "Falcons", "Tigers")


def test_never_accepts_available_back_size_as_matched_volume():
    payload = market(); payload["runners"] = [
        {"runnerName": "Falcons", "ex": {"availableToBack": [{"size": 999999}]}},
        {"runnerName": "Tigers", "ex": {"availableToLay": [{"size": 999999}]}}]
    snapshot = parse_market_book(payload, "Falcons", "Tigers")
    assert snapshot.runners[0].total_matched is None
    assert snapshot.runners[1].total_matched is None


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), True, "not-a-number"])
def test_rejects_invalid_matched_volume(bad):
    payload = market(); payload["runners"][0]["totalMatched"] = bad
    with pytest.raises(SourceSchemaError): parse_market_book(payload, "Falcons", "Tigers")


def test_rejects_unsupported_market_status():
    payload = market(); payload["status"] = "INPLAY"
    with pytest.raises(SourceSchemaError): parse_market_book(payload, "Falcons", "Tigers")


def test_rejects_same_or_empty_team_names():
    with pytest.raises(SourceSchemaError): parse_market_book(market(), "Falcons", "falcons")
    with pytest.raises(SourceSchemaError): parse_market_book(market(), "", "Tigers")
