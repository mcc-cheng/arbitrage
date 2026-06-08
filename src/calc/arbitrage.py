"""True arbitrage detection and stake sizing for two-outcome markets.

An arbitrage exists when you can cover every outcome of an event for a total
cost less than the guaranteed return. With decimal odds taken from the *best*
price available for each outcome (possibly on different platforms):

    sum(1 / odds_i) < 1   =>   arbitrage

The shortfall below 1 is the guaranteed ROI. Stakes are split so the payout is
identical regardless of which outcome wins.

This also covers the prediction-market case (Kalshi/Polymarket): buying YES at
price y and NO at price n locks profit when y + n < 1, because an implied prob
IS 1/decimal_odds, so passing [1/y, 1/n] as decimal odds is equivalent.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ArbStake:
    decimal_odds: float
    stake: float
    payout: float          # stake * odds (same for every leg by construction)


@dataclass
class ArbResult:
    is_arb: bool
    profit_pct: float      # guaranteed ROI on total outlay, e.g. 0.047 = 4.7%
    total_stake: float
    guaranteed_profit: float
    legs: list[ArbStake]


def implied_sum(decimal_odds: list[float]) -> float:
    """Sum of 1/odds across outcomes. < 1.0 means an arbitrage exists."""
    return sum(1.0 / d for d in decimal_odds)


def arbitrage(decimal_odds: list[float], bankroll: float) -> ArbResult:
    """Compute whether the set of best odds forms an arb and size the stakes.

    `bankroll` is the total amount to deploy across all legs.
    """
    if any(d <= 1.0 for d in decimal_odds):
        raise ValueError("Decimal odds must be > 1.0")

    s = implied_sum(decimal_odds)
    is_arb = s < 1.0
    profit_pct = (1.0 / s) - 1.0  # ROI if you scale stakes to the full bankroll

    legs: list[ArbStake] = []
    for d in decimal_odds:
        stake = bankroll * (1.0 / d) / s
        legs.append(ArbStake(decimal_odds=d, stake=stake, payout=stake * d))

    guaranteed_profit = (legs[0].payout - bankroll) if legs else 0.0
    return ArbResult(
        is_arb=is_arb,
        profit_pct=profit_pct,
        total_stake=bankroll,
        guaranteed_profit=guaranteed_profit,
        legs=legs,
    )


def two_way_from_probs(prob_a: float, prob_b: float, bankroll: float) -> ArbResult:
    """Arb check straight from two implied probabilities (e.g. prediction markets).

    prob_a + prob_b < 1 is the arb condition; convert to decimal odds first.
    """
    return arbitrage([1.0 / prob_a, 1.0 / prob_b], bankroll)
