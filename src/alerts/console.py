"""Rich console alert sink (the default)."""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel

from ..models import Opportunity
from .base import AlertSink, format_opportunity

_console = Console()


class ConsoleSink(AlertSink):
    name = "console"

    def send(self, opps: list[Opportunity]) -> None:
        if not opps:
            _console.print("[dim]no new opportunities this cycle[/dim]")
            return
        for opp in opps:
            style = "green" if opp.kind == "arbitrage" else "cyan"
            _console.print(Panel(format_opportunity(opp), border_style=style, expand=False))
