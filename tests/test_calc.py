"""Offline unit tests for the math core. No API keys or network required.

Run with:  pytest -q
"""

import math

import pytest

from src.calc import odds, devig, arbitrage, ev


# --------------------------------------------------------------------------- odds
def test_american_decimal_roundtrip():
    assert odds.american_to_decimal(150) == pytest.approx(2.5)
    assert odds.american_to_decimal(-200) == pytest.approx(1.5)
    assert odds.decimal_to_american(2.5) == 150
    assert odds.decimal_to_american(1.5) == -200


def test_implied_conversions():
    assert odds.decimal_to_implied(2.0) == pytest.approx(0.5)
    assert odds.implied_to_decimal(0.4) == pytest.approx(2.5)
    assert odds.american_to_implied(100) == pytest.approx(0.5)
    assert odds.cents_to_implied(62) == pytest.approx(0.62)


# -------------------------------------------------------------------------- devig
def test_devig_symmetric_line_is_5050():
    # -110 / -110 is the classic 4.5%-vig coin flip; fair should be 50/50.
    p = odds.american_to_implied(-110)
    fair = devig.fair_two_way(p, p)
    assert fair.fair_probs[0] == pytest.approx(0.5)
    assert fair.fair_probs[1] == pytest.approx(0.5)
    assert fair.overround == pytest.approx(0.0476, abs=1e-3)


def test_devig_sums_to_one():
    fair = devig.fair_two_way(0.55, 0.50)  # 5% overround, lopsided
    assert sum(fair.fair_probs) == pytest.approx(1.0)
    assert fair.fair_probs[0] > fair.fair_probs[1]


# ---------------------------------------------------------------------- arbitrage
def test_arbitrage_detects_and_sizes():
    # 2.10 / 2.10 -> implied sum 0.952 -> ~5% arb.
    res = arbitrage.arbitrage([2.10, 2.10], bankroll=1000)
    assert res.is_arb
    assert res.profit_pct == pytest.approx(0.05, abs=1e-3)
    # Payouts equal on both legs -> guaranteed regardless of outcome.
    assert res.legs[0].payout == pytest.approx(res.legs[1].payout)
    assert res.total_stake == pytest.approx(1000)
    assert res.guaranteed_profit == pytest.approx(res.legs[0].payout - 1000)


def test_no_arbitrage_when_sum_over_one():
    res = arbitrage.arbitrage([1.8, 1.9], bankroll=1000)
    assert not res.is_arb
    assert res.profit_pct < 0


def test_prediction_market_yes_no_arb():
    # YES @ $0.47 + NO @ $0.50 = $0.97 < $1 -> ~3.1% arb.
    res = arbitrage.two_way_from_probs(0.47, 0.50, bankroll=1000)
    assert res.is_arb
    assert res.profit_pct == pytest.approx((1 / 0.97) - 1, abs=1e-6)


# ----------------------------------------------------------------------------- ev
def test_poisson_binomial_sums_to_one():
    dist = ev.poisson_binomial([0.6, 0.7, 0.55])
    assert sum(dist) == pytest.approx(1.0)
    assert len(dist) == 4  # k = 0..3


def test_power_breakeven_and_slip_ev():
    # 2-pick power pays 3x -> break-even per leg = sqrt(1/3) ≈ 0.577.
    be = ev.power_leg_breakeven(2, 3.0)
    assert be == pytest.approx(math.sqrt(1 / 3), abs=1e-6)
    # Two legs exactly at break-even -> slip EV multiple == 1.0.
    assert ev.slip_ev_power([be, be], 3.0) == pytest.approx(1.0, abs=1e-6)
    # Better legs -> +EV.
    assert ev.slip_ev_power([0.65, 0.65], 3.0) > 1.0


def test_flex_breakeven_is_consistent():
    table = {3: 2.25, 2: 1.25}  # 3-pick flex
    be = ev.flex_leg_breakeven(3, table)
    assert ev.slip_ev_flex([be] * 3, table) == pytest.approx(1.0, abs=1e-3)


def test_leg_ev_pct_sign():
    be = ev.power_leg_breakeven(2, 3.0)
    good = ev.leg_ev_pct(0.65, be)
    bad = ev.leg_ev_pct(0.50, be)
    assert good.is_positive and good.ev_pct > 0
    assert not bad.is_positive and bad.ev_pct < 0
