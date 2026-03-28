"""Tests for WebSocket manager and Binance WS parsing."""

import json
from datetime import datetime
from data.binance_ws import parse_kline, parse_ticker, parse_book_ticker, parse_ws_message


class TestParseKline:
    def test_closed_kline(self):
        """Closed kline → returns Candle."""
        msg = {
            "e": "kline", "E": 1672515782136, "s": "BTCUSDT",
            "k": {
                "t": 1672515780000, "T": 1672515839999, "s": "BTCUSDT", "i": "5m",
                "f": 100, "L": 200, "o": "87250.00", "c": "87310.50",
                "h": "87350.00", "l": "87200.00", "v": "15.234", "n": 150,
                "x": True, "q": "1330000.00", "V": "8.123", "Q": "710000.00",
            },
        }
        candle = parse_kline(msg)
        assert candle is not None
        assert candle.open == 87250.00
        assert candle.close == 87310.50
        assert candle.high == 87350.00
        assert candle.low == 87200.00
        assert candle.volume == 15.234
        assert candle.trades == 150
        assert candle.timeframe == "5m"
        assert candle.instrument == "BTCUSDT"
        assert candle.is_closed is True

    def test_unclosed_kline(self):
        """Unclosed kline → returns None."""
        msg = {
            "e": "kline", "s": "BTCUSDT",
            "k": {
                "t": 1672515780000, "T": 1672515839999, "s": "BTCUSDT", "i": "5m",
                "o": "87250.00", "c": "87310.50", "h": "87350.00", "l": "87200.00",
                "v": "15.234", "n": 150, "x": False,
            },
        }
        candle = parse_kline(msg)
        assert candle is None


class TestParseTicker:
    def test_24hr_ticker(self):
        msg = {
            "e": "24hrTicker", "s": "BTCUSDT", "c": "87310.50",
            "o": "86800.00", "h": "87600.00", "l": "85900.00",
            "v": "12345.678", "q": "1080000000",
        }
        result = parse_ticker(msg)
        assert result["last_price"] == 87310.50
        assert result["instrument"] == "BTCUSDT"


class TestParseBookTicker:
    def test_book_ticker(self):
        msg = {
            "u": 400900217, "s": "BTCUSDT",
            "b": "87310.00", "B": "1.234",
            "a": "87310.50", "A": "0.567",
        }
        book = parse_book_ticker(msg)
        assert book.bid_price == 87310.00
        assert book.ask_price == 87310.50
        assert book.spread_pct > 0

    def test_spread_calculation(self):
        """Spread = (ask - bid) / mid * 100."""
        msg = {"s": "BTCUSDT", "b": "100.00", "B": "1", "a": "100.10", "A": "1"}
        book = parse_book_ticker(msg)
        expected = (100.10 - 100.00) / 100.05 * 100
        assert abs(book.spread_pct - expected) < 0.001


class TestParseWSMessage:
    def test_kline_routing(self):
        raw = json.dumps({
            "e": "kline", "s": "BTCUSDT",
            "k": {"t": 1000, "T": 2000, "s": "BTCUSDT", "i": "5m",
                   "o": "100", "c": "101", "h": "102", "l": "99",
                   "v": "10", "n": 5, "x": True},
        })
        msg_type, data = parse_ws_message(raw)
        assert msg_type == "kline"
        assert data is not None

    def test_ticker_routing(self):
        raw = json.dumps({
            "e": "24hrTicker", "s": "BTCUSDT", "c": "100",
            "o": "99", "h": "101", "l": "98", "v": "1000", "q": "100000",
        })
        msg_type, data = parse_ws_message(raw)
        assert msg_type == "ticker"

    def test_book_ticker_routing(self):
        raw = json.dumps({
            "u": 1, "s": "BTCUSDT", "b": "100", "B": "1", "a": "100.1", "A": "1",
        })
        msg_type, data = parse_ws_message(raw)
        assert msg_type == "book_ticker"
