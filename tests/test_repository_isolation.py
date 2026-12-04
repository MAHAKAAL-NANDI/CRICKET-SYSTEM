from pathlib import Path


def test_repository_tree_contains_no_tennis_application_or_workflow():
    forbidden = [
        Path("skyfair247_alert.py"),
        Path("skyfair247_source.py"),
        Path("Matches.txt"),
        Path(".github/workflows/tennis-alert.yml"),
        Path(".github/workflows/cleanup-completed-matches.yml"),
        Path(".github/workflows/process-matches.yml"),
    ]
    assert not [str(path) for path in forbidden if path.exists()]
