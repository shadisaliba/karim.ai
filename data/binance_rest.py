"""Binance REST API client — klines, ticker, funding, OI, historical with rate limiting."""

import asyncio
from datetime import datetime
from typing import Optional, Union

import httpx
import structlog

from models.schemas import Candle

log = structlog.get_logger()


class BinanceREST:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.base_url = karim.get("binance_rest_base", "https://api.binance.com")
        self.futures_url = karim.get("binance_futures_rest", "https://fapi.binance.com")
        self.timeout = karim.get("rest_timeout_seconds", 10)
        self.max_retries = karim.get("rest_max_retries", 3)
        self.retry_delay = karim.get("rest_retry_delay_seconds", 2)
        self._semaphore = asyncio.Semaphore(karim.get("rest_rate_limit_per_second", 10))
        # Persistent HTTP client — reuse connections instead of creating per request
        self._client: Optional[httpx.AsyncClient] = None

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
                http2=False,
            )
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def _get(self, url: str, params: dict = None) -> Union[dict, list]:
        """GET with rate limiting, timeout, retry, and persistent client."""
        client = await self._ensure_client()
        async with self._semaphore:
            for attempt in range(self.max_retries):
                try:
                    resp = await client.get(url, params=params)
                    if resp.status_code == 429:
                        log.warning("binance_rate_limit", url=url)
                        await asyncio.sleep(30)
                        continue
                    resp.raise_for_status()
                    return resp.json()
                except Exception as e:
                    log.warning("binance_rest_error", url=url, attempt=attempt + 1, error=str(e))
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(self.retry_delay)
            raise RuntimeError(f"Binance REST failed after {self.max_retries} retries: {url}")

    async def fetch_klines(
        self, symbol: str, interval: str, limit: int = 500, start_time: int = None, end_time: int = None
    ) -> list[Candle]:
        """Fetch klines from Binance REST API."""
        params = {"symbol": symbol, "interval": interval, "limit": limit}
        if start_time:
            params["startTime"] = start_time
        if end_time:
            params["endTime"] = end_time

        data = await self._get(f"{self.base_url}/api/v3/klines", params)
        candles = []
        for item in data:
            candles.append(Candle(
                timestamp=datetime.utcfromtimestamp(item[0] / 1000),
                close_time=datetime.utcfromtimestamp(item[6] / 1000),
                timeframe=interval,
                instrument=symbol,
                open=float(item[1]),
                high=float(item[2]),
                low=float(item[3]),
                close=float(item[4]),
                volume=float(item[5]),
                trades=item[8],
                is_closed=True,
            ))
        return candles

    async def fetch_ticker_24h(self, symbol: str) -> dict:
        """Fetch 24h ticker stats."""
        data = await self._get(f"{self.base_url}/api/v3/ticker/24hr", {"symbol": symbol})
        return data

    async def fetch_funding_rate(self, symbol: str) -> dict:
        """Fetch current funding rate."""
        data = await self._get(f"{self.futures_url}/fapi/v1/fundingRate", {"symbol": symbol, "limit": 1})
        return data[0] if data else {}

    async def fetch_open_interest(self, symbol: str) -> dict:
        """Fetch open interest."""
        data = await self._get(f"{self.futures_url}/fapi/v1/openInterest", {"symbol": symbol})
        return data

    async def fetch_historical_klines(
        self, symbol: str, interval: str, start_date: str, end_date: str
    ) -> list[Candle]:
        """Fetch historical klines with pagination (max 1000 per request)."""
        start_ms = int(datetime.strptime(start_date, "%Y-%m-%d").timestamp() * 1000)
        end_ms = int(datetime.strptime(end_date, "%Y-%m-%d").timestamp() * 1000)

        all_candles = []
        current_start = start_ms

        while current_start < end_ms:
            candles = await self.fetch_klines(
                symbol, interval, limit=1000, start_time=current_start, end_time=end_ms
            )
            if not candles:
                break
            all_candles.extend(candles)
            # Move start to after the last candle
            last_close_ms = int(candles[-1].close_time.timestamp() * 1000) + 1
            if last_close_ms <= current_start:
                break
            current_start = last_close_ms
            log.info("historical_fetch_progress", count=len(all_candles), interval=interval)

        return all_candles
