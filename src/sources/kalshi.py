"""Kalshi adapter using the public market-data REST API (no auth needed to read).

Kalshi exposes thousands of markets, so we bound the scan to a configurable
number of pages of open markets and keep only those whose title looks like one
of the configured sports (decided later by the matcher). Prices come in the
`*_dollars` fields (0..1) and are implied probabilities directly.

Authenticated trading is intentionally out of scope (alert-only bot); the key
fields in .env are wired for a future signed-request upgrade.
"""

from __future__ import annotations

from ..models import Market, MarketType, Selection
from .base import DataSource

# Unified Kalshi host that currently serves both elections and the wider market
# catalogue. Overridable via config `kalshi.base_url`.
DEFAULT_BASE = "https://api.elections.kalshi.com/trade-api/v2"


def _f(value) -> float | None:
    try:
        f = float(value)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


class KalshiSource(DataSource):
    name = "kalshi"

    def _base(self) -> str:
        return self.cfg.get("kalshi", {}).get("base_url", DEFAULT_BASE)

    async def fetch(self) -> list[Market]:
        max_pages = int(self.cfg.get("kalshi", {}).get("max_pages", 3))
        page_size = int(self.cfg.get("kalshi", {}).get("page_size", 1000))

        markets: list[Market] = []
        cursor = None
        for _ in range(max_pages):
            params = {"limit": page_size, "status": "open"}
            if cursor:
                params["cursor"] = cursor
            resp = await self.client.get(f"{self._base()}/markets", params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            for mk in data.get("markets", []):
                m = self._to_market(mk)
                if m is not None:
                    markets.append(m)
            cursor = data.get("cursor")
            if not cursor:
                break
        return markets

    def _to_market(self, mk: dict) -> Market | None:
        # Prefer the resting best quotes; fall back to last trade for thin books.
        yes_ask = _f(mk.get("yes_ask_dollars"))
        no_ask = _f(mk.get("no_ask_dollars"))
        last = _f(mk.get("last_price_dollars"))

        yes_prob = yes_ask if yes_ask is not None else last
        no_prob = no_ask if no_ask is not None else (1.0 - last if last is not None else None)
        if yes_prob is None or no_prob is None:
            return None
        if not (0.0 < yes_prob < 1.0 and 0.0 < no_prob < 1.0):
            return None

        title = mk.get("title", "")
        ticker = mk.get("ticker", "")
        selections = [
            Selection(name="Yes", implied_prob=yes_prob, price=yes_prob,
                      decimal_odds=1.0 / yes_prob),
            Selection(name="No", implied_prob=no_prob, price=no_prob,
                      decimal_odds=1.0 / no_prob),
        ]
        return Market(
            source=self.name,
            market_type=MarketType.BINARY,
            sport="",  # assigned by the matcher from the title
            event=title,
            selections=selections,
            url=f"https://kalshi.com/markets/{mk.get('event_ticker','')}",
            raw_title=title,
            commence_time=mk.get("close_time"),
            raw=mk,
        )
