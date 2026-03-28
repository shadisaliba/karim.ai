"""Command parser — ALL structured commands from Section 4.3."""

import re
from datetime import datetime, timedelta
from typing import Optional

from models.schemas import KnowledgeEntry


class CommandParser:
    """Parse user chat commands into structured actions."""

    COMMANDS = {
        "/status": "status", "/why": "why", "/state": "state", "/levels": "levels",
        "/fvgs": "fvgs", "/risk": "risk", "/config": "config", "/halt": "halt",
        "/resume": "resume", "/teach": "teach", "/forget": "forget",
        "/knowledge": "knowledge", "/history": "history", "/explain": "explain",
        "/performance": "performance", "/reconcile": "reconcile", "/alerts": "alerts",
        "/position": "position", "/help": "help", "/backtest": "backtest",
        "/long": "long", "/short": "short", "/close": "close",
    }

    def parse(self, text: str) -> Optional[dict]:
        """Parse a command string into a structured dict.
        Returns None if not a command.
        """
        text = text.strip()
        if not text.startswith("/"):
            return None

        parts = text.split(maxsplit=1)
        cmd = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        if cmd not in self.COMMANDS:
            return {"command": "unknown", "raw": text}

        action = self.COMMANDS[cmd]

        if action == "teach":
            return self._parse_teach(args)
        elif action == "config":
            return self._parse_config(args)
        elif action == "why":
            return {"command": "why", "trade_id": args.strip()}
        elif action == "forget":
            return {"command": "forget", "kb_id": args.strip()}
        elif action == "history":
            n = int(args.strip()) if args.strip().isdigit() else 10
            return {"command": "history", "limit": n}
        elif action in ("long", "short"):
            return self._parse_trade(action, args)
        elif action == "close":
            pct = 1.0
            if args.strip().endswith("%"):
                pct = float(args.strip().replace("%", "")) / 100
            return {"command": "close", "pct": pct}
        elif action == "alerts":
            return {"command": "alerts", "toggle": args.strip().lower() if args else "on"}
        elif action == "backtest":
            parts = args.split()
            setup = parts[0] if parts else "FBAD"
            days = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 180
            return {"command": "backtest", "setup": setup, "days": days}
        else:
            return {"command": action}

    def _parse_teach(self, args: str) -> dict:
        """Parse /teach category args..."""
        parts = args.split(maxsplit=1)
        if not parts:
            return {"command": "teach", "error": "Usage: /teach <category> <content>"}

        category = parts[0].lower()
        content = parts[1] if len(parts) > 1 else ""

        if category == "level":
            return self._parse_teach_level(content)
        elif category == "rule":
            return self._parse_teach_rule(content)
        elif category == "bias":
            return self._parse_teach_bias(content)
        elif category == "avoid":
            return self._parse_teach_avoid(content)
        elif category == "pattern":
            return self._parse_teach_pattern(content)
        else:
            return {"command": "teach", "error": f"Unknown category: {category}. Use: level, rule, bias, avoid, pattern"}

    def _parse_teach_level(self, content: str) -> dict:
        """Parse: /teach level 85000 major_support [priority=5] [expires=24h]"""
        parts = content.split()
        if len(parts) < 2:
            return {"command": "teach", "error": "Usage: /teach level <price> <type> [priority=N] [expires=Nh]"}

        price = float(parts[0])
        level_type = parts[1]
        priority = 3
        expires = None

        for p in parts[2:]:
            if p.startswith("priority="):
                priority = int(p.split("=")[1])
            elif p.startswith("expires="):
                val = p.split("=")[1]
                hours = int(val.replace("h", ""))
                expires = datetime.utcnow() + timedelta(hours=hours)

        entry = KnowledgeEntry(
            id="", category="level", content=f"{level_type} at {price}",
            price=price, level_type=level_type, instrument="BTCUSDT",
            priority=priority, expires_at=expires,
        )
        return {"command": "teach", "category": "level", "entry": entry}

    def _parse_teach_rule(self, content: str) -> dict:
        """Parse: /teach rule layer2 require RSI divergence..."""
        parts = content.split(maxsplit=1)
        if len(parts) < 2:
            return {"command": "teach", "error": "Usage: /teach rule <layer> <rule content>"}

        layer = parts[0]
        rule_content = parts[1]

        entry = KnowledgeEntry(
            id="", category="rule", content=rule_content,
            applies_to_layer=layer, rule_type="additional_filter",
        )
        return {"command": "teach", "category": "rule", "entry": entry}

    def _parse_teach_bias(self, content: str) -> dict:
        """Parse: /teach bias bearish distributing from 88k"""
        entry = KnowledgeEntry(id="", category="bias", content=content)
        return {"command": "teach", "category": "bias", "entry": entry}

    def _parse_teach_avoid(self, content: str) -> dict:
        """Parse: /teach avoid 85000-86000 chop zone"""
        # Try to extract range
        range_match = re.match(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\s*(.*)", content)
        if range_match:
            low = float(range_match.group(1))
            high = float(range_match.group(2))
            reason = range_match.group(3)
            entry = KnowledgeEntry(
                id="", category="avoid", content=reason or f"avoid zone {low}-{high}",
                price=low, price_upper=high,
            )
        else:
            entry = KnowledgeEntry(id="", category="avoid", content=content)
        return {"command": "teach", "category": "avoid", "entry": entry}

    def _parse_teach_pattern(self, content: str) -> dict:
        """Parse: /teach pattern 3 equal highs within 2%..."""
        entry = KnowledgeEntry(id="", category="pattern", content=content)
        return {"command": "teach", "category": "pattern", "entry": entry}

    def _parse_trade(self, direction: str, args: str) -> dict:
        """Parse: /long 0.001 stop 84000 tp 86000 88000 lev 5"""
        result = {"command": direction, "size": 0, "stop": 0, "tp1": 0, "tp2": 0, "leverage": 5}
        parts = args.split()
        if not parts:
            return result

        # First token is size
        try:
            result["size"] = float(parts[0])
        except ValueError:
            return result

        # Parse keyword arguments
        i = 1
        while i < len(parts):
            token = parts[i].lower()
            if token == "stop" and i + 1 < len(parts):
                result["stop"] = float(parts[i + 1])
                i += 2
            elif token == "tp" and i + 1 < len(parts):
                result["tp1"] = float(parts[i + 1])
                if i + 2 < len(parts) and parts[i + 2].replace(".", "").isdigit():
                    result["tp2"] = float(parts[i + 2])
                    i += 3
                else:
                    i += 2
            elif token in ("lev", "leverage") and i + 1 < len(parts):
                result["leverage"] = int(parts[i + 1])
                i += 2
            else:
                i += 1

        return result

    def _parse_config(self, args: str) -> dict:
        """Parse: /config param value"""
        parts = args.split(maxsplit=1)
        if len(parts) < 2:
            return {"command": "config", "action": "show"}
        return {"command": "config", "action": "set", "param": parts[0], "value": parts[1]}

    @staticmethod
    def help_text() -> str:
        """Return help text listing all commands."""
        return """Available commands:
/status      — Market state, position, session, risk, mode
/explain     — Full natural language explanation of current thinking
/state       — Layer 1 output with all inputs
/levels      — All liquidity levels sorted by weight
/fvgs        — Active FVGs with state and scores
/risk        — Daily P&L, consecutive losses, cooldown
/position    — Current open position details
/history [n] — Last N trade logs (default 10)
/why <id>    — Full reasoning chain for a trade
/performance — Aggregated performance metrics
/config [p v]— Show or update config parameter
/teach <cat> — Teach: level, rule, bias, avoid, pattern
/forget <id> — Deactivate a knowledge base entry
/knowledge   — List all active KB entries
/halt        — Emergency halt trading
/resume      — Resume trading
/reconcile   — Force position reconciliation
/alerts on/off — Toggle notifications
/backtest <setup> <days> — Run backtest
/help        — This help text"""
