"""SX Bet public trade-tape cricket monitor.

Reports native USDC stake by the two exact outcomes of one binary match-winner
market. This is not Betfair BACK/LAY matched volume. It is read-only.
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import sqlite3
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .sxbet_public_volume import SXBetTennisVolumeMonitor, fetch_market_volume, SXBetError

LOG = logging.getLogger("sxbet-cricket-worker")
DB_PATH = Path(os.getenv("STATE_DB", "/data/sxbet-cricket.sqlite3"))
SAMPLE_SECONDS = float(os.getenv("SX_SAMPLE_SECONDS", "5"))
REPORT_SECONDS = float(os.getenv("SX_REPORT_SECONDS", "300"))
DISCOVERY_SECONDS = float(os.getenv("SX_DISCOVERY_SECONDS", "60"))
MAX_PAGES = 20
IST = ZoneInfo("Asia/Kolkata")
BASE = "https://api.sx.bet"


def norm(value: object) -> str:
    return " ".join(str(value or "").casefold().split())


def load_selections() -> list[dict[str, str]]:
    path = Path(os.getenv("SELECTION_FILE", "config/selected_matches.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("matches")
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("No operator-selected cricket fixtures; refusing automatic selection.")
    selections = []
    seen = set()
    for row in rows:
        a, b = str(row.get("team_a", "")).strip(), str(row.get("team_b", "")).strip()
        if not a or not b or norm(a) == norm(b):
            raise RuntimeError("Each selected fixture needs two distinct team names.")
        key = tuple(sorted((norm(a), norm(b))))
        if key in seen:
            raise RuntimeError("Duplicate selected cricket fixture.")
        seen.add(key)
        selections.append({"team_a": a, "team_b": b})
    return selections


def get_json(path: str, params: dict[str, str]) -> dict:
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={
        "Accept": "application/json", "User-Agent": "cricket-sxbet-volume-monitor/1.0"
    })
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise SXBetError("SX Bet returned an unsuccessful or malformed response.")
    return payload


def discover_market(selection: dict[str, str]) -> dict | None:
    expected = {norm(selection["team_a"]), norm(selection["team_b"])}
    cursor = ""
    candidates = []
    for _ in range(MAX_PAGES):
        params = {"sportIds": "15", "liveOnly": "false", "pageSize": "100"}
        if cursor:
            params["paginationKey"] = cursor
        payload = get_json("/markets/active", params)
        data = payload.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("markets"), list):
            raise SXBetError("SX Bet active-market response is missing data.markets.")
        for market in data["markets"]:
            if not isinstance(market, dict):
                continue
            if market.get("status") not in {"ACTIVE", "LIVE"}:
                continue
            if market.get("hasVolume") is not True or not market.get("marketHash"):
                continue
            # Exact two-outcome team labels only: rejects handicaps, totals and props.
            teams = {norm(market.get("teamOneName")), norm(market.get("teamTwoName"))}
            outcomes = {norm(market.get("outcomeOneName")), norm(market.get("outcomeTwoName"))}
            if "" in teams or "" in outcomes or teams != expected or outcomes != expected:
                continue
            market_type = market.get("type")
            if str(market_type).strip() == "201":
                continue
            candidates.append(market)
        cursor = str(data.get("nextKey") or payload.get("nextKey") or "")
        if not cursor:
            break
    else:
        raise SXBetError("SX Bet market discovery exceeded pagination safety limit.")
    if len(candidates) != 1:
        if len(candidates) > 1:
            LOG.error("Ambiguous SX Bet exact winner markets for %s v %s; suppressing report.",
                      selection["team_a"], selection["team_b"])
        return None
    return candidates[0]


class Telegram:
    def __init__(self):
        self.token = os.environ["CRICKET_TELEGRAM_BOT_TOKEN"]
        self.chat_id = os.environ["CRICKET_TELEGRAM_CHAT_ID"]

    def call(self, method: str, payload: dict) -> dict:
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            data=urllib.parse.urlencode(payload).encode(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                result = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Telegram {method} failed: {type(exc).__name__}") from None
        if not result.get("ok"):
            description = str(result.get("description", "unknown Telegram error"))
            if "message is not modified" in description.casefold():
                return {}
            raise RuntimeError(f"Telegram {method} rejected request: {description}")
        return result["result"]

    def send(self, message: str) -> int:
        result = self.call("sendMessage", {
            "chat_id": self.chat_id, "text": message, "disable_web_page_preview": "true"
        })
        return int(result["message_id"])

    def edit(self, message_id: int, message: str) -> None:
        self.call("editMessageText", {
            "chat_id": self.chat_id, "message_id": message_id, "text": message,
            "disable_web_page_preview": "true"
        })


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("""
        CREATE TABLE IF NOT EXISTS sx_cricket_state (
            fixture TEXT PRIMARY KEY, market_hash TEXT NOT NULL, message_id INTEGER,
            last_report REAL, last_a REAL, last_b REAL, closed INTEGER NOT NULL DEFAULT 0
        )
    """)
    db.commit()
    return db


def format_report(selection: dict[str, str], market: dict, volume) -> str:
    a_name = selection["team_a"]
    b_name = selection["team_b"]
    one_is_a = norm(market["outcomeOneName"]) == norm(a_name)
    amount_a = float(volume.outcome_one_usdc if one_is_a else volume.outcome_two_usdc)
    amount_b = float(volume.outcome_two_usdc if one_is_a else volume.outcome_one_usdc)
    total = amount_a + amount_b
    tournament = html.escape(str(market.get("leagueLabel") or "Not provided"))
    stamp = datetime.now(timezone.utc).astimezone(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
    return (
        f"Tournament: {tournament}\n"
        f"TOTAL MARKET VOLUME: USDC {total:,.2f}\n\n"
        f"{html.escape(a_name)}\nUSDC {amount_a:,.2f}\n\n"
        f"{html.escape(b_name)}\nUSDC {amount_b:,.2f}\n\n"
        f"Trades counted: {volume.trade_count}\n"
        f"Last update: {stamp}\n"
        "Source: SX Bet public trade tape"
    )


class Worker:
    def __init__(self, selections, db, telegram):
        self.selections, self.db, self.telegram = selections, db, telegram
        self.markets = {}
        self.last_discovery = 0.0

    def discover(self):
        found = {}
        for selection in self.selections:
            fixture = f'{selection["team_a"]} v {selection["team_b"]}'
            market = discover_market(selection)
            if market:
                found[fixture] = market
                LOG.info("Exact SX Bet market found: fixture=%s hash=%s type=%s",
                         fixture, market["marketHash"], market.get("type"))
            else:
                LOG.info("No unique active exact two-outcome market with volume: %s", fixture)
        self.markets = found
        self.last_discovery = time.monotonic()

    def process(self, selection):
        fixture = f'{selection["team_a"]} v {selection["team_b"]}'
        market = self.markets.get(fixture)
        if not market:
            return
        market_hash = str(market["marketHash"]).lower()
        row = self.db.execute(
            "SELECT market_hash,message_id,last_report,last_a,last_b,closed FROM sx_cricket_state WHERE fixture=?",
            (fixture,),
        ).fetchone()
        old_hash, message_id, last_report, last_a, last_b, closed = row or (None, None, None, None, None, 0)
        if closed:
            return
        volume = fetch_market_volume(
            market_hash, str(market["outcomeOneName"]), str(market["outcomeTwoName"])
        )
        if volume.trade_count <= 0:
            LOG.info("No public trades yet; suppressing empty-volume Telegram report: %s", fixture)
            return
        one_is_a = norm(market["outcomeOneName"]) == norm(selection["team_a"])
        amount_a = float(volume.outcome_one_usdc if one_is_a else volume.outcome_two_usdc)
        amount_b = float(volume.outcome_two_usdc if one_is_a else volume.outcome_one_usdc)
        now = time.time()
        due = message_id is None or last_report is None or now - float(last_report) >= REPORT_SECONDS
        if not due:
            return
        if old_hash == market_hash and last_a is not None and last_b is not None:
            LOG.info("Five-minute change: fixture=%s A_delta=%.6f B_delta=%.6f",
                     fixture, amount_a - float(last_a), amount_b - float(last_b))
        elif old_hash and old_hash != market_hash:
            LOG.warning("Market hash changed; resetting volume comparison baseline: %s", fixture)
        message = format_report(selection, market, volume)
        if message_id is None or old_hash != market_hash:
            message_id = self.telegram.send(message) if message_id is None else self.telegram.send(message)
        else:
            self.telegram.edit(int(message_id), message)
        self.db.execute("""
            INSERT INTO sx_cricket_state (fixture,market_hash,message_id,last_report,last_a,last_b,closed)
            VALUES (?,?,?,?,?,?,0)
            ON CONFLICT(fixture) DO UPDATE SET market_hash=excluded.market_hash,
                message_id=excluded.message_id,last_report=excluded.last_report,
                last_a=excluded.last_a,last_b=excluded.last_b,closed=0
        """, (fixture, market_hash, message_id, now, amount_a, amount_b))
        self.db.commit()
        LOG.info("Telegram volume report sent/edited: fixture=%s A=%.2f B=%.2f total=%.2f USDC",
                 fixture, amount_a, amount_b, amount_a + amount_b)

    async def run(self):
        while True:
            started = time.monotonic()
            try:
                if not self.last_discovery or started - self.last_discovery >= DISCOVERY_SECONDS:
                    await asyncio.to_thread(self.discover)
                for selection in self.selections:
                    try:
                        await asyncio.to_thread(self.process, selection)
                    except Exception:
                        LOG.exception("SX Bet sampling failed safely for %s v %s",
                                      selection["team_a"], selection["team_b"])
            except Exception:
                LOG.exception("SX Bet discovery cycle failed; retaining last valid discovery state.")
            await asyncio.sleep(max(0.1, SAMPLE_SECONDS - (time.monotonic() - started)))


async def main():
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if not os.getenv("CRICKET_TELEGRAM_BOT_TOKEN") or not os.getenv("CRICKET_TELEGRAM_CHAT_ID"):
        raise RuntimeError("Missing cricket Telegram credentials.")
    selections = load_selections()
    LOG.info("SX Bet cricket worker starting: selected=%d sample=%ss Telegram_edit=%ss discovery=%ss",
             len(selections), SAMPLE_SECONDS, REPORT_SECONDS, DISCOVERY_SECONDS)
    LOG.info("Volume semantics: native USDC trade stake by exact binary outcome; not Betfair BACK/LAY matched.")
    worker = Worker(selections, init_db(), Telegram())
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
