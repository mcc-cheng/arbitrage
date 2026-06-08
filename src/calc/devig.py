"""Remove the bookmaker margin (vig) from a two-sided market to get fair odds.

A two-sided market's raw implied probabilities sum to > 1; the excess is the
vig. Devigging redistributes that excess to estimate each side's *true* win
probability, which is what the +EV engine compares PrizePicks lines against.

Two standard methods are provided. Multiplicative (a.k.a. proportional) is the
common default; additive is offered for comparison/robustness checks.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FairLine:
    fair_probs: list[float]   # devigged true probabilities, sum to 1.0
    fair_decimals: list[float]
    overround: float          # raw_sum - 1.0 (the vig), e.g. 0.045 = 4.5%


def _to_fair(raw_probs: list[float], fair_probs: list[float]) -> FairLine:
    overround = sum(raw_probs) - 1.0
    fair_decimals = [1.0 / p if p > 0 else float("inf") for p in fair_probs]
    return FairLine(fair_probs=fair_probs, fair_decimals=fair_decimals, overround=overround)


def devig_multiplicative(raw_probs: list[float]) -> FairLine:
    """fair_i = p_i / sum(p). Scales every side down by the same factor."""
    if not raw_probs or any(p <= 0 for p in raw_probs):
        raise ValueError("raw_probs must be positive")
    total = sum(raw_probs)
    return _to_fair(raw_probs, [p / total for p in raw_probs])


def devig_additive(raw_probs: list[float]) -> FairLine:
    """fair_i = p_i - overround/n. Removes the vig equally in absolute terms."""
    if not raw_probs or any(p <= 0 for p in raw_probs):
        raise ValueError("raw_probs must be positive")
    n = len(raw_probs)
    overround = sum(raw_probs) - 1.0
    fair = [p - overround / n for p in raw_probs]
    if any(p <= 0 for p in fair):  # additive can go negative on lopsided lines
        return devig_multiplicative(raw_probs)
    return _to_fair(raw_probs, fair)


def fair_two_way(prob_a: float, prob_b: float, method: str = "multiplicative") -> FairLine:
    """Convenience for the common 2-outcome case."""
    fn = devig_additive if method == "additive" else devig_multiplicative
    return fn([prob_a, prob_b])
