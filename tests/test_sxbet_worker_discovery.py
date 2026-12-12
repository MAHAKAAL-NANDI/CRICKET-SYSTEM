import pytest

from cricket_monitor import sxbet_worker

HASH = "0x" + "a" * 64

def market(status="ACTIVE", outcome_one="South Africa", outcome_two="Bangladesh"):
    return {
        "marketHash": HASH, "status": status, "sportId": 15, "leagueId": 1192,
        "type": 52, "outcomeOneName": outcome_one, "outcomeTwoName": outcome_two,
        "leagueLabel": "International Cricket",
    }

def test_discovery_uses_leagues_fixtures_and_event_markets(monkeypatch):
    calls = []
    def fake_get_json(path, params):
        calls.append((path, params))
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues":
            return {"status": "success", "data": [{"leagueId": 1192, "label": "International Cricket"}]}
        if path == "/fixtures":
            return {"status": "success", "data": [{"teamOneName": "South Africa",
                "teamTwoName": "Bangladesh", "eventHash": "event-123"}]}
        if path == "/markets/active":
            return {"status": "success", "data": {"markets": [market()]}}
        raise AssertionError((path, params))
    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    result = sxbet_worker.discover_market({"team_a": "South Africa", "team_b": "Bangladesh"})
    assert result["marketHash"] == HASH
    assert calls == [
        ("/sports", {}),
        ("/leagues", {"sportId": "15"}),
        ("/fixtures", {"leagueId": "1192"}),
        ("/markets/active", {"eventHash": "event-123", "pageSize": "100"}),
    ]

def test_discovery_rejects_non_exact_or_ambiguous_markets(monkeypatch):
    def fake_get_json(path, params):
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues":
            return {"status": "success", "data": [{"leagueId": 1192}]}
        if path == "/fixtures":
            return {"status": "success", "data": [{"teamOneName": "South Africa",
                "teamTwoName": "Bangladesh", "eventHash": "event-123"}]}
        rows = [market(outcome_two="Bangladesh A"), market(),
                dict(market(), marketHash="0x" + "b" * 64)]
        return {"status": "success", "data": {"markets": rows}}
    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    assert sxbet_worker.discover_market({"team_a": "South Africa", "team_b": "Bangladesh"}) is None

def test_discovery_ignores_closed_market(monkeypatch):
    def fake_get_json(path, params):
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues":
            return {"status": "success", "data": [{"leagueId": 1192}]}
        if path == "/fixtures":
            return {"status": "success", "data": [{"teamOneName": "South Africa",
                "teamTwoName": "Bangladesh", "eventHash": "event-123"}]}
        return {"status": "success", "data": {"markets": [market(status="SETTLED")]}}
    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    assert sxbet_worker.discover_market({"team_a": "South Africa", "team_b": "Bangladesh"}) is None
