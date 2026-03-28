"""All 17 dataclasses for Karim — the single source of truth for data models."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Candle:
    """OHLCV candle data."""
    timestamp: datetime
    close_time: datetime
    timeframe: str
    instrument: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    trades: int
    is_closed: bool = True


@dataclass
class StructureState:
    """Output of Module A — Structure Engine."""
    structure: str = "neutral"              # "bullish" | "bearish" | "neutral"
    structure_sequence: list = field(default_factory=list)  # [(type, price, time), ...]
    swings: list = field(default_factory=list)
    mss: Optional[dict] = None              # {direction, price, time} or None
    ema_values: dict = field(default_factory=dict)  # {21: float, 50: float, 200: float}
    atr: Optional[float] = None


@dataclass
class LiquiditySweep:
    """Output of Module B — Liquidity Engine sweep detection."""
    sweep_detected: bool = False
    level_price: float = 0.0
    level_type: str = ""                    # swing_high, equal_lows, session_high, etc.
    level_source: str = ""                  # "computed" | "user_kb:{id}"
    sweep_price: float = 0.0               # Price that swept past the level
    sweep_depth_pct: float = 0.0           # How far past the level
    close_reclaimed: bool = False           # Did price close back inside
    reclaim_candles: int = 0                # How many candles to reclaim
    sweep_time: Optional[datetime] = None
    level_weight: float = 3.0              # Priority weight


@dataclass
class DisplacementEvent:
    """Output of Module C — Displacement Engine."""
    displacement_detected: bool = False
    direction: str = ""                     # "bullish" | "bearish"
    strength_score: float = 0.0
    atr_multiple: float = 0.0
    body_ratio_avg: float = 0.0
    overlap_score: float = 0.0
    volume_expansion: float = 0.0
    num_candles: int = 0
    displacement_high: float = 0.0
    displacement_low: float = 0.0
    displacement_candles: list = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None


@dataclass
class RetraceQuality:
    """Output of Module D — Retrace Quality Engine."""
    quality_score: float = 0.0
    depth_pct: float = 0.0                  # Fibonacci retrace %
    overlap_score: float = 0.0
    body_ratio: float = 0.0                 # Retrace avg body / displacement avg body
    volume_contraction: float = 0.0         # Retrace vol / displacement vol
    ema_rejection: bool = False
    reclaim_failure: bool = True
    retrace_candles: list = field(default_factory=list)
    retrace_high: float = 0.0
    retrace_low: float = 0.0
    disqualified: bool = False
    disqualify_reason: str = ""


@dataclass
class FairValueGap:
    """Output of Module E — FVG Engine."""
    fvg_id: str = ""
    instrument: str = ""
    direction: str = ""                     # "bullish" | "bearish"
    timeframe: str = ""
    top: float = 0.0
    bottom: float = 0.0
    midpoint: float = 0.0                   # CE (consequent encroachment)
    formation_time: Optional[datetime] = None
    state: str = "unmitigated"              # unmitigated | partially_mitigated | fully_mitigated | inverted
    preceded_by_sweep: bool = False
    broke_structure: bool = False
    zone_location: str = ""                 # "premium" | "discount" | "equilibrium"
    quality_score: float = 0.0
    size_atr_multiple: float = 0.0


@dataclass
class KnowledgeEntry:
    """User-teachable knowledge base entry."""
    id: str                                 # "kb-0001" format
    created_at: datetime = field(default_factory=datetime.utcnow)
    category: str = ""                      # "level" | "rule" | "pattern" | "bias" | "avoid"
    content: str = ""

    # Level-specific
    price: Optional[float] = None
    price_upper: Optional[float] = None     # For ranges (avoid zones)
    instrument: Optional[str] = None
    level_type: Optional[str] = None        # major_support, major_resistance, etc.

    # Rule-specific
    applies_to_layer: Optional[str] = None  # layer1 | layer2 | layer3 | layer4 | all
    rule_type: Optional[str] = None         # additional_filter | override | weight_adjustment

    # Metadata
    active: bool = True
    expires_at: Optional[datetime] = None
    priority: int = 3                       # 1 (low) to 5 (high)
    times_referenced: int = 0
    last_referenced: Optional[datetime] = None


@dataclass
class PositionSize:
    """Position sizing calculation result."""
    coins: float = 0.0
    notional_usd: float = 0.0
    risk_usd: float = 0.0
    risk_pct: float = 0.0
    leverage_used: float = 0.0
    margin_required: float = 0.0


@dataclass
class Fill:
    """Broker fill confirmation."""
    fill_id: str = ""
    ticker: str = ""
    side: str = ""                          # "long" | "short"
    size_coins: float = 0.0
    fill_price: float = 0.0
    notional_usd: float = 0.0
    timestamp: Optional[datetime] = None
    paper: bool = True


@dataclass
class Position:
    """Open position tracker."""
    ticker: str = ""
    side: str = ""                          # "long" | "short"
    size_coins: float = 0.0
    entry_price: float = 0.0
    stop_price: float = 0.0
    tp1_price: float = 0.0
    tp2_price: float = 0.0
    leverage: float = 1.0
    state: str = "entry_pending"            # entry_pending | position_open | tp1_hit | trailing
    opened_at: Optional[datetime] = None
    unrealized_pnl: float = 0.0


@dataclass
class Order:
    """Exchange order."""
    order_id: str = ""
    ticker: str = ""
    order_type: str = ""                    # "market" | "limit" | "stop"
    side: str = ""                          # "buy" | "sell"
    price: float = 0.0
    size: float = 0.0
    status: str = "pending"                 # pending | filled | cancelled | rejected
    created_at: Optional[datetime] = None


@dataclass
class OrderBook:
    """Best bid/ask snapshot."""
    bid_price: float = 0.0
    bid_qty: float = 0.0
    ask_price: float = 0.0
    ask_qty: float = 0.0
    spread_pct: float = 0.0


@dataclass
class SetupSignal:
    """Layer 2 output — a detected trade setup."""
    setup_type: str = ""                    # "FBAD" | "failed_reclaim" | "htf_continuation"
    direction: str = ""                     # "long" | "short"
    entry_price: float = 0.0
    stop_price: float = 0.0
    tp1_price: float = 0.0
    tp2_price: float = 0.0
    combined_score: float = 0.0
    displacement: Optional[DisplacementEvent] = None
    retrace: Optional[RetraceQuality] = None
    fvg: Optional[FairValueGap] = None
    sweep: Optional[LiquiditySweep] = None
    reasoning: str = ""


@dataclass
class TradeLog:
    """Complete trade journal entry — every signal, taken or not."""
    # Identity
    trade_id: str = ""                      # "T-YYYYMMDD-NNN" format
    timestamp: Optional[datetime] = None
    instrument: str = ""

    # Layer 1 Context
    market_state: str = ""
    htf_bias: str = ""
    ltf_bias: str = ""
    session: str = ""
    atr_value: float = 0.0
    atr_vs_avg: float = 0.0
    ema_21: float = 0.0
    ema_50: float = 0.0
    ema_200: float = 0.0
    structure_sequence: str = ""            # Serialized last 4 swings

    # Layer 2 Setup
    setup_type: str = ""
    combined_score: float = 0.0
    displacement_strength: float = 0.0
    retrace_quality: float = 0.0
    fvg_quality: Optional[float] = None
    sweep_details: Optional[dict] = None
    displacement_details: Optional[dict] = None
    retrace_details: Optional[dict] = None
    fvg_details: Optional[dict] = None

    # Layer 3+4 Execution
    signal_generated: bool = False
    trade_taken: bool = False
    skip_reason: Optional[str] = None
    risk_check_results: Optional[dict] = None
    entry_price: Optional[float] = None
    stop_price: Optional[float] = None
    tp1_price: Optional[float] = None
    tp2_price: Optional[float] = None
    position_size_coins: Optional[float] = None
    notional_usd: Optional[float] = None
    leverage: Optional[float] = None
    risk_usd: Optional[float] = None

    # Outcome
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None
    pnl_usd: Optional[float] = None
    pnl_pct: Optional[float] = None
    r_multiple: Optional[float] = None
    duration_minutes: Optional[int] = None
    tp1_hit: Optional[bool] = None
    tp1_time: Optional[datetime] = None

    # Reasoning
    reasoning_chain: str = ""
    knowledge_base_refs: list = field(default_factory=list)


@dataclass
class BacktestResult:
    """Complete backtest metrics."""
    setup_type: str = ""
    instrument: str = ""
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    total_bars: int = 0

    # Counts
    total_signals: int = 0
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    breakevens: int = 0
    winrate_pct: float = 0.0

    # P&L
    total_pnl_usd: float = 0.0
    total_pnl_pct: float = 0.0
    avg_win_usd: float = 0.0
    avg_loss_usd: float = 0.0
    largest_win_usd: float = 0.0
    largest_loss_usd: float = 0.0
    profit_factor: float = 0.0

    # Risk
    avg_r_multiple: float = 0.0
    best_r: float = 0.0
    worst_r: float = 0.0
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    max_drawdown_pct: float = 0.0
    max_drawdown_usd: float = 0.0

    # Advanced
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    calmar_ratio: float = 0.0

    # Efficiency
    avg_trade_duration_minutes: float = 0.0
    median_trade_duration_minutes: float = 0.0
    longest_trade_minutes: float = 0.0
    signals_skipped: int = 0
    skip_reasons: dict = field(default_factory=dict)

    # Equity curve
    equity_curve: list = field(default_factory=list)

    # Per-trade detail
    trades: list = field(default_factory=list)


@dataclass
class EconomicEvent:
    """Central bank / economic event for halt logic."""
    institution: str = ""                   # "FED" | "ECB" | "PBOC"
    event_type: str = ""                    # "monetary_policy" | "fiscal_data"
    event_name: str = ""
    scheduled_time: Optional[datetime] = None
    duration_minutes: int = 0
    halt_start: Optional[datetime] = None
    halt_end: Optional[datetime] = None
    notes: str = ""


@dataclass
class TradingState:
    """Central shared state for the entire system."""
    current_prices: dict = field(default_factory=dict)      # {instrument: price}
    current_spread: dict = field(default_factory=dict)      # {instrument: spread_pct}
    open_positions: dict = field(default_factory=dict)       # {instrument: Position}
    daily_pnl: float = 0.0
    consecutive_losses: int = 0
    cooldown_until: Optional[datetime] = None
    active_fvgs: list = field(default_factory=list)          # [FairValueGap, ...]
    liquidity_levels: list = field(default_factory=list)     # [{price, type, weight, source}, ...]
    market_state: str = "unknown"
    market_state_reasoning: str = ""
    last_reconcile_time: Optional[datetime] = None
    data_feed_healthy: bool = True
    exchange_connected: bool = False
    is_halted: bool = False
    halt_reason: str = ""
    current_session: str = "unknown"
    knowledge_entries: list = field(default_factory=list)
    mode: str = "signal_only"
    daily_trades_won: int = 0
    daily_trades_lost: int = 0
    signal_markers: list = field(default_factory=list)  # [{time, price, direction, setup, score, taken}]
