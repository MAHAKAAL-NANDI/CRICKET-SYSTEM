import asyncio

from cricket_monitor.models import MarketSnapshot
from cricket_monitor.monitor import monitor_match


class ClosedSource:
    async def snapshot(self, team_a, team_b):
        return MarketSnapshot("A v B", "CLOSED", 1234.5, ())


class TelegramRecorder:
    def __init__(self):
        self.sent = []
        self.edited = []

    def send(self, text):
        self.sent.append(text)
        return 77

    def edit(self, message_id, text):
        self.edited.append((message_id, text))


def test_monitor_sends_once_and_stops_when_market_closes():
    telegram = TelegramRecorder()
    message_id = asyncio.run(
        monitor_match(ClosedSource(), telegram, "A", "B", interval_seconds=300)
    )
    assert message_id == 77
    assert len(telegram.sent) == 1
    assert telegram.edited == []
    assert "MARKET TOTAL MATCHED: ₹1,234.50" in telegram.sent[0]
