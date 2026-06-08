"""Pipeline tests: prove the matcher + engines fire on real edges and reject junk.

Offline — builds synthetic Market objects, no network.
"""

from src.config import Config
from src.engines.arb_engine import find_arbitrage
from src.matching.matcher import match
from src.models import Market, MarketType, Selection


def _cfg() -> Config:
    return Config(raw={
        "bankroll": 1000,
        "thresholds": {"arb_min_profit_pct": 0.5},
        "sports": [{"name": "NBA"}],
    })


def _poly_winner(team_a, pa, team_b, pb, slug):
    return Market(
        source="polymarket", market_type=MarketType.BINARY, sport="",
        event=f"{team_a} vs {team_b}",
        selections=[
            Selection(name=team_a, implied_prob=pa, decimal_odds=1 / pa),
            Selection(name=team_b, implied_prob=pb, decimal_odds=1 / pb),
        ],
        raw_title=f"{team_a} vs. {team_b}", raw={"market_slug": slug},
    )


def _book_moneyline(home, away, p_home, p_away):
    return Market(
        source="theoddsapi", market_type=MarketType.MONEYLINE, sport="NBA",
        event=f"{away} @ {home}",
        selections=[
            Selection(name=home, implied_prob=p_home, decimal_odds=1 / p_home),
            Selection(name=away, implied_prob=p_away, decimal_odds=1 / p_away),
        ],
        raw_title=f"{away} @ {home}", home_team=home, away_team=away,
        commence_time="2026-06-08T23:00:00Z",
    )


def test_arb_fires_cross_platform():
    # Lakers cheap on Polymarket (0.45), Celtics cheap at the book (0.45) -> 0.90 sum -> arb.
    markets = [
        _poly_winner("Lakers", 0.45, "Celtics", 0.58, "nba-lal-bos-2026-06-08"),
        _book_moneyline("Boston Celtics", "Los Angeles Lakers", p_home=0.45, p_away=0.60),
    ]
    events = match(markets, ["NBA"])
    assert len(events) == 1
    opps = find_arbitrage(events, _cfg())
    assert len(opps) == 1
    opp = opps[0]
    assert opp.kind == "arbitrage"
    assert opp.metric_pct > 0
    # the two legs must come from different platforms
    assert {leg.source for leg in opp.legs} == {"polymarket", "theoddsapi"}


def test_same_platform_pair_is_not_emitted():
    # Two Polymarket markets for the same game -> no cross-platform leg pair -> no arb.
    markets = [
        _poly_winner("Lakers", 0.45, "Celtics", 0.45, "nba-lal-bos-2026-06-08"),
    ]
    events = match(markets, ["NBA"])
    opps = find_arbitrage(events, _cfg())
    assert opps == []


def test_derived_market_is_rejected():
    # Spread market (suffixed slug) must not be treated as a winner market.
    spread = _poly_winner("Lakers", 0.50, "Celtics", 0.50,
                          "nba-lal-bos-2026-06-08-spread-home-2pt5")
    assert match([spread], ["NBA"]) == []


def test_futures_market_is_rejected():
    fut = _poly_winner("Yes", 0.16, "No", 0.84, "will-the-lakers-win-the-2026-nba-finals")
    assert match([fut], ["NBA"]) == []
