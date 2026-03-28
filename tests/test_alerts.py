"""Tests for alert routing, filtering, failure handling."""

import asyncio
import pytest
from alerts.dispatcher import AlertDispatcher
from alerts.telegram_bot import TelegramChannel
from alerts.discord_webhook import DiscordChannel


class MockChannel:
    def __init__(self, min_level="INFO"):
        self.min_level = min_level
        self.sent = []
        self.levels = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "CRITICAL": 3}

    def should_send(self, level):
        return self.levels.get(level, 0) >= self.levels.get(self.min_level, 1)

    async def send(self, level, title, message):
        self.sent.append((level, title, message))


class TestAlertDispatcher:
    async def test_routing(self):
        """Messages routed to channels that accept the level."""
        dispatcher = AlertDispatcher()
        info_channel = MockChannel("INFO")
        warning_channel = MockChannel("WARNING")
        dispatcher.add_channel(info_channel)
        dispatcher.add_channel(warning_channel)

        # Start dispatcher
        task = asyncio.create_task(dispatcher.dispatcher_loop())
        await dispatcher.send("INFO", "test info")
        await asyncio.sleep(0.1)
        dispatcher.stop()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

        assert len(info_channel.sent) == 1
        assert len(warning_channel.sent) == 0  # INFO < WARNING threshold

    async def test_critical_always_sent(self):
        """CRITICAL goes to all channels."""
        dispatcher = AlertDispatcher()
        channel = MockChannel("WARNING")
        dispatcher.add_channel(channel)

        task = asyncio.create_task(dispatcher.dispatcher_loop())
        await dispatcher.send("CRITICAL", "emergency")
        await asyncio.sleep(0.1)
        dispatcher.stop()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

        assert len(channel.sent) == 1
        assert channel.sent[0][0] == "CRITICAL"


class TestTelegramChannel:
    def test_should_send_respects_level(self):
        config = {"karim": {"notifications": {"telegram": {
            "enabled": True, "bot_token": "test", "chat_id": "123", "min_level": "WARNING"
        }}}}
        channel = TelegramChannel(config)
        assert channel.should_send("CRITICAL") is True
        assert channel.should_send("WARNING") is True
        assert channel.should_send("INFO") is False

    def test_disabled_channel(self):
        config = {"karim": {"notifications": {"telegram": {
            "enabled": False, "bot_token": "test", "chat_id": "123"
        }}}}
        channel = TelegramChannel(config)
        assert channel.should_send("CRITICAL") is False


class TestDiscordChannel:
    def test_should_send(self):
        config = {"karim": {"notifications": {"discord": {
            "enabled": True, "webhook_url": "https://discord.com/api/webhooks/test", "min_level": "WARNING"
        }}}}
        channel = DiscordChannel(config)
        assert channel.should_send("WARNING") is True
        assert channel.should_send("INFO") is False
