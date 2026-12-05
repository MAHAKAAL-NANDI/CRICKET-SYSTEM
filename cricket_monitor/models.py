"""Normalized, source-independent cricket market models."""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class RunnerVolume:
    name: str
    total_matched: Optional[float] = None


@dataclass(frozen=True)
class RunnerLiquidity:
    """Currently available liquidity on one runner's back and lay ladders."""
    name: str
    back_available: float
    lay_available: float


@dataclass(frozen=True)
class MarketSnapshot:
    event_name: str
    market_status: str
    total_matched: Optional[float]
    runners: tuple[RunnerVolume, ...]
    liquidity: tuple[RunnerLiquidity, ...] = ()
    currency: str = "INR"
    observed_at: str = ""

    @property
    def is_closed(self) -> bool:
        return self.market_status.strip().upper() in {"CLOSED", "SETTLED"}


def team_volume(snapshot: MarketSnapshot, team_name: str) -> Optional[float]:
    """Return runner-level cumulative matched volume; never infer a split."""
    matches = [r for r in snapshot.runners if r.name.casefold() == team_name.casefold()]
    if len(matches) != 1:
        return None
    return matches[0].total_matched


def runner_liquidity(snapshot: MarketSnapshot, team_name: str) -> Optional[RunnerLiquidity]:
    """Return the unique runner's available Back/Lay liquidity."""
    matches = [r for r in snapshot.liquidity if r.name.casefold() == team_name.casefold()]
    return matches[0] if len(matches) == 1 else None
