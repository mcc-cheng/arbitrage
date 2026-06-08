# Sports Arbitrage + EV Scanner

A Python bot that scans betting / prediction-market platforms, detects **true
arbitrage** (guaranteed-profit locks) and **+EV** opportunities, and **alerts**
you. It does **not** place bets — you confirm and bet manually.

> ⚠️ **Read the [Caveats](#caveats--legal) before trusting any output.** This is a
> research/alerting tool. Sports-betting legality varies by jurisdiction and you
> are responsible for compliance and for verifying every line before betting.

## Two engines, two kinds of edge

Platforms are not the same kind of market, so "edge" means two different things:

- **Kalshi & Polymarket** are binary YES/NO markets → the **arbitrage engine**
  finds games where the best price on each outcome (across platforms) sums to
  under 100%, locking guaranteed profit.
- **PrizePicks** is fixed-payout DFS pick'em (not two-sided) → the **+EV engine**
  devigs a sportsbook line into a *fair* probability and flags props whose fair
  probability beats the slip's break-even.

## How it works

```
sources/ ──> normalize to Market objects ──> matching/ ──> engines/ ──> alerts/
(kalshi, polymarket,        (canonical        (strict      (arb + ev)   (console,
 theoddsapi, prizepicks)     models)           matching)                 discord, telegram)
```

The **math core** (`src/calc/`) is pure and fully unit-tested offline:
- `odds.py` — american/decimal/implied conversions
- `devig.py` — remove bookmaker vig → fair probability
- `arbitrage.py` — arb detection + bankroll stake sizing
- `ev.py` — fixed-payout EV (PrizePicks power/flex break-evens, Poisson-binomial)

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # fill in keys you have (none required to start)
```

Run it:

```bash
.venv/bin/python -m src.main --once -v   # one scan cycle, verbose
.venv/bin/python -m src.main             # run forever on config interval
.venv/bin/python -m pytest -q            # run the test suite
```

Kalshi and Polymarket public market data work **with no keys**. The Odds API
needs a free key; PrizePicks is off by default (see caveats).

## Configuration (`config.yaml`)

- `poll_interval_seconds`, `bankroll`
- `thresholds.arb_min_profit_pct`, `thresholds.ev_min_pct`
- `sources.*` — toggle each adapter on/off
- `sports` — which leagues to scan + their per-source ids
- `theoddsapi.*` — regions/markets and `cache_seconds` (conserves free credits)
- `prizepicks_payouts` — power/flex multipliers used by the EV math
- `ev.slip_type` (`power`|`flex`), `ev.slip_size`, `ev.line_tolerance`
- `alerts.*` — console (default) / discord / telegram

Secrets live in `.env`: `THE_ODDS_API_KEY`, optional `KALSHI_*`,
`DISCORD_WEBHOOK_URL`, `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`.

## Data sources

| Source | API | Cost | Notes |
|---|---|---|---|
| Kalshi | [official](https://docs.kalshi.com/) | free | public reads need no key; trading auth out of scope |
| Polymarket | [Gamma API](https://docs.polymarket.com/) | free | no auth for market data |
| The Odds API | [official](https://the-odds-api.com/) | free tier (500 credits) | sportsbook moneylines; **no Pinnacle** on free tier |
| PrizePicks | unofficial | free | **no public API — ToS risk, off by default** |

## Matching is deliberately strict

A false match would invent a fake "arbitrage" and could lose real money, so the
matcher drops anything it can't positively identify as the same game's winner
market:
- Polymarket winner markets are identified by their **dated event slug**
  (`nba-sas-nyk-2026-06-08`); spreads/totals/score-first/futures are rejected.
- The Odds API h2h markets use structured team/date fields.
- Kalshi accepts only clean single-matchup titles (its flat market scan is
  mostly parlays, which are rejected).
- An emitted arb's two legs **must come from different platforms** and
  compatible dates.

Every alert includes the raw market titles and links so you verify before betting.

## Caveats & legal

- **PrizePicks** has no public API. The adapter hits an undocumented endpoint
  that **may violate their Terms of Service**, is Cloudflare/rate-limit
  protected, and can break anytime. It is **disabled by default**. Enabling it is
  at your own risk.
- **The +EV engine needs sportsbook *player-prop* odds**, which the free The
  Odds API h2h feed does **not** include. The engine is built and tested, but
  will find nothing until you supply prop odds (a paid plan / aggregator). EV
  alerts are flagged lower-confidence because no Pinnacle is available to devig
  against on the free tier.
- **Kalshi** sports coverage via the flat market scan is limited; filtering by
  sport-specific series tickers is a future improvement.
- Genuine cross-platform arbitrages are **rare**. Reporting "no opportunities"
  is the normal, honest result most of the time.

## Roadmap (not in v1)

- Player-prop odds source to activate the +EV engine end-to-end
- Kalshi series-ticker filtering for cleaner sports coverage
- SQLite persistence + historical backtesting
- Optional automated execution on Kalshi/Polymarket (with safeguards)
