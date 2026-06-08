"""Canonical data models shared across sources, matching, and engines.

Every source adapter normalizes its raw payload into these objects so the rest
of the pipeline never needs to know which platform a price came from.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class MarketType(str, Enum):
    """The shape of a market, used both for matching and for choosing math."""

    BINARY = "binary"          # YES/NO question (Kalshi, Polymarket)
    MONEYLINE = "moneyline"    # team A vs team B to win (sportsbooks)
    OVER_UNDER = "over_under"  # a line + over/under (props, totals)


@dataclass
class Selection:
    """One side of a market with its price expressed as an implied probability.

    `implied_prob` is the single normalized currency the engines reason about:
      - sportsbook decimal odds d  -> 1 / d
      - Kalshi/Polymarket price p (in dollars, 0..1) -> p directly
    `decimal_odds` is kept for display and stake math; None for fixed-payout DFS.
    """

    name: str                          # "Lakers", "Yes", "Over 25.5"
    implied_prob: float                # 0..1, includes the book's vig
    decimal_odds: Optional[float] = None
    price: Optional[float] = None      # raw platform price if relevant (e.g. $0.62)
    point: Optional[float] = None      # the line for over/under markets


@dataclass
class Market:
    """A single market on a single platform at a point in time."""

    source: str                        # "kalshi", "polymarket", "theoddsapi", ...
    market_type: MarketType
    sport: str                         # "NBA", "NFL", ...
    event: str                         # human label, e.g. "Lakers @ Celtics"
    selections: list[Selection]
    url: str = ""                      # link for the human to verify/place the bet
    raw_title: str = ""                # original platform title (for verification)
    commence_time: Optional[str] = None  # ISO8601 start time when known
    home_team: Optional[str] = None
    away_team: Optional[str] = None
    player: Optional[str] = None       # for player-prop markets
    stat: Optional[str] = None         # "points", "rebounds", ... for props
    raw: dict = field(default_factory=dict)  # untouched source payload for debugging


@dataclass
class OppLeg:
    """One leg of an opportunity: a concrete bet to place on a concrete market."""

    source: str
    selection: str
    implied_prob: float
    decimal_odds: Optional[float]
    url: str
    raw_title: str
    stake: Optional[float] = None      # suggested stake (arbitrage only)


@dataclass
class Opportunity:
    """A detected, alert-worthy edge. Produced by the engines, consumed by alerts."""

    kind: str                          # "arbitrage" or "ev"
    sport: str
    event: str
    legs: list[OppLeg]
    metric_pct: float                  # arb: guaranteed ROI %; ev: per-leg EV %
    detail: str = ""                   # extra human context (slip type, confidence)
    confidence: str = "high"           # "high" | "medium" | "low"

    @property
    def key(self) -> str:
        """Stable identity for deduping the same opp across cycles."""
        legs = "|".join(sorted(f"{l.source}:{l.selection}" for l in self.legs))
        return f"{self.kind}:{self.sport}:{self.event}:{legs}"
