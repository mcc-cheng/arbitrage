"""+EV math for fixed-payout DFS pick'em (PrizePicks / Underdog style).

These platforms are NOT two-sided, so there is no arbitrage. The edge comes from
finding legs whose true (devigged) win probability beats the break-even implied
by the slip's fixed multiplier.

Concepts
--------
Power play (N legs, multiplier M): ALL legs must hit. Slip pays M*stake if all
hit, else 0.  EV multiple = product(p_i) * M.  For equal-prob legs the per-leg
break-even probability is (1/M)^(1/N).

Flex play (N legs): partial payouts for partial hits, given by a table mapping
#hits -> multiplier. EV multiple = sum_k P(exactly k hit) * payout(k), where the
distribution of #hits is the Poisson-binomial of the legs' probabilities.

A single leg is reported as +EV when its fair probability exceeds the slip
type's break-even; `leg_ev_pct` expresses that margin as a percentage.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import prod
from typing import Mapping


def poisson_binomial(probs: list[float]) -> list[float]:
    """P(exactly k successes) for k = 0..len(probs), independent non-equal probs."""
    dist = [1.0]  # dist[k] = P(k successes so far)
    for p in probs:
        nxt = [0.0] * (len(dist) + 1)
        for k, pk in enumerate(dist):
            nxt[k] += pk * (1.0 - p)      # this leg misses
            nxt[k + 1] += pk * p          # this leg hits
        dist = nxt
    return dist


def slip_ev_power(probs: list[float], multiplier: float) -> float:
    """EV multiple of a power play. 1.0 = break-even, 1.08 = +8% expected."""
    return prod(probs) * multiplier


def slip_ev_flex(probs: list[float], payout_table: Mapping[int, float]) -> float:
    """EV multiple of a flex play.

    `payout_table` maps number-of-hits -> multiplier (missing keys pay 0).
    """
    dist = poisson_binomial(probs)
    return sum(dist[k] * payout_table.get(k, 0.0) for k in range(len(dist)))


def power_leg_breakeven(n_legs: int, multiplier: float) -> float:
    """Per-leg fair prob a power slip needs (assuming equal legs) to break even."""
    if n_legs <= 0 or multiplier <= 0:
        raise ValueError("n_legs and multiplier must be positive")
    return (1.0 / multiplier) ** (1.0 / n_legs)


def flex_leg_breakeven(n_legs: int, payout_table: Mapping[int, float]) -> float:
    """Per-leg fair prob a flex slip needs (equal legs) to break even.

    Solved numerically: find p where slip_ev_flex([p]*n) == 1.0 via bisection.
    """
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2.0
        ev = slip_ev_flex([mid] * n_legs, payout_table)
        if ev < 1.0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


@dataclass
class LegEV:
    fair_prob: float
    breakeven: float
    ev_pct: float          # margin over break-even, in % (positive = +EV)
    is_positive: bool


def leg_ev_pct(fair_prob: float, breakeven: float) -> LegEV:
    """Per-leg +EV signal: how far the fair prob sits above the break-even.

    Interpreted as the multiplicative edge a leg contributes to a slip whose
    other legs sit exactly at break-even: ev = fair_prob / breakeven - 1.
    """
    ev = (fair_prob / breakeven) - 1.0 if breakeven > 0 else 0.0
    return LegEV(
        fair_prob=fair_prob,
        breakeven=breakeven,
        ev_pct=ev * 100.0,
        is_positive=fair_prob > breakeven,
    )
