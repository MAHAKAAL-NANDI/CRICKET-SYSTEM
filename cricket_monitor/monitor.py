"""Polling orchestration. A verified Betfair Exchange source must implement snapshot()."""
import asyncio
from typing import Protocol

from .models import MarketSnapshot
from .report import format_report


class MarketSource(Protocol):
    async def snapshot(self, team_a: str, team_b: str) -> MarketSnapshot: ...


async def monitor_match(source: MarketSource, telegram, team_a: str, team_b: str,
                        interval_seconds: int = 300, max_consecutive_errors: int = 5):
    """Send once, edit same Telegram message each poll, stop on closed market."""
    if interval_seconds < 1:
        raise ValueError("interval_seconds must be positive")
    if max_consecutive_errors < 1:
        raise ValueError("max_consecutive_errors must be positive")
    message_id = None
    previous = None
    failures = 0
    while True:
        try:
            current = await source.snapshot(team_a, team_b)
            failures = 0
            report = format_report(current, team_a, team_b, previous)
            if message_id is None:
                message_id = await asyncio.to_thread(telegram.send, report)
            else:
                await asyncio.to_thread(telegram.edit, message_id, report)
            previous = current
            if current.is_closed:
                return message_id
        except Exception:
            failures += 1
            if failures >= max_consecutive_errors:
                raise
        await asyncio.sleep(interval_seconds)
