"""Strict, read-only Betfair Exchange Market Book adapter.

Only the market-level MarketBook.totalMatched field is accepted. Runner totals
and available prices are deliberately ignored.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

from .models import MarketSnapshot


API_URL = "https://api.betfair.com/exchange/betting/json-rpc/v1"


class BetfairError(RuntimeError):
    """Sanitized Betfair API error."""


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0:
        return None
    return number


def parse_market_book(payload: object, *, event_name: str) -> MarketSnapshot:
    """Parse exactly one MarketBook; never derive market volume from runners."""
    if not isinstance(payload, list) or len(payload) != 1:
        raise BetfairError("Betfair returned an unexpected number of market books.")
    book = payload[0]
    if not isinstance(book, dict):
        raise BetfairError("Betfair market-book response is malformed.")
    status = book.get("status")
    if not isinstance(status, str) or not status.strip():
        raise BetfairError("Betfair market status is missing.")
    # MarketBook.totalMatched is the only accepted volume source.
    total_matched = _number(book.get("totalMatched"))
    return MarketSnapshot(
        event_name=event_name,
        market_status=status,
        total_matched=total_matched,
        runners=(),
        currency="INR",
        observed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


class BetfairMarketSource:
    """Read-only listMarketBook client using an already-issued session token."""

    def __init__(self, app_key: str, session_token: str, market_id: str,
                 event_name: str, timeout: int = 20, opener=None):
        missing = [
            name for name, value in (
                ("BETFAIR_APP_KEY", app_key),
                ("BETFAIR_SESSION_TOKEN", session_token),
                ("BETFAIR_MARKET_ID", market_id),
                ("BETFAIR_EVENT_NAME", event_name),
            ) if not value
        ]
        if missing:
            raise BetfairError("Missing required configuration: " + ", ".join(missing))
        self.app_key = app_key
        self.session_token = session_token
        self.market_id = market_id
        self.event_name = event_name
        self.timeout = timeout
        self.opener = opener or urllib.request.urlopen

    @classmethod
    def from_environment(cls):
        return cls(
            app_key=os.environ.get("BETFAIR_APP_KEY", ""),
            session_token=os.environ.get("BETFAIR_SESSION_TOKEN", ""),
            market_id=os.environ.get("BETFAIR_MARKET_ID", ""),
            event_name=os.environ.get("BETFAIR_EVENT_NAME", ""),
        )

    async def snapshot(self, team_a: str = "", team_b: str = "") -> MarketSnapshot:
        """Fetch one snapshot without blocking the event loop."""
        return await asyncio.to_thread(self._snapshot_sync)

    def _snapshot_sync(self) -> MarketSnapshot:
        request_body = [{
            "jsonrpc": "2.0",
            "method": "SportsAPING/v1.0/listMarketBook",
            "params": {"marketIds": [self.market_id]},
            "id": 1,
        }]
        request = urllib.request.Request(
            API_URL,
            data=json.dumps(request_body).encode("utf-8"),
            headers={
                "X-Application": self.app_key,
                "X-Authentication": self.session_token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with self.opener(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Never expose request headers, URL details or credentials.
            raise BetfairError(f"Betfair API HTTP error ({exc.code}).") from None
        except Exception as exc:
            raise BetfairError(
                f"Betfair API request failed ({type(exc).__name__})."
            ) from None

        if not isinstance(result, list) or len(result) != 1:
            raise BetfairError("Betfair returned an invalid JSON-RPC envelope.")
        envelope = result[0]
        if not isinstance(envelope, dict):
            raise BetfairError("Betfair returned a malformed JSON-RPC envelope.")
        if envelope.get("error"):
            error = envelope["error"]
            code = error.get("code", "unknown") if isinstance(error, dict) else "unknown"
            raise BetfairError(f"Betfair rejected listMarketBook (code {code}).")
        if "result" not in envelope:
            raise BetfairError("Betfair response did not contain a market-book result.")
        return parse_market_book(envelope["result"], event_name=self.event_name)
