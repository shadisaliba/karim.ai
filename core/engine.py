"""TradingEngine — main async loop triggered on 5m candle close.
Runs Layer 1 → 2 → 3 → 4, manages state, logs everything. Section 3.3."""

import asyncio
import json
from datetime import datetime

import structlog

from models.schemas import TradingState, SetupSignal
from modules.market_state import MarketStateClassifier
from modules.setup_detector import SetupDetector
from modules.fvg import FVGEngine
from execution.executor import ExecutionEngine
from execution.risk import RiskGovernor
from core.session_manager import SessionManager
from core.event_calendar import EventCalendar
from core.state import persist_state, record_trade_result, state_to_dict
from trade_logging.reasoning import ReasoningBuilder
from trade_logging.trade_log import TradeLogWriter
from models.schemas import TradeLog

log = structlog.get_logger()


class TradingEngine:
    def __init__(self, config: dict, state: TradingState,
                 candle_store=None, broker=None, fallback_broker=None,
                 alert_dispatcher=None, knowledge_base=None):
        self.config = config
        self.state = state
        self.candle_store = candle_store
        self.alert_dispatcher = alert_dispatcher
        self.knowledge_base = knowledge_base

        self.session_mgr = SessionManager(config)
        self.event_cal = EventCalendar(config)
        self.event_cal.load_from_json()

        self.market_classifier = MarketStateClassifier(config)
        self.setup_detector = SetupDetector(config)
        self.fvg_engine = FVGEngine(config)
        self.risk_governor = RiskGovernor(config, self.session_mgr, self.event_cal)

        self.executor = ExecutionEngine(
            config, broker, fallback_broker, self.risk_governor
        ) if broker else None

        self.reasoning_builder = ReasoningBuilder()
        self.trade_log_writer = TradeLogWriter()

        self._new_candle_event = asyncio.Event()
        self._running = False

    def notify_new_candle(self) -> None:
        """Called by WebSocket handler when a new closed 5m candle arrives."""
        self._new_candle_event.set()

    async def run(self) -> None:
        """Main loop — awaits new 5m candle, runs pipeline."""
        self._running = True
        log.info("engine_started", mode=self.state.mode)

        # Set session immediately on startup
        now = datetime.utcnow()
        _, session = self.session_mgr.is_trading_allowed(now)
        self.state.current_session = session

        # Run initial cycle immediately if we have data (don't wait for first 5m close)
        await asyncio.sleep(5)  # Let data feeds connect first
        try:
            await self._cycle()
            log.info("engine_initial_cycle_complete")
        except Exception as e:
            log.warning("engine_initial_cycle_error", error=str(e))

        while self._running:
            await self._new_candle_event.wait()
            self._new_candle_event.clear()

            try:
                await self._cycle()
            except Exception as e:
                log.critical("engine_cycle_error", error=str(e))
                if self.alert_dispatcher:
                    await self.alert_dispatcher.send("CRITICAL", f"Engine error: {e}")

    async def _cycle(self) -> None:
        """Single engine cycle — Layer 1 through 4."""
        now = datetime.utcnow()

        # Update session
        allowed, session = self.session_mgr.is_trading_allowed(now)
        self.state.current_session = session

        # Check halt
        halted, halt_reason = self.event_cal.is_halted(now)
        if halted:
            self.state.is_halted = True
            self.state.halt_reason = halt_reason
            log.info("engine_halted", reason=halt_reason)
            return

        if self.state.is_halted and not halted:
            self.state.is_halted = False
            self.state.halt_reason = ""

        # Load candles
        if not self.candle_store:
            return

        candles_5m = await self.candle_store.get("5m", 300)
        candles_1h = await self.candle_store.get("1h", 168)
        candles_4h = await self.candle_store.get("4h", 120)
        candles_15m = await self.candle_store.get("15m", 200)

        candles_by_tf = {
            "5m": candles_5m, "15m": candles_15m,
            "1h": candles_1h, "4h": candles_4h,
        }

        # Load KB
        kb_entries = []
        if self.knowledge_base:
            kb_entries = await self.knowledge_base.get_all_active()

        # LAYER 1: Market State Classification
        market_state, reasoning = self.market_classifier.classify(candles_by_tf, kb_entries)
        self.state.market_state = market_state
        self.state.market_state_reasoning = reasoning

        log.info("engine_layer1", state=market_state, session=session)

        # Always update FVGs regardless of market state
        if candles_5m:
            self.state.active_fvgs = self.fvg_engine.scan(candles_5m, self.state.active_fvgs)

        # Always update liquidity levels (feeds the UI regardless of signals)
        try:
            struct_candles = candles_5m if len(candles_5m) >= 50 else candles_15m
            if len(struct_candles) >= 50:
                structure = self.setup_detector.structure_engine.analyze(struct_candles)
                candles_1m = await self.candle_store.get("1m", 500) if self.candle_store else []
                session_times = self.session_mgr.get_session_times(now) if hasattr(self.session_mgr, 'get_session_times') else None
                levels = self.setup_detector.liquidity_engine.identify_levels(
                    structure.swings, candles_1m=candles_1m,
                    session_times=session_times, kb_entries=kb_entries,
                )
                self.state.liquidity_levels = levels[:20]  # Top 20 levels
                log.info("engine_levels_updated", count=len(self.state.liquidity_levels))
        except Exception as e:
            log.warning("engine_levels_error", error=str(e))

        # LAYER 2: Setup Detection — ALWAYS runs, even during no_trade
        # Signals are tracked/logged regardless. Only execution is gated.
        # Use neutral direction when market state is no_trade (scan both directions)
        scan_state = market_state if market_state != "no_trade" else "range"
        signal = self.setup_detector.detect(
            scan_state, candles_by_tf, self.state.active_fvgs, kb_entries
        )

        if signal is None:
            log.info("engine_no_signal", market_state=market_state)
            return

        log.info("engine_signal", setup=signal.setup_type, direction=signal.direction,
                 score=signal.combined_score)

        # Add signal marker for chart display
        marker = {
            "time": int(now.timestamp()),
            "price": signal.entry_price,
            "direction": signal.direction,
            "setup": signal.setup_type,
            "score": round(signal.combined_score, 2),
            "stop": signal.stop_price,
            "tp1": signal.tp1_price,
            "taken": False,  # Updated below if executed
            "session": session,
            "outside_window": not allowed,
        }
        self.state.signal_markers.append(marker)
        # Keep last 50 markers
        if len(self.state.signal_markers) > 50:
            self.state.signal_markers = self.state.signal_markers[-50:]

        # Build reasoning (technical + human thesis)
        reasoning_text = self.reasoning_builder.build(
            signal, market_state, session, [e.id for e in kb_entries if e.times_referenced > 0]
        )

        # Log trade (signal, whether taken or not)
        trade_entry = TradeLog(
            instrument="BTCUSDT",
            timestamp=now,
            market_state=market_state,
            session=session,
            setup_type=signal.setup_type,
            combined_score=signal.combined_score,
            displacement_strength=signal.displacement.strength_score if signal.displacement else 0,
            retrace_quality=signal.retrace.quality_score if signal.retrace else 0,
            signal_generated=True,
            entry_price=signal.entry_price,
            stop_price=signal.stop_price,
            tp1_price=signal.tp1_price,
            tp2_price=signal.tp2_price,
            reasoning_chain=reasoning_text,
        )

        # LAYER 3+4: Execution — gated by market state + session
        skip_reason = ""
        if market_state == "no_trade":
            skip_reason = f"market_state={market_state}: {reasoning}"
            marker["taken"] = False
            log.info("engine_signal_skipped_no_trade", setup=signal.setup_type,
                     direction=signal.direction, score=signal.combined_score, reason=skip_reason)
        elif self.executor and allowed:
            current_price = self.state.current_prices.get("BTCUSDT", 0)
            atr = None
            if candles_5m:
                from modules.structure import StructureEngine
                atr = StructureEngine.calculate_atr(candles_5m, 14)

            fill = await self.executor.execute(signal, self.state, current_price, atr)
            if fill:
                trade_entry.trade_taken = True
                trade_entry.position_size_coins = fill.size_coins
                trade_entry.notional_usd = fill.notional_usd
                # Mark signal marker as taken
                if self.state.signal_markers:
                    self.state.signal_markers[-1]["taken"] = True

                # Alert with thesis
                if self.alert_dispatcher:
                    thesis = self.reasoning_builder.thesis(signal, market_state, session, taken=True)
                    await self.alert_dispatcher.send(
                        "INFO", f"TRADE OPENED: {signal.setup_type} {signal.direction} @ {fill.fill_price}\n{thesis}"
                    )
            else:
                trade_entry.trade_taken = False
                skip_reason = "execution_blocked_or_signal_only"
                trade_entry.skip_reason = skip_reason
        elif not allowed:
            skip_reason = f"outside_trading_window_{session}"
            trade_entry.trade_taken = False
            trade_entry.skip_reason = skip_reason
        else:
            skip_reason = "signal_only_mode"
            trade_entry.trade_taken = False
            trade_entry.skip_reason = skip_reason

        # Generate human-readable thesis and attach to marker + trade log
        thesis = self.reasoning_builder.thesis(
            signal, market_state, session,
            taken=trade_entry.trade_taken, skip_reason=skip_reason,
        )
        trade_entry.reasoning_chain = reasoning_text + "\n\n--- THESIS ---\n" + thesis

        # Attach thesis to the signal marker for chart tooltip
        if self.state.signal_markers:
            self.state.signal_markers[-1]["thesis"] = thesis

        # Push thesis to chat via alert (so user sees it in the terminal)
        if self.alert_dispatcher:
            level = "INFO" if trade_entry.trade_taken else "SIGNAL"
            prefix = "SIGNAL" if not trade_entry.trade_taken else "TRADE"
            await self.alert_dispatcher.send(level, f"{prefix}: {thesis}")

        await self.trade_log_writer.write(trade_entry)
        await persist_state(self.state)

    def stop(self) -> None:
        self._running = False
        self._new_candle_event.set()  # Unblock wait
