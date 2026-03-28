"""Abstract broker interface — Section 13.1 of the spec."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from models.schemas import Fill, Position, Order


class BaseBroker(ABC):
    @abstractmethod
    async def connect(self) -> bool: ...

    @abstractmethod
    async def open_long(self, ticker: str, size_coins: float, leverage: int,
                         stop_price: float, tp_prices: list[float]) -> Fill: ...

    @abstractmethod
    async def open_short(self, ticker: str, size_coins: float, leverage: int,
                          stop_price: float, tp_prices: list[float]) -> Fill: ...

    @abstractmethod
    async def close_position(self, ticker: str, pct: float = 1.0) -> Fill: ...

    @abstractmethod
    async def modify_stop(self, ticker: str, new_stop: float) -> bool: ...

    @abstractmethod
    async def modify_tp(self, ticker: str, tp_index: int, new_tp: float) -> bool: ...

    @abstractmethod
    async def get_position(self, ticker: str) -> Optional[Position]: ...

    @abstractmethod
    async def get_all_positions(self) -> dict: ...

    @abstractmethod
    async def get_open_orders(self, ticker: str) -> list[Order]: ...

    @abstractmethod
    async def has_stop_order(self, ticker: str) -> bool: ...

    @abstractmethod
    async def place_emergency_stop(self, ticker: str, stop_price: float) -> bool: ...

    @abstractmethod
    async def cancel_all_orders(self, ticker: str) -> bool: ...

    @abstractmethod
    async def get_balance(self) -> float: ...

    @abstractmethod
    async def get_price(self, ticker: str) -> float: ...

    @abstractmethod
    async def get_recent_trades(self, ticker: str, since: datetime) -> list[dict]: ...

    @abstractmethod
    async def ping(self) -> bool: ...
