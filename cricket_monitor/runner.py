"""Fail-closed Skyfair247 launcher for operator-selected cricket matches.

No match is monitored unless it is explicitly present in config/selected_matches.json
and the Skyfair247 source contract has been verified.
"""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_CONFIG = ROOT / "config" / "target_event.json"
SELECTION_CONFIG = ROOT / "config" / "selected_matches.json"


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
    if config.get("reporting_mode") != "single_market_total_matched":
        raise StartupBlocked("Unsafe reporting mode; expected market-level matched total only.")
    return config


def main() -> None:
    # Validate selection first. Empty selection must never send a Telegram message.
    matches = load_selected_matches()
    verify_source_ready()
    # A live adapter is deliberately not wired until the verified response contract
    # is implemented and tested. Do not fall back to the legacy Betfair adapter.
    raise StartupBlocked(
        f"{len(matches)} selected match(es) found, but the Skyfair247 live adapter is not yet available."
    )


if __name__ == "__main__":
    main()
