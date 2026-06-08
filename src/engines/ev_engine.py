"""+EV engine for PrizePicks player props vs devigged sportsbook prop lines.

Pipeline per PrizePicks projection:
  1. Find a sportsbook over/under market for the same player + stat (and a line
     within `line_tolerance`).
  2. Devig the sportsbook's two-sided prices -> fair P(over), P(under).
  3. Compare the fair probability to the per-leg break-even of the configured
     PrizePicks slip type. A side is +EV when fair_prob > break_even.

NOTE: this needs sportsbook PLAYER-PROP odds. The Odds API free h2h feed does
NOT include them — enable `theoddsapi.player_props` (credit-heavy) or plug in a
paid source. Without prop odds this engine simply finds nothing.
"""

from __future__ import annotations

import logging

from ..calc.devig import fair_two_way
from ..calc.ev import flex_leg_breakeven, leg_ev_pct, power_leg_breakeven
from ..config import Config
from ..models import Market, MarketType, Opportunity, OppLeg

log = logging.getLogger(__name__)

# PrizePicks stat label -> normalized token shared with sportsbook prop markets.
STAT_ALIASES = {
    "points": "points", "pts": "points",
    "rebounds": "rebounds", "rebs": "rebounds",
    "assists": "assists", "ast": "assists",
    "pts+rebs+asts": "pra", "pra": "pra",
    "passing yards": "passing_yards", "rushing yards": "rushing_yards",
    "receiving yards": "receiving_yards",
}


def _norm_stat(stat: str) -> str:
    return STAT_ALIASES.get((stat or "").strip().lower(), (stat or "").strip().lower())


def _norm_player(name: str) -> str:
    return " ".join((name or "").lower().split())


def _slip_breakeven(cfg: Config) -> tuple[float, str]:
    """Break-even per-leg prob for the slip type the user intends to play.

    Configurable via config `ev.slip_type` ('power'|'flex') and `ev.slip_size`.
    Defaults to a 5-pick flex, a common +EV-friendly structure.
    """
    ev_cfg = cfg.get("ev", {}) or {}
    slip_type = ev_cfg.get("slip_type", "flex")
    size = int(ev_cfg.get("slip_size", 5))
    payouts = cfg.get("prizepicks_payouts", {})
    if slip_type == "power":
        mult = float(payouts.get("power", {}).get(size, 0)) or 3.0
        return power_leg_breakeven(size, mult), f"{size}-pick power"
    table = payouts.get("flex", {}).get(size) or {size: 10.0, size - 1: 2.0}
    table = {int(k): float(v) for k, v in table.items()}
    return flex_leg_breakeven(size, table), f"{size}-pick flex"


def _index_book_props(markets: list[Market]) -> dict[tuple[str, str], list[Market]]:
    idx: dict[tuple[str, str], list[Market]] = {}
    for m in markets:
        if m.market_type != MarketType.OVER_UNDER or m.source == "prizepicks":
            continue
        if not m.player:
            continue
        idx.setdefault((_norm_player(m.player), _norm_stat(m.stat or "")), []).append(m)
    return idx


def find_ev(markets: list[Market], cfg: Config) -> list[Opportunity]:
    min_ev = float(cfg.thresholds.get("ev_min_pct", 3.0))
    tol = float((cfg.get("ev", {}) or {}).get("line_tolerance", 0.5))
    breakeven, slip_label = _slip_breakeven(cfg)

    book_idx = _index_book_props(markets)
    pp_markets = [m for m in markets
                  if m.source == "prizepicks" and m.market_type == MarketType.OVER_UNDER]
    opps: list[Opportunity] = []

    for pp in pp_markets:
        key = (_norm_player(pp.player or ""), _norm_stat(pp.stat or ""))
        candidates = book_idx.get(key, [])
        pp_line = pp.selections[0].point
        book = _closest_line(candidates, pp_line, tol)
        if book is None:
            continue

        over = next((s for s in book.selections if "over" in s.name.lower()), None)
        under = next((s for s in book.selections if "under" in s.name.lower()), None)
        if not over or not under:
            continue
        fair = fair_two_way(over.implied_prob, under.implied_prob)
        fair_over, fair_under = fair.fair_probs[0], fair.fair_probs[1]

        for side, fair_prob in (("Over", fair_over), ("Under", fair_under)):
            leg = leg_ev_pct(fair_prob, breakeven)
            if not leg.is_positive or leg.ev_pct < min_ev:
                continue
            opps.append(Opportunity(
                kind="ev",
                sport=pp.sport,
                event=f"{pp.player} {pp.stat} {pp_line}",
                legs=[OppLeg(
                    source="prizepicks",
                    selection=f"{side} {pp_line}",
                    implied_prob=fair_prob,
                    decimal_odds=None,
                    url=pp.url,
                    raw_title=pp.raw_title,
                )],
                metric_pct=leg.ev_pct,
                detail=(f"fair P({side})={fair_prob:.1%} vs {slip_label} "
                        f"break-even {breakeven:.1%} (book: {book.source})"),
                confidence="medium",  # no Pinnacle on free tier -> softer devig
            ))
    return opps


def _closest_line(candidates: list[Market], pp_line, tol: float) -> Market | None:
    if pp_line is None:
        return None
    best, best_diff = None, tol + 1e-9
    for m in candidates:
        line = m.selections[0].point
        if line is None:
            continue
        diff = abs(line - pp_line)
        if diff <= tol and diff < best_diff:
            best, best_diff = m, diff
    return best
