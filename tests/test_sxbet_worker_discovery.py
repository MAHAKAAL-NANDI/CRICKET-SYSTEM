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


def catalogue():
    return {"status": "success", "data": [{"leagueId": 1192, "label": "International Cricket"}]}


def test_discovery_falls_back_to_full_league_catalogue_and_finds_market(monkeypatch):
    calls = []

    def fake_get_json(path, params):
        calls.append((path, params))
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues/active":
            return {"status": "success", "data": []}
        if path == "/leagues":
            return catalogue()
        if path == "/fixture/active":
            return {"status": "success", "data": []}
        if path == "/markets/active":
            assert params["leagueId"] == "1192"
            return {"status": "success", "data": {"markets": [market()]}}
        raise AssertionError((path, params))

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    result = sxbet_worker.discover_market({"team_a": "South Africa", "team_b": "Bangladesh"})
    assert result["marketHash"] == HASH
    assert ("/leagues/active", {"sportId": "15"}) in calls
    assert ("/leagues", {"sportId": "15"}) in calls


def test_minute_market_scan_finds_exact_fixture_in_league_feed(monkeypatch):
    calls = []

    def fake_get_json(path, params):
        calls.append((path, params))
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues/active":
            return {"status": "success", "data": []}
        if path == "/leagues":
            return catalogue()
        if path == "/markets/active":
            assert params == {"leagueId": "1192", "pageSize": "100"}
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
    assert len(calls) == 4


def test_minute_market_scan_rejects_ambiguous_or_closed_markets(monkeypatch):
    def fake_get_json(path, params):
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues/active":
            return {"status": "success", "data": []}
        if path == "/leagues":
            return catalogue()
        return {"status": "success", "data": {"markets": [
            market(status="SETTLED"),
            market(suffix="b"),
            market(suffix="c"),
        ]}}

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    assert sxbet_worker.discover_active_market(
        {"team_a": "South Africa", "team_b": "Bangladesh"}
    ) is None


def test_minute_market_scan_rejects_non_exact_outcomes(monkeypatch):
    def fake_get_json(path, params):
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues/active":
            return {"status": "success", "data": []}
        if path == "/leagues":
            return catalogue()
        return {"status": "success", "data": {"markets": [
            market(outcome_two="Bangladesh A"),
        ]}}

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    assert sxbet_worker.discover_active_market(
        {"team_a": "South Africa", "team_b": "Bangladesh"}
    ) is None

def test_fixture_names_reads_sx_participant_fields():
    row = {"participantOneName": "Brisbane Heat", "participantTwoName": "Sydney Sixers"}
    assert sxbet_worker._fixture_names(row) == ("Brisbane Heat", "Sydney Sixers")


def test_discovery_uses_exact_fixture_event_id(monkeypatch):
    calls = []

    def fake_get_json(path, params):
        calls.append((path, params))
        if path == "/sports":
            return {"status": "success", "data": [{"sportId": 15, "label": "Cricket"}]}
        if path == "/leagues/active":
            return {"status": "success", "data": [{"leagueId": 1199, "label": "Big Bash League"}]}
        if path == "/fixture/active":
            return {"status": "success", "data": [{
                "participantOneName": "Brisbane Heat",
                "participantTwoName": "Sydney Sixers",
                "eventId": "L21012134",
            }]}
        if path == "/markets/active":
            assert params == {"eventId": "L21012134", "pageSize": "100"}
            return {"status": "success", "data": {"markets": [{
                **market(outcome_one="Brisbane Heat", outcome_two="Sydney Sixers"),
                "sportXeventId": "L21012134",
            }]}}
        raise AssertionError((path, params))

    monkeypatch.setattr(sxbet_worker, "get_json", fake_get_json)
    result = sxbet_worker.discover_market(
        {"team_a": "Brisbane Heat", "team_b": "Sydney Sixers"}
    )
    assert result["marketHash"] == HASH
    assert ("/markets/active", {"eventId": "L21012134", "pageSize": "100"}) in calls
