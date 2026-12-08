"""Odds-API.net read-only cricket exchange volume worker.

Uses cumulative per-runner traded_volume as the team matched figures.
BACK/LAY ladders are displayed only as prices and available sizes.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://api.odds-api.net/v1"
DB_PATH = Path(os.getenv("STATE_DB", "/data/cricket-monitor.sqlite3"))
POLL_SECONDS = 60
REPORT_SECONDS = 300
MAX_SNAPSHOT_AGE = 180
MARKET_METADATA_CACHE = {}
LOG = logging.getLogger("odds-api-cricket-worker")

ALIASES = {
    "sharjah warriorz": "sharjah warriors",
    "sharjah warriors": "sharjah warriors",
}

def norm(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()

def canonical(value):
    value = norm(value)
    return ALIASES.get(value, value)

def load_selections():
    path = Path(os.getenv("SELECTION_FILE", "config/selected_matches.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    matches = data.get("matches")
    if not isinstance(matches, list) or not matches or len(matches) > 2:
        raise RuntimeError("Selection must contain one or two operator-selected matches.")
    out, seen = [], set()
    for item in matches:
        a, b = str(item.get("team_a", "")).strip(), str(item.get("team_b", "")).strip()
        if not a or not b or canonical(a) == canonical(b):
            raise RuntimeError("Every selection requires two distinct teams.")
        key = tuple(sorted((canonical(a), canonical(b))))
        if key in seen:
            raise RuntimeError("Duplicate selected fixture.")
        seen.add(key)
        out.append({"team_a": a, "team_b": b})
    return out

def request_json(path, params=None):
    key = os.getenv("ODDS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("ODDS_API_KEY is missing.")
    query = urllib.parse.urlencode(params or {})
    url = BASE + path + (("?" + query) if query else "")
    req = urllib.request.Request(url, headers={
        "X-API-Key": key, "Accept": "application/json",
        "User-Agent": "Cricket-Market-Monitor/2.0"
    }, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return response.status, payload, dict(response.headers)
    except urllib.error.HTTPError as exc:
        # Do not expose response bodies or request URLs, which may contain sensitive data.
        raise RuntimeError(f"Odds API returned HTTP {exc.code}.") from None

def get_event(selection):
    now = int(time.time())
    status, body, _ = request_json("/events", {
        "sport": "cricket", "start_from": now - 86400,
        "start_to": now + 3 * 86400, "limit": 200
    })
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError("Odds API event discovery returned an invalid response.")
    found = []
    for event in body.get("items") or []:
        teams = {canonical(event.get("home_team")), canonical(event.get("away_team"))}
        if teams == {canonical(selection["team_a"]), canonical(selection["team_b"])}:
            event_id = event.get("event_id") or event.get("id")
            if event_id:
                found.append((str(event_id), event))
    if len(found) > 1:
        # Prefer the closest start time, but never silently choose if timestamps tie.
        found.sort(key=lambda pair: str(pair[1].get("start_time") or ""))
        first_time = found[0][1].get("start_time")
        tied = [x for x in found if x[1].get("start_time") == first_time]
        if len(tied) != 1:
            raise RuntimeError("Multiple exact fixture events found; refusing an ambiguous selection.")
        return found[0]
    return found[0] if found else (None, None)

def get_market_metadata(event_id):
    if event_id in MARKET_METADATA_CACHE:
        return MARKET_METADATA_CACHE[event_id]
    status, body, _ = request_json(
        f"/events/{urllib.parse.quote(event_id, safe='')}/exchange/markets",
        {"exchange": "betfair", "market_types": "MATCH_ODDS", "refresh": "true"}
    )
    if status != 200 or not isinstance(body, dict):
        return {}
    candidates = [
        market for market in (body.get("markets") or [])
        if str(market.get("market_key") or "").casefold() == "moneyline"
        and len(market.get("runners") or []) == 2
    ]
    if len(candidates) != 1:
        return {}
    market = candidates[0]
    metadata = {
        "competition_name": market.get("competition_name") or "",
        "market_id": market.get("market_id") or "",
    }
    MARKET_METADATA_CACHE[event_id] = metadata
    return metadata

def parse_levels(raw):
    result = []
    if not isinstance(raw, list):
        return result
    for item in raw[:3]:
        price = size = None
        if isinstance(item, dict):
            price = item.get("price") or item.get("odds")
            size = item.get("size") or item.get("amount") or item.get("available")
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            price, size = item[0], item[1]
        if isinstance(price, (int, float)) and isinstance(size, (int, float)) and price > 0 and size >= 0:
            result.append((float(price), float(size)))
    return result

def fmt_levels(levels):
    if not levels:
        return "No offer"
    return " | ".join(f"{p:.2f} (£{s:,.2f})" for p, s in levels)

def snapshot_for(selection, event_id):
    status, body, _ = request_json(
        f"/events/{urllib.parse.quote(event_id, safe='')}/exchange/orderbook/snapshot",
        {"exchanges": "betfair", "depth": 3, "refresh": "true"}
    )
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError("Odds API exchange snapshot returned an invalid response.")
    books = [
        book for book in (body.get("items") or [])
        if str(book.get("market_key") or "").casefold() == "moneyline"
        and len(book.get("selections") or []) == 2
    ]
    if len(books) != 1:
        if not books:
            return None
        raise RuntimeError("Multiple two-runner Match Odds markets found; refusing to choose.")
    book = books[0]
    if str(book.get("currency") or "").upper() != "GBP":
        raise RuntimeError("Selected exchange market is not denominated in GBP.")
    if str(book.get("status") or "").upper() != "OPEN":
        return {"closed": True, "status": str(book.get("status") or "UNKNOWN")}
    observed = book.get("observed_at") or body.get("as_of_ts_ms")
    if observed is not None:
        try:
            if isinstance(observed, (int, float)):
                observed_seconds = float(observed) / (1000 if float(observed) > 10_000_000_000 else 1)
            else:
                observed_text = str(observed).replace("Z", "+00:00")
                observed_seconds = datetime.fromisoformat(observed_text).timestamp()
            if abs(time.time() - observed_seconds) > MAX_SNAPSHOT_AGE:
                raise RuntimeError("Odds API snapshot is stale; refusing to publish stale volumes.")
        except (TypeError, ValueError, OverflowError):
            raise RuntimeError("Odds API snapshot timestamp is invalid.") from None
    selections = book.get("selections") or []
    by_name = {canonical(x.get("selection_name")): x for x in selections}
    if set(by_name) != {canonical(selection["team_a"]), canonical(selection["team_b"])}:
        raise RuntimeError("Odds API runner names do not exactly match the selected fixture.")
    def volume(row):
        value = row.get("traded_volume")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
            raise RuntimeError("Odds API did not supply a valid per-runner traded_volume.")
        return float(value)
    arow, brow = by_name[canonical(selection["team_a"])], by_name[canonical(selection["team_b"])]
    va, vb = volume(arow), volume(brow)
    total = book.get("total_matched")
    if not isinstance(total, (int, float)) or abs((va + vb) - float(total)) >= 0.02:
        raise RuntimeError("Runner traded volumes do not reconcile to market total_matched.")
    return {
        "event_id": event_id, "market_id": book.get("market_id") or book.get("market_name") or "moneyline",
        "tournament": book.get("competition_name") or book.get("competition") or "",
        "team_a": va, "team_b": vb, "total": va + vb,
        "status": str(book.get("status") or "UNKNOWN"),
        "a_back": parse_levels(arow.get("available_to_back")),
        "a_lay": parse_levels(arow.get("available_to_lay")),
        "b_back": parse_levels(brow.get("available_to_back")),
        "b_lay": parse_levels(brow.get("available_to_lay")),
        "in_play": bool(book.get("in_play")),
    }

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("""CREATE TABLE IF NOT EXISTS odds_api_match_state (
        fixture TEXT PRIMARY KEY, message_id INTEGER, last_a REAL, last_b REAL,
        last_report REAL, closed INTEGER NOT NULL DEFAULT 0
    )""")
    db.commit()
    return db

class Telegram:
    def __init__(self):
        self.dry_run = os.getenv("ODDS_API_DRY_RUN") == "1"
        if self.dry_run:
            self.token = ""
            self.chat_id = "dry-run"
            return
        self.token = os.environ["CRICKET_TELEGRAM_BOT_TOKEN"]
        self.chat_id = os.getenv("CRICKET_TELEGRAM_CHAT_ID", "1834313082")
    def call(self, method, payload):
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=20) as response:
            result = json.loads(response.read())
        if not result.get("ok"):
            raise RuntimeError(f"Telegram {method} returned an unsuccessful response.")
        return result["result"]
    def send(self, message):
        if self.dry_run:
            LOG.info("DRY_RUN_TELEGRAM_NEW_MESSAGE\\n%s", message)
            return 1
        return int(self.call("sendMessage", {
            "chat_id": self.chat_id, "text": message, "parse_mode": "HTML",
            "disable_web_page_preview": True})["message_id"])
    def edit(self, message_id, message):
        if self.dry_run:
            LOG.info("DRY_RUN_TELEGRAM_EDIT_MESSAGE\\n%s", message)
            return
        self.call("editMessageText", {
            "chat_id": self.chat_id, "message_id": message_id,
            "text": message, "parse_mode": "HTML", "disable_web_page_preview": True})

def format_report(selection, snap, prior):
    da = 0.0 if prior is None else max(0.0, snap["team_a"] - prior[0])
    db = 0.0 if prior is None else max(0.0, snap["team_b"] - prior[1])
    stamp = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %I:%M:%S %p IST")
    a, b = selection["team_a"], selection["team_b"]
    return (
        f"Tournament: {snap['tournament'] or 'Not provided'}\n"
        f"TOTAL MARKET VOLUME (A + B): £{snap['total']:,.2f}\n\n"
        f"{a}\n"
        f"  <b>BACK:</b> {fmt_levels(snap['a_back'])}\n"
        f"  <b>LAY:</b> {fmt_levels(snap['a_lay'])}\n"
        f"  <b>🔴 Matched: £{snap['team_a']:,.2f}  (change: +£{da:,.2f})</b>\n\n"
        f"{b}\n"
        f"  <b>BACK:</b> {fmt_levels(snap['b_back'])}\n"
        f"  <b>LAY:</b> {fmt_levels(snap['b_lay'])}\n"
        f"  <b>🔴 Matched: £{snap['team_b']:,.2f}  (change: +£{db:,.2f})</b>\n"
        f"Last update: {stamp}\n"
    )

def run_cycle(db, telegram, selections):
    now = time.time()
    for selection in selections:
        fixture = " v ".join(sorted((canonical(selection["team_a"]), canonical(selection["team_b"]))))
        event_id, event = get_event(selection)
        if not event_id:
            LOG.info("Selected fixture not yet in Odds API event catalogue: %s", fixture)
            continue
        market_meta = get_market_metadata(event_id)
        snap = snapshot_for(selection, event_id)
        if snap is not None:
            snap["tournament"] = (snap.get("tournament") or market_meta.get("competition_name")
                                  or event.get("competition_name") or event.get("competition")
                                  or event.get("league") or event.get("tournament") or "")
            snap["market_id"] = snap.get("market_id") or market_meta.get("market_id")
        if snap is None:
            LOG.info("No unique two-runner Match Odds snapshot yet: %s", fixture)
            continue
        row = db.execute(
            "SELECT message_id,last_a,last_b,last_report,closed FROM odds_api_match_state WHERE fixture=?",
            (fixture,)).fetchone()
        message_id, last_a, last_b, last_report, closed = row or (None, None, None, None, 0)
        if closed:
            continue
        LOG.info("Fresh exchange snapshot sampled for %s; Telegram cadence remains %ss.", fixture, REPORT_SECONDS)
        if snap.get("closed"):
            if message_id is not None:
                closing = (f"Tournament: {event.get('competition_name') or 'Not provided'}\n"
                           f"{selection['team_a']} v {selection['team_b']}\n"
                           f"Market status: {snap['status']}\n"
                           f"Last update: {datetime.now(timezone.utc).astimezone(ZoneInfo('Asia/Kolkata')).strftime('%d %b %Y, %I:%M:%S %p IST')}")
                telegram.edit(int(message_id), closing)
            db.execute("INSERT OR REPLACE INTO odds_api_match_state VALUES (?,?,?,?,?,1)",
                       (fixture, message_id, last_a, last_b, now))
            db.commit()
            continue
        due = message_id is None or last_report is None or now - float(last_report) >= REPORT_SECONDS
        if due:
            prior = None if last_a is None or last_b is None else (float(last_a), float(last_b))
            message = format_report(selection, snap, prior)
            if message_id is None:
                message_id = telegram.send(message)
            else:
                telegram.edit(int(message_id), message)
            db.execute("INSERT OR REPLACE INTO odds_api_match_state VALUES (?,?,?,?,?,0)",
                       (fixture, int(message_id), snap["team_a"], snap["team_b"], now))
            db.commit()
            LOG.info("Telegram report updated for %s; cumulative per-runner volume reconciled.", fixture)

def main():
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    selections = load_selections()
    required = ("ODDS_API_KEY",) if os.getenv("ODDS_API_DRY_RUN") == "1" else ("ODDS_API_KEY", "CRICKET_TELEGRAM_BOT_TOKEN")
    for name in required:
        if not os.getenv(name):
            raise RuntimeError(f"Missing required environment variable: {name}")
    db, telegram = init_db(), Telegram()
    # Use a monotonic deadline so request latency does not get added to every
    # one-minute sample interval. Reports remain gated by REPORT_SECONDS.
    next_poll = time.monotonic()
    while True:
        try:
            run_cycle(db, telegram, selections)
        except Exception as exc:
            LOG.error("Polling cycle failed safely: %s: %s", type(exc).__name__, str(exc)[:240])
        next_poll += POLL_SECONDS
        delay = next_poll - time.monotonic()
        if delay <= 0:
            # Do not burst requests after a slow cycle; resume on the next
            # one-minute boundary instead.
            next_poll = time.monotonic() + POLL_SECONDS
            delay = POLL_SECONDS
        time.sleep(delay)

if __name__ == "__main__":
    main()
