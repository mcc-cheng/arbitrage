"""Group equivalent GAME-WINNER markets across platforms into MatchedEvents.

Precision is the priority: a false match produces a fake "arbitrage" that could
lose real money, so the matcher is deliberately strict and drops anything it
cannot positively identify as the same game's moneyline / winner market.

How each source is identified as a clean game-winner market:
  - Polymarket: the winner market's slug equals the dated event slug, e.g.
    `nba-sas-nyk-2026-06-08`. Derived markets (spread/total/score-first) carry a
    suffix and are rejected; futures use undated `will-...` slugs and are rejected.
  - The Odds API: h2h markets are winner markets by definition; teams and date
    come from the structured event fields.
  - Kalshi: only clean single-matchup titles with exactly two known teams and no
    parlay/derived markers are accepted (the flat market scan is mostly parlays).

Markets are keyed by (sport, {teamA, teamB}) and, when an arb is formed, the two
legs are required to come from DIFFERENT platforms and compatible dates.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from ..models import Market, MarketType
from . import normalize

log = logging.getLogger(__name__)

# Polymarket dated game-winner slug: league-abbr-abbr-YYYY-MM-DD (no suffix).
_POLY_GAME_SLUG = re.compile(r"^([a-z]+)-([a-z0-9]+)-([a-z0-9]+)-(\d{4}-\d{2}-\d{2})$")

_LEAGUE_TO_SPORT = {"nba": "NBA", "nfl": "NFL", "mlb": "MLB", "nhl": "NHL"}

# Markers that disqualify a Kalshi/binary title from being a clean game winner.
_DERIVED_MARKERS = (
    "spread", "score first", "first inning", "total", "over", "under",
    "odd/even", "margin", "by over", "by more", "mvp", "champion", "series",
    "exact", "quarter", "half", "props", "to score",
)
_YES, _NO = {"yes"}, {"no"}


@dataclass
class OutcomeQuote:
    team: str
    source: str
    implied_prob: float
    decimal_odds: float | None
    url: str
    raw_title: str
    selection_name: str
    date: str | None = None


@dataclass
class MatchedEvent:
    sport: str
    team_a: str
    team_b: str
    quotes: dict[str, list[OutcomeQuote]] = field(default_factory=dict)
    consensus: dict[str, float] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"{self.team_a} vs {self.team_b}"


def _date_of(ts: str | None) -> str | None:
    return ts[:10] if ts and len(ts) >= 10 else None


def _classify(m: Market, sports: list[str]) -> tuple[str, list[str], str | None] | None:
    """Return (sport, [teams], date) if m is a clean game-winner market, else None."""
    sports_upper = {s.upper() for s in sports}

    if m.source == "theoddsapi" and m.market_type == MarketType.MONEYLINE:
        if m.sport.upper() not in sports_upper or not (m.home_team and m.away_team):
            return None
        ta = normalize.normalize_team(m.away_team, m.sport)
        tb = normalize.normalize_team(m.home_team, m.sport)
        if ta and tb and ta != tb:
            return m.sport.upper(), [ta, tb], _date_of(m.commence_time)
        return None

    if m.source == "polymarket":
        slug = (m.raw or {}).get("market_slug", "")
        mo = _POLY_GAME_SLUG.match(slug)
        if not mo:
            return None  # derived market or futures -> reject
        sport = _LEAGUE_TO_SPORT.get(mo.group(1))
        if not sport or sport not in sports_upper:
            return None
        # winner markets use the two team names as outcomes
        teams = [normalize.normalize_team(s.name, sport) for s in m.selections]
        teams = [t for t in teams if t]
        if len(teams) == 2 and teams[0] != teams[1]:
            return sport, teams, mo.group(4)
        return None

    if m.source == "kalshi":
        title = m.raw_title.lower()
        if title.count(",") > 0 or title.count("yes ") > 1 or title.count("no ") > 1:
            return None  # parlay / multi-leg
        if any(mark in title for mark in _DERIVED_MARKERS):
            return None
        sport = normalize.detect_sport(m.raw_title, sports)
        if not sport:
            return None
        teams = normalize.recognize_teams(m.raw_title, sport)
        if len(teams) == 2:
            return sport, teams, _date_of(m.commence_time)
        return None

    return None


def _map_selection_to_team(sel, teams: list[str], sport: str) -> str | None:
    direct = normalize.normalize_team(sel.name, sport)
    if direct in teams:
        return direct
    name = sel.name.strip().lower()
    if name in _YES:
        return teams[0]
    if name in _NO:
        return teams[1]
    return None


def match(markets: list[Market], sports: list[str]) -> list[MatchedEvent]:
    groups: dict[tuple, MatchedEvent] = {}

    for m in markets:
        info = _classify(m, sports)
        if not info:
            continue
        sport, teams, date = info
        ordered = sorted(teams)
        key = (sport, ordered[0], ordered[1])
        ev = groups.get(key)
        if ev is None:
            ev = MatchedEvent(sport=sport, team_a=ordered[0], team_b=ordered[1])
            ev.quotes = {ordered[0]: [], ordered[1]: []}
            groups[key] = ev

        for sel in m.selections:
            team = _map_selection_to_team(sel, teams, sport)
            if team not in ev.quotes:
                continue
            ev.quotes[team].append(OutcomeQuote(
                team=team, source=m.source, implied_prob=sel.implied_prob,
                decimal_odds=sel.decimal_odds, url=m.url, raw_title=m.raw_title,
                selection_name=sel.name, date=date,
            ))

        if m.market_type == MarketType.MONEYLINE:
            for team, prob in ((m.raw or {}).get("consensus") or {}).items():
                canon = normalize.normalize_team(team, sport)
                if canon in (ordered[0], ordered[1]) and canon not in ev.consensus:
                    ev.consensus[canon] = prob

    matched = [e for e in groups.values()
               if e.quotes.get(e.team_a) and e.quotes.get(e.team_b)]
    log.info("matcher: %d game-winner events with both sides priced", len(matched))
    return matched
