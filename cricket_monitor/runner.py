"""One-cycle Skyfair247 Match Odds monitor for operator-selected cricket matches."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .models import team_volume
from .report import format_report
from .skyfair_adapter import get_snapshot
from .telegram import TelegramClient

ROOT = Path(__file__).resolve().parents[1]
SOURCE_CONFIG = ROOT / "config" / "target_event.json"
SELECTION_CONFIG = ROOT / "config" / "selected_matches.json"
STATE_CONFIG = ROOT / "config" / "monitor_state.json"


class StartupBlocked(RuntimeError):
    """Raised when safe live monitoring prerequisites are not satisfied."""


def load_selected_matches(path: Path = SELECTION_CONFIG) -> list[dict]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise StartupBlocked("No operator-selected matches configured.") from None
    except (OSError, json.JSONDecodeError):
        raise StartupBlocked("Selected-match configuration is unreadable.") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("matches"), list):
        raise StartupBlocked("Selected-match configuration must contain a matches array.")
    matches = payload["matches"]
    if not matches:
        raise StartupBlocked("No operator-selected matches; no Telegram alerts will be sent.")
    if len(matches) > 2:
        raise StartupBlocked("At most two operator-selected matches are allowed per day.")
    required = ("event_id", "market_id", "team_a", "team_b")
    seen = set()
    for item in matches:
        if not isinstance(item, dict) or any(
            not isinstance(item.get(key), (str, int)) or not str(item[key]).strip()
            for key in required
        ):
            raise StartupBlocked("Each selected match needs event_id, market_id, team_a and team_b.")
        identity = (str(item["event_id"]), str(item["market_id"]))
        if identity in seen:
            raise StartupBlocked("Duplicate selected match found.")
        seen.add(identity)
    return matches


def verify_source_ready(path: Path = SOURCE_CONFIG) -> dict:
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise StartupBlocked("Source configuration is unreadable.") from None
    verification = config.get("source_verification", {})
    if config.get("source") != "skyfair247":
        raise StartupBlocked("Configured source is not Skyfair247.")
    if not verification.get("api_endpoint_discovered") or not verification.get("response_schema_verified"):
        raise StartupBlocked("Skyfair247 API endpoint and response schema are not verified; monitoring is disabled.")
    required_checks = (
        "team_level_traded_volume_verified",
        "continuous_one_second_sampling_verified",
        "telegram_five_minute_edit_loop_verified",
    )
    if any(verification.get(check) is not True for check in required_checks):
        raise StartupBlocked(
            "Skyfair team-level traded volume and the continuous one-second/five-minute worker "
            "have not all passed verification; Telegram market updates remain disabled."
        )
    if config.get("reporting_mode") != "team_level_traded_volume":
        raise StartupBlocked("Unsafe reporting mode; expected verified team-level traded volume.")
    if verification.get("live_polling_enabled") is not True:
        raise StartupBlocked("Live polling is explicitly disabled until all source and worker checks pass.")
    return config


def _load_state() -> dict:
    try:
        value = json.loads(STATE_CONFIG.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {"matches": {}}
    except (OSError, json.JSONDecodeError):
        return {"matches": {}}


def _save_state(state: dict) -> None:
    STATE_CONFIG.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    matches = load_selected_matches()
    config = verify_source_ready()
    token = os.environ.get("CRICKET_TELEGRAM_BOT_TOKEN", "")
    chat_id = str(config.get("telegram", {}).get("chat_id", "1834313082"))
    if not token:
        raise StartupBlocked("CRICKET_TELEGRAM_BOT_TOKEN is not configured.")
    telegram = TelegramClient(token, chat_id)
    state = _load_state()
    state.setdefault("matches", {})
    for item in matches:
        key = f"{item['event_id']}:{item['market_id']}"
        prior = state["matches"].get(key, {})
        if prior.get("disabled") or prior.get("closed"):
            continue
        snapshot = get_snapshot(str(item["event_id"]), str(item["market_id"]), str(item["team_a"]), str(item["team_b"]))
        if snapshot.market_status == "UNKNOWN":
            raise StartupBlocked("Skyfair market status could not be verified; refusing an ambiguous update.")
        team_a_volume = team_volume(snapshot, str(item["team_a"]))
        team_b_volume = team_volume(snapshot, str(item["team_b"]))
        if team_a_volume is None or team_b_volume is None:
            raise StartupBlocked(
                "Skyfair did not provide separately verified cumulative traded volume for both teams; "
                "no Telegram message was sent or edited."
            )
        report = format_report(snapshot, item["team_a"], item["team_b"])
        message_id = prior.get("message_id")
        if message_id is None:
            message_id = telegram.send(report)
        elif prior.get("last_report") != report:
            telegram.edit(int(message_id), report)
        state["matches"][key] = {
            "message_id": int(message_id),
            "last_report": report,
            "last_total_matched": snapshot.total_matched,
            "market_status": snapshot.market_status,
            "closed": snapshot.is_closed,
        }
        _save_state(state)
        print(f"Updated selected match {key}; market status {snapshot.market_status}.")
    print("Skyfair Match Odds polling cycle completed.")


if __name__ == "__main__":
    main()
