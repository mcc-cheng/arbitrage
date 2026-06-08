"""Polymarket adapter using the public Gamma API (no auth, free).

We pull active events tagged `sports`, then flatten their binary markets.
Gamma already publishes `outcomePrices` (the current market prices, 0..1) which
are implied probabilities directly, so no CLOB call is needed for v1.
"""

from __future__ import annotations

import json

from ..models import Market, MarketType, Selection
from .base import DataSource

GAMMA = "https://gamma-api.polymarket.com"


def _parse_json_list(value) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return []
    return []


class PolymarketSource(DataSource):
    name = "polymarket"

    async def fetch(self) -> list[Market]:
        resp = await self.client.get(
            f"{GAMMA}/events",
            params={
                "closed": "false",
                "active": "true",
                "tag_slug": "sports",
                "order": "volume24hr",
                "ascending": "false",
                "limit": 200,
            },
            timeout=30,
        )
        resp.raise_for_status()
        events = resp.json()

        markets: list[Market] = []
        for ev in events:
            title = ev.get("title", "")
            for mk in ev.get("markets", []) or []:
                outcomes = _parse_json_list(mk.get("outcomes"))
                prices = _parse_json_list(mk.get("outcomePrices"))
                if len(outcomes) != 2 or len(prices) != 2:
                    continue  # v1 handles two-outcome markets only
                try:
                    probs = [float(p) for p in prices]
                except (TypeError, ValueError):
                    continue
                if not all(0.0 < p < 1.0 for p in probs):
                    continue

                selections = [
                    Selection(name=str(o), implied_prob=p, price=p,
                              decimal_odds=(1.0 / p) if p > 0 else None)
                    for o, p in zip(outcomes, probs)
                ]
                markets.append(Market(
                    source=self.name,
                    market_type=MarketType.BINARY,
                    sport="",  # assigned by the matcher from the slug
                    event=title,
                    selections=selections,
                    url=f"https://polymarket.com/event/{ev.get('slug','')}",
                    raw_title=mk.get("question", title),
                    commence_time=mk.get("gameStartTime") or ev.get("startDate"),
                    # market_slug is the structural signal the matcher relies on:
                    # a game-winner market's slug equals the dated event slug.
                    raw={"market_slug": mk.get("slug", ""), "event_slug": ev.get("slug", "")},
                ))
        return markets
