"""Strict parser for a Betfair-shaped Skyfair market-book response.

This module deliberately parses captured/verified payloads only. It does not
guess a Skyfair URL, sport ID, authentication scheme, or event-list schema.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .models import MarketSnapshot, RunnerVolume


class SourceSchemaError(ValueError):
    """Raised when the upstream response does not match the verified contract."""


def _number(value: Any, field: str, *, required: bool = False):
    if value is None and not required:
        return None
    if isinstance(value, bool):
        raise SourceSchemaError(f"{field} must be numeric, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise SourceSchemaError(f"{field} must be numeric") from exc
    if result < 0:
        raise SourceSchemaError(f"{field} cannot be negative")
    return result


def parse_market_book(payload: Any, team_a: str, team_b: str) -> MarketSnapshot:
    """Parse one exact Match Odds market from a Betfair-style market-book object.

    The market must identify both requested teams as unique runners. The parser
    accepts either a single market object or a one-element list. It will not
    choose between multiple markets or silently map partial/ambiguous runners.
    """
    if isinstance(payload, list):
        if len(payload) != 1:
            raise SourceSchemaError("Expected exactly one market-book object")
        payload = payload[0]
    if not isinstance(payload, dict):
        raise SourceSchemaError("Market-book payload must be an object")

    market_name = str(payload.get("marketName") or "").strip().casefold()
    if market_name and market_name not in {"match odds", "match_odds"}:
        raise SourceSchemaError(f"Refusing non-Match-Odds market: {market_name!r}")

    raw_runners = payload.get("runners")
    if not isinstance(raw_runners, list):
        raise SourceSchemaError("Market-book response has no runners array")

    parsed = []
    for item in raw_runners:
        if not isinstance(item, dict):
            continue
        name = str(item.get("runnerName") or item.get("name") or "").strip()
        if not name:
            continue
        parsed.append(RunnerVolume(name=name, total_matched=_number(
            item.get("totalMatched"), f"runner {name} totalMatched"
        )))

    names = [r.name.casefold() for r in parsed]
    if names.count(team_a.casefold()) != 1 or names.count(team_b.casefold()) != 1:
        raise SourceSchemaError(
            "Requested teams must each appear exactly once as named market runners"
        )

    status = str(payload.get("status") or "").strip().upper()
    if not status:
        raise SourceSchemaError("Market status is missing")

    total = _number(payload.get("totalMatched"), "market totalMatched")
    return MarketSnapshot(
        event_name=str(payload.get("eventName") or f"{team_a} v {team_b}"),
        market_status=status,
        total_matched=total,
        runners=tuple(parsed),
        currency=str(payload.get("currency") or "INR").upper(),
        observed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
