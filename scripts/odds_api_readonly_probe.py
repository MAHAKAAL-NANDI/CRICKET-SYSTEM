"""Read-only Odds-API.net pre-match cricket exchange validation."""
from __future__ import annotations
import json, os, time, urllib.error, urllib.parse, urllib.request

BASE = "https://api.odds-api.net/v1"
API_KEY = os.getenv("ODDS_API_KEY", "").strip()
TEAMS = ("Dubai Capitals", "Sharjah Warriors")
TIMEOUT = 20

def get(path: str, params: dict | None = None):
    query = urllib.parse.urlencode(params or {})
    url = f"{BASE}{path}" + (f"?{query}" if query else "")
    req = urllib.request.Request(url, headers={
        "X-API-Key": API_KEY, "Accept": "application/json",
        "User-Agent": "Cricket-Odds-API-PreMatch-Validation/1.0"
    }, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            raw = r.read().decode("utf-8")
            return r.status, json.loads(raw) if raw else {}, dict(r.headers)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try: body = json.loads(raw)
        except json.JSONDecodeError: body = {"detail": raw[:250]}
        return e.code, body if isinstance(body, dict) else {}, dict(e.headers or {})
    except Exception as e:
        return 0, {"detail": type(e).__name__}, {}

def err(status, body, headers):
    return {"http_status": status, "code": body.get("code"),
            "detail": str(body.get("detail") or body.get("message") or "")[:220],
            "request_id": headers.get("X-Request-ID") or body.get("request_id")}

def volume(sel):
    for k in ("traded_volume", "total_matched", "matched"):
        v = sel.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v), k
    levels = sel.get("traded_volume_by_price")
    if isinstance(levels, list) and levels and all(
        isinstance(x, dict) and isinstance(x.get("size"), (int, float)) for x in levels
    ):
        return sum(float(x["size"]) for x in levels), "sum_traded_volume_by_price"
    return None, "not_supplied"

def main():
    if not API_KEY:
        print("PROBE_RESULT=BLOCKED_MISSING_ODDS_API_KEY"); return 2

    now = int(time.time())
    status, body, headers = get("/events", {
        "sport": "cricket", "start_from": now - 7200,
        "start_to": now + 86400, "limit": 100
    })
    if status != 200:
        print("EVENT_DISCOVERY_ERROR=" + json.dumps(err(status, body, headers)))
        print("PROBE_RESULT=PREMATCH_EVENT_DISCOVERY_FAILED"); return 1

    events = body.get("items") or []
    print("DISCOVERY_SOURCE=odds_api_scheduled_events")
    print("CRICKET_EVENTS_IN_WINDOW=" + str(len(events)))
    print("EVENT_CATALOGUE_STALE=" + str(body.get("stale")))
    print("EVENT_CATALOGUE_SOURCE_AGE_SECONDS=" + str(body.get("source_age_seconds")))

    def norm(s):
        return " ".join(str(s or "").casefold().replace(" v ", " ").replace(" vs ", " ").split())
    target = norm(" ".join(TEAMS))
    chosen = []
    for ev in events:
        home = ev.get("home_team") or ""
        away = ev.get("away_team") or ""
        teams = {norm(home), norm(away)}
        if norm(TEAMS[0]) in teams and norm(TEAMS[1]) in teams:
            chosen.append(ev)
    if not chosen:
        print("TARGET_FIXTURE_FOUND=False")
        print("UPCOMING_CRICKET_EVENT_SAMPLE=" + json.dumps(events[:10], ensure_ascii=True))
        print("PROBE_RESULT=TARGET_PREMATCH_FIXTURE_NOT_IN_EVENT_CATALOGUE")
        return 1

    print("TARGET_FIXTURE_FOUND=True")
    samples = []
    for ev in chosen[:3]:
        event_id = ev.get("event_id") or ev.get("id")
        if not event_id:
            continue
        st, catalogue, ch = get(f"/events/{urllib.parse.quote(str(event_id), safe='')}/exchange/markets",
                                {"exchange": "betfair", "market_types": "MATCH_ODDS", "refresh": "true"})
        if st != 200:
            print("EXCHANGE_MARKET_DISCOVERY_ERROR=" + json.dumps(err(st, catalogue, ch)))
            continue
        market_rows = catalogue.get("markets") or []
        print("BETFAIR_MARKET_CATALOGUE=" + json.dumps({"event_id": event_id, "count": len(market_rows), "markets": market_rows[:10]}, ensure_ascii=True))
        st, snap, sh = get(f"/events/{urllib.parse.quote(str(event_id), safe='')}/exchange/orderbook/snapshot",
                           {"exchanges": "betfair", "depth": 3})
        if st != 200:
            print("EXCHANGE_SNAPSHOT_ERROR=" + json.dumps({
                "event": (ev.get("home_team") or "") + " v " + (ev.get("away_team") or ""),
                **err(st, snap, sh)
            }))
            continue
        books = snap.get("items") or []
        # Only the two-runner Match Odds market; exclude Match Odds Including Tie.
        match_odds = [b for b in books
                      if str(b.get("market_key") or "").casefold() == "moneyline"
                      and len(b.get("selections") or []) == 2]
        for book in match_odds:
            runners = []
            for sel in book.get("selections") or []:
                v, src = volume(sel)
                runners.append({
                    "selection_name": sel.get("selection_name"),
                    "matched_or_traded_volume": v, "volume_field": src,
                    "last_traded_price": sel.get("last_traded_price"),
                    "back": (sel.get("available_to_back") or [])[:3],
                    "lay": (sel.get("available_to_lay") or [])[:3]
                })
            samples.append({
                "event": (ev.get("home_team") or "") + " v " + (ev.get("away_team") or ""),
                "start_time": ev.get("start_time"),
                "event_id": event_id,
                "market_name": book.get("market_name"),
                "market_key": book.get("market_key"),
                "status": book.get("status"), "in_play": book.get("in_play"),
                "currency": book.get("currency"),
                "total_matched": book.get("total_matched"),
                "observed_at": book.get("observed_at") or snap.get("as_of_ts_ms"),
                "selections": runners
            })

    print("PREMATCH_MATCH_ODDS_SAMPLES=" + json.dumps(samples, ensure_ascii=True))
    valid = [s for s in samples if s.get("market_key") == "moneyline"
        and s.get("in_play") is False
        and str(s.get("status") or "").casefold() == "open"
        and s.get("currency") == "GBP" and len(s.get("selections") or []) == 2
        and all(x.get("matched_or_traded_volume") is not None for x in s["selections"])
        and abs(sum(x["matched_or_traded_volume"] for x in s["selections"]) - float(s.get("total_matched") or 0)) < 0.02]
    if valid:
        print("PROBE_RESULT=PASS_PREMATCH_MATCH_ODDS_WITH_RUNNER_VOLUME")
        print("NOTE=Only explicit matched/traded fields count as volume; BACK/LAY ladder sizes are available liquidity, not matched volume.")
        return 0
    if samples:
        print("PROBE_RESULT=PREMATCH_MATCH_ODDS_FOUND_BUT_VOLUME_OR_STATE_INCOMPLETE")
        return 1
    print("PROBE_RESULT=TARGET_EVENT_FOUND_BUT_NO_BETFAIR_MATCH_ODDS_BOOK")
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
