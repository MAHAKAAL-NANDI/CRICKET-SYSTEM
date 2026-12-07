"""Live Betfair Odds API probe: validate cricket Match Odds runner matched fields and WS entitlement."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.parse
import urllib.request

BASE = "https://betfair-odds.com/betfair/v1"
WS_URL = "wss://betfair-odds.com/betfair/v1/stream"
KEY = os.environ.get("BETFAIR_ODDS_API_KEY", "").strip()


def http_get(path: str, params: dict | None = None) -> dict:
    query = urllib.parse.urlencode(params or {})
    url = BASE + "/" + path + (("?" + query) if query else "")
    req = urllib.request.Request(
        url,
        headers={"x-portal-apikey": KEY, "Accept": "application/json",
                 "User-Agent": "CricketMarketMonitor/2.0"},
    )
    with urllib.request.urlopen(req, timeout=25) as response:
        data = json.loads(response.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected JSON shape from /{path}")
    return data


def norm(value: object) -> str:
    return " ".join(str(value or "").casefold().split())


def valid_match_odds(event: dict) -> list[dict]:
    rows = event.get("markets", [])
    if not isinstance(rows, list):
        return []
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        if isinstance(row, dict) and row.get("marketType") == "MATCH_ODDS":
            grouped.setdefault(str(row.get("marketId") or ""), []).append(row)
    results = []
    team1, team2 = norm(event.get("team1")), norm(event.get("team2"))
    for market_id, market_rows in grouped.items():
        if not market_id:
            continue
        by_runner: dict[str, dict] = {}
        for row in market_rows:
            runner = norm(row.get("runner"))
            if runner in {team1, team2}:
                by_runner[runner] = row
        if set(by_runner) != {team1, team2}:
            continue
        values = [by_runner[team1].get("matched"), by_runner[team2].get("matched")]
        if any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in values):
            continue
        results.append({
            "market_id": market_id,
            "team1": {"name": event.get("team1"), "matched_gbp": values[0]},
            "team2": {"name": event.get("team2"), "matched_gbp": values[1]},
            "market_total_check": round(float(values[0]) + float(values[1]), 2),
        })
    return results


def summarize_board(board: dict, source: str) -> list[dict]:
    live_map = board.get("liveMap", {})
    if not isinstance(live_map, dict):
        raise RuntimeError(f"{source} response missing liveMap object")
    candidates = []
    for event_id, event in live_map.items():
        if not isinstance(event, dict) or norm(event.get("sport")) != "cricket":
            continue
        matches = valid_match_odds(event)
        for match in matches:
            candidates.append({
                "source": source,
                "event_id": str(event_id),
                "teams": f"{event.get('team1')} v {event.get('team2')}",
                "tournament": event.get("tournament"),
                "market_id": match["market_id"],
                "team1": match["team1"],
                "team2": match["team2"],
            })
    return candidates


async def websocket_probe() -> tuple[bool, list[dict]]:
    try:
        import websockets
    except ImportError:
        raise RuntimeError("Python package websockets is not installed")
    candidates: list[dict] = []
    async with websockets.connect(WS_URL, open_timeout=15, close_timeout=5,
                                  ping_interval=20, ping_timeout=20,
                                  max_size=8 * 1024 * 1024) as ws:
        await ws.send(json.dumps({"action": "authenticate", "apiKey": KEY}))
        authenticated = False
        subscribed = False
        for _ in range(30):
            raw = await asyncio.wait_for(ws.recv(), timeout=15)
            msg = json.loads(raw)
            kind = msg.get("type")
            if kind == "authenticated":
                authenticated = True
                print("WS_AUTHENTICATED=" + json.dumps({
                    "tier": msg.get("tier"),
                    "ws_addon": msg.get("ws_addon"),
                    "capabilities": msg.get("capabilities"),
                }))
                if msg.get("ws_addon") is not True or "ws_live" not in (msg.get("capabilities") or []):
                    raise RuntimeError("WebSocket authenticated but live WS entitlement is not active")
                await ws.send(json.dumps({
                    "action": "subscribe", "feeds": ["live"],
                    "sports": ["cricket"], "mode": "full",
                }))
            elif kind == "subscribed":
                subscribed = True
                print("WS_SUBSCRIBED=" + json.dumps({
                    "feed": msg.get("feed"), "sports": msg.get("sports"),
                    "mode": msg.get("mode"),
                }))
            elif kind == "snapshot":
                candidates.extend(summarize_board(msg, "websocket"))
                if candidates:
                    break
                # A small snapshot may be complete without seq/final.
                if "final" not in msg or msg.get("final") is True:
                    break
            elif kind == "ping":
                await ws.send(json.dumps({"action": "pong"}))
            elif kind == "error":
                raise RuntimeError("WebSocket provider error: " + json.dumps({
                    "code": msg.get("code"), "message": msg.get("message"),
                    "required_capability": msg.get("required_capability"),
                }))
        return authenticated and subscribed, candidates


async def main() -> int:
    if not KEY:
        print("PROBE_RESULT=BLOCKED_MISSING_SECRET")
        return 1
    account = http_get("me")
    capabilities = account.get("capabilities", [])
    safe_account = {
        "active": account.get("active"),
        "tier": account.get("tier"),
        "ws_active": account.get("ws_active"),
        "capabilities": capabilities,
        "limits": account.get("limits"),
    }
    print("BETFAIR_ACCOUNT=" + json.dumps(safe_account, ensure_ascii=True))
    if account.get("active") is not True:
        print("PROBE_RESULT=BLOCKED_ACCOUNT_INACTIVE")
        return 1

    rest_board = http_get("livemap", {"feed": "live", "sports": "cricket"})
    rest_candidates = summarize_board(rest_board, "rest")
    meta = rest_board.get("meta", {})
    print("REST_LIVE_BOARD=" + json.dumps({
        "age_ms": meta.get("age_ms") if isinstance(meta, dict) else None,
        "stale": meta.get("stale") if isinstance(meta, dict) else None,
        "cricket_match_odds_candidates": len(rest_candidates),
        "sample": rest_candidates[:10],
    }, ensure_ascii=True))

    ws_ok, ws_candidates = await websocket_probe()
    print("WS_CRICKET_MATCH_ODDS_CANDIDATES=" + json.dumps(ws_candidates[:10], ensure_ascii=True))
    candidates = ws_candidates or rest_candidates
    if not ws_ok:
        print("PROBE_RESULT=WEBSOCKET_SUBSCRIPTION_NOT_VERIFIED")
        return 1
    if not candidates:
        print("PROBE_RESULT=WS_ACTIVE_BUT_NO_LIVE_CRICKET_MATCH_ODDS_SAMPLE")
        print("NOTE=WebSocket entitlement and subscription passed, but no live cricket Match Odds runner sample was available. Do not activate production yet.")
        return 1

    print("PROBE_RESULT=PASS_LIVE_RUNNER_MATCHED_FIELDS")
    print("VERIFIED=Authenticated WebSocket subscription and live cricket Match Odds rows with separate numeric per-runner matched fields. Provider documentation defines matched as cumulative Betfair totalMatched in GBP.")
    print("NEXT=Resolve the operator-selected teams to the provider event/market IDs, then run the end-to-end Telegram and reconnect tests before enabling production.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except Exception as exc:
        # Never include request URLs, headers, or credentials in diagnostics.
        print(f"PROBE_RESULT=ERROR_{type(exc).__name__}")
        print("ERROR_DETAIL=" + str(exc)[:500].replace(KEY, "[REDACTED]"))
        raise SystemExit(1)
