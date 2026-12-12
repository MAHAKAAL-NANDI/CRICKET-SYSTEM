import pytest

from cricket_monitor import sxbet_worker


HASH = "0x" + "a" * 64


def market(status="ACTIVE", outcome_one="Abu Dhabi Knight Riders", outcome_two="Desert Vipers"):
    return {
        "marketHash": HASH,
        "status": status,
        "sportId": 15,
        "leagueId": 1192,
        "type": 52,
        "outcomeOneName": outcome_one,
        "outcomeTwoName": outcome_two,
        "leagueLabel": "International League T20",
    }


def test_discovery_queries_active_markets_by_dynamic_sport_id(monkeypatch):
    calls = []

    def fake_get_json(path, params):
        calls.append((path, params))
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/markets/active":
            return {"status": "success", "data": {"markets": [market()]}}
        raise AssertionError(path)

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    result = sxbet_worker.discover_market({
        "team_a": "Abu Dhabi Knight Riders",
        "team_b": "Desert Vipers",
    })

    assert result["marketHash"] == HASH
    assert calls == [
        ("/sports", {}),
        ("/markets/active", {"sportIds": "15", "pageSize": "100"}),
    ]


def test_discovery_rejects_non_exact_or_ambiguous_markets(monkeypatch):
    def fake_get_json(path, params):
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        rows = [
            market(outcome_two="Desert Vipers XI"),
            market(outcome_one="Abu Dhabi Knight Riders", outcome_two="Desert Vipers"),
            dict(market(), marketHash="0x" + "b" * 64),
        ]
        return {"status": "success", "data": {"markets": rows}}

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    result = sxbet_worker.discover_market({
        "team_a": "Abu Dhabi Knight Riders",
        "team_b": "Desert Vipers",
    })
    assert result is None


def test_discovery_ignores_closed_market(monkeypatch):
    def fake_get_json(path, params):
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        return {"status": "success", "data": {"markets": [market(status="SETTLED")]}}
    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    assert sxbet_worker.discover_market({
        "team_a": "Abu Dhabi Knight Riders",
        "team_b": "Desert Vipers",
    }) is None
