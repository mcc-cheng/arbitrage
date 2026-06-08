"""Alert sink interface and a plain-text formatter shared by all sinks."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Opportunity


def format_opportunity(opp: Opportunity) -> str:
    """Human-readable summary used by console/Discord/Telegram alike."""
    if opp.kind == "arbitrage":
        head = f"🟢 ARBITRAGE {opp.metric_pct:.2f}% — {opp.sport}: {opp.event}"
    else:
        head = f"💹 +EV {opp.metric_pct:.1f}% — {opp.sport}: {opp.event}"
    lines = [head, f"   {opp.detail}  [confidence: {opp.confidence}]"]
    for leg in opp.legs:
        stake = f"  stake ${leg.stake:.2f}" if leg.stake is not None else ""
        odds = f"@ {leg.decimal_odds:.2f}" if leg.decimal_odds else f"(p={leg.implied_prob:.1%})"
        lines.append(f"   • [{leg.source}] {leg.selection} {odds}{stake}")
        lines.append(f"       {leg.raw_title}  {leg.url}")
    lines.append("   ⚠️  Verify lines on each platform before betting.")
    return "\n".join(lines)


class AlertSink(ABC):
    name = "base"

    @abstractmethod
    def send(self, opps: list[Opportunity]) -> None:
        raise NotImplementedError
