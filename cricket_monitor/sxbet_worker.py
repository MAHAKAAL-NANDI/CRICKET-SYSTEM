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
MARKET_SCAN_SECONDS = max(30.0, float(os.getenv("SX_MARKET_SCAN_SECONDS", "60")))
DISCOVERY_SECONDS = max(60.0, float(os.getenv("SX_DISCOVERY_SECONDS", "600")))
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


def _fixture_names(row):
    """Extract participant names from documented fixture fields and nested labels."""
    if not isinstance(row, dict):
        return "", ""
    one = row.get("teamOneName") or row.get("outcomeOneName") or row.get("team1Name")
    two = row.get("teamTwoName") or row.get("outcomeTwoName") or row.get("team2Name")
    if not one or not two:
        outcomes = row.get("outcomes")
        if isinstance(outcomes, list) and len(outcomes) == 2:
            one = one or (outcomes[0].get("label") if isinstance(outcomes[0], dict) else outcomes[0])
            two = two or (outcomes[1].get("label") if isinstance(outcomes[1], dict) else outcomes[1])
    return str(one or "").strip(), str(two or "").strip()


def _event_id(row):
    if not isinstance(row, dict):
        return ""
    for key in ("sportXeventId", "eventId", "eventHash", "fixtureId", "id"):
        value = row.get(key)
        if value:
            return str(value)
    return ""


def _market_outcome_names(market):
    if not isinstance(market, dict):
        return []
    outcomes = market.get("outcomes")
    if isinstance(outcomes, list):
        labels = []
        for outcome in outcomes:
            if isinstance(outcome, dict):
                labels.append(str(outcome.get("label") or outcome.get("name") or outcome.get("outcomeName") or ""))
            else:
                labels.append(str(outcome or ""))
        if len(labels) == 2 and all(labels):
            return labels
    one = market.get("outcomeOneName") or market.get("teamOneName")
    two = market.get("outcomeTwoName") or market.get("teamTwoName")
    return [str(one or ""), str(two or "")] if one and two else []


def discover_market(selection):
    expected = {norm(selection["team_a"]), norm(selection["team_b"])}
    sport_id = cricket_sport_id()
    candidates, seen_hashes = [], set()
    leagues_payload = get_json("/leagues/active", {"sportId": sport_id})
    leagues = _rows(leagues_payload)
    LOG.info("SX active cricket leagues: sportId=%s count=%d", sport_id, len(leagues))
    if not leagues:
        # The active-league index is cached; inspect the full league catalogue
        # as a fallback so newly scheduled cricket fixtures are not missed.
        try:
            leagues = _rows(get_json("/leagues", {"sportId": sport_id}))
            LOG.info("SX full cricket league catalogue fallback: sportId=%s count=%d",
                     sport_id, len(leagues))
        except Exception as exc:
            LOG.warning("SX full cricket league catalogue failed (%s)", type(exc).__name__)

    for league in leagues:
        if not isinstance(league, dict):
            continue
        league_id = league.get("leagueId") or league.get("id")
        if league_id is None:
            continue
        league_id = str(league_id)
        try:
            fixture_payload = get_json("/fixture/active", {"leagueId": league_id})
        except Exception as exc:
            LOG.warning("SX active fixture lookup failed leagueId=%s (%s)",
                        league_id, type(exc).__name__)
            continue
        fixtures = _rows(fixture_payload)
        LOG.info("SX active fixtures leagueId=%s label=%s rows=%d teams=%s",
                 league_id, str(league.get("label") or league.get("name") or ""), len(fixtures),
                 ["/".join(_fixture_names(row)) for row in fixtures if isinstance(row, dict)])

        matching_events = []
        for fixture in fixtures:
            if not isinstance(fixture, dict):
                continue
            one, two = _fixture_names(fixture)
            event_id = _event_id(fixture)
            if event_id and {norm(one), norm(two)} == expected:
                matching_events.append((event_id, fixture))
        # Some fixture catalogue versions omit participant fields. In that
        # case still inspect markets for this league and validate their exact
        # binary outcome names before accepting anything.
        market_payloads = []
        for event_id, fixture in matching_events:
            try:
                market_payloads.append((fixture, get_json("/markets/active",
                    {"eventId": event_id, "pageSize": "100"})))
            except Exception as exc:
                LOG.warning("SX event market lookup failed eventId=%s (%s)",
                            event_id, type(exc).__name__)
        if not matching_events:
            try:
                market_payloads.append((league, get_json("/markets/active",
                    {"leagueId": league_id, "pageSize": "100"})))
            except Exception as exc:
                LOG.warning("SX league market lookup failed leagueId=%s (%s)",
                            league_id, type(exc).__name__)

        for parent, payload in market_payloads:
            for market in _rows(payload, "markets"):
                if not isinstance(market, dict):
                    continue
                labels = _market_outcome_names(market)
                if len(labels) != 2 or {norm(labels[0]), norm(labels[1])} != expected:
                    continue
                status = str(market.get("status") or "").upper()
                if status not in {"LIVE", "ACTIVE"}:
                    continue
                market_hash = str(market.get("marketHash") or "").lower()
                if not market_hash or market_hash in seen_hashes:
                    continue
                market_type = str(market.get("type") or "").casefold()
                if market_type in {"201", "spread", "total", "over_under", "handicap"}:
                    continue
                normalized = dict(market)
                normalized["outcomeOneName"], normalized["outcomeTwoName"] = labels
                normalized.setdefault("leagueLabel",
                    parent.get("leagueLabel") or parent.get("label") or parent.get("leagueName"))
                candidates.append(normalized)
                seen_hashes.add(market_hash)

    # The active-leagues index is cached and can omit a sport even while
    # an in-play market exists. Fall back to the live active-market catalogue,
    # paginating it and filtering locally by the resolved Cricket sport ID.
    if not candidates:
        pagination_key = None
        scanned = 0
        for page in range(100):
            # Scan the complete active feed and filter by sport locally. The
            # sportIds filter has returned empty results despite listed fixtures.
            # Omitting liveOnly includes pre-match and in-play active markets.
            params = {"pageSize": "100"}
            if pagination_key:
                params["paginationKey"] = pagination_key
            try:
                payload = get_json("/markets/active", params)
            except Exception as exc:
                LOG.warning("SX direct live-market fallback failed page=%d (%s)",
                            page + 1, type(exc).__name__)
                break
            markets = _rows(payload, "markets")
            scanned += len(markets)
            for market in markets:
                if not isinstance(market, dict):
                    continue
                if str(market.get("sportId", "")) != str(sport_id):
                    continue
                labels = _market_outcome_names(market)
                if len(labels) != 2 or {norm(labels[0]), norm(labels[1])} != expected:
                    continue
                if str(market.get("status") or "").upper() not in {"LIVE", "ACTIVE"}:
                    continue
                market_hash = str(market.get("marketHash") or "").lower()
                if not market_hash or market_hash in seen_hashes:
                    continue
                market_type = str(market.get("type") or "").casefold()
                if market_type in {"201", "spread", "total", "over_under", "handicap"}:
                    continue
                normalized = dict(market)
                normalized["outcomeOneName"], normalized["outcomeTwoName"] = labels
                candidates.append(normalized)
                seen_hashes.add(market_hash)
            data = payload.get("data") if isinstance(payload, dict) else None
            pagination_key = data.get("nextKey") if isinstance(data, dict) else None
            if not pagination_key:
                break
        LOG.info("SX direct live-market fallback: sportId=%s scanned=%d exactWinnerMarkets=%d",
                 sport_id, scanned, len(candidates))

    LOG.info("SX league→fixture→market discovery fixture=%s v %s leagues=%d exactWinnerMarkets=%d",
             selection["team_a"], selection["team_b"], len(leagues), len(candidates))
    if len(candidates) != 1:
        if len(candidates) > 1:
            LOG.error("Ambiguous exact winner markets; suppressing volume for %s v %s",
                      selection["team_a"], selection["team_b"])
        return None
    return candidates[0]


def discover_active_market(selection):
    """Fast exact-match scan of all active Cricket markets, including pre-match."""
    expected = {norm(selection["team_a"]), norm(selection["team_b"])}
    sport_id = cricket_sport_id()
    candidates, seen_hashes = [], set()
    pagination_key = None
    scanned = 0
    for page in range(100):
        params = {"sportIds": str(sport_id), "pageSize": "100"}
        if pagination_key:
            params["paginationKey"] = pagination_key
        payload = get_json("/markets/active", params)
        markets = _rows(payload, "markets")
        scanned += len(markets)
        for market in markets:
            if not isinstance(market, dict):
                continue
            market_sport = market.get("sportId")
            if market_sport is not None and str(market_sport) != str(sport_id):
                continue
            labels = _market_outcome_names(market)
            if len(labels) != 2 or {norm(labels[0]), norm(labels[1])} != expected:
                continue
            if str(market.get("status") or "").upper() not in {"LIVE", "ACTIVE"}:
                continue
            market_hash = str(market.get("marketHash") or "").lower()
            if not market_hash or market_hash in seen_hashes:
                continue
            market_type = str(market.get("type") or "").casefold()
            if market_type in {"201", "spread", "total", "over_under", "handicap"}:
                continue
            normalized = dict(market)
            normalized["outcomeOneName"], normalized["outcomeTwoName"] = labels
            candidates.append(normalized)
            seen_hashes.add(market_hash)
        data = payload.get("data") if isinstance(payload, dict) else None
        pagination_key = data.get("nextKey") if isinstance(data, dict) else None
        if not pagination_key:
            break
    LOG.info("SX minute market scan: sportId=%s scanned=%d exactWinnerMarkets=%d fixture=%s v %s",
             sport_id, scanned, len(candidates), selection["team_a"], selection["team_b"])
    return candidates[0] if len(candidates) == 1 else None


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
        self.markets, self.last_discovery, self.last_market_scan = {}, 0.0, 0.0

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

    def scan_active_markets(self):
        found = {}
        for selection in self.selections:
            fixture = f"{selection['team_a']} v {selection['team_b']}"
            try:
                market = discover_active_market(selection)
                if market:
                    found[fixture] = market
                    LOG.info("Active SX cricket market confirmed: %s hash=%s",
                             fixture, market["marketHash"])
                else:
                    LOG.info("No unique active exact winner market yet: %s", fixture)
            except Exception:
                LOG.exception("SX minute market scan failed safely for %s", fixture)
        self.markets, self.last_market_scan = found, time.monotonic()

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
                if not self.last_market_scan or started - self.last_market_scan >= MARKET_SCAN_SECONDS:
                    await asyncio.to_thread(self.scan_active_markets)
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
    LOG.info("SX cricket worker started: fixtures=%d sample=%ss report_edit=%ss market_scan=%ss catalogue_refresh=%ss",
             len(selections), SAMPLE_SECONDS, REPORT_SECONDS, MARKET_SCAN_SECONDS, DISCOVERY_SECONDS)
    LOG.info("Native USDC stake by exact binary outcome; not Betfair BACK/LAY matched volume.")
    await Worker(selections, init_db(), Telegram()).run()


if __name__ == "__main__":
    asyncio.run(main())
