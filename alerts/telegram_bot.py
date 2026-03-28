"""Telegram notification channel using httpx. Section 16.1."""

import httpx
import structlog

log = structlog.get_logger()

LEVEL_PRIORITY = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "CRITICAL": 3}


class TelegramChannel:
    def __init__(self, config: dict):
        karim = config.get("karim", {})
        tg = karim.get("notifications", {}).get("telegram", {})
        self.bot_token = tg.get("bot_token", "")
        self.chat_id = tg.get("chat_id", "")
        self.min_level = tg.get("min_level", "INFO")
        self.enabled = tg.get("enabled", True)

    def should_send(self, level: str) -> bool:
        if not self.enabled or not self.bot_token or not self.chat_id:
            return False
        return LEVEL_PRIORITY.get(level, 0) >= LEVEL_PRIORITY.get(self.min_level, 1)

    async def send(self, level: str, title: str, message: str) -> None:
        if not self.bot_token or not self.chat_id:
            return
        text = f"[{level}] {title}\n{message}" if title else f"[{level}] {message}"
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(url, json={"chat_id": self.chat_id, "text": text, "parse_mode": "HTML"})
        except Exception as e:
            log.warning("telegram_send_failed", error=str(e))
