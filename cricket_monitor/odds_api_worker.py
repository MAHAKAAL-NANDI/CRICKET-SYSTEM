"""Odds-API.net read-only cricket exchange volume worker.

Uses cumulative per-runner traded_volume as the team matched figures.
BACK/LAY ladders are displayed only as prices and available sizes.
"""
from __future__ import annotations

import html
import json
import logging
import math
import os
import random
import re
import sqlite3
import threading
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
MAX_CONSECUTIVE_CYCLE_FAILURES = 5
MAX_CYCLE_STALL_SECONDS = 360
WATCHDOG_CHECK_SECONDS = 30
MAX_SNAPSHOT_AGE = 180
EVENT_PAGE_LIMIT = 200
EVENT_MAX_PAGES = 5
TERMINAL_MARKET_STATUSES = {"CLOSED", "SETTLED", "RESULTED", "FINISHED", "COMPLETED"}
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
        "User-Agent": "Cricket-Market-Monitor/2.1"
    }, method="GET")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
                return response.status, payload, dict(response.headers)
        except urllib.error.HTTPError as exc:
            retryable = exc.code == 429 or 500 <= exc.code <= 599
            if not retryable or attempt == 3:
                raise RuntimeError(f"Odds API returned HTTP {exc.code}.") from None
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            try:
                delay = max(0.5, float(retry_after)) if retry_after is not None else min(60.0, 2.0 ** attempt)
            except (TypeError, ValueError):
                delay = min(60.0, 2.0 ** attempt)
            time.sleep(delay + random.uniform(0.0, 0.35))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise RuntimeError("Odds API request failed after retries.") from None
            time.sleep(min(30.0, 2.0 ** attempt) + random.uniform(0.0, 0.35))
    raise RuntimeError("Odds API request failed after retries.")


def _event_start_epoch(event):
    raw = event.get("start_time") or event.get("start_at") or event.get("commence_time")
    if isinstance(raw, (int, float)):
        return float(raw) / (1000 if float(raw) > 10_000_000_000 else 1)
    if raw:
        try:
            return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError, OverflowError):
            return None
    return None


def get_event(selection):
    now = time.time()
    params = {
        "sport": "cricket", "start_from": int(now - 86400),
        "start_to": int(now + 3 * 86400), "limit": EVENT_PAGE_LIMIT
    }
    found, cursor, seen_cursors = [], None, set()
    for _ in range(EVENT_MAX_PAGES):
        page_params = dict(params)
        if cursor:
            page_params["cursor"] = cursor
        status, body, _ = request_json("/events", page_params)
        if status != 200 or not isinstance(body, dict) or not isinstance(body.get("items"), list):
            raise RuntimeError("Odds API event discovery returned an invalid response.")
        for event in body["items"]:
            teams = {canonical(event.get("home_team")), canonical(event.get("away_team"))}
            if teams == {canonical(selection["team_a"]), canonical(selection["team_b"])}:
                event_id = event.get("event_id") or event.get("id")
                if event_id:
                    found.append((str(event_id), event))
        next_cursor = body.get("next_cursor")
        if not next_cursor or str(next_cursor) in seen_cursors:
            break
        seen_cursors.add(str(next_cursor))
        cursor = str(next_cursor)
    if not found:
        return None, None
    def rank(pair):
        event = pair[1]
        live = bool(event.get("in_play") or str(event.get("status") or "").upper() in {"LIVE", "IN_PLAY", "IN-PLAY"})
        start = _event_start_epoch(event)
        return (0 if live else 1, abs((start if start is not None else now) - now))
    found.sort(key=rank)
    if len(found) > 1 and rank(found[0]) == rank(found[1]):
        raise RuntimeError("Multiple equally plausible exact fixture events found; refusing an ambiguous selection.")
    return found[0]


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
        and (market.get("market_id") or market.get("exchange_market_id"))
    ]
    if len(candidates) != 1:
        return {}
    market = candidates[0]
    metadata = {
        "competition_name": market.get("competition_name") or "",
        "market_id": str(market.get("market_id") or market.get("exchange_market_id") or ""),
        "runner_names": sorted(filter(None, (canonical(x.get("name") or x.get("selection_name") or x.get("runner_name") or x.get("runnerName")) for x in market.get("runners") or []))),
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
    """Show only the best available price, matching the compact Telegram layout."""
    if not levels:
        return "No offer"
    return f"{levels[0][0]:.2f}"

def snapshot_for(selection, event_id):
    status, body, _ = request_json(
        f"/events/{urllib.parse.quote(event_id, safe='')}/exchange/orderbook/snapshot",
        {"exchanges": "betfair", "depth": 3, "refresh": "true"}
    )
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError("Odds API exchange snapshot returned an invalid response.")
    metadata = get_market_metadata(event_id)
    raw_books = body.get("items") or []
    expected = {canonical(selection["team_a"]), canonical(selection["team_b"])}
    candidate_books = [
        book for book in raw_books
        if str(book.get("exchange") or "").casefold() == "betfair"
        and str(book.get("market_key") or "").casefold() == "moneyline"
        and norm(book.get("market_name")) == "match odds"
        and str(book.get("period") or "full time").casefold() in {
            "full time", "full_time", "full-time", "full match", "full_match", "match"
        }
        and len(book.get("selections") or []) == 2
    ]
    books = []
    non_gbp = []
    for candidate in candidate_books:
        names = [canonical(x.get("selection_name")) for x in candidate.get("selections") or []]
        if len(set(names)) == 2 and set(names) == expected:
            if metadata.get("runner_names") and set(metadata["runner_names"]) != expected:
                continue
            currency = str(candidate.get("currency") or "").upper()
            if currency != "GBP":
                non_gbp.append({
                    "exchange_market_id": candidate.get("exchange_market_id") or candidate.get("market_id"),
                    "currency": currency or "MISSING",
                })
                continue
            books.append(candidate)
    if len(books) != 1:
        if not books:
            descriptors = [{
                "exchange": x.get("exchange"),
                "market_key": x.get("market_key"),
                "market_name": x.get("market_name"),
                "period": x.get("period"),
                "exchange_market_id": x.get("exchange_market_id") or x.get("market_id"),
                "currency": x.get("currency") or "MISSING",
                "status": x.get("status"),
                "runner_names": [y.get("selection_name") for y in x.get("selections") or []],
            } for x in candidate_books[:12]]
            LOG.warning(
                "No exact GBP Betfair Match Odds snapshot for selected runner pair %s; "
                "non_gbp_candidates=%s; metadata runners=%s; candidates=%s",
                sorted(expected), non_gbp, metadata.get("runner_names") or "not supplied", descriptors
            )
            return None
        descriptors = [{
            "id": x.get("id"),
            "exchange_market_id": x.get("exchange_market_id") or x.get("market_id"),
            "market_name": x.get("market_name"),
            "bet_type": x.get("bet_type"),
            "period": x.get("period"),
            "status": x.get("status"),
            "total_matched": x.get("total_matched"),
            "runner_names": [y.get("selection_name") for y in x.get("selections") or []],
        } for x in books]
        LOG.error("Ambiguous exact Betfair full-match snapshots for %s: %s", sorted(expected), descriptors)
        raise RuntimeError("Multiple exact Betfair full-match snapshots found for the selected runner pair; refusing to choose.")
    book = books[0]
    market_id = str(book.get("exchange_market_id") or book.get("market_id") or "")
    market_status = str(book.get("status") or "UNKNOWN").upper()
    if market_status in {"SUSPENDED", "INACTIVE"}:
        return {"suspended": True, "status": market_status}
    if market_status in TERMINAL_MARKET_STATUSES:
        return {"closed": True, "status": market_status}
    if market_status != "OPEN":
        raise RuntimeError(f"Unrecognised market status {market_status}; refusing to close or publish it.")
    observed = book.get("observed_at") or body.get("as_of_ts_ms")
    if observed is None:
        raise RuntimeError("Odds API snapshot has no source timestamp; refusing to publish unverified freshness.")
    try:
        if isinstance(observed, (int, float)):
            observed_seconds = float(observed) / (1000 if float(observed) > 10_000_000_000 else 1)
        else:
            observed_text = str(observed).replace("Z", "+00:00")
            observed_seconds = datetime.fromisoformat(observed_text).timestamp()
        age = time.time() - observed_seconds
        ttl = body.get("ttl_seconds") or book.get("ttl_seconds")
        freshness_limit = min(MAX_SNAPSHOT_AGE, float(ttl)) if ttl is not None else MAX_SNAPSHOT_AGE
        if age < -30 or age > freshness_limit:
            raise RuntimeError("Odds API snapshot is stale or timestamp is in the future; refusing to publish stale volumes.")
    except (TypeError, ValueError, OverflowError):
        raise RuntimeError("Odds API snapshot timestamp or TTL is invalid.") from None
    selections = book.get("selections") or []
    by_name = {canonical(x.get("selection_name")): x for x in selections}
    expected = {canonical(selection["team_a"]), canonical(selection["team_b"])}
    if len(selections) != 2 or len(by_name) != 2 or set(by_name) != expected:
        raise RuntimeError("Odds API runner names do not exactly and uniquely match the selected fixture.")
    if metadata.get("runner_names") and set(metadata["runner_names"]) != expected:
        raise RuntimeError("Verified market metadata runners do not match the selected fixture.")
    def volume(row):
        value = row.get("traded_volume")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)) or value < 0:
            raise RuntimeError("Odds API did not supply a finite, non-negative per-runner traded_volume.")
        return float(value)
    arow, brow = by_name[canonical(selection["team_a"])], by_name[canonical(selection["team_b"])]
    va, vb = volume(arow), volume(brow)
    total = book.get("total_matched")
    if (not isinstance(total, (int, float)) or isinstance(total, bool)
            or not math.isfinite(float(total)) or float(total) < 0
            or abs((va + vb) - float(total)) >= 0.02):
        raise RuntimeError("Runner traded volumes do not reconcile to a finite market total_matched.")
    return {
        "event_id": event_id, "market_id": market_id,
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
        f"Tournament: {html.escape(str(snap['tournament'] or 'Not provided'))}\n"
        f"TOTAL VOLUME  = £{snap['total']:,.2f}\n\n"
        f"{html.escape(str(a))}\n"
        f"  BACK: {fmt_levels(snap['a_back'])}  LAY: {fmt_levels(snap['a_lay'])}\n"
        f"  🔴 Matched: £{snap['team_a']:,.2f}  (change: +£{da:,.2f})\n\n"
        f"{html.escape(str(b))}\n"
        f"  BACK: {fmt_levels(snap['b_back'])}  LAY: {fmt_levels(snap['b_lay'])}\n"
        f"  🔴 Matched: £{snap['team_b']:,.2f}  (change: +£{db:,.2f})\n"
        f"Last update: {stamp}\n"
    )

def run_cycle(db, telegram, selections):
    now = time.time()
    for selection in selections:
        fixture = " v ".join(sorted((canonical(selection["team_a"]), canonical(selection["team_b"]))))
        event_id, event = get_event(selection)
        if not event_id:
            LOG.error("Selected fixture not yet in Odds API event catalogue after paginated discovery: %s", fixture)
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
        if snap.get("suspended"):
            LOG.warning("Selected Match Odds market is temporarily %s; retaining monitoring state: %s", snap["status"], fixture)
            continue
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

def _cycle_stall_watchdog(last_cycle_completed):
    """Terminate a wedged worker; Railway's ALWAYS policy then starts a clean process."""
    while True:
        time.sleep(WATCHDOG_CHECK_SECONDS)
        age = time.monotonic() - last_cycle_completed[0]
        if age > MAX_CYCLE_STALL_SECONDS:
            LOG.critical(
                "WATCHDOG_STALL: no polling cycle completed for %.0fs (limit=%ss); exiting for Railway restart.",
                age, MAX_CYCLE_STALL_SECONDS
            )
            os._exit(1)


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
    consecutive_failures = 0
    last_cycle_completed = [time.monotonic()]
    threading.Thread(
        target=_cycle_stall_watchdog,
        args=(last_cycle_completed,),
        name="cycle-stall-watchdog",
        daemon=True,
    ).start()
    while True:
        try:
            run_cycle(db, telegram, selections)
        except Exception as exc:
            consecutive_failures += 1
            LOG.exception(
                "Polling cycle failed safely (%d/%d consecutive failures): %s: %s",
                consecutive_failures, MAX_CONSECUTIVE_CYCLE_FAILURES,
                type(exc).__name__, str(exc)[:240]
            )
            if consecutive_failures >= MAX_CONSECUTIVE_CYCLE_FAILURES:
                LOG.critical(
                    "WATCHDOG_RESTART: %d consecutive polling failures; exiting so Railway ALWAYS restart policy can recover the worker.",
                    consecutive_failures
                )
                raise
        else:
            if consecutive_failures:
                LOG.info("WATCHDOG_RECOVERED: polling cycle succeeded after %d consecutive failures.", consecutive_failures)
            consecutive_failures = 0
        # Mark completion only after the cycle returns or fails; a blocked cycle
        # is detected independently by the watchdog thread above.
        last_cycle_completed[0] = time.monotonic()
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
