import sqlite3
import time
import unittest
from unittest.mock import patch

from cricket_monitor.odds_api_worker import Worker, currency_prefix, parse_timestamp


def market(name="Match Odds", age=2, currency="AUD", include_draw=False, traded=True, status="open"):
    selections = [
        {"selection_name": "Dubai Capitals", "traded_volume": 125.5 if traded else None,
         "available_to_back": [{"price": 2.1, "size": 10}],
         "available_to_lay": [{"price": 2.12, "size": 12}]},
        {"selection_name": "Gulf Giants", "traded_volume": 200.25,
         "available_to_back": [{"price": 1.9, "size": 8}],
         "available_to_lay": [{"price": 1.92, "size": 9}]},
    ]
    if include_draw:
        selections.append({"selection_name": "The Draw", "traded_volume": 20.0})
    return {
        "exchange": "betfair",
        "market_name": name,
        "period": "full time",
        "status": status,
        "in_play": True,
        "currency": currency,
        "observed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - age)),
        "exchange_market_id": "1.234",
        "selections": selections,
    }


class OddsApiWorkerTests(unittest.TestCase):
    def setUp(self):
        self.selection = {"team_a": "Dubai Capitals", "team_b": "Gulf Giants"}
        self.worker = Worker([self.selection], sqlite3.connect(":memory:"), object())

    def snapshot(self, item):
        with patch("cricket_monitor.odds_api_worker.request_json",
                   return_value={"items": [item]}):
            return self.worker.snapshot(self.selection, "event-1")

    def test_two_runner_match_odds_uses_runner_traded_volume(self):
        result = self.snapshot(market())
        self.assertEqual(result["team_a"], 125.5)
        self.assertEqual(result["team_b"], 200.25)
        self.assertEqual(result["total"], 325.75)
        self.assertEqual(result["currency"], "AUD")

    def test_three_way_match_odds_excludes_draw(self):
        result = self.snapshot(market(include_draw=True))
        self.assertEqual(result["total"], 325.75)

    def test_wrong_market_name_is_rejected(self):
        self.assertIsNone(self.snapshot(market(name="Match Odds Including Tie")))

    def test_stale_market_is_rejected(self):
        self.assertIsNone(self.snapshot(market(age=1900)))

    def test_market_older_than_180_seconds_is_rejected(self):
        self.assertIsNone(self.snapshot(market(age=181)))

    def test_suspended_market_is_suppressed_not_marked_terminal(self):
        self.assertIsNone(self.snapshot(market(status="suspended")))

    def test_unknown_market_status_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "Unrecognised Betfair market status"):
            self.snapshot(market(status="halted"))

    def test_missing_market_id_is_rejected(self):
        item = market()
        item.pop("exchange_market_id")
        self.assertIsNone(self.snapshot(item))

    def test_missing_runner_volume_is_rejected(self):
        self.assertIsNone(self.snapshot(market(traded=False)))

    def test_currency_is_never_relabelled(self):
        self.assertEqual(currency_prefix("GBP"), "£")
        self.assertEqual(currency_prefix("AUD"), "A$")
        self.assertEqual(currency_prefix("USD"), "$")

    def test_total_reconciles_to_rounded_team_values(self):
        item = market()
        item["selections"][0]["traded_volume"] = 1.004
        item["selections"][1]["traded_volume"] = 2.004
        result = self.snapshot(item)
        self.assertEqual(result["team_a"], 1.00)
        self.assertEqual(result["team_b"], 2.00)
        self.assertEqual(result["total"], 3.00)

    def test_telegram_report_uses_requested_compact_format(self):
        snap = {
            "currency": "GBP", "total": 325.75, "team_a": 125.50, "team_b": 200.25,
            "a_back": [(2.18, 8.36), (2.16, 15.10), (2.14, 25.81)],
            "a_lay": [(2.20, 7.16), (2.24, 19.73), (2.26, 52.40)],
            "b_back": [(1.84, 284.51), (1.83, 21.11), (1.82, 103.83)],
            "b_lay": [(1.85, 26.10), (1.86, 41.51), (1.98, 61.33)],
            "source_age": 28,
            "tournament": "International League T20",
        }
        message = self.worker.report_text(self.selection, snap, None)
        self.assertIn("TOTAL VOLUME  = £325.75", message)
        self.assertIn("  BACK: 2.18  LAY: 2.20", message)
        self.assertIn("  BACK: 1.84  LAY: 1.85", message)
        self.assertIn("🔴 Matched: £125.50  (change: +£0.00)", message)
        self.assertIn("🔴 Matched: £200.25  (change: +£0.00)", message)
        self.assertIn("Last update:", message)
        self.assertNotIn("Source data age:", message)
        self.assertNotIn(" | ", message)
        self.assertNotIn(" (£", message)

    def test_timestamp_parser_accepts_iso_and_milliseconds(self):
        self.assertIsNotNone(parse_timestamp("2026-12-10T12:00:00Z"))
        self.assertIsNotNone(parse_timestamp(1765370000000))


if __name__ == "__main__":
    unittest.main()
