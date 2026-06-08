"""The Odds API adapter (sportsbook moneylines) — free tier, credit-aware.

Free credits are scarce, so each sport's response is cached for `cache_seconds`
and we log the remaining-credits header after every live call. Per event we
record, for each outcome:
  - the BEST decimal odds across books -> used by the arbitrage engine
  - the per-book consensus (average implied prob) -> used by the EV engine to
    devig into a fair probability (stored in market.raw["consensus"]).

Requires THE_ODDS_API_KEY in .env. Without it the adapter no-ops (returns []).
"""

from __future__ import annotations

import logging
import time

from ..calc.odds import decimal_to_implied
from ..models import Market, MarketType, Selection
from .base import DataSource

log = logging.getLogger(__name__)
BASE = "https://api.the-odds-api.com/v4"


class TheOddsApiSource(DataSource):
    name = "theoddsapi"

    def __init__(self, cfg, client):
        super().__init__(cfg, client)
        self._cache: dict[str, tuple[float, list[Market]]] = {}

    def _settings(self) -> dict:
        return self.cfg.get("theoddsapi", {})

    async def fetch(self) -> list[Market]:
        api_key = self.cfg.env.get("THE_ODDS_API_KEY", "")
        if not api_key:
            log.info("theoddsapi: no THE_ODDS_API_KEY set, skipping")
            return []

        s = self._settings()
        cache_ttl = int(s.get("cache_seconds", 120))
        markets: list[Market] = []
        for sport in self.cfg.sports:
            key = sport.get("theoddsapi_key")
            if not key:
                continue
            markets.extend(await self._fetch_sport(sport["name"], key, api_key, s, cache_ttl))
        return markets

    async def _fetch_sport(self, sport_name, sport_key, api_key, s, cache_ttl) -> list[Market]:
        now = time.monotonic()
        cached = self._cache.get(sport_key)
        if cached and (now - cached[0]) < cache_ttl:
            return cached[1]

        resp = await self.client.get(
            f"{BASE}/sports/{sport_key}/odds",
            params={
                "apiKey": api_key,
                "regions": s.get("regions", "us"),
                "markets": s.get("markets", "h2h"),
                "oddsFormat": s.get("odds_format", "decimal"),
            },
            timeout=30,
        )
        remaining = resp.headers.get("x-requests-remaining")
        used = resp.headers.get("x-requests-last")
        if remaining is not None:
            log.info("theoddsapi: %s used=%s remaining=%s credits", sport_key, used, remaining)
        resp.raise_for_status()

        out = [self._to_market(sport_name, ev) for ev in resp.json()]
        out = [m for m in out if m is not None]
        self._cache[sport_key] = (now, out)
        return out

    def _to_market(self, sport_name: str, ev: dict) -> Market | None:
        home, away = ev.get("home_team"), ev.get("away_team")
        # Gather every h2h price across books, grouped by outcome name.
        best: dict[str, float] = {}            # name -> best decimal odds
        implied_samples: dict[str, list[float]] = {}
        for bk in ev.get("bookmakers", []):
            for mkt in bk.get("markets", []):
                if mkt.get("key") != "h2h":
                    continue
                for oc in mkt.get("outcomes", []):
                    name, price = oc.get("name"), oc.get("price")
                    if not name or not price or price <= 1.0:
                        continue
                    if price > best.get(name, 0):
                        best[name] = price
                    implied_samples.setdefault(name, []).append(decimal_to_implied(price))

        if len(best) < 2:
            return None  # need both sides for arb/devig

        selections = [
            Selection(name=name, implied_prob=decimal_to_implied(dec), decimal_odds=dec)
            for name, dec in best.items()
        ]
        consensus = {name: sum(v) / len(v) for name, v in implied_samples.items()}
        return Market(
            source=self.name,
            market_type=MarketType.MONEYLINE,
            sport=sport_name,
            event=f"{away} @ {home}" if home and away else ev.get("id", ""),
            selections=selections,
            url="https://the-odds-api.com/",
            raw_title=f"{away} @ {home}",
            commence_time=ev.get("commence_time"),
            home_team=home,
            away_team=away,
            raw={"consensus": consensus, "event": ev},
        )
