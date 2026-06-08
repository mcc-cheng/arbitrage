"""PrizePicks adapter (UNOFFICIAL / reverse-engineered).

WARNING: PrizePicks has no public API. This hits an undocumented endpoint and
may violate their Terms of Service; it is rate-limited / Cloudflare-protected
and can break at any time. It is DISABLED by default in config.yaml. Use at your
own risk and responsibility.

PrizePicks is fixed-payout DFS, so its lines have no price/probability of their
own. We emit OVER_UNDER markets (player, stat, line) with neutral 0.5 selections;
the EV engine derives the fair probability from a matched sportsbook line.
"""

from __future__ import annotations

import asyncio
import logging

from ..models import Market, MarketType, Selection
from .base import DataSource

log = logging.getLogger(__name__)
BASE = "https://api.prizepicks.com/projections"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Origin": "https://app.prizepicks.com",
    "Referer": "https://app.prizepicks.com/",
}


class PrizePicksSource(DataSource):
    name = "prizepicks"

    async def fetch(self) -> list[Market]:
        markets: list[Market] = []
        for sport in self.cfg.sports:
            league_id = sport.get("prizepicks_league_id")
            if not league_id:
                continue
            markets.extend(await self._fetch_league(sport["name"], league_id))
            await asyncio.sleep(2.0)  # be polite; avoid rate-limit/Cloudflare
        return markets

    async def _fetch_league(self, sport_name: str, league_id) -> list[Market]:
        resp = await self.client.get(
            BASE,
            params={"league_id": league_id, "per_page": 250, "single_stat": "true"},
            headers=_HEADERS,
            timeout=30,
        )
        if resp.status_code != 200:
            log.warning("prizepicks: league %s returned HTTP %s (likely blocked)",
                        league_id, resp.status_code)
            return []
        payload = resp.json()

        # Build a player lookup from the JSON:API `included` section.
        players: dict[str, dict] = {}
        for inc in payload.get("included", []):
            if inc.get("type") in ("new_player", "player"):
                players[inc["id"]] = inc.get("attributes", {})

        markets: list[Market] = []
        for proj in payload.get("data", []):
            attrs = proj.get("attributes", {})
            line = attrs.get("line_score")
            stat = attrs.get("stat_type")
            if line is None or stat is None:
                continue
            rel = proj.get("relationships", {}).get("new_player", {}).get("data", {})
            player_attrs = players.get(rel.get("id", ""), {})
            player_name = player_attrs.get("name") or attrs.get("description", "")

            selections = [
                Selection(name=f"Over {line}", implied_prob=0.5, point=float(line)),
                Selection(name=f"Under {line}", implied_prob=0.5, point=float(line)),
            ]
            markets.append(Market(
                source=self.name,
                market_type=MarketType.OVER_UNDER,
                sport=sport_name,
                event=f"{player_name} {stat} {line}",
                selections=selections,
                url="https://app.prizepicks.com/",
                raw_title=f"{player_name} {stat} o/u {line}",
                player=player_name,
                stat=stat,
                raw=attrs,
            ))
        return markets
