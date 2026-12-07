"""Persistent read-only cricket Match Odds matched-volume monitor."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import websockets

WS_URL = "wss://betfair-odds.com/betfair/v1/stream"
REST_ME = "https://betfair-odds.com/betfair/v1/me"
DB_PATH = Path(os.getenv("STATE_DB", "/data/cricket-monitor.sqlite3"))
SAMPLE_SECONDS = 1.0
REPORT_SECONDS = 300.0
MAX_STALE_SECONDS = 45.0
LOG = logging.getLogger("cricket-monitor")


def norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().casefold()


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
        if not a or not b or norm(a) == norm(b):
            raise RuntimeError("Every selection needs two distinct exact team names.")
        key = tuple(sorted((norm(a), norm(b))))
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
            "chat_id": self.chat_id, "text": text, "disable_web_page_preview": True
        })["message_id"])

    def edit(self, message_id: int, text: str) -> None:
        self.call("editMessageText", {
            "chat_id": self.chat_id, "message_id": message_id,
            "text": text, "disable_web_page_preview": True
        })


@dataclass
class Event:
    head: dict = field(default_factory=dict)
    rows: dict = field(default_factory=dict)
    # Status is per market id, not per event.
    statuses: dict = field(default_factory=dict)


def row_key(row: dict) -> tuple[str, str, str]:
    handicap = str(row.get("handicap", 0)).strip()
    if handicap in {"0.0", "-0.0"}:
        handicap = "0"
    return (str(row.get("marketId")), str(row.get("runnerId")), handicap)


class Worker:
    def __init__(self, db: sqlite3.Connection, selections: list[dict], telegram: Telegram):
        self.db, self.selections, self.telegram = db, selections, telegram
        self.book: dict[str, Event] = {}
        self.last_frame = time.monotonic()
        self.last_sample = 0.0
        self.last_report: dict[str, float] = {}

    def apply_snapshot(self, frame: dict) -> None:
        # Provider emits either one complete snapshot (no final field) or
        # multiple chunks sharing seq, with final=true on the last chunk.
        for event_id, raw in (frame.get("liveMap") or {}).items():
            if not isinstance(raw, dict):
                continue
            ev = Event(head={k: raw.get(k) for k in
                ("team1", "team2", "sport", "tournament", "openTimestamp")})
            for row in raw.get("markets") or []:
                if isinstance(row, dict):
                    ev.rows[row_key(row)] = row
            self.book[str(event_id)] = ev

    def apply_delta(self, frame: dict) -> None:
        for event_id in frame.get("removed") or []:
            self.book.pop(str(event_id), None)
        for event_id, patch in (frame.get("events") or {}).items():
            event_id = str(event_id)
            if patch.get("new"):
                ev = Event(head=patch.get("head") or {})
                self.book[event_id] = ev
            else:
                ev = self.book.setdefault(event_id, Event())
            if patch.get("head"):
                ev.head.update(patch["head"])
            for row in patch.get("rows") or []:
                if isinstance(row, dict):
                    ev.rows[row_key(row)] = row
            for removed in patch.get("removedRows") or []:
                parts = str(removed).split()
                if len(parts) == 3:
                    ev.rows.pop(tuple(parts), None)
            # A status applies to rows in this market; store by market id
            # using changed rows or removed-row identities.
            market_ids = {str(r.get("marketId")) for r in patch.get("rows") or []}
            market_ids.update(str(str(x).split()[0]) for x in patch.get("removedRows") or [] if str(x).split())
            if patch.get("status") is not None:
                for mid in market_ids:
                    ev.statuses[mid] = str(patch["status"]).upper()

    def selected_snapshot(self, selection: dict) -> tuple[str, str, str, float, float, str] | None:
        a, b = selection["team_a"], selection["team_b"]
        matches = []
        for event_id, ev in self.book.items():
            if norm(ev.head.get("sport")) != "cricket":
                continue
            teams = {norm(ev.head.get("team1")), norm(ev.head.get("team2"))}
            if teams != {norm(a), norm(b)}:
                continue
            grouped: dict[str, list[dict]] = {}
            for row in ev.rows.values():
                if row.get("marketType") == "MATCH_ODDS":
                    grouped.setdefault(str(row.get("marketId")), []).append(row)
            for market_id, rows in grouped.items():
                by_runner = {}
                for row in rows:
                    runner = norm(row.get("runner"))
                    if runner in {norm(a), norm(b)} and str(row.get("handicap", 0)) in {"0", "0.0"}:
                        by_runner[runner] = row
                # Refuse any market that is not exactly the two named team runners.
                if set(by_runner) != {norm(a), norm(b)} or len(rows) != 2:
                    continue
                va, vb = by_runner[norm(a)].get("matched"), by_runner[norm(b)].get("matched")
                if any(not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0 for v in (va, vb)):
                    continue
                status = ev.statuses.get(market_id, "UNKNOWN")
                matches.append((event_id, market_id, str(ev.head.get("tournament") or ""),
                                 float(va), float(vb), status))
        if len(matches) > 1:
            raise RuntimeError(f"Ambiguous exact fixture/market match for {a} v {b}; refusing to choose.")
        return matches[0] if matches else None

    def format(self, selection: dict, values: tuple, baseline: tuple[float, float] | None) -> str:
        event_id, market_id, tournament, va, vb, status = values
        a, b = selection["team_a"], selection["team_b"]
        if baseline is None:
            da = db = 0.0
        else:
            da, db = va - baseline[0], vb - baseline[1]
        return (
            "🏏 CRICKET MATCH ODDS — MATCHED VOLUME\n"
            f"{a}: £{va:,.2f}  (change: +£{da:,.2f})\n"
            f"{b}: £{vb:,.2f}  (change: +£{db:,.2f})\n"
            f"Market status: {status}\n"
            f"Tournament: {tournament or 'Not provided'}"
        )

    async def sample_and_report(self) -> None:
        now = time.time()
        if time.monotonic() - self.last_frame > MAX_STALE_SECONDS:
            raise RuntimeError("Live feed stale: no WebSocket frame received within 45 seconds.")
        for selection in self.selections:
            fixture = " v ".join(sorted((norm(selection["team_a"]), norm(selection["team_b"]))))
            cur = self.selected_snapshot(selection)
            if cur is None:
                continue
            event_id, market_id, tournament, va, vb, status = cur
            row = self.db.execute("SELECT message_id,last_a,last_b,baseline_a,baseline_b,last_report,closed FROM match_state WHERE fixture=?", (fixture,)).fetchone()
            if row and row[6]:
                continue
            message_id, last_a, last_b, base_a, base_b, last_report, _closed = row or (None, None, None, None, None, None, 0)
            closed = status == "CLOSED"
            # Do not publish until the provider supplies authoritative market status.
            if status not in {"OPEN", "CLOSED"}:
                continue
            due = message_id is None or closed or last_report is None or now - float(last_report) >= REPORT_SECONDS
            if due:
                baseline = None if base_a is None or base_b is None else (float(base_a), float(base_b))
                text = self.format(selection, cur, baseline)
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
                LOG.info("Telegram %s for %s; status=%s", "sent" if row is None or message_id is None else "updated", fixture, status)
            else:
                self.db.execute("UPDATE match_state SET last_a=?,last_b=?,status=? WHERE fixture=?", (va,vb,status,fixture))
                self.db.commit()
            if closed:
                LOG.info("Market closed; stopped updates for %s", fixture)

    async def run_socket(self) -> None:
        # Every reconnect starts from a clean book and waits for a fresh snapshot.
        self.book.clear()
        self.last_frame = time.monotonic()
        async with websockets.connect(WS_URL, open_timeout=15, close_timeout=5,
                                      ping_interval=20, ping_timeout=20,
                                      max_size=32 * 1024 * 1024) as ws:
            await ws.send(json.dumps({"action":"authenticate","apiKey":os.environ["BETFAIR_ODDS_API_KEY"]}))
            authenticated = False
            subscribed = False
            snapshot_seq = None
            async for raw in ws:
                frame = json.loads(raw)
                kind = frame.get("type")
                if kind == "authenticated":
                    if frame.get("ws_addon") is not True or "ws_live" not in (frame.get("capabilities") or []):
                        raise RuntimeError("Account authenticated but live WebSocket entitlement is not active.")
                    authenticated = True
                    await ws.send(json.dumps({"action":"subscribe","feeds":["live"],"sports":["cricket"],"mode":"delta"}))
                elif kind == "subscribed":
                    subscribed = frame.get("feed") == "live"
                    LOG.info("Subscribed to live cricket feed in delta mode.")
                elif kind == "snapshot":
                    seq = frame.get("seq")
                    if seq is not None and snapshot_seq != seq:
                        self.book.clear()
                        snapshot_seq = seq
                    self.apply_snapshot(frame)
                    LOG.info("Received live snapshot chunk: events=%d book_events=%d final=%s",
                             len(frame.get("liveMap") or {}), len(self.book), frame.get("final"))
                    if "final" not in frame or frame.get("final") is True:
                        self.last_frame = time.monotonic()
                        for selection in self.selections:
                            found = self.selected_snapshot(selection)
                            LOG.info("Selected fixture snapshot check: %s v %s; matched_market=%s",
                                     selection["team_a"], selection["team_b"], found is not None)
                elif kind == "delta":
                    self.apply_delta(frame)
                    LOG.info("Received live delta: changed_events=%d removed_events=%d book_events=%d",
                             len(frame.get("events") or {}), len(frame.get("removed") or []), len(self.book))
                    self.last_frame = time.monotonic()
                elif kind == "ping":
                    self.last_frame = time.monotonic()
                    await ws.send(json.dumps({"action":"pong"}))
                elif kind == "stale":
                    raise RuntimeError("Provider marked live feed stale.")
                elif kind == "error":
                    raise RuntimeError(f"Provider WebSocket error: {frame.get('code')} {frame.get('message')}")
    async def sampling_loop(self) -> None:
        while True:
            await asyncio.sleep(SAMPLE_SECONDS)
            if self.book:
                await self.sample_and_report()


async def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL","INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    selections = load_selections()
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
            LOG.info("Connecting to Betfair live cricket WebSocket; selected fixtures=%d", len(selections))
            sampler = asyncio.create_task(worker.sampling_loop())
            try:
                await worker.run_socket()
            finally:
                sampler.cancel()
                try:
                    await sampler
                except asyncio.CancelledError:
                    pass
            delay = 2
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            LOG.exception("Feed worker disconnected: %s", exc)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)


if __name__ == "__main__":
    asyncio.run(main())
