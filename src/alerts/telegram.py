"""Telegram bot alert sink (optional)."""

from __future__ import annotations

import logging

import httpx

from ..models import Opportunity
from .base import AlertSink, format_opportunity

log = logging.getLogger(__name__)


class TelegramSink(AlertSink):
    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id

    def send(self, opps: list[Opportunity]) -> None:
        if not (self.bot_token and self.chat_id) or not opps:
            return
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        for opp in opps:
            text = format_opportunity(opp)
            try:
                httpx.post(url, json={"chat_id": self.chat_id, "text": text[:4000]}, timeout=15)
            except Exception as exc:  # noqa: BLE001
                log.warning("telegram: failed to post alert: %s", exc)
