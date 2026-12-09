import time
import unittest
from unittest.mock import patch

from cricket_monitor import odds_api_worker as worker


class OddsApiSafetyTests(unittest.TestCase):
    def setUp(self):
        worker.MARKET_METADATA_CACHE.clear()
        worker.MARKET_METADATA_CACHE["event-1"] = {
            "market_id": "bfm-internal-market",
            "competition_name": "International League T20",
            "runner_names": sorted(["dubai capitals", "sharjah warriors"]),
        }
        self.selection = {"team_a": "Dubai Capitals", "team_b": "Sharjah Warriorz"}
        self.body = {
            "as_of_ts_ms": int(time.time() * 1000),
            "ttl_seconds": 120,
            "items": [{
                "market_key": "moneyline",
                "market_name": "Match Odds",
                "exchange": "betfair",
                "period": "full time",
                "exchange_market_id": "1.266646766",
                "currency": "GBP",
                "status": "OPEN",
                "total_matched": 300.0,
                "competition_name": "International League T20",
                "selections": [
                    {"selection_name": "Dubai Capitals", "traded_volume": 100.0,
                     "available_to_back": [{"price": 1.9, "size": 10}],
                     "available_to_lay": [{"price": 2.0, "size": 20}]},
                    {"selection_name": "Sharjah Warriors", "traded_volume": 200.0,
                     "available_to_back": [], "available_to_lay": []},
                ],
            }],
        }

    def snapshot(self, body=None):
        with patch.object(worker, "request_json", return_value=(200, body or self.body, {})):
            return worker.snapshot_for(self.selection, "event-1")

    def test_open_market_accepts_exact_verified_market_and_runners(self):
        result = self.snapshot()
        self.assertEqual(result["team_a"], 100.0)
        self.assertEqual(result["team_b"], 200.0)
        self.assertEqual(result["total"], 300.0)

    def test_ignores_non_match_odds_two_runner_markets(self):
        body = dict(self.body)
        other = dict(self.body["items"][0], market_name="To Win the Toss")
        body["items"] = [other, self.body["items"][0]]
        result = self.snapshot(body)
        self.assertEqual(result["market_id"], "1.266646766")
        self.assertEqual(result["total"], 300.0)

    def test_non_gbp_exact_market_is_skipped_without_publishing(self):
        body = dict(self.body)
        body["items"] = [dict(self.body["items"][0], currency="INR")]
        self.assertIsNone(self.snapshot(body))

    def test_gbp_market_wins_over_non_gbp_duplicate(self):
        body = dict(self.body)
        non_gbp = dict(self.body["items"][0], currency="INR")
        body["items"] = [non_gbp, self.body["items"][0]]
        result = self.snapshot(body)
        self.assertEqual(result["market_id"], "1.266646766")
        self.assertEqual(result["total"], 300.0)

    def test_suspended_market_is_not_marked_terminal(self):
        body = self.body.copy()
        body["items"] = [dict(self.body["items"][0], status="SUSPENDED")]
        result = self.snapshot(body)
        self.assertTrue(result["suspended"])
        self.assertFalse(result.get("closed", False))

    def test_closed_market_is_terminal(self):
        body = self.body.copy()
        body["items"] = [dict(self.body["items"][0], status="CLOSED")]
        self.assertTrue(self.snapshot(body)["closed"])

    def test_unknown_status_fails_closed_instead_of_marking_closed(self):
        body = self.body.copy()
        body["items"] = [dict(self.body["items"][0], status="HALTED")]
        with self.assertRaisesRegex(RuntimeError, "Unrecognised market status"):
            self.snapshot(body)

    def test_missing_timestamp_is_rejected(self):
        body = dict(self.body)
        body.pop("as_of_ts_ms")
        body["items"] = [dict(self.body["items"][0])]
        with self.assertRaisesRegex(RuntimeError, "no source timestamp"):
            self.snapshot(body)

    def test_stale_timestamp_is_rejected(self):
        body = dict(self.body)
        body["as_of_ts_ms"] = int((time.time() - 500) * 1000)
        with self.assertRaisesRegex(RuntimeError, "stale"):
            self.snapshot(body)

    def test_provider_market_id_and_betfair_exchange_id_are_not_compared(self):
        result = self.snapshot()
        self.assertEqual(result["market_id"], "1.266646766")
        self.assertEqual(worker.MARKET_METADATA_CACHE["event-1"]["market_id"], "bfm-internal-market")

    def test_duplicate_runner_names_are_rejected(self):
        body = dict(self.body)
        row = self.body["items"][0]
        body["items"] = [dict(row, selections=[
            row["selections"][0],
            dict(row["selections"][1], selection_name="Dubai Capitals"),
        ])]
        self.assertIsNone(self.snapshot(body))

    def test_non_finite_volume_is_rejected(self):
        body = dict(self.body)
        row = self.body["items"][0]
        body["items"] = [dict(row, selections=[
            dict(row["selections"][0], traded_volume=float("nan")),
            row["selections"][1],
        ])]
        with self.assertRaisesRegex(RuntimeError, "finite"):
            self.snapshot(body)

    def test_html_values_are_escaped(self):
        selection = {"team_a": "<b>Team A</b>", "team_b": "Team B"}
        snap = {
            "tournament": "<script>bad</script>", "total": 3.0,
            "team_a": 1.0, "team_b": 2.0,
            "a_back": [], "a_lay": [], "b_back": [], "b_lay": [],
        }
        message = worker.format_report(selection, snap, None)
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;", message)
        self.assertIn("&lt;b&gt;Team A&lt;/b&gt;", message)
        self.assertNotIn("<script>", message)

    def test_event_discovery_follows_pagination(self):
        page1 = (200, {"items": [], "next_cursor": "page-2"}, {})
        page2 = (200, {"items": [{
            "event_id": "event-2", "home_team": "Sharjah Warriors",
            "away_team": "Dubai Capitals", "status": "LIVE", "in_play": True
        }]}, {})
        with patch.object(worker, "request_json", side_effect=[page1, page2]) as req:
            event_id, event = worker.get_event(self.selection)
        self.assertEqual(event_id, "event-2")
        self.assertTrue(event["in_play"])
        self.assertEqual(req.call_count, 2)


if __name__ == "__main__":
    unittest.main()
