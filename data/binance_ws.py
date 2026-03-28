"""Parse Binance kline/ticker/bookTicker using EXACT formats from Section 7.1."""

import json
from datetime import datetime
from typing import Optional

from models.schemas import Candle, OrderBook


def parse_kline(msg: dict) -> Optional[Candle]:
    """Parse a Binance kline WebSocket message into a Candle.
    Returns None if the kline is not closed (only closed candles for analysis).
    """
    k = msg.get("k", {})
    if not k.get("x", False):  # NOT closed — ignore for analysis
        return None
    return Candle(
        timestamp=datetime.utcfromtimestamp(k["t"] / 1000),
        close_time=datetime.utcfromtimestamp(k["T"] / 1000),
        timeframe=k["i"],
        instrument=k["s"],
        open=float(k["o"]),
        high=float(k["h"]),
        low=float(k["l"]),
        close=float(k["c"]),
        volume=float(k["v"]),
        trades=k["n"],
        is_closed=True,
    )


def parse_kline_live(msg: dict) -> Optional[Candle]:
    """Parse ANY kline update (closed or not) for real-time chart display."""
    k = msg.get("k", {})
    if not k:
        return None
    return Candle(
        timestamp=datetime.utcfromtimestamp(k["t"] / 1000),
        close_time=datetime.utcfromtimestamp(k["T"] / 1000),
        timeframe=k["i"],
        instrument=k["s"],
        open=float(k["o"]),
        high=float(k["h"]),
        low=float(k["l"]),
        close=float(k["c"]),
        volume=float(k["v"]),
        trades=k["n"],
        is_closed=k.get("x", False),
    )


def parse_ticker(msg: dict) -> dict:
    """Parse a Binance 24hr ticker message.
    Returns dict with last_price and other 24h stats.
    """
    return {
        "instrument": msg.get("s", ""),
        "last_price": float(msg.get("c", 0)),
        "open_24h": float(msg.get("o", 0)),
        "high_24h": float(msg.get("h", 0)),
        "low_24h": float(msg.get("l", 0)),
        "volume_24h": float(msg.get("v", 0)),
        "quote_volume_24h": float(msg.get("q", 0)),
    }


def parse_book_ticker(msg: dict) -> OrderBook:
    """Parse a Binance bookTicker message into OrderBook."""
    bid = float(msg.get("b", 0))
    ask = float(msg.get("a", 0))
    mid = (bid + ask) / 2 if (bid + ask) > 0 else 1
    spread_pct = (ask - bid) / mid * 100 if mid > 0 else 0

    return OrderBook(
        bid_price=bid,
        bid_qty=float(msg.get("B", 0)),
        ask_price=ask,
        ask_qty=float(msg.get("A", 0)),
        spread_pct=round(spread_pct, 6),
    )


def parse_ws_message(raw: str) -> tuple:
    """Parse raw WS message and route to appropriate parser.
    Returns (msg_type, parsed_data).
    """
    data = json.loads(raw) if isinstance(raw, str) else raw
    event = data.get("e", "")

    if event == "kline":
        candle = parse_kline(data)
        return ("kline", candle)
    elif event == "24hrTicker":
        ticker = parse_ticker(data)
        return ("ticker", ticker)
    elif "b" in data and "a" in data and "s" in data and "e" not in data:
        # bookTicker has no "e" field
        book = parse_book_ticker(data)
        return ("book_ticker", book)
    else:
        return ("unknown", data)
