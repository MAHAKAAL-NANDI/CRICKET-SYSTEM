import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cricket_monitor.odds_api_worker import load_selections


class OperatorSelectionConfigTests(unittest.TestCase):
    def test_empty_list_waits_for_operator_instead_of_auto_selecting_fixtures(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "selected_matches.json"
            path.write_text(json.dumps({"matches": []}), encoding="utf-8")
            with patch.dict(os.environ, {"SELECTION_FILE": str(path)}):
                self.assertEqual(load_selections(), [])

    def test_one_or_two_exact_operator_fixtures_are_accepted(self):
        fixtures = [
            {"team_a": "Mumbai Indians", "team_b": "Chennai Super Kings"},
            {"team_a": "Sydney Sixers", "team_b": "Brisbane Heat"},
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "selected_matches.json"
            path.write_text(json.dumps({"matches": fixtures}), encoding="utf-8")
            with patch.dict(os.environ, {"SELECTION_FILE": str(path)}):
                self.assertEqual(load_selections(), fixtures)

    def test_more_than_two_fixtures_are_rejected(self):
        fixtures = [
            {"team_a": "A", "team_b": "B"},
            {"team_a": "C", "team_b": "D"},
            {"team_a": "E", "team_b": "F"},
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "selected_matches.json"
            path.write_text(json.dumps({"matches": fixtures}), encoding="utf-8")
            with patch.dict(os.environ, {"SELECTION_FILE": str(path)}):
                with self.assertRaises(RuntimeError):
                    load_selections()

    def test_duplicate_or_invalid_sides_are_rejected(self):
        fixtures = [{"team_a": "Sydney Sixers", "team_b": "Sydney Sixers"}]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "selected_matches.json"
            path.write_text(json.dumps({"matches": fixtures}), encoding="utf-8")
            with patch.dict(os.environ, {"SELECTION_FILE": str(path)}):
                with self.assertRaises(RuntimeError):
                    load_selections()


if __name__ == "__main__":
    unittest.main()
