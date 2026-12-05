"""Start up to two independently monitored cricket Match Odds markets.

This entry point is intentionally not wired to a scheduled GitHub workflow.
Run only where Betfair API access is lawful and permitted.
"""
from __future__ import annotations

import asyncio
import os

from .betfair_adapter import BetfairMarketSource
from .monitor import monitor_match
from .telegram import TelegramClient


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


async def _monitor_one(slot: int, telegram: TelegramClient, interval: int):
    suffix = str(slot)
    source = BetfairMarketSource(
        app_key=_required("BETFAIR_APP_KEY"),
        session_token=_required("BETFAIR_SESSION_TOKEN"),
        market_id=_required(f"BETFAIR_MARKET_ID_{suffix}"),
        event_name=_required(f"BETFAIR_EVENT_NAME_{suffix}"),
    )
    team_a = os.environ.get(f"TEAM_A_{suffix}", "Team A")
    team_b = os.environ.get(f"TEAM_B_{suffix}", "Team B")
    try:
        await monitor_match(source, telegram, team_a, team_b,
                            interval_seconds=interval)
    except Exception as exc:
        # Do not print environment values, request headers, or exception payloads.
        print(f"Match slot {slot} stopped: {type(exc).__name__}")


async def main():
    token = _required("CRICKET_TELEGRAM_BOT_TOKEN")
    chat_id = _required("CRICKET_TELEGRAM_CHAT_ID")
    interval = int(os.environ.get("CRICKET_POLL_INTERVAL_SECONDS", "300"))
    if interval < 300:
        raise RuntimeError("Polling interval must be at least 300 seconds.")
    telegram = TelegramClient(token, chat_id)

    configured = [
        slot for slot in (1, 2)
        if os.environ.get(f"BETFAIR_MARKET_ID_{slot}", "").strip()
    ]
    if not configured:
        raise RuntimeError("Configure BETFAIR_MARKET_ID_1 and its event name.")
    for slot in configured:
        _required(f"BETFAIR_EVENT_NAME_{slot}")
    await asyncio.gather(*(
        _monitor_one(slot, telegram, interval) for slot in configured
    ))


if __name__ == "__main__":
    asyncio.run(main())
