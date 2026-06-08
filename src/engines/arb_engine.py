"""True-arbitrage engine for head-to-head game-winner events.

For each matched game it searches for the best CROSS-PLATFORM pair of prices —
one leg on team_a, one on team_b, sourced from two different platforms — and
checks the arbitrage condition

    1/odds_a + 1/odds_b < 1

Requiring different platforms is a safety rule: two prices from the same market
can never form a real arb (their Yes/No already sum to >1 with the spread), so
any same-source "arb" would be a matcher artifact. Legs must also share a
compatible date. Stakes are sized to the bankroll for an identical payout.
"""

from __future__ import annotations

from datetime import date

from ..calc.arbitrage import arbitrage
from ..config import Config
from ..matching.matcher import MatchedEvent, OutcomeQuote
from ..models import Opportunity, OppLeg


def _dates_compatible(a: OutcomeQuote, b: OutcomeQuote) -> bool:
    """Same calendar day within a 1-day tolerance (timezone slop), else unknown ok."""
    if not a.date or not b.date:
        return True
    try:
        da, db = date.fromisoformat(a.date), date.fromisoformat(b.date)
    except ValueError:
        return True
    return abs((da - db).days) <= 1


def _best_cross_platform_pair(
    a_quotes: list[OutcomeQuote], b_quotes: list[OutcomeQuote]
) -> tuple[OutcomeQuote, OutcomeQuote] | None:
    """Lowest combined implied prob with distinct sources and compatible dates."""
    best: tuple[OutcomeQuote, OutcomeQuote] | None = None
    best_sum = 1.0
    for qa in a_quotes:
        if qa.decimal_odds is None:
            continue
        for qb in b_quotes:
            if qb.decimal_odds is None or qb.source == qa.source:
                continue
            if not _dates_compatible(qa, qb):
                continue
            s = qa.implied_prob + qb.implied_prob
            if s < best_sum:
                best, best_sum = (qa, qb), s
    return best


def find_arbitrage(events: list[MatchedEvent], cfg: Config) -> list[Opportunity]:
    min_profit = float(cfg.thresholds.get("arb_min_profit_pct", 0.5)) / 100.0
    bankroll = cfg.bankroll
    opps: list[Opportunity] = []

    for ev in events:
        pair = _best_cross_platform_pair(ev.quotes[ev.team_a], ev.quotes[ev.team_b])
        if pair is None:
            continue
        qa, qb = pair
        res = arbitrage([qa.decimal_odds, qb.decimal_odds], bankroll)
        if not res.is_arb or res.profit_pct < min_profit:
            continue

        legs = [
            OppLeg(source=qa.source, selection=f"{ev.team_a} ({qa.selection_name})",
                   implied_prob=qa.implied_prob, decimal_odds=qa.decimal_odds,
                   url=qa.url, raw_title=qa.raw_title, stake=round(res.legs[0].stake, 2)),
            OppLeg(source=qb.source, selection=f"{ev.team_b} ({qb.selection_name})",
                   implied_prob=qb.implied_prob, decimal_odds=qb.decimal_odds,
                   url=qb.url, raw_title=qb.raw_title, stake=round(res.legs[1].stake, 2)),
        ]
        opps.append(Opportunity(
            kind="arbitrage",
            sport=ev.sport,
            event=ev.label,
            legs=legs,
            metric_pct=res.profit_pct * 100.0,
            detail=(f"guaranteed profit ${res.guaranteed_profit:.2f} on "
                    f"${res.total_stake:.0f} stake ({qa.source} + {qb.source})"),
            confidence="high",
        ))
    return opps
