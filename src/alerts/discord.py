"""Discord webhook alert sink (optional)."""

from __future__ import annotations

import logging

import httpx

from ..models import Opportunity
from .base import AlertSink, format_opportunity

log = logging.getLogger(__name__)


class DiscordSink(AlertSink):
    name = "discord"

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send(self, opps: list[Opportunity]) -> None:
        if not self.webhook_url or not opps:
            return
        for opp in opps:
            content = "```\n" + format_opportunity(opp) + "\n```"
            try:
                httpx.post(self.webhook_url, json={"content": content[:1900]}, timeout=15)
            except Exception as exc:  # noqa: BLE001
                log.warning("discord: failed to post alert: %s", exc)
