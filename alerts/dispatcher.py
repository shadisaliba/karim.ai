"""AlertDispatcher — async queue, level routing. Section 16.4."""

import asyncio
import structlog

log = structlog.get_logger()


class AlertDispatcher:
    def __init__(self, config: dict = None):
        self.config = config or {}
        self.queue = asyncio.Queue()
        self.channels = []
        self._running = False

    def add_channel(self, channel) -> None:
        """Add a notification channel."""
        self.channels.append(channel)

    async def send(self, level: str, message: str, title: str = None) -> None:
        """Fire-and-forget: enqueue alert."""
        await self.queue.put((level, title or "", message))

    async def dispatcher_loop(self) -> None:
        """Runs as async task. Processes queue, sends to channels."""
        self._running = True
        while self._running:
            try:
                level, title, message = await asyncio.wait_for(self.queue.get(), timeout=1.0)
                for channel in self.channels:
                    if channel.should_send(level):
                        asyncio.create_task(self._safe_send(channel, level, title, message))
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                log.warning("alert_dispatcher_error", error=str(e))

    async def _safe_send(self, channel, level: str, title: str, message: str) -> None:
        """Send to channel, never crash on failure."""
        try:
            await channel.send(level, title, message)
        except Exception as e:
            log.warning("alert_channel_failed", channel=type(channel).__name__, error=str(e))

    def stop(self) -> None:
        self._running = False
