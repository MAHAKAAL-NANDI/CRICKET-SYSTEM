import asyncio
import sqlite3
import time

from cricket_monitor.betfair_worker import Event, Worker, row_key


class TelegramStub:
    def send(self, text):
        return 1
    def edit(self, message_id, text):
        pass


def make_worker():
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE TABLE match_state (
        fixture TEXT PRIMARY KEY, event_id TEXT, market_id TEXT,
        message_id INTEGER, last_a REAL, last_b REAL,
        baseline_a REAL, baseline_b REAL, last_report REAL,
        status TEXT, closed INTEGER NOT NULL DEFAULT 0
    )""")
    return Worker(db, [{"team_a": "MI Emirates", "team_b": "Sharjah Warriors"}], TelegramStub())


def runner(name, runner_id, matched, market="1.234"):
    return {
        "marketId": market, "marketType": "MATCH_ODDS", "runner": name,
        "runnerId": runner_id, "handicap": 0, "matched": matched,
        "backOdds": 1.85 if runner_id == 1 else 2.10,
        "backSize": 125.0, "layOdds": 1.87 if runner_id == 1 else 2.12,
        "laySize": 98.0,
    }


def test_row_key_normalizes_zero_handicap():
    assert row_key(runner("A", 1, 10)) == ("1.234", "1", "0")


def test_exact_team_runner_volumes_are_separate_and_status_gated():
    worker = make_worker()
    ev = Event(
        head={"team1": "MI Emirates", "team2": "Sharjah Warriors", "sport": "cricket", "tournament": "ILT20"},
        rows={
            row_key(runner("MI Emirates", 1, 125.5)): runner("MI Emirates", 1, 125.5),
            row_key(runner("Sharjah Warriors", 2, 98.25)): runner("Sharjah Warriors", 2, 98.25),
        },
        statuses={"1.234": "OPEN"},
    )
    worker.book["event-1"] = ev
    result = worker.selected_snapshot(worker.selections[0])
    assert result == ("event-1", "1.234", "ILT20", 125.5, 98.25, "OPEN", "live",
                    1.85, 125.0, 1.87, 98.0, 2.10, 125.0, 2.12, 98.0, "1", "2", [], [], [], [])


def test_refuses_three_runner_or_ambiguous_match_odds_market():
    worker = make_worker()
    rows = [
        runner("MI Emirates", 1, 125.5),
        runner("Sharjah Warriors", 2, 98.25),
        runner("The Draw", 3, 4.0),
    ]
    ev = Event(
        head={"team1": "MI Emirates", "team2": "Sharjah Warriors", "sport": "cricket"},
        rows={row_key(r): r for r in rows},
        statuses={"1.234": "OPEN"},
    )
    worker.book["event-1"] = ev
    assert worker.selected_snapshot(worker.selections[0]) is None


def test_market_status_is_taken_from_delta_market_not_event_global():
    worker = make_worker()
    a = runner("MI Emirates", 1, 10)
    b = runner("Sharjah Warriors", 2, 20)
    worker.apply_delta({
        "type": "delta",
        "events": {
            "event-1": {
                "head": {"team1": "MI Emirates", "team2": "Sharjah Warriors", "sport": "cricket"},
                "rows": [a, b],
                "status": "OPEN",
                "inPlay": True,
            }
        },
        "removed": [],
    })
    result = worker.selected_snapshot(worker.selections[0])
    assert result is not None
    assert result[5] == "OPEN"
    assert result[6] == "live"



def test_prematch_snapshot_is_kept_separate_and_selected_until_live_event_arrives():
    worker = make_worker()
    a = runner("MI Emirates", 1, 725.0, market="1.555")
    b = runner("Sharjah Warriors", 2, 1710.0, market="1.555")
    worker.apply_snapshot({
        "type": "snapshot",
        "feed": "prematch",
        "liveMap": {
            "prematch-event": {
                "team1": "MI Emirates",
                "team2": "Sharjah Warriors",
                "sport": "cricket",
                "tournament": "ILT20",
                "markets": [a, b],
            }
        },
    })
    worker.apply_delta({
        "type": "delta",
        "feed": "prematch",
        "events": {
            "prematch-event": {
                "rows": [a, b],
                "status": "OPEN",
            }
        },
        "removed": [],
    })
    result = worker.selected_snapshot(worker.selections[0])
    assert result == (
        "prematch-event", "1.555", "ILT20", 725.0, 1710.0, "OPEN", "prematch",
        1.85, 125.0, 1.87, 98.0, 2.10, 125.0, 2.12, 98.0, "1", "2", [], [], [], []
    )
    assert "prematch:prematch-event" in worker.book


def test_live_market_takes_priority_over_prematch_copy():
    worker = make_worker()
    for feed, event_id, market_id, a_value, b_value in (
        ("prematch", "event-pre", "1.555", 700.0, 1700.0),
        ("live", "event-live", "1.777", 750.0, 1750.0),
    ):
        a = runner("MI Emirates", 1, a_value, market=market_id)
        b = runner("Sharjah Warriors", 2, b_value, market=market_id)
        worker.apply_snapshot({
            "type": "snapshot",
            "feed": feed,
            "liveMap": {
                event_id: {
                    "team1": "MI Emirates",
                    "team2": "Sharjah Warriors",
                    "sport": "cricket",
                    "markets": [a, b],
                }
            },
        })
        worker.apply_delta({
            "type": "delta",
            "feed": feed,
            "events": {event_id: {"rows": [a, b], "status": "OPEN"}},
            "removed": [],
        })
    result = worker.selected_snapshot(worker.selections[0])
    assert result[0] == "event-live"
    assert result[1] == "1.777"
    assert result[3:5] == (750.0, 1750.0)
    assert result[6] == "live"


def test_removed_rows_normalize_zero_handicap_and_preserve_market_status():
    worker = make_worker()
    a = runner("MI Emirates", 1, 10)
    b = runner("Sharjah Warriors", 2, 20)
    worker.apply_delta({
        "type": "delta",
        "feed": "prematch",
        "events": {
            "event-1": {
                "new": True,
                "head": {
                    "team1": "MI Emirates",
                    "team2": "Sharjah Warriors",
                    "sport": "cricket",
                },
                "rows": [a, b],
            }
        },
        "removed": [],
    })
    worker.apply_delta({
        "type": "delta",
        "feed": "prematch",
        "events": {
            "event-1": {
                "removedRows": ["1.234 1 0.0", "1.234 2 0"],
                "status": "CLOSED",
            }
        },
        "removed": [],
    })
    ev = worker.book["prematch:event-1"]
    assert ev.rows == {}
    assert ev.statuses["1.234"] == "CLOSED"



def test_fresh_prematch_snapshot_reports_runner_amounts_even_before_status_delta():
    class TelegramCapture:
        def __init__(self):
            self.sent = []
            self.edited = []

        def send(self, text):
            self.sent.append(text)
            return 77

        def edit(self, message_id, text):
            self.edited.append((message_id, text))

    worker = make_worker()
    capture = TelegramCapture()
    worker.telegram = capture
    a = runner("MI Emirates", 1, 724.65, market="1.555")
    b = runner("Sharjah Warriors", 2, 1710.47, market="1.555")
    worker.apply_snapshot({
        "type": "snapshot",
        "feed": "prematch",
        "liveMap": {
            "event-pre": {
                "team1": "MI Emirates",
                "team2": "Sharjah Warriors",
                "sport": "cricket",
                "tournament": "ILT20",
                "markets": [a, b],
            }
        },
    })
    worker.last_frame = time.monotonic()
    asyncio.run(worker.sample_and_report())
    assert len(capture.sent) == 1
    message = capture.sent[0]
    assert message.startswith("Tournament: ILT20\nTOTAL VOLUME  = £2,435.12\n\n")
    assert "MI Emirates\n  BACK: 1.85  LAY: 1.87\n  🔴 Matched: £724.65  (change: +£0.00)" in message
    assert "Sharjah Warriors\n  BACK: 2.10  LAY: 2.12\n  🔴 Matched: £1,710.47  (change: +£0.00)" in message
    assert "PAIRED AVAILABLE LIQUIDITY" not in message
    assert "Market status:" not in message
    assert "Available:" not in message
    assert "Last update: " in message
    assert message.rstrip().endswith("IST")
    assert capture.edited == []



def test_explicit_sharjah_franchise_rename_alias_maps_exact_runner_identity():
    worker = make_worker()
    ev = Event(
        head={"team1": "MI Emirates", "team2": "Sharjah Warriorz", "sport": "cricket", "tournament": "ILT20"},
        rows={
            row_key(runner("MI Emirates", 1, 125.5)): runner("MI Emirates", 1, 125.5),
            row_key(runner("Sharjah Warriorz", 2, 98.25)): runner("Sharjah Warriorz", 2, 98.25),
        },
        statuses={"1.234": "OPEN"},
    )
    worker.book["event-rename"] = ev
    result = worker.selected_snapshot(worker.selections[0])
    assert result is not None
    assert result[3:5] == (125.5, 98.25)


def test_sharjah_alias_does_not_allow_abbreviated_or_prefix_runner_names():
    worker = make_worker()
    ev = Event(
        head={"team1": "MI Emirates", "team2": "Sharjah Warriors", "sport": "cricket"},
        rows={
            row_key(runner("MI Emirates", 1, 125.5)): runner("MI Emirates", 1, 125.5),
            row_key(runner("Sharjah War", 2, 98.25)): runner("Sharjah War", 2, 98.25),
        },
        statuses={"1.234": "OPEN"},
    )
    worker.book["event-prefix"] = ev
    assert worker.selected_snapshot(worker.selections[0]) is None


def test_fresh_rest_live_snapshot_is_reported_without_websocket_market_status():
    class TelegramCapture:
        def __init__(self):
            self.sent = []
            self.edited = []

        def send(self, text):
            self.sent.append(text)
            return 88

        def edit(self, message_id, text):
            self.edited.append((message_id, text))

    worker = make_worker()
    capture = TelegramCapture()
    worker.telegram = capture
    worker.db.executescript("""
        CREATE TABLE live_observations (
            fixture TEXT NOT NULL, observed_at INTEGER NOT NULL, market_id TEXT NOT NULL,
            team_a_matched REAL NOT NULL, team_b_matched REAL NOT NULL,
            team_a_back_ladder TEXT NOT NULL, team_a_lay_ladder TEXT NOT NULL,
            team_b_back_ladder TEXT NOT NULL, team_b_lay_ladder TEXT NOT NULL,
            PRIMARY KEY (fixture, observed_at)
        );
        CREATE TABLE live_sessions (
            fixture TEXT PRIMARY KEY, started_at INTEGER NOT NULL, market_id TEXT NOT NULL
        );
    """)
    a = runner("MI Emirates", 1, 1250.25)
    b = runner("Sharjah Warriors", 2, 975.75)
    worker.apply_snapshot({
        "type": "snapshot",
        "feed": "live",
        "liveMap": {
            "live-event": {
                "team1": "MI Emirates",
                "team2": "Sharjah Warriors",
                "sport": "cricket",
                "tournament": "ILT20",
                "markets": [a, b],
            }
        },
    })
    # REST livemap exposes runner matched totals but not the WS market-status
    # envelope. The fresh live-feed membership is the live signal.
    worker.last_frame = time.monotonic()
    worker.graph_probed.add(("1.234", "1", "2"))
    asyncio.run(worker.sample_and_report())
    assert len(capture.sent) == 1
    assert "TOTAL VOLUME  = £2,226.00" in capture.sent[0]
    assert "Matched: £1,250.25" in capture.sent[0]
    assert "Matched: £975.75" in capture.sent[0]
    assert "Last update: " in capture.sent[0]
    assert worker.db.execute("SELECT COUNT(*) FROM live_sessions").fetchone()[0] == 1
