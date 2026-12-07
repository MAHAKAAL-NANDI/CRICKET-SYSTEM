"""Continuous source sampling with a separate Telegram reporting interval."""
import asyncio
import time
from typing import Protocol

from .models import MarketSnapshot, team_volume
from .report import format_report


class MarketSource(Protocol):
    async def snapshot(self, team_a: str, team_b: str) -> MarketSnapshot: ...


async def monitor_match(
    source: MarketSource,
    telegram,
    team_a: str,
    team_b: str,
    sample_interval_seconds: int = 1,
    report_interval_seconds: int = 300,
    max_consecutive_errors: int = 5,
    *,
    clock=None,
    sleep=None,
):
    """Sample on a one-second cadence; edit Telegram on a separate five-minute cadence.

    A report is never sent unless both configured runners have their own actual
    cumulative matched-volume field. Market-level totals are not used as a proxy.
    """
    if sample_interval_seconds < 1:
        raise ValueError("sample_interval_seconds must be positive")
    if report_interval_seconds < 1:
        raise ValueError("report_interval_seconds must be positive")
    if max_consecutive_errors < 1:
        raise ValueError("max_consecutive_errors must be positive")

    clock = clock or time.monotonic
    sleep = sleep or asyncio.sleep
    message_id = None
    report_baseline = None
    last_report_at = None
    failures = 0
    next_sample_at = clock()

    while True:
        try:
            current = await source.snapshot(team_a, team_b)

            current_a = team_volume(current, team_a)
            current_b = team_volume(current, team_b)
            if current_a is None or current_b is None:
                if current.is_closed:
                    return message_id
                raise RuntimeError(
                    "Skyfair did not provide separate cumulative traded volume for both teams."
                )
            # Reset the consecutive-error counter only after a fully valid sample.
            failures = 0

            now = clock()
            due = message_id is None or current.is_closed or (
                last_report_at is not None and now - last_report_at >= report_interval_seconds
            )
            if due:
                report = format_report(current, team_a, team_b, report_baseline)
                if message_id is None:
                    message_id = await asyncio.to_thread(telegram.send, report)
                else:
                    await asyncio.to_thread(telegram.edit, message_id, report)
                report_baseline = current
                last_report_at = now

            if current.is_closed:
                return message_id
        except Exception:
            failures += 1
            if failures >= max_consecutive_errors:
                raise

        next_sample_at += sample_interval_seconds
        now = clock()
        if next_sample_at <= now:
            next_sample_at = now + sample_interval_seconds
        await sleep(max(0.0, next_sample_at - now))


async def monitor_liquidity_match(
    source: MarketSource,
    telegram,
    team_a: str,
    team_b: str,
    sample_interval_seconds: int = 1,
    report_interval_seconds: int = 300,
    max_consecutive_errors: int = 5,
    *,
    clock=None,
    sleep=None,
):
    """Sample Skyfair Back/Lay liquidity each second; edit Telegram every 5 minutes.

    Team A indicator = Back A + Lay B.
    Team B indicator = Back B + Lay A.
    These are available-liquidity sums, never labelled as matched money.
    """
    from .report import format_liquidity_report

    if sample_interval_seconds < 1 or report_interval_seconds < 1:
        raise ValueError("Sampling and report intervals must be positive.")
    if max_consecutive_errors < 1:
        raise ValueError("max_consecutive_errors must be positive.")

    clock = clock or time.monotonic
    sleep = sleep or asyncio.sleep
    message_id = None
    report_baseline = None
    last_report_at = None
    failures = 0
    next_sample_at = clock()

    while True:
        try:
            current = await source.snapshot(team_a, team_b)
            from .models import runner_liquidity
            if runner_liquidity(current, team_a) is None or runner_liquidity(current, team_b) is None:
                raise RuntimeError("Skyfair did not provide valid Back and Lay ladders for both teams.")
            # A malformed sample must count toward the consecutive-error limit.
            failures = 0

            now = clock()
            due = message_id is None or current.is_closed or (
                last_report_at is not None and now - last_report_at >= report_interval_seconds
            )
            if due:
                report = format_liquidity_report(current, team_a, team_b, report_baseline)
                if message_id is None:
                    message_id = await asyncio.to_thread(telegram.send, report)
                else:
                    await asyncio.to_thread(telegram.edit, message_id, report)
                report_baseline = current
                last_report_at = now

            if current.is_closed:
                return message_id
        except Exception:
            failures += 1
            if failures >= max_consecutive_errors:
                raise

        next_sample_at += sample_interval_seconds
        now = clock()
        if next_sample_at <= now:
            next_sample_at = now + sample_interval_seconds
        await sleep(max(0.0, next_sample_at - now))
