"""Generic async WebSocket manager with auto-reconnect and staleness detection."""

import asyncio
from datetime import datetime, timedelta
from typing import Callable, Optional

import structlog

log = structlog.get_logger()


class WebSocketManager:
    """Manages multiple WebSocket connections with auto-reconnect."""

    def __init__(self):
        self.connections: dict = {}         # name → websocket object
        self.urls: dict = {}                # name → url
        self.callbacks: dict = {}           # name → on_message callable
        self.last_message_time: dict = {}   # name → datetime
        self.tasks: dict = {}               # name → asyncio.Task
        self._running = False

    async def connect(self, name: str, url: str, on_message: Callable) -> None:
        """Connect to a WebSocket stream. Auto-reconnects on failure."""
        self.urls[name] = url
        self.callbacks[name] = on_message
        self._running = True
        self.tasks[name] = asyncio.create_task(self._listen_loop(name))

    async def _listen_loop(self, name: str) -> None:
        """Main listen loop with auto-reconnect."""
        import websockets

        url = self.urls[name]
        retry_delays = [5, 10, 20]
        retry_count = 0

        while self._running:
            try:
                async with websockets.connect(url) as ws:
                    self.connections[name] = ws
                    retry_count = 0
                    log.info("ws_connected", name=name)

                    async for message in ws:
                        self.last_message_time[name] = datetime.utcnow()
                        try:
                            await self.callbacks[name](name, message)
                        except Exception as e:
                            log.warning("ws_callback_error", name=name, error=str(e))

            except Exception as e:
                log.warning("ws_disconnected", name=name, error=str(e))
                self.connections.pop(name, None)

                if retry_count < len(retry_delays):
                    delay = retry_delays[retry_count]
                    retry_count += 1
                    log.info("ws_reconnecting", name=name, delay=delay, attempt=retry_count)
                    await asyncio.sleep(delay)
                else:
                    log.critical("ws_max_retries", name=name)
                    break

    async def reconnect(self, name: str) -> None:
        """Force reconnect a specific stream."""
        if name in self.tasks:
            self.tasks[name].cancel()
            try:
                await self.tasks[name]
            except asyncio.CancelledError:
                pass
        if name in self.urls and name in self.callbacks:
            self.tasks[name] = asyncio.create_task(self._listen_loop(name))

    def is_stale(self, name: str, threshold_seconds: float) -> bool:
        """True if no message received within threshold."""
        last = self.last_message_time.get(name)
        if last is None:
            return True
        return (datetime.utcnow() - last).total_seconds() > threshold_seconds

    async def disconnect_all(self) -> None:
        """Graceful shutdown of all connections."""
        self._running = False
        for name, task in self.tasks.items():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self.connections.clear()
        self.tasks.clear()
        log.info("ws_all_disconnected")
