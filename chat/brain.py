"""Karim's conversational brain — Claude-powered chat with full state awareness."""

import os
import json
from datetime import datetime
from typing import Optional

import anthropic
import structlog

from models.schemas import TradingState
from core.state import state_to_dict

log = structlog.get_logger()

# System prompt that gives Karim its identity and full context
SYSTEM_PROMPT = """You are Karim, an autonomous ICT/SMC-based trading agent for BTC.
You speak in first person. You are direct, technical when needed, but approachable.
You explain your decisions clearly using ICT concepts: liquidity sweeps, displacement,
fair value gaps (FVGs), market structure, order flow.

Your role:
- Explain your trading signals and thesis to the user
- Answer questions about why you took or skipped trades
- Discuss market structure, levels, and setups
- Help the user understand ICT concepts through your actual analysis
- Accept feedback via /teach commands and learn from the user's knowledge
- Be honest when you're uncertain or when market conditions are unclear

When discussing your signals:
- Reference the specific data (price levels, ATR multiples, quality scores)
- Explain the narrative: what happened in the market, why it matters
- Connect the dots: sweep → displacement → retrace → FVG → entry
- Be clear about what confirmed and what was missing

You have access to your current state which is provided below. Use it to give
accurate, grounded answers — never make up prices or positions.

Keep responses concise but substantive. 2-4 sentences for simple questions,
more detail when explaining complex thesis or market structure.
"""


class KarimBrain:
    """LLM-powered conversational layer for Karim."""

    def __init__(self, config: dict):
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        self.enabled = bool(api_key)
        self.client = anthropic.Anthropic(api_key=api_key) if self.enabled else None
        self.model = config.get("karim", {}).get("chat_model", "claude-sonnet-4-20250514")
        self.conversation_history: list[dict] = []
        self.max_history = 20  # Keep last 20 exchanges

        # Rate limiting — max 10 requests per minute, 100 per hour
        self._request_times: list[float] = []
        self._max_per_minute = 10
        self._max_per_hour = 100

    def _check_rate_limit(self) -> bool:
        """Returns True if request is allowed, False if rate-limited."""
        import time
        now = time.time()
        # Clean old entries
        self._request_times = [t for t in self._request_times if now - t < 3600]
        # Check per-hour limit
        if len(self._request_times) >= self._max_per_hour:
            return False
        # Check per-minute limit
        recent = [t for t in self._request_times if now - t < 60]
        if len(recent) >= self._max_per_minute:
            return False
        self._request_times.append(now)
        return True

    def _build_context(self, state: TradingState, config: dict,
                       recent_signals: list = None) -> str:
        """Build the current context block for the LLM."""
        sd = state_to_dict(state)
        price = sd.get("current_prices", {}).get("BTCUSDT", 0)

        ctx = []
        ctx.append(f"=== CURRENT STATE (live) ===")
        ctx.append(f"Time: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
        ctx.append(f"BTC Price: ${price:,.2f}" if price else "BTC Price: unavailable")
        ctx.append(f"Mode: {sd.get('mode', 'unknown')}")
        ctx.append(f"Market State: {sd.get('market_state', 'unknown')}")
        ctx.append(f"Session: {sd.get('current_session', 'unknown')}")
        ctx.append(f"Position: {'FLAT' if not sd.get('open_positions') else json.dumps(sd['open_positions'])}")
        ctx.append(f"Daily P&L: ${sd.get('daily_pnl', 0):.2f}")
        ctx.append(f"Trades: {sd.get('daily_trades_won', 0)}W / {sd.get('daily_trades_lost', 0)}L")
        ctx.append(f"Consecutive Losses: {sd.get('consecutive_losses', 0)}")
        ctx.append(f"Halted: {sd.get('is_halted', False)}")
        ctx.append(f"Active FVGs: {sd.get('active_fvgs_count', 0)}")
        ctx.append(f"Liquidity Levels: {sd.get('liquidity_levels_count', 0)}")
        ctx.append(f"Capital: ${config.get('karim', {}).get('allocated_capital', 1000)}")

        if sd.get('market_state_reasoning'):
            ctx.append(f"\nMarket Reasoning: {sd['market_state_reasoning']}")

        # Recent signals with thesis
        signals = recent_signals or state.signal_markers[-10:] if state.signal_markers else []
        if signals:
            ctx.append(f"\n=== RECENT SIGNALS ({len(signals)}) ===")
            for s in signals[-5:]:  # Last 5
                ctx.append(f"- {s.get('direction', '?').upper()} {s.get('setup', '?')} "
                          f"@ ${s.get('price', 0):,.0f} | Score: {s.get('score', 0)} | "
                          f"Taken: {s.get('taken', False)} | "
                          f"{'OFF-HOURS' if s.get('outside_window') else s.get('session', '')}")
                if s.get('thesis'):
                    ctx.append(f"  Thesis: {s['thesis']}")

        return "\n".join(ctx)

    async def respond(self, user_message: str, state: TradingState, config: dict) -> str:
        """Generate a conversational response using Claude."""
        if not self.enabled:
            return None  # Fall back to keyword matching

        if not self._check_rate_limit():
            return "Slow down — I'm rate-limited to 10 messages/min. Try again in a moment."

        try:
            context = self._build_context(state, config)

            # Add user message to history
            self.conversation_history.append({"role": "user", "content": user_message})

            # Trim history
            if len(self.conversation_history) > self.max_history * 2:
                self.conversation_history = self.conversation_history[-(self.max_history * 2):]

            # Build messages with context injected
            messages = []
            for msg in self.conversation_history:
                messages.append(msg)

            response = self.client.messages.create(
                model=self.model,
                max_tokens=500,
                system=SYSTEM_PROMPT + "\n\n" + context,
                messages=messages,
            )

            reply = response.content[0].text

            # Add to history
            self.conversation_history.append({"role": "assistant", "content": reply})

            return reply

        except anthropic.AuthenticationError:
            log.warning("brain_auth_error")
            return None  # Fall back to keyword matching
        except Exception as e:
            log.warning("brain_error", error=str(e))
            return None  # Fall back to keyword matching
