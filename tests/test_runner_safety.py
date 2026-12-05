import json

import pytest

from cricket_monitor.runner import StartupBlocked, load_selected_matches, verify_source_ready


def test_empty_allowlist_sends_no_matches(tmp_path):
    path = tmp_path / "selected.json"
    path.write_text(json.dumps({"matches": []}), encoding="utf-8")
    with pytest.raises(StartupBlocked, match="No operator-selected matches"):
        load_selected_matches(path)


def test_allowlist_rejects_more_than_two_matches(tmp_path):
    path = tmp_path / "selected.json"
    item = {"event_id": "1", "market_id": "1.2", "team_a": "A", "team_b": "B"}
    path.write_text(json.dumps({"matches": [item, {**item, "event_id": "2"}, {**item, "event_id": "3"}]}), encoding="utf-8")
    with pytest.raises(StartupBlocked, match="At most two"):
        load_selected_matches(path)


def test_allowlist_accepts_only_explicit_selected_matches(tmp_path):
    path = tmp_path / "selected.json"
    item = {"event_id": "36394714", "market_id": "1.266451025", "team_a": "A", "team_b": "B"}
    path.write_text(json.dumps({"matches": [item]}), encoding="utf-8")
    assert load_selected_matches(path) == [item]


def test_skyfair_source_stays_disabled_until_schema_verified(tmp_path):
    path = tmp_path / "source.json"
    path.write_text(json.dumps({
        "source": "skyfair247",
        "reporting_mode": "single_market_total_matched",
        "source_verification": {
            "api_endpoint_discovered": False,
            "response_schema_verified": False
        }
    }), encoding="utf-8")
    with pytest.raises(StartupBlocked, match="not verified"):
        verify_source_ready(path)
