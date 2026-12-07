import sqlite3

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
    assert result == ("event-1", "1.234", "ILT20", 125.5, 98.25, "OPEN")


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
    assert result[-1] == "OPEN"
