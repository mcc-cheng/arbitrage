"""Odds and probability conversions.

The whole pipeline reasons in *implied probability* (0..1). These helpers move
between the formats different platforms publish:
  - American odds (+150, -200) used by US sportsbooks
  - Decimal odds (2.50) used by The Odds API and most calculators
  - Implied probability (0.40) used internally
  - Cents price (62 -> $0.62) used by Kalshi/Polymarket = implied prob directly
"""

from __future__ import annotations


def american_to_decimal(american: float) -> float:
    """+150 -> 2.50, -200 -> 1.50."""
    if american == 0:
        raise ValueError("American odds cannot be 0")
    if american > 0:
        return 1.0 + american / 100.0
    return 1.0 + 100.0 / abs(american)


def decimal_to_american(decimal_odds: float) -> float:
    """2.50 -> +150, 1.50 -> -200."""
    if decimal_odds <= 1.0:
        raise ValueError("Decimal odds must be > 1.0")
    if decimal_odds >= 2.0:
        return round((decimal_odds - 1.0) * 100.0)
    return round(-100.0 / (decimal_odds - 1.0))


def decimal_to_implied(decimal_odds: float) -> float:
    """2.50 -> 0.40. Includes the book's vig."""
    if decimal_odds <= 1.0:
        raise ValueError("Decimal odds must be > 1.0")
    return 1.0 / decimal_odds


def implied_to_decimal(prob: float) -> float:
    """0.40 -> 2.50."""
    if not 0.0 < prob < 1.0:
        raise ValueError("Probability must be in (0, 1)")
    return 1.0 / prob


def american_to_implied(american: float) -> float:
    return decimal_to_implied(american_to_decimal(american))


def cents_to_implied(cents: float) -> float:
    """Prediction-market price in cents (62) -> implied prob (0.62)."""
    return cents / 100.0
