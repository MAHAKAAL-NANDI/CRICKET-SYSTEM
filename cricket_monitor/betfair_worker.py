"""Persistent read-only cricket Match Odds matched-volume monitor."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

REST_BASE = "https://betfair-odds.com/betfair/v1"
REST_ME = REST_BASE + "/me"
DB_PATH = Path(os.getenv("STATE_DB", "/data/cricket-monitor.sqlite3"))
SAMPLE_SECONDS = 1.0
REPORT_SECONDS = 300.0
MAX_STALE_SECONDS = 45.0
LOG = logging.getLogger("cricket-monitor")


def norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().casefold()


# Explicit franchise-name continuity only; no prefix or fuzzy matching.
TEAM_ALIASES = {
    "sharjah warriors": "sharjah warriors",
    "sharjah warriorz": "sharjah warriors",
}


def canonical_team(s: Any) -> str:
    value = norm(s)
    return TEAM_ALIASES.get(value, value)


def load_selections() -> list[dict[str, str]]:
    path = Path(os.getenv("SELECTION_FILE", "config/selected_matches.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    matches = data.get("matches")
    if not isinstance(matches, list) or len(matches) > 2:
        raise RuntimeError("Selection must contain zero to two matches.")
    result = []
    seen = set()
    for m in matches:
        a, b = str(m.get("team_a", "")).strip(), str(m.get("team_b", "")).strip()
        if not a or not b or canonical_team(a) == canonical_team(b):
            raise RuntimeError("Every selection needs two distinct exact team names.")
        key = tuple(sorted((canonical_team(a), canonical_team(b))))
        if key in seen:
            raise RuntimeError("Duplicate selected fixture.")
        seen.add(key)
        result.append({"team_a": a, "team_b": b})
    return result


def init_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("""CREATE TABLE IF NOT EXISTS match_state (
        fixture TEXT PRIMARY KEY, event_id TEXT, market_id TEXT,
        message_id INTEGER, last_a REAL, last_b REAL,
        baseline_a REAL, baseline_b REAL, last_report REAL,
        status TEXT, closed INTEGER NOT NULL DEFAULT 0
    )""")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS live_observations (
            fixture TEXT NOT NULL,
            observed_at INTEGER NOT NULL,
            market_id TEXT NOT NULL,
            team_a_matched REAL NOT NULL,
            team_b_matched REAL NOT NULL,
            team_a_back_ladder TEXT NOT NULL,
            team_a_lay_ladder TEXT NOT NULL,
            team_b_back_ladder TEXT NOT NULL,
            team_b_lay_ladder TEXT NOT NULL,
            PRIMARY KEY (fixture, observed_at)
        );
        CREATE TABLE IF NOT EXISTS live_sessions (
            fixture TEXT PRIMARY KEY,
            started_at INTEGER NOT NULL,
            market_id TEXT NOT NULL
        );
    """)
    db.commit()
    return db


class Telegram:
    def __init__(self):
        self.token = os.environ["CRICKET_TELEGRAM_BOT_TOKEN"]
        self.chat_id = os.getenv("CRICKET_TELEGRAM_CHAT_ID", "1834313082")

    def call(self, method: str, payload: dict) -> dict:
        import urllib.request
        body = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            data=body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            result = json.loads(r.read())
        if not result.get("ok"):
            raise RuntimeError(f"Telegram {method} failed: {result}")
        return result["result"]

    def send(self, text: str) -> int:
        return int(self.call("sendMessage", {
            "chat_id": self.chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True
        })["message_id"])

    def edit(self, message_id: int, text: str) -> None:
        self.call("editMessageText", {
            "chat_id": self.chat_id, "message_id": message_id,
            "text": text, "parse_mode": "HTML", "disable_web_page_preview": True
        })


@dataclass
class Event:
    head: dict = field(default_factory=dict)
    rows: dict = field(default_factory=dict)
    statuses: dict = field(default_factory=dict)
    feed: str = "live"


def normalize_ladder(value: Any) -> list[tuple[float, float]]:
    """Return validated [price, available-size] levels from the provider feed."""
    if not isinstance(value, list):
        return []
    levels = []
    for item in value:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        price, size = item[0], item[1]
        if (isinstance(price, (int, float)) and not isinstance(price, bool)
                and isinstance(size, (int, float)) and not isinstance(size, bool)
                and price > 0 and size >= 0):
            levels.append((float(price), float(size)))
            if len(levels) == 3:
                break
    return levels


def ladder_total(levels: list[tuple[float, float]]) -> float:
    return sum(size for _price, size in levels)


def format_ladder(levels: list[tuple[float, float]]) -> str:
    if not levels:
        return "No offer"
    return " | ".join(f"{price:.2f} (£{size:,.2f})" for price, size in levels)


def normalized_handicap(value: Any) -> str:
    handicap = str(value if value is not None else 0).strip()
    if handicap in {"0.0", "-0.0"}:
        return "0"
    return handicap


def row_key(row: dict) -> tuple[str, str, str]:
    return (
        str(row.get("marketId")),
        str(row.get("runnerId")),
        normalized_handicap(row.get("handicap", 0)),
    )


class Worker:
    def __init__(self, db: sqlite3.Connection, selections: list[dict], telegram: Telegram):
        self.db, self.selections, self.telegram = db, selections, telegram
        # Event IDs are feed-scoped by the provider; keep live and prematch
        # books separate even when the same event ID appears in both.
        self.book: dict[str, Event] = {}
        self.snapshot_seq_by_feed: dict[str, Any] = {}
        self.last_frame = time.monotonic()
        self.last_sample = 0.0
        self.last_report: dict[str, float] = {}
        self.graph_probed: set[tuple[str, str, str]] = set()
        self.live_started: set[str] = set()

    @staticmethod
    def _book_key(feed: str, event_id: str) -> str:
        return f"{feed}:{event_id}"

    def clear_feed(self, feed: str) -> None:
        prefix = f"{feed}:"
        for key in [key for key in self.book if key.startswith(prefix)]:
            self.book.pop(key, None)

    def apply_snapshot(self, frame: dict) -> None:
        # Both feed snapshots use the same liveMap envelope; the feed field
        # identifies which independent board the event IDs belong to.
        feed = str(frame.get("feed") or "live")
        for event_id, raw in (frame.get("liveMap") or {}).items():
            if not isinstance(raw, dict):
                continue
            ev = Event(
                head={k: raw.get(k) for k in
                      ("team1", "team2", "sport", "tournament", "openTimestamp")},
                feed=feed,
            )
            for row in raw.get("markets") or []:
                if isinstance(row, dict):
                    ev.rows[row_key(row)] = row
            self.book[self._book_key(feed, str(event_id))] = ev

    def apply_delta(self, frame: dict) -> None:
        feed = str(frame.get("feed") or "live")
        for event_id in frame.get("removed") or []:
            self.book.pop(self._book_key(feed, str(event_id)), None)
        for event_id, patch in (frame.get("events") or {}).items():
            event_id = str(event_id)
            key = self._book_key(feed, event_id)
            if patch.get("new"):
                ev = Event(head=patch.get("head") or {}, feed=feed)
                self.book[key] = ev
            else:
                ev = self.book.setdefault(key, Event(feed=feed))
            if patch.get("head"):
                ev.head.update(patch["head"])
            for row in patch.get("rows") or []:
                if isinstance(row, dict):
                    ev.rows[row_key(row)] = row
            for removed in patch.get("removedRows") or []:
                parts = str(removed).split()
                if len(parts) == 3:
                    identity = (parts[0], parts[1], normalized_handicap(parts[2]))
                    ev.rows.pop(identity, None)
            # Provider status is market-scoped. On prematch CLOSED updates,
            # the affected market rows commonly arrive in removedRows.
            market_ids = {
                str(r.get("marketId")) for r in patch.get("rows") or []
                if isinstance(r, dict) and r.get("marketId") is not None
            }
            market_ids.update(
                str(str(x).split()[0])
                for x in patch.get("removedRows") or []
                if str(x).split()
            )
            if patch.get("status") is not None:
                for mid in market_ids:
                    ev.statuses[mid] = str(patch["status"]).upper()

    def selected_snapshot(self, selection: dict) -> tuple | None:
        a, b = selection["team_a"], selection["team_b"]
        matches = []
        for book_key, ev in self.book.items():
            event_id = book_key.split(":", 1)[1] if ":" in book_key else book_key
            if norm(ev.head.get("sport")) != "cricket":
                continue
            teams = {canonical_team(ev.head.get("team1")), canonical_team(ev.head.get("team2"))}
            if teams != {canonical_team(a), canonical_team(b)}:
                continue
            grouped: dict[str, list[dict]] = {}
            for row in ev.rows.values():
                if row.get("marketType") == "MATCH_ODDS":
                    grouped.setdefault(str(row.get("marketId")), []).append(row)
            for market_id, rows in grouped.items():
                by_runner = {}
                for row in rows:
                    runner = canonical_team(row.get("runner"))
                    if runner in {canonical_team(a), canonical_team(b)} and normalized_handicap(row.get("handicap", 0)) == "0":
                        by_runner[runner] = row
                if set(by_runner) != {canonical_team(a), canonical_team(b)} or len(rows) != 2:
                    continue
                va, vb = by_runner[canonical_team(a)].get("matched"), by_runner[canonical_team(b)].get("matched")
                if any(not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0 for v in (va, vb)):
                    continue
                status = ev.statuses.get(market_id, "UNKNOWN")
                row_a, row_b = by_runner[canonical_team(a)], by_runner[canonical_team(b)]
                matches.append((ev.feed, event_id, market_id, str(ev.head.get("tournament") or ""),
                                 float(va), float(vb), status,
                                 row_a.get("backOdds"), row_a.get("backSize"),
                                 row_a.get("layOdds"), row_a.get("laySize"),
                                 row_b.get("backOdds"), row_b.get("backSize"),
                                 row_b.get("layOdds"), row_b.get("laySize"),
                                 normalize_ladder(row_a.get("backLadder")),
                                 normalize_ladder(row_a.get("layLadder")),
                                 normalize_ladder(row_b.get("backLadder")),
                                 normalize_ladder(row_b.get("layLadder")),
                                 str(row_a.get("runnerId")), str(row_b.get("runnerId"))))
        if not matches:
            return None
        # Prefer the in-play board once the fixture appears there. Until then,
        # keep reporting from the prematch board instead of missing the fixture.
        live_matches = [item for item in matches if item[0] == "live"]
        preferred = live_matches if live_matches else [item for item in matches if item[0] == "prematch"]
        if not preferred:
            preferred = matches
        if len(preferred) > 1:
            raise RuntimeError(f"Ambiguous exact fixture/market match for {a} v {b}; refusing to choose.")
        (feed, event_id, market_id, tournament, va, vb, status,
         a_back, a_back_size, a_lay, a_lay_size,
         b_back, b_back_size, b_lay, b_lay_size,
         a_back_ladder, a_lay_ladder, b_back_ladder, b_lay_ladder,
         runner_a_id, runner_b_id) = preferred[0]
        return (event_id, market_id, tournament, va, vb, status, feed,
                a_back, a_back_size, a_lay, a_lay_size,
                b_back, b_back_size, b_lay, b_lay_size,
                runner_a_id, runner_b_id,
                a_back_ladder, a_lay_ladder, b_back_ladder, b_lay_ladder)

    @staticmethod
    def _display(value: Any, decimals: int = 2) -> str:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return "N/A"
        return f"{value:,.{decimals}f}"

    def format(self, selection: dict, values: tuple, baseline: tuple[float, float] | None) -> str:
        (event_id, market_id, tournament, va, vb, status, feed,
         a_back, a_back_size, a_lay, a_lay_size,
         b_back, b_back_size, b_lay, b_lay_size) = values[:15]
        a, b = selection["team_a"], selection["team_b"]
        if baseline is None:
            da = db = 0.0
        else:
            da, db = va - baseline[0], vb - baseline[1]
        total_market = va + vb
        a_back_ladder, a_lay_ladder, b_back_ladder, b_lay_ladder = values[17:21]
        # These paired figures are AVAILABLE liquidity, not traded money.
        paired_a = ladder_total(a_back_ladder) + ladder_total(b_lay_ladder)
        paired_b = ladder_total(b_back_ladder) + ladder_total(a_lay_ladder)
        return (
            f"Tournament: {tournament or 'Not provided'}\n"
            f"TOTAL VOLUME  = £{total_market:,.2f}\n\n"
            f"{a}\n"
            f"  BACK: {self._display(a_back)}  LAY: {self._display(a_lay)}\n"
            f"  🔴 Matched: £{va:,.2f}  (change: +£{da:,.2f})\n\n"
            f"{b}\n"
            f"  BACK: {self._display(b_back)}  LAY: {self._display(b_lay)}\n"
            f"  🔴 Matched: £{vb:,.2f}  (change: +£{db:,.2f})\n\n"
            f"Last update: {datetime.now(timezone.utc).astimezone(ZoneInfo('Asia/Kolkata')).strftime('%d %b %Y, %I:%M:%S %p IST')}"
        )


    @staticmethod
    def _probe_betfair_graph(market_id: str, selection_id: str) -> tuple[int, str, int, str]:
        query = urllib.parse.urlencode({
            "marketId": market_id, "selectionId": selection_id,
            "handicap": "0", "alt": "json",
        })
        url = "https://graphs.betfair.com/loadRunnerChart?" + query
        request = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; CricketMarketMonitor/1.0)",
            "Accept": "application/json,text/plain,*/*",
        })
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                body = response.read(2_000_000)
                content_type = response.headers.get("Content-Type", "")
                try:
                    parsed = json.loads(body.decode("utf-8"))
                    shape = ",".join(parsed.keys()) if isinstance(parsed, dict) else type(parsed).__name__
                except Exception:
                    shape = "non_json"
                return response.status, content_type, len(body), shape
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers.get("Content-Type", ""), 0, "http_error"
        except Exception as exc:
            return 0, type(exc).__name__, 0, str(exc)[:160]

    async def probe_graphs_once(self, selection: dict, values: tuple) -> None:
        market_id = str(values[1])
        runner_ids = (str(values[15]), str(values[16]))
        key = (market_id, runner_ids[0], runner_ids[1])
        if key in self.graph_probed:
            return
        self.graph_probed.add(key)
        LOG.info("Betfair graph probe starting: fixture=%s v %s marketId=%s teamA_selectionId=%s teamB_selectionId=%s",
                 selection["team_a"], selection["team_b"], market_id, *runner_ids)
        for team, selection_id in zip((selection["team_a"], selection["team_b"]), runner_ids):
            result = await asyncio.to_thread(self._probe_betfair_graph, market_id, selection_id)
            status_code, content_type, byte_count, shape = result
            LOG.info("Betfair graph probe result: team=%s marketId=%s selectionId=%s http=%s content_type=%s bytes=%s response_shape=%s",
                     team, market_id, selection_id, status_code, content_type, byte_count, shape)

    async def sample_and_report(self) -> None:
        now = time.time()
        if time.monotonic() - self.last_frame > MAX_STALE_SECONDS:
            raise RuntimeError("Live feed stale: no WebSocket frame received within 45 seconds.")
        for selection in self.selections:
            fixture = " v ".join(sorted((canonical_team(selection["team_a"]), canonical_team(selection["team_b"]))))
            cur = self.selected_snapshot(selection)
            if cur is None:
                continue
            # Once a fixture has appeared on the live board, never fall back
            # to its prematch copy if it later leaves the live board.
            if cur[6] != "live" and self.db.execute(
                    "SELECT 1 FROM live_sessions WHERE fixture=?", (fixture,)).fetchone():
                continue
            event_id, market_id, tournament, va, vb, status, feed = cur[:7]
            await self.probe_graphs_once(selection, cur)
            row = self.db.execute("SELECT message_id,last_a,last_b,baseline_a,baseline_b,last_report,closed FROM match_state WHERE fixture=?", (fixture,)).fetchone()
            if row and row[6]:
                continue
            message_id, last_a, last_b, base_a, base_b, last_report, _closed = row or (None, None, None, None, None, None, 0)
            # A prematch market closing is not proof that the match itself
            # has finished; the same fixture may now be published on the live feed.
            closed = status == "CLOSED" and feed == "live"
            # Live reports require authoritative market status. A fresh
            # prematch board snapshot may not carry status until that market
            # next changes; its runner matched values are still valid source
            # data, so publish them with UNKNOWN explicitly labelled.
            # REST livemap snapshots do not expose market status. Presence on
            # the fresh in-play board is the live signal; never invent OPEN/CLOSED.
            if status not in {"OPEN", "CLOSED"} and not (feed in {"prematch", "live"} and status == "UNKNOWN"):
                continue
            live_now = feed == "live" and status in {"OPEN", "UNKNOWN"}
            live_started_now = False
            if live_now:
                self.db.execute(
                    "INSERT OR IGNORE INTO live_sessions (fixture, started_at, market_id) VALUES (?,?,?)",
                    (fixture, int(now), market_id))
                live_started_now = self.db.execute("SELECT changes()").fetchone()[0] == 1
                if live_started_now:
                    LOG.info("LIVE CALCULATIONS STARTED: %s market=%s", fixture, market_id)
            # Capture one durable observation per second only after the fixture
            # is on the live feed with an OPEN Match Odds market.
            if live_now:
                (a_back_ladder, a_lay_ladder, b_back_ladder, b_lay_ladder) = cur[17:21]
                self.db.execute(
                    """INSERT OR REPLACE INTO live_observations
                    (fixture,observed_at,market_id,team_a_matched,team_b_matched,
                     team_a_back_ladder,team_a_lay_ladder,team_b_back_ladder,team_b_lay_ladder)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (fixture, int(now), market_id, va, vb,
                     json.dumps(a_back_ladder), json.dumps(a_lay_ladder),
                     json.dumps(b_back_ladder), json.dumps(b_lay_ladder)))
                self.db.execute(
                    "DELETE FROM live_observations WHERE fixture=? AND observed_at<?",
                    (fixture, int(now) - 7 * 86400))
                self.db.commit()
            due = (message_id is None or closed or live_started_now or last_report is None
                   or now - float(last_report) >= REPORT_SECONDS)
            if due:
                is_new_message = message_id is None
                baseline = (None if live_started_now or base_a is None or base_b is None
                            else (float(base_a), float(base_b)))
                text = self.format(selection, cur, baseline)
                # Send one notification when monitoring starts, then edit the
                # same Telegram message for scheduled updates. This prevents
                # repeated push alerts while keeping the displayed figures current.
                if message_id is None:
                    message_id = await asyncio.to_thread(self.telegram.send, text)
                else:
                    await asyncio.to_thread(self.telegram.edit, int(message_id), text)
                self.db.execute("""INSERT INTO match_state
                    (fixture,event_id,market_id,message_id,last_a,last_b,baseline_a,baseline_b,last_report,status,closed)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(fixture) DO UPDATE SET
                    event_id=excluded.event_id,market_id=excluded.market_id,message_id=excluded.message_id,
                    last_a=excluded.last_a,last_b=excluded.last_b,baseline_a=excluded.last_a,
                    baseline_b=excluded.last_b,last_report=excluded.last_report,status=excluded.status,closed=excluded.closed
                """, (fixture,event_id,market_id,message_id,va,vb,va,vb,now,status,int(closed)))
                self.db.commit()
                LOG.info("Telegram %s for %s; status=%s feed=%s",
                         "sent" if is_new_message else "updated", fixture, status, feed)
            else:
                self.db.execute("UPDATE match_state SET last_a=?,last_b=?,status=? WHERE fixture=?", (va,vb,status,fixture))
                self.db.commit()
            if closed:
                LOG.info("Market closed; stopped updates for %s", fixture)

    @staticmethod
    def _rest_get_json(url: str, api_key: str) -> dict:
        request = urllib.request.Request(url, headers={
            "x-portal-apikey": api_key,
            "Accept": "application/json",
            "User-Agent": "CricketMarketMonitor/1.0",
        })
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.loads(response.read(64 * 1024 * 1024).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read(16_000)
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception:
                body = {}
            code = body.get("error", "http_error") if isinstance(body, dict) else "http_error"
            required = body.get("required_capability") if isinstance(body, dict) else None
            tier = body.get("current_tier") if isinstance(body, dict) else None
            raise RuntimeError(
                f"Betfair REST HTTP {exc.code}: {code}; "
                f"required_capability={required or 'unknown'}; current_tier={tier or 'unknown'}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Betfair REST transport error: {exc.reason}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Betfair REST returned a non-object JSON response.")
        return payload

    async def run_rest_poll(self) -> None:
        """Poll the provider's supported REST feeds; no WebSocket add-on required."""
        api_key = os.environ["BETFAIR_ODDS_API_KEY"]
        account = await asyncio.to_thread(self._rest_get_json, REST_ME, api_key)
        capabilities = set(account.get("capabilities") or [])
        required = {"rest_live", "rest_prematch"}
        tier = str(account.get("tier") or "unknown")
        if account.get("active") is not True or not required.issubset(capabilities):
            raise RuntimeError(
                "Betfair REST access is not active for both feeds; "
                f"tier={tier}, capabilities={sorted(capabilities)}"
            )
        if tier.casefold() in {"trial", "free_trial", "free"}:
            raise RuntimeError(
                "The provider trial is limited to 100 REST requests/day; "
                "one-second live + prematch polling requires an active paid REST plan."
            )
        limits = account.get("limits") or {}
        per_second = limits.get("perSec") if isinstance(limits, dict) else None
        if isinstance(per_second, (int, float)) and per_second < 2:
            raise RuntimeError(
                f"Betfair REST plan limit is {per_second} requests/second; "
                "two-feed one-second polling requires at least 2."
            )
        LOG.info(
            "Betfair REST access verified: tier=%s capabilities=%s limit_per_sec=%s; "
            "WebSocket entitlement is not required.",
            tier, sorted(capabilities), per_second if per_second is not None else "provider default"
        )
        while True:
            cycle_started = time.monotonic()
            for feed in ("live", "prematch"):
                url = f"{REST_BASE}/livemap?feed={feed}&sports=cricket"
                payload = await asyncio.to_thread(self._rest_get_json, url, api_key)
                meta = payload.get("meta")
                live_map = payload.get("liveMap")
                if not isinstance(meta, dict) or meta.get("stale") is not False:
                    raise RuntimeError(
                        f"Betfair {feed} REST board is stale or missing freshness metadata; "
                        f"meta={meta if isinstance(meta, dict) else 'missing'}"
                    )
                if not isinstance(live_map, dict):
                    raise RuntimeError(f"Betfair {feed} REST response has no valid liveMap.")
                # REST livemap is a complete snapshot: remove departed events
                # before applying it so old runner values cannot remain cached.
                self.clear_feed(feed)
                self.apply_snapshot({"feed": feed, "liveMap": live_map})
                LOG.debug(
                    "BETFAIR_REST_POLL feed=%s events=%s age_ms=%s stale=%s",
                    feed, meta.get("event_count", len(live_map)),
                    meta.get("age_ms"), meta.get("stale")
                )
            self.last_frame = time.monotonic()
            if self.book:
                await self.sample_and_report()
            elapsed = time.monotonic() - cycle_started
            await asyncio.sleep(max(0.0, SAMPLE_SECONDS - elapsed))


def _vexora_shape(value: Any, depth: int = 0) -> dict:
    """Return field names and nested object shape only; never log credentials or full payloads."""
    if depth > 3:
        return {"type": type(value).__name__}
    if isinstance(value, dict):
        return {str(k): _vexora_shape(v, depth + 1) for k, v in list(value.items())[:40]}
    if isinstance(value, list):
        return {"type": "array", "count": len(value),
                "item": _vexora_shape(value[0], depth + 1) if value else None}
    return {"type": type(value).__name__}


def _vexora_get(path: str, api_key: str) -> tuple[int, Any]:
    url = "https://betfair.vexoranetworks.com/sandbox/v1/" + path.lstrip("/")
    request = urllib.request.Request(url, headers={
        "X-API-Key": api_key,
        "Accept": "application/json",
        "User-Agent": "CricketMarketMonitor/1.0 sandbox-read-only-probe",
    })
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read(4_000_000)
            try:
                return response.status, json.loads(raw.decode("utf-8"))
            except Exception:
                return response.status, {"_non_json_bytes": len(raw)}
    except urllib.error.HTTPError as exc:
        raw = exc.read(64_000)
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = {"message": raw.decode("utf-8", errors="replace")[:500]}
        return exc.code, body
    except Exception as exc:
        return 0, {"_transport_error": type(exc).__name__, "message": str(exc)[:240]}


async def probe_vexora_sandbox_once() -> None:
    """Exercise only Vexora's sandbox with GET requests; never touch live endpoints."""
    api_key = os.getenv("VEXORA_SANDBOX_API_KEY")
    if os.getenv("VEXORA_SANDBOX_PROBE") != "1":
        LOG.info("Vexora sandbox probe skipped: set VEXORA_SANDBOX_PROBE=1 to run an explicit diagnostic.")
        return
    if not api_key:
        LOG.info("Vexora sandbox probe skipped: VEXORA_SANDBOX_API_KEY is not configured.")
        return
    LOG.info("VEXORA_SANDBOX_PROBE starting: read-only GET checks; key value withheld.")
    for endpoint in ("sports", "events?sport=2", "events?sportId=2", "events?sport_id=2", "events?eventTypeId=2", "inplay", "inplay?sport=2", "inplay?sportId=2", "inplay?sport_id=2", "inplay?eventTypeId=2", "usage"):
        status, payload = await asyncio.to_thread(_vexora_get, endpoint, api_key)
        if isinstance(payload, dict):
            envelope_keys = sorted(payload.keys())
            data = payload.get("data")
            if isinstance(data, list):
                sample_shape = _vexora_shape(data[0]) if data else {"type": "array", "count": 0}
            elif data is not None:
                sample_shape = _vexora_shape(data)
            else:
                sample_shape = None
            if endpoint == "sports" and isinstance(data, list):
                LOG.info("VEXORA_SANDBOX_PROBE sports_catalog=%s",
                         json.dumps([{"id": x.get("id"), "name": x.get("name")} for x in data[:40]
                                     if isinstance(x, dict)], separators=(",", ":"))[:3000])
            if endpoint.startswith(("events?", "inplay?")) and isinstance(data, list):
                tennis_rows = []
                for item in data[:8]:
                    if not isinstance(item, dict):
                        continue
                    event = item.get("event") if isinstance(item.get("event"), dict) else {}
                    market = item.get("market") if isinstance(item.get("market"), dict) else {}
                    runners = market.get("runners") if isinstance(market.get("runners"), list) else []
                    tennis_rows.append({
                        "event_id": event.get("id") or item.get("id"),
                        "event": event.get("name") or item.get("name"),
                        "sport": item.get("sport"),
                        "market": market.get("name") or market.get("type"),
                        "market_status": market.get("status"),
                        "inplay": market.get("inplay") if "inplay" in market else item.get("inplay"),
                        "market_totalMatched": market.get("totalMatched"),
                        "runner_count": len(runners),
                        "runners": [{
                            "name": runner.get("name"),
                            "totalMatched": runner.get("totalMatched"),
                            "back_levels": len(runner.get("back") or []),
                            "lay_levels": len(runner.get("lay") or []),
                        } for runner in runners if isinstance(runner, dict)],
                        "event_keys": sorted(item.keys()),
                    })
                meta = payload.get("meta")
                LOG.info("VEXORA_SANDBOX_PROBE query_endpoint=%s count=%d meta=%s sample=%s",
                         endpoint, len(data), json.dumps(meta, separators=(",", ":"))[:1000],
                         json.dumps(tennis_rows, separators=(",", ":"))[:5000])
            if endpoint == "inplay" and isinstance(data, list):
                sport_values = sorted({str(x.get("sport")) for x in data if isinstance(x, dict)})
                LOG.info("VEXORA_SANDBOX_PROBE inplay_sport_values=%s item_count=%d",
                         json.dumps(sport_values[:40]), len(data))
                cricket_rows = []
                for item in data:
                    if not isinstance(item, dict) or "cricket" not in str(item.get("sport", "")).casefold():
                        continue
                    event = item.get("event") if isinstance(item.get("event"), dict) else {}
                    market = item.get("market") if isinstance(item.get("market"), dict) else {}
                    runners = market.get("runners") if isinstance(market.get("runners"), list) else []
                    cricket_rows.append({
                        "event": event.get("name"),
                        "market": market.get("name") or market.get("type"),
                        "market_status": market.get("status"),
                        "market_totalMatched": market.get("totalMatched"),
                        "runners": [{
                            "name": runner.get("name"),
                            "totalMatched": runner.get("totalMatched"),
                            "back_levels": len(runner.get("back") or []),
                            "lay_levels": len(runner.get("lay") or []),
                        } for runner in runners if isinstance(runner, dict)],
                    })
                    if len(cricket_rows) >= 5:
                        break
                LOG.info("VEXORA_SANDBOX_PROBE cricket_inplay_count=%d sample=%s",
                         len(cricket_rows), json.dumps(cricket_rows, separators=(",", ":"))[:5000])
            error = payload.get("error")
            error_summary = None
            if isinstance(error, dict):
                error_summary = {
                    "code": str(error.get("code", ""))[:100],
                    "message": str(error.get("message", ""))[:240],
                }
            LOG.info("VEXORA_SANDBOX_PROBE endpoint=%s http=%s envelope_keys=%s data_shape=%s error=%s",
                     endpoint, status, envelope_keys, json.dumps(sample_shape, separators=(",", ":"))[:3000],
                     json.dumps(error_summary, separators=(",", ":")) if error_summary else "none")
        else:
            LOG.info("VEXORA_SANDBOX_PROBE endpoint=%s http=%s response_type=%s",
                     endpoint, status, type(payload).__name__)
    LOG.info("VEXORA_SANDBOX_PROBE finished: inspect endpoint status and schema; no production calculations changed.")


async def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL","INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    selections = load_selections()
    await probe_vexora_sandbox_once()
    if not selections:
        raise RuntimeError("No operator-selected matches configured; refusing auto-add.")
    for name in ("BETFAIR_ODDS_API_KEY","CRICKET_TELEGRAM_BOT_TOKEN"):
        if not os.getenv(name):
            raise RuntimeError(f"Missing required environment variable: {name}")
    db = init_db()
    telegram = Telegram()
    worker = Worker(db, selections, telegram)
    delay = 2
    while True:
        try:
            LOG.info("Polling Betfair REST live + prematch cricket feeds; selected fixtures=%d", len(selections))
            await worker.run_rest_poll()
            delay = 2
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            LOG.exception("Feed worker disconnected: %s", exc)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)


if __name__ == "__main__":
    asyncio.run(main())
