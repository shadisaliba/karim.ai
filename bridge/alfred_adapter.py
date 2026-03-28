"""Optional Alfred bridge — registers Karim as karim_004 in Alfred's registry.
Converts SetupSignal → TradeProposal. Zero imports from Stratton Oakmont codebase."""

from models.schemas import SetupSignal


class AlfredAdapter:
    """Optional plugin to integrate with Alfred's agent registry."""

    AGENT_ID = "karim_004"
    AGENT_NAME = "Karim"
    AGENT_TYPE = "market_structure"

    def __init__(self, config: dict = None):
        self.config = config or {}
        self.enabled = False

    def register(self, registry: dict) -> None:
        """Register Karim in Alfred's agent registry."""
        registry[self.AGENT_ID] = {
            "name": self.AGENT_NAME,
            "type": self.AGENT_TYPE,
            "status": "active",
            "instruments": self.config.get("karim", {}).get("instruments", ["BTCUSDT"]),
        }
        self.enabled = True

    def signal_to_proposal(self, signal: SetupSignal) -> dict:
        """Convert Karim's SetupSignal to Alfred's TradeProposal format."""
        return {
            "agent_id": self.AGENT_ID,
            "agent_name": self.AGENT_NAME,
            "instrument": "BTCUSDT",
            "direction": signal.direction,
            "entry_price": signal.entry_price,
            "stop_price": signal.stop_price,
            "tp1_price": signal.tp1_price,
            "tp2_price": signal.tp2_price,
            "confidence": signal.combined_score,
            "setup_type": signal.setup_type,
            "reasoning": signal.reasoning,
        }

    def report_pnl(self, pnl_usd: float, trade_id: str) -> dict:
        """Format P&L for Alfred's dashboard."""
        return {
            "agent_id": self.AGENT_ID,
            "trade_id": trade_id,
            "pnl_usd": pnl_usd,
        }
