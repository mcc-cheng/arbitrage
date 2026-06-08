"""Load configuration from config.yaml and secrets from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    raw: dict[str, Any]
    env: dict[str, str] = field(default_factory=dict)

    # --- convenience accessors -------------------------------------------------
    @property
    def poll_interval(self) -> int:
        return int(self.raw.get("poll_interval_seconds", 60))

    @property
    def bankroll(self) -> float:
        return float(self.raw.get("bankroll", 1000))

    @property
    def thresholds(self) -> dict[str, float]:
        return self.raw.get("thresholds", {})

    @property
    def enabled_sources(self) -> dict[str, bool]:
        return self.raw.get("sources", {})

    @property
    def sports(self) -> list[dict]:
        return self.raw.get("sports", [])

    def source_enabled(self, name: str) -> bool:
        return bool(self.enabled_sources.get(name, False))

    def get(self, key: str, default: Any = None) -> Any:
        return self.raw.get(key, default)


def load_config(path: str | os.PathLike | None = None) -> Config:
    load_dotenv(ROOT / ".env")
    cfg_path = Path(path) if path else ROOT / "config.yaml"
    raw = yaml.safe_load(cfg_path.read_text()) or {}
    env = {
        "THE_ODDS_API_KEY": os.getenv("THE_ODDS_API_KEY", ""),
        "KALSHI_API_KEY_ID": os.getenv("KALSHI_API_KEY_ID", ""),
        "KALSHI_PRIVATE_KEY_PATH": os.getenv("KALSHI_PRIVATE_KEY_PATH", ""),
        "DISCORD_WEBHOOK_URL": os.getenv("DISCORD_WEBHOOK_URL", ""),
        "TELEGRAM_BOT_TOKEN": os.getenv("TELEGRAM_BOT_TOKEN", ""),
        "TELEGRAM_CHAT_ID": os.getenv("TELEGRAM_CHAT_ID", ""),
    }
    return Config(raw=raw, env=env)
