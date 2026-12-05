#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required. Install python3 and python3-venv first." >&2
  exit 1
fi

python3 - <<'PY'
import json
from pathlib import Path

cfg = json.loads(Path("config/target_event.json").read_text())
if cfg.get("polling_enabled") is not False:
    raise SystemExit("Refusing preflight: polling must remain disabled.")
if cfg.get("telegram_market_updates_enabled") is not False:
    raise SystemExit("Refusing preflight: recurring Telegram updates must remain disabled.")
if not str(cfg.get("status", "")).startswith("BLOCKED_"):
    raise SystemExit("Refusing preflight: source readiness must remain explicitly blocked.")
print("Safety gate verified: live polling and recurring Telegram updates are disabled.")
PY

python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check --upgrade pip
.venv/bin/python -m pip install --disable-pip-version-check pytest
.venv/bin/python -m compileall -q cricket_monitor
.venv/bin/python -m pytest -q

echo
echo "Preflight passed. This does NOT start a live monitor."
echo "A verified provider adapter and end-to-end market test are still required."
