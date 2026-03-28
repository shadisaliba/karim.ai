"""Natural language response builder — /explain narrative and formatted responses."""

from datetime import datetime
from models.schemas import TradingState, FairValueGap


class Responder:
    """Builds human-readable responses for chat commands."""

    def status(self, state: TradingState) -> str:
        pos_text = "FLAT"
        if state.open_positions:
            for ticker, pos in state.open_positions.items():
                pos_text = f"{pos.side.upper()} {ticker} @ {pos.entry_price} | P&L: ${pos.unrealized_pnl:.2f}"

        lines = [
            f"Market State: {state.market_state}",
            f"Session: {state.current_session}",
            f"Mode: {state.mode}",
            f"Position: {pos_text}",
            f"Daily P&L: ${state.daily_pnl:.2f}",
            f"Trades: {state.daily_trades_won}W / {state.daily_trades_lost}L",
            f"Consecutive Losses: {state.consecutive_losses}",
            f"Data Feed: {'healthy' if state.data_feed_healthy else 'UNHEALTHY'}",
            f"Exchange: {'connected' if state.exchange_connected else 'DISCONNECTED'}",
        ]
        if state.is_halted:
            lines.append(f"HALTED: {state.halt_reason}")
        return "\n".join(lines)

    def explain(self, state: TradingState) -> str:
        """Full natural language explanation of current thinking."""
        parts = []
        parts.append(f"Right now I classify the market as **{state.market_state}**.")
        if state.market_state_reasoning:
            parts.append(state.market_state_reasoning)

        if state.active_fvgs:
            parts.append(f"\nI'm tracking {len(state.active_fvgs)} active FVGs.")

        if state.liquidity_levels:
            parts.append(f"Monitoring {len(state.liquidity_levels)} liquidity levels.")

        if state.open_positions:
            for ticker, pos in state.open_positions.items():
                parts.append(f"\nPosition: {pos.side} {ticker} @ {pos.entry_price}")
                parts.append(f"Stop: {pos.stop_price} | TP1: {pos.tp1_price} | State: {pos.state}")
        else:
            parts.append("\nNo open positions. Watching for setups.")

        return "\n".join(parts)

    def levels(self, levels: list) -> str:
        """Format liquidity levels."""
        if not levels:
            return "No liquidity levels tracked."
        lines = [f"Tracking {len(levels)} levels:"]
        for lvl in levels[:15]:
            swept = " (swept)" if lvl.get("swept") else ""
            source = f" [{lvl.get('source', 'computed')}]" if lvl.get("source", "computed") != "computed" else ""
            lines.append(f"  {lvl['price']:.2f} {lvl.get('type', '')} w={lvl.get('weight', 0):.1f}{swept}{source}")
        return "\n".join(lines)

    def fvgs(self, fvgs: list) -> str:
        """Format active FVGs."""
        if not fvgs:
            return "No active FVGs."
        lines = [f"Active FVGs: {len(fvgs)}"]
        for f in fvgs:
            if isinstance(f, FairValueGap):
                lines.append(f"  {f.direction.upper()} {f.bottom:.2f}-{f.top:.2f} | TF: {f.timeframe} | Score: {f.quality_score:.2f} | State: {f.state}")
            elif isinstance(f, dict):
                lines.append(f"  {f.get('direction', '').upper()} {f.get('bottom', 0):.2f}-{f.get('top', 0):.2f}")
        return "\n".join(lines)

    def risk(self, state: TradingState, config: dict = None) -> str:
        """Format risk status."""
        capital = config.get("karim", {}).get("allocated_capital", 500) if config else 500
        pnl_pct = (state.daily_pnl / capital * 100) if capital > 0 else 0
        lines = [
            f"Daily P&L: ${state.daily_pnl:.2f} ({pnl_pct:.2f}%)",
            f"Consecutive Losses: {state.consecutive_losses}",
            f"Cooldown: {'until ' + state.cooldown_until.isoformat() if state.cooldown_until else 'inactive'}",
            f"Positions: {len(state.open_positions)}",
        ]
        return "\n".join(lines)

    def performance(self, trades: list) -> str:
        """Aggregate performance from trade logs."""
        if not trades:
            return "No trades recorded yet."
        total = len(trades)
        wins = sum(1 for t in trades if t.get("pnl_usd", 0) > 0)
        losses = sum(1 for t in trades if t.get("pnl_usd", 0) < 0)
        total_pnl = sum(t.get("pnl_usd", 0) for t in trades)
        winrate = wins / total * 100 if total > 0 else 0
        return f"Total trades: {total} | Wins: {wins} | Losses: {losses} | Winrate: {winrate:.1f}% | P&L: ${total_pnl:.2f}"

    def help(self) -> str:
        from chat.commands import CommandParser
        return CommandParser.help_text()
