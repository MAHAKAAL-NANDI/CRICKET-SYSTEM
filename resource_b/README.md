# Resource B — Confirmed-completion cleanup

Runs a dry-run preview first. It removes only an exact tournament/player pair when Skyfair247's feed shows a terminal best-of-three set count and does not indicate the match is live. Missing, ambiguous, malformed, or still-live matches are retained. Every removal is written to `completed_results.json`.
