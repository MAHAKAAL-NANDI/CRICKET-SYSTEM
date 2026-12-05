"""Strict parser for a captured Skyfair247 Match Odds market-book response.

This module intentionally does not guess Skyfair URLs, authentication, or schemas.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from .models import MarketSnapshot, RunnerVolume


class SourceSchemaError(ValueError):
    """Raised when the upstream response does not match the verified contract."""


def _number(value: Any, field: str):
    if value is None:
        return None
    if isinstance(value, bool):
        raise SourceSchemaError(f"{field} must be numeric, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise SourceSchemaError(f"{field} must be numeric") from exc
    if not math.isfinite(result) or result < 0:
        raise SourceSchemaError(f"{field} must be a finite, non-negative number")
    return result


def parse_market_book(payload: Any, team_a: str, team_b: str) -> MarketSnapshot:
    if not team_a.strip() or not team_b.strip() or team_a.casefold() == team_b.casefold():
        raise SourceSchemaError("Two distinct, non-empty team names are required")
    if isinstance(payload, list):
        if len(payload) != 1:
            raise SourceSchemaError("Expected exactly one market-book object")
        payload = payload[0]
    if not isinstance(payload, dict):
        raise SourceSchemaError("Market-book payload must be an object")

    market_name = str(payload.get("marketName") or "").strip().casefold()
    if market_name not in {"match odds", "match_odds"}:
        raise SourceSchemaError(
            f"Expected an explicit Match Odds marketName, got {market_name or 'missing'!r}"
        )

    raw_runners = payload.get("runners")
    if not isinstance(raw_runners, list):
        raise SourceSchemaError("Market-book response has no runners array")

    parsed = []
    for item in raw_runners:
        if not isinstance(item, dict):
            raise SourceSchemaError("Every runner entry must be an object")
        name = str(item.get("runnerName") or item.get("name") or "").strip()
        if not name:
            raise SourceSchemaError("A runner is missing its name")
        parsed.append(RunnerVolume(
            name=name,
            total_matched=_number(item.get("totalMatched"), f"runner {name} totalMatched"),
        ))

    names = [runner.name.casefold() for runner in parsed]
    if names.count(team_a.casefold()) != 1 or names.count(team_b.casefold()) != 1:
        raise SourceSchemaError(
            "Requested teams must each appear exactly once as named market runners"
        )

    status = str(payload.get("status") or "").strip().upper()
    if status not in {"OPEN", "SUSPENDED", "CLOSED", "SETTLED"}:
        raise SourceSchemaError(f"Missing or unsupported market status: {status or 'missing'}")

    total = _number(payload.get("totalMatched"), "market totalMatched")
    return MarketSnapshot(
        event_name=str(payload.get("eventName") or f"{team_a} v {team_b}"),
        market_status=status,
        total_matched=total,
        runners=tuple(parsed),
        currency=str(payload.get("currency") or "INR").upper(),
        observed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
