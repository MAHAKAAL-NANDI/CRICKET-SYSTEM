"""Read-only Skyfair247 Match Odds market and available-liquidity adapter."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from .models import MarketSnapshot, RunnerLiquidity, RunnerVolume


class SkyfairDataError(RuntimeError):
    """Raised when the public Skyfair page cannot verify a safe market snapshot."""


def _ladder_available(levels, label: str) -> float:
    """Sum available size across explicit [price, size] or size-bearing levels."""
    if levels is None:
        raise SkyfairDataError(f"Skyfair {label} ladder is missing.")
    if not isinstance(levels, list):
        raise SkyfairDataError(f"Skyfair {label} ladder is not a list.")
    total = Decimal("0")
    for level in levels:
        size = None
        if isinstance(level, (list, tuple)) and len(level) >= 2:
            size = level[1]
        elif isinstance(level, dict):
            for key in ("size", "amount", "available", "volume"):
                if key in level:
                    size = level[key]
                    break
        if size is None:
            raise SkyfairDataError(f"Skyfair {label} ladder level has no recognised size field.")
        try:
            value = Decimal(str(size).replace(",", "").strip())
        except (InvalidOperation, AttributeError):
            raise SkyfairDataError(f"Skyfair {label} ladder contains a non-numeric size.") from None
        if not value.is_finite() or value < 0:
            raise SkyfairDataError(f"Skyfair {label} ladder contains an invalid size.")
        total += value
    return float(total)


def parse_market_snapshot(payload: dict, page_text: str, team_a: str, team_b: str) -> MarketSnapshot:
    """Parse market total and per-runner available Back/Lay liquidity.

    The repeated matched field is market-level and is never used as team volume.
    """
    records = payload.get("match") if isinstance(payload, dict) else None
    if not isinstance(records, list) or len(records) != 2:
        raise SkyfairDataError("Expected exactly two Match Odds selections in the Skyfair response.")
    by_name = {str(item.get("name", "")).strip().casefold(): item for item in records if isinstance(item, dict)}
    expected = {team_a.strip().casefold(), team_b.strip().casefold()}
    if len(by_name) != 2 or set(by_name) != expected:
        raise SkyfairDataError("Skyfair Match Odds selections do not match the configured teams.")
    try:
        values = [Decimal(str(by_name[name]["matched"])) for name in (team_a.strip().casefold(), team_b.strip().casefold())]
    except (KeyError, InvalidOperation, TypeError):
        raise SkyfairDataError("Skyfair did not provide a numeric matched field for both selections.") from None
    if any(not value.is_finite() or value < 0 for value in values) or values[0] != values[1]:
        raise SkyfairDataError("The two selection records do not carry one consistent market matched value.")
    ui_match = re.search(r"Matched\s*INR\s*([\d,]+(?:\.\d{1,2})?)", page_text, re.IGNORECASE)
    if not ui_match:
        raise SkyfairDataError("The event page's market-level Matched INR label was not found.")
    try:
        ui_value = Decimal(ui_match.group(1).replace(",", ""))
    except InvalidOperation:
        raise SkyfairDataError("The event page's market-level Matched value was unreadable.") from None
    if ui_value != values[0].quantize(Decimal("0.01")):
        raise SkyfairDataError("The API matched value does not equal the page's market-level Matched label.")

    liquidity = []
    for name in (team_a, team_b):
        record = by_name[name.casefold()]
        back = _ladder_available(record.get("back"), f"{name} Back")
        lay = _ladder_available(record.get("lay"), f"{name} Lay")
        liquidity.append(RunnerLiquidity(name=name, back_available=back, lay_available=lay))

    status_text = page_text.casefold()
    if re.search(r"market\s+(?:is\s+)?(?:closed|settled)", status_text):
        market_status = "CLOSED"
    elif "in-play" in status_text or "in play" in status_text:
        market_status = "IN-PLAY"
    elif re.search(r"market\s+(?:is\s+)?open", status_text):
        market_status = "OPEN"
    else:
        market_status = "UNKNOWN"
    return MarketSnapshot(
        event_name=f"{team_a} v {team_b}",
        market_status=market_status,
        total_matched=float(values[0]),
        runners=(RunnerVolume(team_a), RunnerVolume(team_b)),
        liquidity=tuple(liquidity),
        currency="INR",
        observed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


async def fetch_snapshot(event_id: str, market_id: str, team_a: str, team_b: str) -> MarketSnapshot:
    from playwright.async_api import async_playwright

    url = "https://skyfair247.live/event?" + urlencode({"type": "4", "id": str(event_id), "market": str(market_id)})
    captured: list[dict] = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        page = await browser.new_page(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
        )
        async def on_response(response):
            from urllib.parse import urlsplit
            if urlsplit(response.url).path != "/market-data" or response.status != 200:
                return
            try:
                data = await response.json()
                if isinstance(data, dict) and isinstance(data.get("match"), list):
                    captured.append(data)
            except Exception:
                return
        page.on("response", on_response)
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            for _ in range(30):
                if captured:
                    break
                await page.wait_for_timeout(500)
            page_text = await page.locator("body").inner_text()
            if not captured:
                raise SkyfairDataError("No successful Skyfair /market-data response was observed.")
            payload = captured[-1]
            print("SKYFAIR_SCHEMA top_level_keys=" + ",".join(sorted(map(str, payload.keys()))))
            for index, record in enumerate(payload.get("match", [])):
                if isinstance(record, dict):
                    print(f"SKYFAIR_SCHEMA selection_{index}_keys=" + ",".join(sorted(map(str, record.keys()))))
            return parse_market_snapshot(payload, page_text, team_a, team_b)
        finally:
            await browser.close()


def get_snapshot(event_id: str, market_id: str, team_a: str, team_b: str) -> MarketSnapshot:
    return asyncio.run(fetch_snapshot(event_id, market_id, team_a, team_b))
