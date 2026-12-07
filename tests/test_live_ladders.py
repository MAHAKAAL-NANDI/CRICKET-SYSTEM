import unittest

from cricket_monitor.betfair_worker import format_ladder, ladder_total, normalize_ladder


class LadderTests(unittest.TestCase):
    def test_normalizes_up_to_three_valid_levels(self):
        raw = [[2.1, 100], [2.08, 200], [2.06, 300], [2.04, 400]]
        self.assertEqual(
            normalize_ladder(raw),
            [(2.1, 100.0), (2.08, 200.0), (2.06, 300.0)],
        )

    def test_rejects_invalid_levels(self):
        self.assertEqual(
            normalize_ladder([[0, 10], [2.0, -1], ["bad", 4], [1.9, 5]]),
            [(1.9, 5.0)],
        )

    def test_ladder_total_is_available_size_only(self):
        levels = normalize_ladder([[2.1, 100], [2.08, 200], [2.06, 300]])
        self.assertEqual(ladder_total(levels), 600.0)

    def test_format_shows_price_and_size(self):
        levels = normalize_ladder([[2.1, 100], [2.08, 200]])
        self.assertEqual(format_ladder(levels), "2.10 (£100.00) | 2.08 (£200.00)")

    def test_empty_ladder_is_explicit(self):
        self.assertEqual(format_ladder([]), "No offer")


if __name__ == "__main__":
    unittest.main()
