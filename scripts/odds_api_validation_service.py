"""Isolated Railway validation loop for Odds-API.net. No Telegram or production writes."""
import time
from odds_api_readonly_probe import main

INTERVAL_SECONDS = 60

while True:
    print("ODDS_API_VALIDATION_CYCLE=START", flush=True)
    try:
        result = main()
        print(f"ODDS_API_VALIDATION_CYCLE_RESULT={result}", flush=True)
    except Exception as exc:
        # Never print exception text because a transport exception may include a URL.
        print(f"ODDS_API_VALIDATION_CYCLE_ERROR={type(exc).__name__}", flush=True)
    time.sleep(INTERVAL_SECONDS)
