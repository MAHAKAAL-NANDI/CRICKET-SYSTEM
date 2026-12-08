"""Read-only Odds-API.net Betfair pre-match cricket order-book probe.

Uses the documented Betfair pre-match event catalogue and multiplexed order-book
WebSocket. It never places bets, changes orders, or sends Telegram messages.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.odds-api.net/v1"
WS_BASE = "wss://api.odds-api.net/v1/exchange/orderbooks/ws"
API_KEY = os.getenv("ODDS_API_KEY", "").strip()
HTTP_TIMEOUT = 20
WS_READ_SECONDS = 15
MAX_EVENTS = 50


class ProbeError(RuntimeError):
    pass


def get(path: str, params: dict[str, object] | None = None) -> tuple[int, dict, dict]:
    query = urllib.parse.urlencode(params or {})
    url = f"{BASE}{path}" + (f"?{query}" if query else "")
    request = urllib.request.Request(
        url,
        headers={"X-API-Key": API_KEY, "Accept": "application/json",
                 "User-Agent": "Cricket-Odds-API-ReadOnly-Probe/3.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            raw = response.read().decode("utf-8")
            payload = json.loads(raw) if raw else {}
            return response.status, payload if isinstance(payload, dict) else {}, dict(response.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"detail": raw[:240]}
        return exc.code, payload if isinstance(payload, dict) else {}, dict(exc.headers or {})
    except Exception as exc:
        raise ProbeError(type(exc).__name__) from None


def safe_error(status: int, payload: dict, headers: dict) -> dict:
    detail = payload.get("detail") or payload.get("message") or payload.get("code")
    return {
        "http_status": status,
        "code": payload.get("code"),
        "detail": str(detail)[:220] if detail is not None else None,
        "request_id": headers.get("X-Request-ID") or payload.get("request_id"),
    }


def selection_volume(selection: dict) -> tuple[float | None, str]:
    """Return explicit traded activity only; never use available ladder sizes."""
    for key in ("traded_volume", "total_matched", "matched"):
        value = selection.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value), key
    levels = selection.get("traded_volume_by_price")
    if isinstance(levels, list) and levels and all(
        isinstance(level, dict) and isinstance(level.get("size"), (int, float))
        for level in levels
    ):
        return sum(float(level["size"]) for level in levels), "sum_traded_volume_by_price"
    return None, "not_supplied"


def top_levels(value: object) -> list[dict]:
    if not isinstance(value, list):
        return []
    return [
        {"price": row.get("price"), "size": row.get("size")}
        for row in value[:3] if isinstance(row, dict)
    ]


def dicts_with_selections(value: object):
    """Find order-book objects regardless of the stream's image/delta envelope."""
    if isinstance(value, dict):
        if isinstance(value.get("selections"), list):
            yield value
        for child in value.values():
            yield from dicts_with_selections(child)
    elif isinstance(value, list):
        for child in value:
            yield from dicts_with_selections(child)


def summarize_book(book: dict, event: dict, message: dict) -> dict:
    runners = []
    for selection in book.get("selections") or []:
        if not isinstance(selection, dict):
            continue
        volume, volume_source = selection_volume(selection)
        traded_levels = selection.get("traded_volume_by_price")
        runners.append({
            "selection_name": selection.get("selection_name"),
            "selection_key": selection.get("selection_key"),
            "matched_or_traded_volume": volume,
            "volume_field": volume_source,
            "traded_price_levels_count": len(traded_levels) if isinstance(traded_levels, list) else 0,
            "last_traded_price": selection.get("last_traded_price"),
            "back": top_levels(selection.get("available_to_back")),
            "lay": top_levels(selection.get("available_to_lay")),
        })

    return {
        "event": event.get("event_name") or event.get("name"),
        "competition": event.get("competition_name"),
        "event_id": event.get("event_id") or event.get("betfair_event_id"),
        "market_id_present": bool(event.get("match_odds_market_id")),
        "market_name": book.get("market_name") or "Match Odds (subscribed market)",
        "market_key": book.get("market_key"),
        "status": book.get("status"),
        "in_play": book.get("in_play"),
        "currency": book.get("currency"),
        "market_total_matched": book.get("total_matched"),
        "market_total_available": book.get("total_available"),
        "observed_at": book.get("observed_at") or message.get("observed_at"),
        "source_ts": book.get("source_ts") or message.get("source_ts"),
        "source_delayed": book.get("source_delayed", message.get("source_delayed")),
        "origin": message.get("origin"),
        "in_sync": book.get("in_sync", message.get("in_sync")),
        "sync": message.get("sync"),
        "selections": runners,
    }


def main() -> int:
    if not API_KEY:
        print("PROBE_RESULT=BLOCKED_MISSING_ODDS_API_KEY")
        return 2

    # Use the dedicated native Betfair pre-match catalogue. Each row carries the
    # opaque Match Odds market ID intended for the multiplexed WebSocket.
    status, payload, headers = get(
        "/exchange/betfair/events",
        {"sport": "cricket", "in_play": "false", "limit": 50},
    )
    if status != 200:
        print("BETFAIR_PREMATCH_DISCOVERY=" + json.dumps(safe_error(status, payload, headers)))
        result = "INVALID_API_KEY" if status == 401 else (
            "BETFAIR_PREMATCH_ACCESS_DENIED" if status == 403 else "BETFAIR_PREMATCH_DISCOVERY_FAILED"
        )
        print("PROBE_RESULT=" + result)
        return 1

    events = payload.get("items") or []
    print("DISCOVERY_SOURCE=betfair_native_prematch_catalogue")
    print("PREMATCH_CRICKET_EVENT_COUNT=" + str(len(events)))
    print("CATALOGUE_STALE=" + str(payload.get("stale")))
    print("CATALOGUE_SOURCE_AGE_SECONDS=" + str(payload.get("source_age_seconds")))
    eligible = [
        row for row in events
        if isinstance(row, dict) and row.get("match_odds_market_id")
    ][:MAX_EVENTS]
    print("PREMATCH_MATCH_ODDS_MARKETS_WITH_IDS=" + str(len(eligible)))
    print("PREMATCH_EVENT_SAMPLE=" + json.dumps([
        {
            "event": row.get("event_name"),
            "competition": row.get("competition_name"),
            "in_play": row.get("in_play"),
            "match_odds_market_id_present": bool(row.get("match_odds_market_id")),
            "runner_names": row.get("runners"),
        }
        for row in eligible
    ], ensure_ascii=True))

    if not eligible:
        print("PROBE_RESULT=NO_PREMATCH_CRICKET_MATCH_ODDS_MARKET_ID")
        return 1

    try:
        import websocket
    except ImportError:
        print("PROBE_RESULT=WEBSOCKET_CLIENT_DEPENDENCY_MISSING")
        return 1

    # The provider's documented multiplexed stream accepts up to five opaque
    # market IDs. The key is supplied only in the handshake URL and is never logged.
    ws_url = WS_BASE + "?" + urllib.parse.urlencode({"api_key": API_KEY})
    ws = None
    messages = []
    try:
        ws = websocket.create_connection(
            ws_url,
            timeout=8,
            enable_multithread=False,
            header=["User-Agent: Cricket-Odds-API-ReadOnly-Probe/3.0"],
        )
        command = {
            "op": "subscribe",
            "market_ids": [row["match_odds_market_id"] for row in eligible],
            "depth": 3,
        }
        ws.send(json.dumps(command))
        deadline = time.monotonic() + WS_READ_SECONDS
        while time.monotonic() < deadline and len(messages) < 20:
            ws.settimeout(max(1, deadline - time.monotonic()))
            try:
                raw = ws.recv()
            except websocket.WebSocketTimeoutException:
                break
            if not raw:
                continue
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                messages.append({"type": "non_json_frame"})
                continue
            if isinstance(message, dict):
                messages.append(message)
                # Stop early only after an order-book image has arrived.
                if any(True for _ in dicts_with_selections(message)):
                    break
    except Exception as exc:
        # Do not print exception text: some websocket libraries include URLs.
        print("WEBSOCKET_ERROR_TYPE=" + type(exc).__name__)
        print("PROBE_RESULT=BETFAIR_ORDERBOOK_WEBSOCKET_FAILED")
        return 1
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass

    print("WEBSOCKET_MESSAGES_RECEIVED=" + str(len(messages)))
    message_types = [m.get("type") for m in messages if isinstance(m, dict)]
    print("WEBSOCKET_MESSAGE_TYPES=" + json.dumps(message_types))

    samples = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        for book in dicts_with_selections(message):
            # The subscribed market IDs are all Match Odds markets. Do not
            # fabricate selection volume if the provider omits it.
            message_event_id = str(message.get("event_id") or book.get("event_id") or "")
            matching_events = [
                event for event in eligible
                if str(event.get("event_id") or event.get("betfair_event_id") or "") == message_event_id
            ]
            if matching_events:
                event = matching_events[0]
            elif len(eligible) == 1:
                event = eligible[0]
            else:
                # Never attribute an unidentified order book to the wrong match.
                continue
            samples.append(summarize_book(book, event, message))

    # Keep only one sample per event, preferring a live-origin image to a cache image.
    deduped = {}
    for sample in samples:
        key = str(sample.get("event_id") or sample.get("event"))
        previous = deduped.get(key)
        if previous is None or (previous.get("origin") != "live" and sample.get("origin") == "live"):
            deduped[key] = sample
    samples = list(deduped.values())
    print("MATCH_ODDS_SAMPLES=" + json.dumps(samples, ensure_ascii=True))

    valid = [
        sample for sample in samples
        if sample.get("in_play") is False
        and str(sample.get("status") or "").casefold() == "open"
        and sample.get("currency")
        and len(sample.get("selections") or []) >= 2
        and all(row.get("matched_or_traded_volume") is not None for row in sample["selections"])
    ]
    if valid:
        print("PROBE_RESULT=PASS_PREMATCH_CRICKET_MATCH_ODDS_WITH_RUNNER_VOLUME")
        print("NOTE=Runner volume comes only from explicit traded/matched fields or traded_volume_by_price. Available BACK/LAY size is liquidity, not matched volume.")
        return 0
    if samples:
        print("PROBE_RESULT=ORDERBOOK_RECEIVED_BUT_RUNNER_VOLUME_OR_PREMATCH_STATE_INCOMPLETE")
        return 1
    if any(t in {"subscribed", "heartbeat"} for t in message_types):
        print("PROBE_RESULT=WEBSOCKET_CONNECTED_BUT_NO_ORDERBOOK_IMAGE")
        return 1
    print("PROBE_RESULT=NO_MATCH_ODDS_ORDERBOOK_IMAGE_RECEIVED")
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ProbeError as exc:
        print("PROBE_RESULT=REQUEST_FAILED_" + str(exc))
        raise SystemExit(1)
