"""Odds-API.net Betfair cricket matched-volume monitor.

Source of truth: per-runner traded_volume from the exact Betfair Match Odds market.
Sampling and Telegram edit cadence are deliberately independent.
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import math
import os
import random
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = os.getenv("ODDS_API_BASE_URL", "https://api.odds-api.net/v1").rstrip("/")
DB_PATH = Path(os.getenv("STATE_DB", "/data/cricket-monitor.sqlite3"))
SAMPLE_SECONDS = 1.0
REPORT_SECONDS = 300.0
DISCOVERY_SECONDS = 120.0
MAX_SOURCE_AGE_SECONDS = 180.0
EVENT_PAGE_LIMIT = 1000
EVENT_MAX_PAGES = 10
TERMINAL_STATUSES = {"CLOSED", "SETTLED", "RESULTED", "FINISHED", "COMPLETED"}
ACTIVE_STATUSES = {"OPEN", "ACTIVE", "IN_PLAY", "TRADING"}
SUSPENDED_STATUSES = {"SUSPENDED", "INACTIVE"}
IST = ZoneInfo("Asia/Kolkata")
LOG = logging.getLogger("odds-api-cricket-worker")

ALIASES = {
    "sharjah warriorz": "sharjah warriors",
    "sharjah warriors": "sharjah warriors",
    "mumbai indians emirates": "mi emirates",
    "mi emirates": "mi emirates",
}
DRAW_NAMES = {"draw", "the draw", "tie", "the tie"}


def norm(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def canonical(value: object) -> str:
    key = norm(value)
    return ALIASES.get(key, key)


def load_selections() -> list[dict[str, str]]:
    path = Path(os.getenv("SELECTION_FILE", "config/selected_matches.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    matches = data.get("matches")
    if not isinstance(matches, list) or len(matches) > 2:
        raise RuntimeError("Selection must be a list containing zero, one, or two operator-selected matches.")
    out, seen = [], set()
    for item in matches:
        a, b = str(item.get("team_a", "")).strip(), str(item.get("team_b", "")).strip()
        if not a or not b or canonical(a) == canonical(b):
            raise RuntimeError("Every selection requires two distinct team names.")
        key = tuple(sorted((canonical(a), canonical(b))))
        if key in seen:
            raise RuntimeError("Duplicate selected fixture.")
        seen.add(key)
        out.append({"team_a": a, "team_b": b})
    return out


def parse_timestamp(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        return number / 1000.0 if number > 10_000_000_000 else number
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def safe_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0:
        return None
    return number


def currency_prefix(code: str) -> str:
    return {"GBP": "£", "AUD": "A$", "USD": "$", "EUR": "€", "INR": "₹"}.get(code.upper(), code.upper() + " ")


def init_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("""
        CREATE TABLE IF NOT EXISTS odds_api_event_state (
            event_id TEXT PRIMARY KEY,
            fixture TEXT NOT NULL,
            message_id INTEGER,
            last_report REAL,
            last_a REAL,
            last_b REAL,
            currency TEXT,
            market_id TEXT,
            closed INTEGER NOT NULL DEFAULT 0
        )
    """)
    db.commit()
    return db


def request_json(path: str, params: dict[str, object] | None = None) -> dict:
    key = os.getenv("ODDS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("ODDS_API_KEY is missing.")
    query = urllib.parse.urlencode({
        k: str(v).lower() if isinstance(v, bool) else str(v)
        for k, v in (params or {}).items() if v is not None
    })
    url = BASE + path + (("?" + query) if query else "")
    request = urllib.request.Request(url, headers={
        "X-API-Key": key,
        "Accept": "application/json",
        "User-Agent": "CricketMarketMonitor/3.0",
    })
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=18) as response:
                payload = json.loads(response.read(16 * 1024 * 1024).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise RuntimeError("Odds-API returned a non-object JSON response.")
                return payload
        except urllib.error.HTTPError as exc:
            retryable = exc.code == 429 or 500 <= exc.code <= 599
            if not retryable or attempt == 3:
                body = exc.read(1000).decode("utf-8", errors="replace")
                raise RuntimeError(f"Odds-API HTTP {exc.code}: {body[:400]}") from None
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            try:
                delay = max(1.0, float(retry_after)) if retry_after else min(20.0, 2.0 ** attempt)
            except (TypeError, ValueError):
                delay = min(20.0, 2.0 ** attempt)
            time.sleep(delay + random.uniform(0.0, 0.25))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            if attempt == 3:
                raise RuntimeError(f"Odds-API request failed after retries: {type(exc).__name__}") from None
            time.sleep(min(15.0, 2.0 ** attempt) + random.uniform(0.0, 0.25))
    raise RuntimeError("Odds-API request failed after retries.")


def parse_levels(raw: object) -> list[tuple[float, float]]:
    levels: list[tuple[float, float]] = []
    if not isinstance(raw, list):
        return levels
    for item in raw[:3]:
        if isinstance(item, dict):
            price = item.get("price")
            size = item.get("size")
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            price, size = item[0], item[1]
        else:
            continue
        if (isinstance(price, (int, float)) and not isinstance(price, bool)
                and isinstance(size, (int, float)) and not isinstance(size, bool)
                and math.isfinite(float(price)) and math.isfinite(float(size))
                and price > 0 and size >= 0):
            levels.append((float(price), float(size)))
    return levels


def format_levels(levels: list[tuple[float, float]], prefix: str) -> str:
    if not levels:
        return "—"
    return " | ".join(f"{price:.2f} ({prefix}{size:,.2f})" for price, size in levels[:3])


def format_source_age(seconds: float) -> str:
    total = max(0, int(seconds))
    minutes, secs = divmod(total, 60)
    if minutes < 1:
        return f"{secs}s"
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m"


class Telegram:
    def __init__(self):
        self.dry_run = os.getenv("ODDS_API_DRY_RUN") == "1"
        if self.dry_run:
            self.token, self.chat_id = "", "dry-run"
        else:
            self.token = os.getenv("CRICKET_TELEGRAM_BOT_TOKEN", "").strip()
            self.chat_id = os.getenv("CRICKET_TELEGRAM_CHAT_ID", "").strip()

    def call(self, method: str, payload: dict) -> dict:
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
        if not result.get("ok"):
            description = str(result.get("description", "unknown error"))
            if "message is not modified" in description.casefold():
                return {}
            raise RuntimeError(f"Telegram {method} failed: {description}")
        return result["result"]

    def send(self, message: str) -> int:
        if self.dry_run:
            LOG.info("DRY_RUN_TELEGRAM_SEND\\n%s", message)
            return 1
        result = self.call("sendMessage", {
            "chat_id": self.chat_id, "text": message, "parse_mode": "HTML",
            "disable_web_page_preview": True,
        })
        return int(result["message_id"])

    def edit(self, message_id: int, message: str) -> None:
        if self.dry_run:
            LOG.info("DRY_RUN_TELEGRAM_EDIT\\n%s", message)
            return
        self.call("editMessageText", {
            "chat_id": self.chat_id, "message_id": message_id, "text": message,
            "parse_mode": "HTML", "disable_web_page_preview": True,
        })


class Worker:
    def __init__(self, selections: list[dict[str, str]], db: sqlite3.Connection, telegram: Telegram):
        self.selections, self.db, self.telegram = selections, db, telegram
        self.events: dict[str, tuple[str, dict]] = {}
        self.last_discovery = 0.0

    def discover(self) -> None:
        now = int(time.time())
        params: dict[str, object] = {
            "sport": "cricket", "start_from": now - 86400,
            "start_to": now + 7 * 86400, "limit": EVENT_PAGE_LIMIT,
        }
        pages: list[dict] = []
        cursor = None
        seen_cursors: set[str] = set()
        for _ in range(EVENT_MAX_PAGES):
            page_params = dict(params)
            if cursor:
                page_params["cursor"] = cursor
            body = request_json("/events", page_params)
            items = body.get("items")
            if not isinstance(items, list):
                raise RuntimeError("Odds-API /events response has no items array.")
            pages.extend(x for x in items if isinstance(x, dict))
            next_cursor = body.get("next_cursor")
            if not next_cursor or str(next_cursor) in seen_cursors:
                break
            cursor = str(next_cursor)
            seen_cursors.add(cursor)
        matched: dict[str, tuple[str, dict]] = {}
        for selection in self.selections:
            expected = {canonical(selection["team_a"]), canonical(selection["team_b"])}
            candidates = []
            for event in pages:
                if norm(event.get("sport")) != "cricket":
                    continue
                if {canonical(event.get("home_team")), canonical(event.get("away_team"))} != expected:
                    continue
                event_id = event.get("event_id")
                if event_id is not None:
                    candidates.append((str(event_id), event))
            if len(candidates) > 1:
                live = [x for x in candidates if x[1].get("in_play") is True]
                if len(live) == 1:
                    candidates = live
                else:
                    starts = [(parse_timestamp(x[1].get("start_time")), x) for x in candidates]
                    starts = [(t, x) for t, x in starts if t is not None]
                    if starts:
                        starts.sort(key=lambda pair: abs(pair[0] - time.time()))
                        if len(starts) > 1 and abs(abs(starts[0][0] - time.time()) - abs(starts[1][0] - time.time())) < 60:
                            raise RuntimeError(f"Ambiguous exact event match for {selection['team_a']} v {selection['team_b']}.")
                        candidates = [starts[0][1]]
                    else:
                        raise RuntimeError(f"Multiple exact events found for {selection['team_a']} v {selection['team_b']}.")
            if candidates:
                fixture = " v ".join((selection["team_a"], selection["team_b"]))
                matched[fixture] = candidates[0]
        self.events = matched
        self.last_discovery = time.monotonic()
        for fixture, (event_id, event) in matched.items():
            LOG.info("Selected fixture resolved: fixture=%s event=%s in_play=%s status=%s start_time=%s",
                     fixture, event_id, event.get("in_play"), event.get("status"), event.get("start_time"))
        LOG.info("Odds-API discovery complete: selected=%d exact_events=%d pages=%d",
                 len(self.selections), len(matched), min(EVENT_MAX_PAGES, len(pages) // EVENT_PAGE_LIMIT + 1))

    def snapshot(self, selection: dict[str, str], event_id: str) -> dict | None:
        body = request_json(
            f"/events/{urllib.parse.quote(event_id, safe='')}/exchange/orderbook/snapshot",
            {"exchanges": "betfair", "depth": 3, "include_source": True,
             "refresh": True, "refresh_timeout_seconds": 5},
        )
        items = body.get("items")
        if not isinstance(items, list):
            raise RuntimeError(f"Odds-API snapshot for {event_id} has no items array.")
        expected = {canonical(selection["team_a"]), canonical(selection["team_b"])}
        candidates = []
        for market in items:
            if not isinstance(market, dict):
                continue
            if norm(market.get("exchange")) != "betfair":
                continue
            # Exact Match Odds only: never confuse toss, winner, tie-included,
            # or similarly named markets with the requested market.
            if norm(market.get("market_name")) != "match odds":
                continue
            period = norm(market.get("period"))
            if period and period not in {"full time", "full_time", "full-time", "match", "full match"}:
                continue
            runners = market.get("selections")
            if not isinstance(runners, list):
                continue
            names = [canonical(r.get("selection_name")) for r in runners if isinstance(r, dict)]
            team_names = [name for name in names if name in expected]
            extras = [name for name in names if name not in expected]
            if (len(team_names) == 2 and set(team_names) == expected
                    and len(set(team_names)) == 2
                    and all(name in DRAW_NAMES for name in extras)
                    and len(extras) <= 1):
                candidates.append(market)
        if len(candidates) != 1:
            if len(candidates) > 1:
                raise RuntimeError(f"Ambiguous exact Betfair Match Odds market for {event_id}; refusing to select.")
            return None
        market = candidates[0]
        observed = parse_timestamp(market.get("observed_at"))
        if observed is None:
            LOG.warning("Rejecting market without its own observed_at timestamp: event=%s", event_id)
            return None
        age = time.time() - observed
        if age < -10 or age > MAX_SOURCE_AGE_SECONDS:
            LOG.warning("Rejecting stale Betfair Match Odds: event=%s source_age=%.1fs limit=%.1fs observed_at=%s in_play=%s status=%s",
                        event_id, age, MAX_SOURCE_AGE_SECONDS, market.get("observed_at"), market.get("in_play"), market.get("status"))
            return None
        currency = str(market.get("currency") or "").strip().upper()
        if not currency:
            LOG.warning("Rejecting Betfair Match Odds with no explicit currency: event=%s", event_id)
            return None
        status = norm(market.get("status")).upper()
        if status in SUSPENDED_STATUSES:
            LOG.info("Suppressing suspended Betfair market: event=%s status=%s", event_id, status)
            return None
        if status in TERMINAL_STATUSES:
            return {"terminal": True, "status": status, "market": market}
        if status not in ACTIVE_STATUSES:
            raise RuntimeError(
                f"Unrecognised Betfair market status {status or '<missing>'!r}; refusing to publish volume."
            )
        by_name: dict[str, dict] = {}
        for runner in market.get("selections") or []:
            name = canonical(runner.get("selection_name"))
            if name in expected:
                if name in by_name:
                    raise RuntimeError(f"Duplicate runner name in exact Match Odds market for event {event_id}.")
                by_name[name] = runner
        if set(by_name) != expected:
            return None

        def traded(runner: dict) -> float | None:
            value = runner.get("traded_volume")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return None
            number = float(value)
            return number if math.isfinite(number) and number >= 0 else None

        arow = by_name[canonical(selection["team_a"])]
        brow = by_name[canonical(selection["team_b"])]
        va, vb = traded(arow), traded(brow)
        if va is None or vb is None:
            LOG.warning("Rejecting Match Odds without both runner traded_volume values: event=%s", event_id)
            return None
        # Round each displayed runner amount first, then sum those displayed values so the Telegram total always reconciles exactly.
        va, vb = round(va, 2), round(vb, 2)
        market_id = str(market.get("exchange_market_id") or market.get("id") or "").strip()
        if not market_id:
            LOG.warning("Rejecting Betfair Match Odds without an exchange market ID: event=%s", event_id)
            return None
        return {
            "event_id": event_id,
            "market_id": market_id,
            "tournament": market.get("competition_name") or market.get("competition") or market.get("league") or "",
            "currency": currency,
            "team_a": va,
            "team_b": vb,
            "total": va + vb,
            "a_back": parse_levels(arow.get("available_to_back")),
            "a_lay": parse_levels(arow.get("available_to_lay")),
            "b_back": parse_levels(brow.get("available_to_back")),
            "b_lay": parse_levels(brow.get("available_to_lay")),
            "source_age": age,
            "status": status or "UNKNOWN",
        }

    def report_text(self, selection: dict[str, str], snap: dict, prior: tuple[float, float] | None) -> str:
        prefix = currency_prefix(snap["currency"])
        da = 0.0 if prior is None else max(0.0, snap["team_a"] - prior[0])
        db = 0.0 if prior is None else max(0.0, snap["team_b"] - prior[1])
        stamp = datetime.now(timezone.utc).astimezone(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
        a, b = html.escape(selection["team_a"]), html.escape(selection["team_b"])
        tournament = html.escape(str(snap["tournament"] or "Not provided"))

        return (
            f" Tournament: {tournament}\\n"
            f"TOTAL VOLUME  = {prefix}{snap['total']:,.2f}\\n\\n"
            f"{a}\\n"
            f"  BACK (price / available): {format_levels(snap['a_back'], prefix)}\\n"
            f"  LAY (price / available): {format_levels(snap['a_lay'], prefix)}\\n"
            f"  🔴 Matched: {prefix}{snap['team_a']:,.2f}  (change: +{prefix}{da:,.2f})\\n\\n"
            f"{b}\\n"
            f"  BACK (price / available): {format_levels(snap['b_back'], prefix)}\\n"
            f"  LAY (price / available): {format_levels(snap['b_lay'], prefix)}\\n"
            f"  🔴 Matched: {prefix}{snap['team_b']:,.2f}  (change: +{prefix}{db:,.2f})\\n\\n"
            f"Last update: {stamp}"
        )

    async def process(self, selection: dict[str, str]) -> None:
        fixture = " v ".join((selection["team_a"], selection["team_b"]))
        found = self.events.get(fixture)
        if not found:
            return
        event_id, event = found
        snap = await asyncio.to_thread(self.snapshot, selection, event_id)
        if snap is not None and not snap.get("terminal") and not snap.get("tournament"):
            snap["tournament"] = event.get("league") or event.get("competition") or event.get("tournament") or ""
        if snap is None:
            return
        row = self.db.execute(
            "SELECT message_id,last_report,last_a,last_b,currency,market_id,closed FROM odds_api_event_state WHERE event_id=?",
            (event_id,),
        ).fetchone()
        message_id, last_report, last_a, last_b, old_currency, old_market_id, closed = row or (None, None, None, None, None, None, 0)
        if closed:
            return
        now = time.time()
        if snap.get("terminal"):
            if message_id is not None:
                closing = (
                    f"Tournament: {html.escape(str(event.get('league') or 'Not provided'))}\n"
                    f"{html.escape(selection['team_a'])} v {html.escape(selection['team_b'])}\n"
                    f"Market status: {html.escape(snap['status'])}\n"
                    f"Last update: {datetime.now(timezone.utc).astimezone(IST).strftime('%d %b %Y, %I:%M:%S %p IST')}"
                )
                await asyncio.to_thread(self.telegram.edit, int(message_id), closing)
            self.db.execute("""
                INSERT INTO odds_api_event_state
                    (event_id,fixture,message_id,last_report,last_a,last_b,currency,market_id,closed)
                VALUES (?,?,?,?,?,?,?,?,1)
                ON CONFLICT(event_id) DO UPDATE SET closed=1
            """, (event_id, fixture, message_id, now, last_a, last_b, old_currency,
                  snap["market"].get("exchange_market_id") or snap["market"].get("id")))
            self.db.commit()
            LOG.info("Terminal market state recorded: fixture=%s status=%s", fixture, snap["status"])
            return
        due = message_id is None or last_report is None or now - float(last_report) >= REPORT_SECONDS
        if not due:
            # Keep last_a/last_b as the last Telegram-reported values. Updating
            # them every sample would make the next five-minute change appear zero.
            return
        same_market_basis = old_market_id == snap["market_id"] and old_currency == snap["currency"]
        prior = (
            (float(last_a), float(last_b))
            if last_a is not None and last_b is not None and same_market_basis
            else None
        )
        if message_id is not None and old_market_id and old_market_id != snap["market_id"]:
            LOG.warning(
                "Market ID changed; resetting volume-change baseline: event=%s old_market=%s new_market=%s",
                event_id, old_market_id, snap["market_id"],
            )
        elif message_id is not None and old_currency and old_currency != snap["currency"]:
            LOG.warning(
                "Market currency changed; resetting volume-change baseline: event=%s old_currency=%s new_currency=%s",
                event_id, old_currency, snap["currency"],
            )
        message = self.report_text(selection, snap, prior)
        if message_id is None:
            message_id = await asyncio.to_thread(self.telegram.send, message)
            action = "sent"
        else:
            await asyncio.to_thread(self.telegram.edit, int(message_id), message)
            action = "edited"
        self.db.execute("""
            INSERT INTO odds_api_event_state
                (event_id,fixture,message_id,last_report,last_a,last_b,currency,market_id,closed)
            VALUES (?,?,?,?,?,?,?,?,0)
            ON CONFLICT(event_id) DO UPDATE SET
                fixture=excluded.fixture,message_id=excluded.message_id,
                last_report=excluded.last_report,last_a=excluded.last_a,last_b=excluded.last_b,
                currency=excluded.currency,market_id=excluded.market_id
        """, (event_id, fixture, message_id, now, snap["team_a"], snap["team_b"],
              snap["currency"], snap["market_id"]))
        self.db.commit()
        LOG.info(
            "Telegram %s: fixture=%s event=%s market=%s currency=%s A=%.2f B=%.2f total=%.2f source_age=%.1fs",
            action, fixture, event_id, snap["market_id"], snap["currency"],
            snap["team_a"], snap["team_b"], snap["total"], snap["source_age"],
        )

    async def run(self) -> None:
        while True:
            try:
                latest_selections = load_selections()
            except Exception as exc:
                LOG.error("Invalid operator selection file; monitoring paused safely: %s", exc)
                await asyncio.sleep(30.0)
                continue
            if latest_selections != self.selections:
                self.selections = latest_selections
                self.events = {}
                self.last_discovery = 0.0
                LOG.info("Operator selection list changed; active fixtures=%d", len(self.selections))
            if not self.selections:
                LOG.info("Waiting for operator-supplied cricket match list; no fixtures will be auto-added.")
                await asyncio.sleep(30.0)
                continue
            if not os.getenv("ODDS_API_KEY", "").strip():
                LOG.warning("Waiting for ODDS_API_KEY; no provider requests will be made.")
                await asyncio.sleep(30.0)
                continue
            if not os.getenv("CRICKET_TELEGRAM_BOT_TOKEN", "").strip() or not os.getenv("CRICKET_TELEGRAM_CHAT_ID", "").strip():
                LOG.error("Waiting for CRICKET_TELEGRAM_BOT_TOKEN and CRICKET_TELEGRAM_CHAT_ID.")
                await asyncio.sleep(30.0)
                continue
            started = time.monotonic()
            if not self.last_discovery or started - self.last_discovery >= DISCOVERY_SECONDS:
                await asyncio.to_thread(self.discover)
            results = await asyncio.gather(
                *(self.process(selection) for selection in self.selections),
                return_exceptions=True,
            )
            for selection, result in zip(self.selections, results):
                if isinstance(result, Exception):
                    LOG.error("Fixture cycle failed safely for %s v %s: %s",
                              selection["team_a"], selection["team_b"], result)
            elapsed = time.monotonic() - started
            await asyncio.sleep(max(0.0, SAMPLE_SECONDS - elapsed))


async def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    selections = load_selections()
    LOG.info(
        "Odds-API.net cricket monitor process started: selected=%d sample=%ss Telegram_edit=%ss source_max_age=%ss",
        len(selections), SAMPLE_SECONDS, REPORT_SECONDS, MAX_SOURCE_AGE_SECONDS,
    )
    LOG.info(
        "Matched-volume calculation: exact Betfair Match Odds selection.traded_volume for each team; "
        "total is A+B; draw/tie excluded; currency preserved; source age capped at 180s; "
        "unknown market statuses and missing market IDs are rejected."
    )
    db = init_db()
    worker = Worker(selections, db, Telegram())
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
