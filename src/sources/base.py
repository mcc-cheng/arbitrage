"""Abstract data source. Every platform adapter implements `fetch()`.

Adapters take the loaded Config plus a shared httpx.AsyncClient and return a
flat list of canonical `Market` objects. They must NOT raise on a normal
empty/closed-market response; they log and return [] so one flaky source never
takes the whole scan down.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import httpx

from ..config import Config
from ..models import Market

log = logging.getLogger(__name__)


class DataSource(ABC):
    name: str = "base"

    def __init__(self, cfg: Config, client: httpx.AsyncClient):
        self.cfg = cfg
        self.client = client

    @abstractmethod
    async def fetch(self) -> list[Market]:
        """Return current markets for the configured sports. Never raises."""
        raise NotImplementedError

    async def safe_fetch(self) -> list[Market]:
        try:
            markets = await self.fetch()
            log.info("%s: fetched %d markets", self.name, len(markets))
            return markets
        except Exception as exc:  # noqa: BLE001 - one source must not kill the scan
            log.warning("%s: fetch failed: %s", self.name, exc)
            return []
