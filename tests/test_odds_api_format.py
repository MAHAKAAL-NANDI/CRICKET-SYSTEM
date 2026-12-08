import unittest

from cricket_monitor.odds_api_worker import fmt_levels, format_report


class OddsApiTelegramFormatTests(unittest.TestCase):
    def test_back_and_lay_show_prices_without_available_sizes(self):
        levels = [(1.91, 500.0), (1.92, 250.0), (1.93, 100.0)]
        self.assertEqual(fmt_levels(levels), "1.91 | 1.92 | 1.93")

    def test_report_matches_requested_notification_layout(self):
        selection = {"team_a": "Dubai Capitals", "team_b": "Sharjah Warriorz"}
        snapshot = {
            "tournament": "International League T20",
            "total": 77421629.94,
            "team_a": 937897.23,
            "team_b": 76483732.71,
            "a_back": [(1.91, 100.0)],
            "a_lay": [(1.92, 200.0)],
            "b_back": [(2.10, 300.0)],
            "b_lay": [(2.12, 400.0)],
        }
        message = format_report(selection, snapshot, (930619.94, 75350600.38))
        self.assertTrue(message.startswith(
            "Tournament: International League T20\nTOTAL VOLUME  = £77,421,629.94\n\n"
        ))
        self.assertIn("Dubai Capitals\n  <b>BACK:</b> 1.91\n  <b>LAY:</b> 1.92\n", message)
        self.assertIn("  🔴 Matched: £937,897.23  (change: +£7,277.29)", message)
        self.assertIn("Sharjah Warriorz\n  <b>BACK:</b> 2.10\n  <b>LAY:</b> 2.12\n", message)
        self.assertIn("  🔴 Matched: £76,483,732.71  (change: +£1,133,132.33)", message)
        self.assertNotIn("£100.00", message)
        self.assertNotIn("Market status:", message)
        self.assertIn("Last update: ", message)
        self.assertTrue(message.rstrip().endswith("IST"))


if __name__ == "__main__":
    unittest.main()
