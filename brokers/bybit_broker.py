"""Bybit V5 API broker adapter — paper mode with simulated fills.
Section 13.2 of the spec."""

import uuid
from datetime import datetime
from typing import Optional

import structlog

from brokers.base_broker import BaseBroker
from models.schemas import Fill, Position, Order

log = structlog.get_logger()


class BybitBroker(BaseBroker):
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.mode = karim.get("mode", "signal_only")
        self.slippage_pct = karim.get("paper_slippage_pct", 0.02)
        self.is_testnet = True

        # Paper mode state
        self._positions: dict[str, Position] = {}
        self._orders: dict[str, list[Order]] = {}
        self._balance: float = karim.get("allocated_capital", 500.0)
        self._trade_history: list[dict] = []
        self._last_prices: dict[str, float] = {"BTCUSDT": 87000.0}
        self._connected = False

    async def connect(self) -> bool:
        self._connected = True
        log.info("bybit_connected", mode=self.mode, testnet=self.is_testnet)
        return True

    async def open_long(self, ticker: str, size_coins: float, leverage: int,
                         stop_price: float, tp_prices: list[float]) -> Fill:
        price = self._last_prices.get(ticker, 87000.0)
        fill_price = price * (1 + self.slippage_pct / 100)  # Slippage against

        self._positions[ticker] = Position(
            ticker=ticker, side="long", size_coins=size_coins,
            entry_price=fill_price, stop_price=stop_price,
            tp1_price=tp_prices[0] if tp_prices else 0,
            tp2_price=tp_prices[1] if len(tp_prices) > 1 else 0,
            leverage=leverage, state="position_open", opened_at=datetime.utcnow(),
        )

        # Place stop order
        self._orders.setdefault(ticker, []).append(Order(
            order_id=f"stop-{uuid.uuid4().hex[:8]}", ticker=ticker,
            order_type="stop", side="sell", price=stop_price,
            size=size_coins, status="pending", created_at=datetime.utcnow(),
        ))

        fill = Fill(
            fill_id=f"fill-{uuid.uuid4().hex[:8]}", ticker=ticker, side="long",
            size_coins=size_coins, fill_price=fill_price,
            notional_usd=size_coins * fill_price, timestamp=datetime.utcnow(),
            paper=True,
        )
        self._trade_history.append({"fill": fill, "action": "open_long"})
        log.info("paper_long_opened", ticker=ticker, size=size_coins, price=fill_price)
        return fill

    async def open_short(self, ticker: str, size_coins: float, leverage: int,
                          stop_price: float, tp_prices: list[float]) -> Fill:
        price = self._last_prices.get(ticker, 87000.0)
        fill_price = price * (1 - self.slippage_pct / 100)

        self._positions[ticker] = Position(
            ticker=ticker, side="short", size_coins=size_coins,
            entry_price=fill_price, stop_price=stop_price,
            tp1_price=tp_prices[0] if tp_prices else 0,
            tp2_price=tp_prices[1] if len(tp_prices) > 1 else 0,
            leverage=leverage, state="position_open", opened_at=datetime.utcnow(),
        )

        self._orders.setdefault(ticker, []).append(Order(
            order_id=f"stop-{uuid.uuid4().hex[:8]}", ticker=ticker,
            order_type="stop", side="buy", price=stop_price,
            size=size_coins, status="pending", created_at=datetime.utcnow(),
        ))

        fill = Fill(
            fill_id=f"fill-{uuid.uuid4().hex[:8]}", ticker=ticker, side="short",
            size_coins=size_coins, fill_price=fill_price,
            notional_usd=size_coins * fill_price, timestamp=datetime.utcnow(),
            paper=True,
        )
        self._trade_history.append({"fill": fill, "action": "open_short"})
        log.info("paper_short_opened", ticker=ticker, size=size_coins, price=fill_price)
        return fill

    async def close_position(self, ticker: str, pct: float = 1.0) -> Fill:
        pos = self._positions.get(ticker)
        if not pos:
            return Fill(fill_id="none", paper=True)

        price = self._last_prices.get(ticker, 87000.0)
        close_size = pos.size_coins * pct

        if pos.side == "long":
            fill_price = price * (1 - self.slippage_pct / 100)
        else:
            fill_price = price * (1 + self.slippage_pct / 100)

        if pct >= 1.0:
            del self._positions[ticker]
            self._orders.pop(ticker, None)
        else:
            pos.size_coins -= close_size

        fill = Fill(
            fill_id=f"fill-{uuid.uuid4().hex[:8]}", ticker=ticker,
            side="close_" + pos.side, size_coins=close_size,
            fill_price=fill_price, notional_usd=close_size * fill_price,
            timestamp=datetime.utcnow(), paper=True,
        )
        self._trade_history.append({"fill": fill, "action": "close"})
        return fill

    async def modify_stop(self, ticker: str, new_stop: float) -> bool:
        orders = self._orders.get(ticker, [])
        for order in orders:
            if order.order_type == "stop":
                order.price = new_stop
                return True
        return False

    async def modify_tp(self, ticker: str, tp_index: int, new_tp: float) -> bool:
        pos = self._positions.get(ticker)
        if not pos:
            return False
        if tp_index == 0:
            pos.tp1_price = new_tp
        elif tp_index == 1:
            pos.tp2_price = new_tp
        return True

    async def get_position(self, ticker: str) -> Optional[Position]:
        return self._positions.get(ticker)

    async def get_all_positions(self) -> dict:
        return dict(self._positions)

    async def get_open_orders(self, ticker: str) -> list[Order]:
        return self._orders.get(ticker, [])

    async def has_stop_order(self, ticker: str) -> bool:
        orders = self._orders.get(ticker, [])
        return any(o.order_type == "stop" and o.status == "pending" for o in orders)

    async def place_emergency_stop(self, ticker: str, stop_price: float) -> bool:
        self._orders.setdefault(ticker, []).append(Order(
            order_id=f"emergency-{uuid.uuid4().hex[:8]}", ticker=ticker,
            order_type="stop", side="sell", price=stop_price,
            size=0, status="pending", created_at=datetime.utcnow(),
        ))
        log.critical("emergency_stop_placed", ticker=ticker, stop=stop_price)
        return True

    async def cancel_all_orders(self, ticker: str) -> bool:
        self._orders.pop(ticker, None)
        return True

    async def get_balance(self) -> float:
        return self._balance

    async def get_price(self, ticker: str) -> float:
        return self._last_prices.get(ticker, 0.0)

    async def get_recent_trades(self, ticker: str, since: datetime) -> list[dict]:
        return [t for t in self._trade_history if t["fill"].ticker == ticker]

    async def ping(self) -> bool:
        return self._connected

    def set_price(self, ticker: str, price: float) -> None:
        """Update simulated price for paper trading."""
        self._last_prices[ticker] = price
