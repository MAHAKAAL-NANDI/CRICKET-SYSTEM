import asyncio
import json

import pytest

from cricket_monitor.betfair_adapter import (
    BetfairError,
    BetfairMarketSource,
    parse_market_book,
)
from cricket_monitor.models import MarketSnapshot
from cricket_monitor.report import format_report


def test_parser_accepts_only_explicit_market_level_total_matched():
    snap = parse_market_book(
        [{"status": "OPEN", "totalMatched": 12500.5,
          "runners": [{"totalMatched": 9000}, {"totalMatched": 3500.5}]}],
        event_name="Team A v Team B",
    )
    assert snap.total_matched == 12500.5
    assert snap.runners == ()


@pytest.mark.parametrize("value", [None, "120", -1, float("inf"), True, {}])
def test_parser_does_not_infer_or_accept_invalid_market_total(value):
    snap = parse_market_book(
        [{"status": "OPEN", "totalMatched": value,
          "runners": [{"totalMatched": 999999}]}],
        event_name="A v B",
    )
    assert snap.total_matched is None


def test_parser_rejects_missing_status_and_ambiguous_books():
    with pytest.raises(BetfairError):
        parse_market_book([{"totalMatched": 12}], event_name="A v B")
    with pytest.raises(BetfairError):
        parse_market_book([], event_name="A v B")
    with pytest.raises(BetfairError):
        parse_market_book([{"status": "OPEN"}, {"status": "OPEN"}], event_name="A v B")


def test_report_shows_one_market_total_only():
    snap = MarketSnapshot("A v B", "OPEN", 850000, ())
    text = format_report(snap, "A", "B")
    assert "MARKET TOTAL MATCHED: ₹850,000.00" in text
    assert "RUNNER" not in text
    assert "BACK" not in text
    assert "LAY" not in text
    assert "A =" not in text
    assert "B =" not in text


def test_missing_market_total_is_never_replaced_by_runner_values():
    snap = MarketSnapshot("A v B", "OPEN", None, ())
    text = format_report(snap, "A", "B")
    assert "N/A (field not supplied by source)" in text
    assert "0.00" not in text


def test_betfair_source_requires_all_credentials_and_market_identity():
    with pytest.raises(BetfairError, match="BETFAIR_APP_KEY"):
        BetfairMarketSource("", "session", "1.2", "A v B")


def test_request_is_read_only_and_uses_market_id_only():
    captured = {}

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self):
            return json.dumps([{"jsonrpc": "2.0", "result": [
                {"status": "OPEN", "totalMatched": 321.0, "runners": []}
            ], "id": 1}]).encode()

    def opener(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return Response()

    source = BetfairMarketSource("app", "session", "1.234", "A v B", opener=opener)
    snap = asyncio.run(source.snapshot())
    body = json.loads(captured["request"].data)
    assert body[0]["method"] == "SportsAPING/v1.0/listMarketBook"
    assert body[0]["params"] == {"marketIds": ["1.234"]}
    assert captured["request"].get_method() == "POST"
    assert snap.total_matched == 321.0
