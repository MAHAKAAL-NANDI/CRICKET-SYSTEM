import pytest

from cricket_monitor import sxbet_worker

HASH = "0x" + "a" * 64


def market(status="ACTIVE", outcome_one="South Africa", outcome_two="Bangladesh", suffix="a"):
    return {
        "marketHash": "0x" + suffix * 64,
        "status": status,
        "sportId": 15,
        "leagueId": 1192,
        "type": 52,
        "outcomeOneName": outcome_one,
        "outcomeTwoName": outcome_two,
        "leagueLabel": "International Cricket",
    }


def test_discovery_falls_back_to_full_league_catalogue_and_includes_prematch(monkeypatch):
    calls = []

    def fake_get_json(path, params):
        calls.append((path, params))
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues/active":
            return {"status": "success", "data": []}
        if path == "/leagues":
            return {"status": "success", "data": [{"leagueId": 1192, "label": "International Cricket"}]}
        if path == "/fixture/active":
            return {"status": "success", "data": []}
        if path == "/markets/active":
            if "leagueId" in params:
                return {"status": "success", "data": {"markets": []}}
            assert params.get("sportIds") == "15"
            assert "liveOnly" not in params
            return {"status": "success", "data": {"markets": [market()]}}
        raise AssertionError((path, params))

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    result = sxbet_worker.discover_market({"team_a": "South Africa", "team_b": "Bangladesh"})
    assert result["marketHash"] == HASH
    assert ("/leagues/active", {"sportId": "15"}) in calls
    assert ("/leagues", {"sportId": "15"}) in calls


def test_active_market_scan_finds_exact_selected_fixture(monkeypatch):
    calls = []

    def fake_get_json(path, params):
        calls.append((path, params))
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/markets/active":
            assert params == {"sportIds": "15", "pageSize": "100"}
            return {"status": "success", "data": {"markets": [
                market(outcome_two="Bangladesh A", suffix="b"),
                market(),
            ]}}
        raise AssertionError((path, params))

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    result = sxbet_worker.discover_active_market(
        {"team_a": "South Africa", "team_b": "Bangladesh"}
    )
    assert result["marketHash"] == HASH
    assert len(calls) == 2


def test_active_market_scan_rejects_ambiguous_or_closed_markets(monkeypatch):
    def fake_get_json(path, params):
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        rows = [
            market(status="SETTLED"),
            market(suffix="b"),
            market(suffix="c"),
        ]
        return {"status": "success", "data": {"markets": rows}}

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    assert sxbet_worker.discover_active_market(
        {"team_a": "South Africa", "team_b": "Bangladesh"}
    ) is None


def test_discovery_rejects_non_exact_and_ambiguous_markets(monkeypatch):
    def fake_get_json(path, params):
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues/active":
            return {"status": "success", "data": []}
        if path == "/leagues":
            return {"status": "success", "data": []}
        return {"status": "success", "data": {"markets": [
            market(outcome_two="Bangladesh A"),
            market(),
            market(suffix="b"),
        ]}}

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    assert sxbet_worker.discover_market(
        {"team_a": "South Africa", "team_b": "Bangladesh"}
    ) is None
