"""Discord notification channel using httpx webhook. Section 16.1."""

import httpx
import structlog

log = structlog.get_logger()

LEVEL_PRIORITY = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "CRITICAL": 3}


class DiscordChannel:
    def __init__(self, config: dict):
        karim = config.get("karim", {})
        dc = karim.get("notifications", {}).get("discord", {})
        self.webhook_url = dc.get("webhook_url", "")
        self.min_level = dc.get("min_level", "WARNING")
        self.enabled = dc.get("enabled", False)

    def should_send(self, level: str) -> bool:
        if not self.enabled or not self.webhook_url:
            return False
        return LEVEL_PRIORITY.get(level, 0) >= LEVEL_PRIORITY.get(self.min_level, 2)

    async def send(self, level: str, title: str, message: str) -> None:
        if not self.webhook_url:
            return
        content = f"**[{level}]** {title}\n{message}" if title else f"**[{level}]** {message}"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(self.webhook_url, json={"content": content[:2000]})
        except Exception as e:
            log.warning("discord_send_failed", error=str(e))
