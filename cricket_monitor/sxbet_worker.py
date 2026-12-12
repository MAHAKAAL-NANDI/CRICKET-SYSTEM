"""Read-only SX Bet cricket trade-tape monitor; never places orders."""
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

from .sxbet_public_volume import fetch_market_volume, SXBetError

LOG = logging.getLogger("sxbet-cricket-worker")
BASE = "https://api.sx.bet"
DB_PATH = Path(os.getenv("STATE_DB", "/data/sxbet-cricket.sqlite3"))
SAMPLE_SECONDS = max(5.0, float(os.getenv("SX_SAMPLE_SECONDS", "5")))
REPORT_SECONDS = max(60.0, float(os.getenv("SX_REPORT_SECONDS", "300")))
DISCOVERY_SECONDS = max(30.0, float(os.getenv("SX_DISCOVERY_SECONDS", "60")))
IST = ZoneInfo("Asia/Kolkata")


def norm(value):
    return " ".join(str(value or "").casefold().split())


def load_selections():
    path = Path(os.getenv("SELECTION_FILE", "config/selected_matches.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("matches")
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("No operator-selected cricket fixtures; refusing auto-selection.")
    result, seen = [], set()
    for row in rows:
        a, b = str(row.get("team_a", "")).strip(), str(row.get("team_b", "")).strip()
        if not a or not b or norm(a) == norm(b):
            raise RuntimeError("Each selected fixture requires two distinct team names.")
        key = tuple(sorted((norm(a), norm(b))))
        if key in seen:
            raise RuntimeError("Duplicate selected fixture.")
        seen.add(key)
        result.append({"team_a": a, "team_b": b})
    return result


def get_json(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json",
        "User-Agent": "cricket-sxbet-volume-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise SXBetError("SX Bet returned an unsuccessful or malformed response.")
    return payload


def _rows(payload, key=None):
    """Normalize SX catalogue responses without assuming one envelope shape."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if key and isinstance(data.get(key), list):
            return data[key]
        for candidate in ("leagues", "fixtures", "events", "markets"):
            if isinstance(data.get(candidate), list):
                return data[candidate]
    if isinstance(payload, dict) and key and isinstance(payload.get(key), list):
        return payload[key]
    return []


def cricket_sport_id():
    """Resolve the live cricket sport ID from SX's own catalogue; never hardcode it."""
    payload = get_json("/sports", {})
    rows = _rows(payload)
    matches = []
    for sport in rows:
        if not isinstance(sport, dict):
            continue
        label = norm(sport.get("label") or sport.get("name"))
        if label in {"cricket", "international cricket"} or label.startswith("cricket "):
            value = sport.get("sportId") or sport.get("id")
            if value is not None:
                matches.append((str(value), str(sport.get("label") or sport.get("name") or "")))
    if len(matches) != 1:
        raise SXBetError("Could not resolve one exact Cricket sport ID from SX /sports catalogue.")
    sport_id, label = matches[0]
    LOG.info("SX cricket sport resolved from /sports: label=%s sportId=%s", label, sport_id)
    return sport_id


def discover_market(selection):
    expected = {norm(selection["team_a"]), norm(selection["team_b"])}

    # The official search endpoint returns active fixtures with teamOneName,
    # teamTwoName and sportXeventId. Use it directly rather than guessing the
    # fixture schema from league catalogue responses.
    fixtures_by_event = {}
    for query in (selection["team_a"], selection["team_b"]):
        try:
            payload = get_json("/search", {"query": query})
        except Exception as exc:
            LOG.warning("SX fixture search failed for %s (%s)", query, type(exc).__name__)
            continue
        search_rows = _rows(payload)
        sample = []
        for fixture in search_rows[:8]:
            if not isinstance(fixture, dict):
                sample.append({"rowType": type(fixture).__name__})
                continue
            one = str(fixture.get("teamOneName") or fixture.get("outcomeOneName") or "")
            two = str(fixture.get("teamTwoName") or fixture.get("outcomeTwoName") or "")
            event_id = str(fixture.get("sportXeventId") or fixture.get("eventId") or fixture.get("eventHash") or "")
            sample.append({"keys": list(fixture.keys())[:30], "teamOne": one,
                           "teamTwo": two, "eventId": event_id})
            if event_id and {norm(one), norm(two)} == expected:
                fixtures_by_event[event_id] = fixture
        LOG.info("SX search diagnostic query=%s rows=%d sample=%s",
                 query, len(search_rows), json.dumps(sample, default=str)[:5000])

    candidates, seen_hashes = [], set()

    # Fallback: SX's active-market catalogue can expose an in-play moneyline
    # even when the fixture search index omits the event. Scan only cricket
    # LIVE markets, paginate safely, and still require an exact two-outcome
    # team-name match before accepting any market.
    if not fixtures_by_event:
        sport_id = cricket_sport_id()
        pagination_key = ""
        for page in range(10):
            params = {"sportIds": sport_id, "liveOnly": "true", "pageSize": "100"}
            if pagination_key:
                params["paginationKey"] = pagination_key
            try:
                payload = get_json("/markets/active", params)
            except Exception as exc:
                LOG.warning("SX live cricket market scan failed page=%d (%s)",
                            page + 1, type(exc).__name__)
                break
            rows = _rows(payload, "markets")
            for market in rows:
                if not isinstance(market, dict):
                    continue
                outcomes = market.get("outcomes")
                if not isinstance(outcomes, list) or len(outcomes) != 2:
                    continue
                labels = [str(x.get("label") or "") for x in outcomes if isinstance(x, dict)]
                if len(labels) != 2 or {norm(labels[0]), norm(labels[1])} != expected:
                    continue
                if str(market.get("status") or "").upper() not in {"LIVE", "ACTIVE"}:
                    continue
                market_type = str(market.get("type") or "").casefold()
                if market_type in {"201", "spread", "total", "over_under", "handicap"}:
                    continue
                market_hash = str(market.get("marketHash") or "").lower()
                if market_hash and market_hash not in seen_hashes:
                    normalized = dict(market)
                    normalized["outcomeOneName"], normalized["outcomeTwoName"] = labels
                    candidates.append(normalized)
                    seen_hashes.add(market_hash)
            data = payload.get("data") if isinstance(payload, dict) else {}
            pagination_key = str((data.get("nextKey") if isinstance(data, dict) else "") or
                                 payload.get("nextKey") or "")
            LOG.info("SX live cricket market scan page=%d rows=%d exactWinnerMarkets=%d hasNext=%s",
                     page + 1, len(rows), len(candidates), bool(pagination_key))
            if not pagination_key:
                break

    for event_id, fixture in fixtures_by_event.items():
        try:
            payload = get_json("/markets/active", {"eventId": event_id, "pageSize": "100"})
        except Exception as exc:
            LOG.warning("SX market lookup failed for event %s (%s)", event_id, type(exc).__name__)
            continue
        for market in _rows(payload, "markets"):
            if not isinstance(market, dict):
                continue
            status = str(market.get("status") or "").upper()
            outcomes = market.get("outcomes")
            if isinstance(outcomes, list):
                labels = [str(x.get("label") or x.get("name") or "") for x in outcomes if isinstance(x, dict)]
            else:
                labels = [
                    str(market.get("outcomeOneName") or market.get("teamOneName") or ""),
                    str(market.get("outcomeTwoName") or market.get("teamTwoName") or ""),
                ]
            if len(labels) < 2 or {norm(labels[0]), norm(labels[1])} != expected:
                continue
            if status not in {"ACTIVE", "LIVE"}:
                continue
            market_type = str(market.get("type") or "").casefold()
            if market_type in {"201", "spread", "total", "over_under", "handicap"}:
                continue
            market_hash = str(market.get("marketHash") or "").lower()
            if market_hash and market_hash not in seen_hashes:
                normalized = dict(market)
                normalized["outcomeOneName"], normalized["outcomeTwoName"] = labels[:2]
                normalized.setdefault("leagueLabel", fixture.get("leagueLabel") or fixture.get("leagueName"))
                candidates.append(normalized)
                seen_hashes.add(market_hash)

    LOG.info("SX direct fixture search fixture=%s v %s exactFixtures=%d exactWinnerMarkets=%d events=%s",
             selection["team_a"], selection["team_b"], len(fixtures_by_event),
             len(candidates), json.dumps(list(fixtures_by_event.keys())))
    if len(candidates) != 1:
        if len(candidates) > 1:
            LOG.error("Ambiguous exact winner markets; suppressing volume for %s v %s",
                      selection["team_a"], selection["team_b"])
        return None
    return candidates[0]

class Telegram:
    def __init__(self):
        self.token = os.environ["CRICKET_TELEGRAM_BOT_TOKEN"]
        self.chat_id = os.environ["CRICKET_TELEGRAM_CHAT_ID"]

    def call(self, method, payload):
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            data=urllib.parse.urlencode(payload).encode(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                result = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Telegram {method} failed: {type(exc).__name__}") from None
        if not result.get("ok"):
            description = str(result.get("description", "unknown Telegram error"))
            if "message is not modified" in description.casefold():
                return {}
            raise RuntimeError(f"Telegram {method} rejected request: {description}")
        return result["result"]

    def send(self, message):
        return int(self.call("sendMessage", {"chat_id": self.chat_id, "text": message,
            "disable_web_page_preview": "true"})["message_id"])

    def edit(self, message_id, message):
        self.call("editMessageText", {"chat_id": self.chat_id, "message_id": message_id,
            "text": message, "disable_web_page_preview": "true"})


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("""CREATE TABLE IF NOT EXISTS sx_cricket_state (
        fixture TEXT PRIMARY KEY, market_hash TEXT NOT NULL, message_id INTEGER,
        last_report REAL, last_a REAL, last_b REAL)""")
    db.commit()
    return db


def report_text(selection, market, volume):
    one_is_a = norm(market["outcomeOneName"]) == norm(selection["team_a"])
    amount_a = float(volume.outcome_one_usdc if one_is_a else volume.outcome_two_usdc)
    amount_b = float(volume.outcome_two_usdc if one_is_a else volume.outcome_one_usdc)
    total = amount_a + amount_b
    stamp = datetime.now(timezone.utc).astimezone(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
    tournament = html.escape(str(market.get("leagueLabel") or "Not provided"))
    return (
        f"Tournament: {tournament}\n"
        f"TOTAL MARKET VOLUME: USDC {total:,.2f}\n\n"
        f"{html.escape(selection['team_a'])}\nUSDC {amount_a:,.2f}\n\n"
        f"{html.escape(selection['team_b'])}\nUSDC {amount_b:,.2f}\n\n"
        f"Trades counted: {volume.trade_count}\nLast update: {stamp}\n"
        "Source: SX Bet public trade tape"
    ), amount_a, amount_b


class Worker:
    def __init__(self, selections, db, telegram):
        self.selections, self.db, self.telegram = selections, db, telegram
        self.markets, self.last_discovery = {}, 0.0

    def discover(self):
        found = {}
        for selection in self.selections:
            fixture = f"{selection['team_a']} v {selection['team_b']}"
            market = discover_market(selection)
            if market:
                found[fixture] = market
                LOG.info("Exact SX market found: %s hash=%s type=%s",
                         fixture, market["marketHash"], market.get("type"))
            else:
                LOG.info("No unique active exact winner market with volume: %s", fixture)
        self.markets, self.last_discovery = found, time.monotonic()

    def process(self, selection):
        fixture = f"{selection['team_a']} v {selection['team_b']}"
        market = self.markets.get(fixture)
        if not market:
            return
        market_hash = str(market["marketHash"]).lower()
        row = self.db.execute(
            "SELECT market_hash,message_id,last_report,last_a,last_b FROM sx_cricket_state WHERE fixture=?",
            (fixture,)).fetchone()
        old_hash, message_id, last_report, last_a, last_b = row or (None, None, None, None, None)
        volume = fetch_market_volume(market_hash, str(market["outcomeOneName"]),
                                     str(market["outcomeTwoName"]))
        if volume.trade_count <= 0:
            LOG.info("No public trades yet; no Telegram volume alert: %s", fixture)
            return
        now = time.time()
        if message_id is not None and last_report is not None and now - float(last_report) < REPORT_SECONDS:
            return
        message, amount_a, amount_b = report_text(selection, market, volume)
        if message_id is None or old_hash != market_hash:
            message_id = self.telegram.send(message)
        else:
            self.telegram.edit(int(message_id), message)
        self.db.execute("""INSERT INTO sx_cricket_state
            (fixture,market_hash,message_id,last_report,last_a,last_b) VALUES (?,?,?,?,?,?)
            ON CONFLICT(fixture) DO UPDATE SET market_hash=excluded.market_hash,
            message_id=excluded.message_id,last_report=excluded.last_report,
            last_a=excluded.last_a,last_b=excluded.last_b""",
            (fixture, market_hash, message_id, now, amount_a, amount_b))
        self.db.commit()
        LOG.info("Telegram volume sent/edited: %s A=%.2f B=%.2f total=%.2f USDC",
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
                        LOG.exception("SX sampling failed safely for %s v %s",
                                      selection["team_a"], selection["team_b"])
            except Exception:
                LOG.exception("SX discovery failed; no estimated volume will be sent.")
            await asyncio.sleep(max(0.1, SAMPLE_SECONDS - (time.monotonic() - started)))


async def main():
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if not os.getenv("CRICKET_TELEGRAM_BOT_TOKEN") or not os.getenv("CRICKET_TELEGRAM_CHAT_ID"):
        raise RuntimeError("Missing cricket Telegram credentials.")
    selections = load_selections()
    LOG.info("SX cricket worker started: fixtures=%d sample=%ss report_edit=%ss discovery=%ss",
             len(selections), SAMPLE_SECONDS, REPORT_SECONDS, DISCOVERY_SECONDS)
    LOG.info("Native USDC stake by exact binary outcome; not Betfair BACK/LAY matched volume.")
    await Worker(selections, init_db(), Telegram()).run()


if __name__ == "__main__":
    asyncio.run(main())
