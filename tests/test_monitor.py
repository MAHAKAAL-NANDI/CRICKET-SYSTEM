import asyncio

from cricket_monitor.models import MarketSnapshot, RunnerVolume, RunnerLiquidity
from cricket_monitor.monitor import monitor_match, monitor_liquidity_match


class SequenceSource:
    def __init__(self, snapshots):
        self.snapshots = list(snapshots)
        self.calls = 0

    async def snapshot(self, team_a, team_b):
        self.calls += 1
        index = min(self.calls - 1, len(self.snapshots) - 1)
        return self.snapshots[index]


class TelegramRecorder:
    def __init__(self):
        self.sent = []
        self.edited = []

    def send(self, text):
        self.sent.append(text)
        return 77

    def edit(self, message_id, text):
        self.edited.append((message_id, text))


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.now += seconds


def snap(status, a, b, market_total=1000):
    return MarketSnapshot(
        "A v B",
        status,
        market_total,
        (RunnerVolume("A", a), RunnerVolume("B", b)),
    )


def test_monitor_sends_once_and_stops_when_market_closes():
    source = SequenceSource([snap("CLOSED", 100, 200)])
    telegram = TelegramRecorder()
    clock = FakeClock()
    message_id = asyncio.run(
        monitor_match(
            source, telegram, "A", "B",
            sample_interval_seconds=1,
            report_interval_seconds=300,
            clock=clock,
            sleep=clock.sleep,
        )
    )
    assert message_id == 77
    assert source.calls == 1
    assert len(telegram.sent) == 1
    assert telegram.edited == []


def test_samples_every_second_but_edits_only_on_five_minute_boundary():
    snapshots = [
        snap("OPEN", 100, 200),
        snap("OPEN", 101, 202),
        snap("OPEN", 102, 204),
        snap("OPEN", 103, 206),
        snap("OPEN", 104, 208),
        snap("OPEN", 105, 210),
        snap("CLOSED", 106, 212),
    ]
    source = SequenceSource(snapshots)
    telegram = TelegramRecorder()
    clock = FakeClock()

    asyncio.run(
        monitor_match(
            source, telegram, "A", "B",
            sample_interval_seconds=1,
            report_interval_seconds=5,
            clock=clock,
            sleep=clock.sleep,
        )
    )

    assert source.calls == 7
    assert len(telegram.sent) == 1
    assert len(telegram.edited) == 2
    assert all(message_id == 77 for message_id, _ in telegram.edited)
    five_minute_report = telegram.edited[0][1]
    assert "A matched volume: ₹105.00" in five_minute_report
    assert "A increase since previous report: ₹5.00" in five_minute_report
    assert "B increase since previous report: ₹10.00" in five_minute_report


def test_sampler_compensates_for_fetch_latency_instead_of_drifting():
    clock = FakeClock()
    starts = []

    class SlowSource:
        async def snapshot(self, team_a, team_b):
            starts.append(clock())
            await clock.sleep(0.4)
            status = "CLOSED" if len(starts) == 3 else "OPEN"
            return snap(status, 10 + len(starts), 20 + len(starts))

    telegram = TelegramRecorder()
    asyncio.run(
        monitor_match(
            SlowSource(), telegram, "A", "B",
            sample_interval_seconds=1,
            report_interval_seconds=300,
            clock=clock,
            sleep=clock.sleep,
        )
    )
    assert starts == [0.0, 1.0, 2.0]


def test_missing_runner_volume_never_sends_a_market_total_as_team_volume():
    missing = MarketSnapshot("A v B", "OPEN", 999999, (RunnerVolume("A"), RunnerVolume("B")))
    source = SequenceSource([missing])
    telegram = TelegramRecorder()
    clock = FakeClock()

    try:
        asyncio.run(
            monitor_match(
                source, telegram, "A", "B",
                sample_interval_seconds=1,
                report_interval_seconds=300,
                max_consecutive_errors=2,
                clock=clock,
                sleep=clock.sleep,
            )
        )
        assert False, "expected source-data failure"
    except RuntimeError as exc:
        assert "separate cumulative traded volume" in str(exc)

    assert telegram.sent == []
    assert telegram.edited == []


def liquidity_snap(status, a_back, a_lay, b_back, b_lay):
    return MarketSnapshot(
        "A v B", status, 1000,
        (RunnerVolume("A"), RunnerVolume("B")),
        liquidity=(
            RunnerLiquidity("A", a_back, a_lay),
            RunnerLiquidity("B", b_back, b_lay),
        ),
    )


def test_liquidity_monitor_uses_requested_cross_team_formula_and_edits_same_message():
    snapshots = [
        liquidity_snap("OPEN", 100, 20, 50, 10),
        liquidity_snap("OPEN", 105, 21, 53, 11),
        liquidity_snap("OPEN", 110, 22, 56, 12),
        liquidity_snap("OPEN", 115, 23, 59, 13),
        liquidity_snap("OPEN", 120, 24, 62, 14),
        liquidity_snap("OPEN", 130, 25, 70, 15),
        liquidity_snap("CLOSED", 130, 25, 70, 15),
    ]
    source = SequenceSource(snapshots)
    telegram = TelegramRecorder()
    clock = FakeClock()

    message_id = asyncio.run(
        monitor_liquidity_match(
            source, telegram, "A", "B",
            sample_interval_seconds=1,
            report_interval_seconds=5,
            clock=clock,
            sleep=clock.sleep,
        )
    )

    assert message_id == 77
    assert source.calls == 7
    assert len(telegram.sent) == 1
    assert len(telegram.edited) == 2
    assert all(mid == 77 for mid, _ in telegram.edited)
    first = telegram.sent[0]
    assert "TEAM A COMBINED (Back A + Lay B): ₹110.00" in first
    assert "TEAM B COMBINED (Back B + Lay A): ₹70.00" in first
    latest = telegram.edited[0][1]
    assert "TEAM A COMBINED (Back A + Lay B): ₹145.00" in latest
    assert "TEAM B COMBINED (Back B + Lay A): ₹95.00" in latest
    assert "Change since last report: +₹35.00" in latest
    assert "Change since last report: +₹25.00" in latest
    assert "NOT matched/traded money" in latest
