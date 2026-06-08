"""Entry point: scan loop that fetches sources, finds opportunities, and alerts.

Usage:
    python -m src.main            # run forever on the configured interval
    python -m src.main --once     # single cycle (good for testing / cron)
"""

from __future__ import annotations

import argparse
import asyncio
import logging

import httpx

from .alerts.console import ConsoleSink
from .alerts.discord import DiscordSink
from .alerts.telegram import TelegramSink
from .config import Config, load_config
from .engines.arb_engine import find_arbitrage
from .engines.ev_engine import find_ev
from .matching.matcher import match
from .models import Opportunity
from .sources.base import DataSource
from .sources.kalshi import KalshiSource
from .sources.polymarket import PolymarketSource
from .sources.prizepicks import PrizePicksSource
from .sources.theoddsapi import TheOddsApiSource

log = logging.getLogger("arbitrage")

SOURCE_CLASSES = {
    "kalshi": KalshiSource,
    "polymarket": PolymarketSource,
    "theoddsapi": TheOddsApiSource,
    "prizepicks": PrizePicksSource,
}


def build_sources(cfg: Config, client: httpx.AsyncClient) -> list[DataSource]:
    return [cls(cfg, client) for name, cls in SOURCE_CLASSES.items()
            if cfg.source_enabled(name)]


def build_sinks(cfg: Config):
    sinks = []
    alerts = cfg.get("alerts", {})
    if alerts.get("console", True):
        sinks.append(ConsoleSink())
    if alerts.get("discord") and cfg.env.get("DISCORD_WEBHOOK_URL"):
        sinks.append(DiscordSink(cfg.env["DISCORD_WEBHOOK_URL"]))
    if alerts.get("telegram") and cfg.env.get("TELEGRAM_BOT_TOKEN"):
        sinks.append(TelegramSink(cfg.env["TELEGRAM_BOT_TOKEN"], cfg.env["TELEGRAM_CHAT_ID"]))
    return sinks


async def scan_once(cfg: Config, sources: list[DataSource]) -> list[Opportunity]:
    results = await asyncio.gather(*(s.safe_fetch() for s in sources))
    markets = [m for batch in results for m in batch]
    log.info("scan: %d markets from %d sources", len(markets), len(sources))

    sport_names = [s["name"] for s in cfg.sports]
    events = match(markets, sport_names)
    opps = find_arbitrage(events, cfg) + find_ev(markets, cfg)
    opps.sort(key=lambda o: o.metric_pct, reverse=True)
    return opps


async def run(cfg: Config, once: bool) -> None:
    seen: set[str] = set()
    async with httpx.AsyncClient(follow_redirects=True) as client:
        sources = build_sources(cfg, client)
        sinks = build_sinks(cfg)
        log.info("sources: %s | sinks: %s",
                 [s.name for s in sources], [s.name for s in sinks])

        while True:
            opps = await scan_once(cfg, sources)
            fresh = [o for o in opps if o.key not in seen]
            for o in fresh:
                seen.add(o.key)
            for sink in sinks:
                sink.send(fresh)

            if once:
                return
            await asyncio.sleep(cfg.poll_interval)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sports arbitrage + EV scanner")
    parser.add_argument("--once", action="store_true", help="run a single scan cycle")
    parser.add_argument("--config", default=None, help="path to config.yaml")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg = load_config(args.config)
    asyncio.run(run(cfg, once=args.once))


if __name__ == "__main__":
    main()
