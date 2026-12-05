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
        "reporting_mode": "team_level_traded_volume",
        "source_verification": {
            "api_endpoint_discovered": False,
            "response_schema_verified": False
        }
    }), encoding="utf-8")
    with pytest.raises(StartupBlocked, match="not verified"):
        verify_source_ready(path)


def test_skyfair_stays_blocked_without_runner_volume_and_worker_proof(tmp_path):
    path = tmp_path / "source.json"
    path.write_text(json.dumps({
        "source": "skyfair247",
        "reporting_mode": "team_level_traded_volume",
        "source_verification": {
            "api_endpoint_discovered": True,
            "response_schema_verified": True,
            "team_level_traded_volume_verified": False,
            "continuous_one_second_sampling_verified": False,
            "telegram_five_minute_edit_loop_verified": False,
            "live_polling_enabled": False
        }
    }), encoding="utf-8")
    with pytest.raises(StartupBlocked, match="have not all passed verification"):
        verify_source_ready(path)


def test_source_ready_requires_every_gate_to_be_explicitly_true(tmp_path):
    path = tmp_path / "source.json"
    path.write_text(json.dumps({
        "source": "skyfair247",
        "reporting_mode": "team_level_traded_volume",
        "source_verification": {
            "api_endpoint_discovered": True,
            "response_schema_verified": True,
            "team_level_traded_volume_verified": True,
            "continuous_one_second_sampling_verified": True,
            "telegram_five_minute_edit_loop_verified": True,
            "live_polling_enabled": True
        }
    }), encoding="utf-8")
    assert verify_source_ready(path)["source"] == "skyfair247"
