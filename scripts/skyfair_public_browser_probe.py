#!/usr/bin/env python3
"""Anonymous, read-only browser feasibility probe for one public Skyfair Match Odds page.

This is a diagnostic only. It starts with a clean browser context, strips Cookie and
authorization headers from every request, does not read browser storage, and never
calls bet-placement routes. It reports only the selected event's visible market text
and schemas/runner-volume candidates from anonymous JSON responses.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

EVENT_URL = os.environ.get(
    "SKYFAIR_EVENT_URL",
    "https://skyfair247.live/event?type=4&id=36395133&market=1.266438012",
)
TEAM_NAMES = (
    os.environ.get("TEAM_A", "Abu Dhabi Knight Riders"),
    os.environ.get("TEAM_B", "Gulf Giants"),
)
SENSITIVE_HEADERS = {
    "cookie", "authorization", "proxy-authorization", "x-auth-token",
    "x-access-token", "x-api-key",
}


def safe_route_label(url: str) -> str:
    parsed = urlsplit(url)
    return f"{parsed.hostname or 'unknown'}{parsed.path}"


def numeric(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def walk_runner_candidates(node, found):
    if isinstance(node, dict):
        name = next((node.get(k) for k in (
            "runnerName", "selectionName", "name", "teamName"
        ) if isinstance(node.get(k), str)), None)
        if name:
            for key in ("totalMatched", "matched", "matchedVolume", "tradedVolume"):
                value = node.get(key)
                number = numeric(value)
                if number is not None:
                    found.append((name, key, number))
            ex = node.get("ex")
            if isinstance(ex, dict):
                traded = ex.get("tradedVolume")
                if isinstance(traded, list):
                    # The presence of a traded ladder is recorded, but its entries
                    # are not summed: a ladder is not a cumulative team total.
                    found.append((name, "ex.tradedVolume[list]", len(traded)))
        for value in node.values():
            walk_runner_candidates(value, found)
    elif isinstance(node, list):
        for value in node:
            walk_runner_candidates(value, found)


async def main():
    print("PROBE_MODE=anonymous_public_browser")
    print("EVENT=" + safe_route_label(EVENT_URL))
    print("TEAM_A=" + TEAM_NAMES[0])
    print("TEAM_B=" + TEAM_NAMES[1])
    json_summaries = []
    response_errors = []
    response_tasks = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1440, "height": 1100},
            locale="en-GB",
            service_workers="block",
        )

        async def strip_credentials(route):
            headers = dict(route.request.headers)
            for key in list(headers):
                if key.lower() in SENSITIVE_HEADERS:
                    headers.pop(key, None)
            await route.continue_(headers=headers)

        await context.route("**/*", strip_credentials)
        page = await context.new_page()

        async def inspect_response(response):
            try:
                content_type = response.headers.get("content-type", "").lower()
                if "json" not in content_type:
                    return
                # Only inspect anonymous JSON responses associated with this page.
                body = await response.body()
                if len(body) > 2_000_000:
                    return
                data = json.loads(body.decode("utf-8", "replace"))
                candidates = []
                walk_runner_candidates(data, candidates)
                keys = sorted(data.keys()) if isinstance(data, dict) else []
                relevant = [
                    item for item in candidates
                    if any(team.casefold() in item[0].casefold() for team in TEAM_NAMES)
                ]
                if relevant or any(k in {"totalMatched", "runners", "selections"} for k in keys):
                    json_summaries.append({
                        "route": safe_route_label(response.url),
                        "status": response.status,
                        "top_keys": keys[:60],
                        "team_candidates": relevant[:20],
                    })
            except Exception as exc:
                response_errors.append(type(exc).__name__)

        page.on("response", lambda response: response_tasks.append(asyncio.create_task(inspect_response(response))))
        try:
            response = await page.goto(EVENT_URL, wait_until="domcontentloaded", timeout=45000)
            print(f"PAGE_HTTP={response.status if response else 'no-response'}")
        except Exception as exc:
            print(f"PAGE_NAVIGATION={type(exc).__name__}: {exc}")
        await page.wait_for_timeout(15000)
        if response_tasks:
            await asyncio.gather(*response_tasks, return_exceptions=True)

        try:
            title = await page.title()
            print("PAGE_TITLE=" + re.sub(r"\s+", " ", title)[:180])
            body_text = await page.locator("body").inner_text(timeout=10000)
            lines = [re.sub(r"\s+", " ", line).strip() for line in body_text.splitlines()]
            lines = [line for line in lines if line]
            terms = ("total matched", "selection volume", "last price", "traded", "to back", "to lay")
            selected = []
            for index, line in enumerate(lines):
                if any(term in line.casefold() for term in terms) or any(
                    team.casefold() in line.casefold() for team in TEAM_NAMES
                ):
                    selected.append(" | ".join(lines[max(0, index - 1):min(len(lines), index + 2)]))
            for line in list(dict.fromkeys(selected))[:45]:
                print("VISIBLE_TEXT=" + line[:500])
        except Exception as exc:
            print("VISIBLE_TEXT_ERROR=" + type(exc).__name__)

        await page.close()
        await context.close()
        await browser.close()

    for item in json_summaries[:50]:
        print("ANON_JSON=" + json.dumps(item, ensure_ascii=True, sort_keys=True))

    per_team = {}
    for item in json_summaries:
        for name, field, value in item["team_candidates"]:
            for team in TEAM_NAMES:
                if name.casefold() == team.casefold() or team.casefold() in name.casefold():
                    per_team.setdefault(team, []).append((field, value))

    distinct_team_values = {}
    for team, values in per_team.items():
        # Keep exact field/value pairs; do not aggregate ladder entries.
        distinct_team_values[team] = sorted(set(values))

    print("TEAM_VOLUME_CANDIDATES=" + json.dumps(distinct_team_values, ensure_ascii=True))
    if all(distinct_team_values.get(team) for team in TEAM_NAMES):
        left = {v for _, v in distinct_team_values[TEAM_NAMES[0]]}
        right = {v for _, v in distinct_team_values[TEAM_NAMES[1]]}
        if left and right and left != right:
            print("RESULT=POTENTIAL_DISTINCT_TEAM_VOLUME_FIELDS_FOUND; manual semantic validation required")
        else:
            print("RESULT=NO_DISTINCT_TEAM_VOLUME; candidate values are missing or identical")
    else:
        print("RESULT=NO_DISTINCT_TEAM_VOLUME; anonymous public page did not return a matched total for both teams")
    print("IMPORTANT=No one-second sampler or Telegram reporting was started by this diagnostic.")
    if response_errors:
        print("JSON_INSPECTION_ERRORS=" + ",".join(sorted(set(response_errors))))


if __name__ == "__main__":
    asyncio.run(main())
