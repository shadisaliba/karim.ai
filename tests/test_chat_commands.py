"""Tests for chat commands — /status, /teach, /config, /halt, /history, /help."""

from chat.commands import CommandParser


parser = CommandParser()


class TestCommandParser:
    def test_status(self):
        result = parser.parse("/status")
        assert result["command"] == "status"

    def test_help(self):
        result = parser.parse("/help")
        assert result["command"] == "help"

    def test_halt(self):
        result = parser.parse("/halt")
        assert result["command"] == "halt"

    def test_resume(self):
        result = parser.parse("/resume")
        assert result["command"] == "resume"

    def test_explain(self):
        result = parser.parse("/explain")
        assert result["command"] == "explain"

    def test_history_default(self):
        result = parser.parse("/history")
        assert result["command"] == "history"
        assert result["limit"] == 10

    def test_history_custom(self):
        result = parser.parse("/history 25")
        assert result["command"] == "history"
        assert result["limit"] == 25

    def test_config_show(self):
        result = parser.parse("/config")
        assert result["command"] == "config"
        assert result["action"] == "show"

    def test_config_set(self):
        result = parser.parse("/config leverage 3")
        assert result["command"] == "config"
        assert result["action"] == "set"
        assert result["param"] == "leverage"
        assert result["value"] == "3"

    def test_not_a_command(self):
        result = parser.parse("hello karim")
        assert result is None

    def test_unknown_command(self):
        result = parser.parse("/foo")
        assert result["command"] == "unknown"


class TestTeachLevel:
    def test_basic_level(self):
        result = parser.parse("/teach level 85000 major_support")
        assert result["command"] == "teach"
        assert result["category"] == "level"
        assert result["entry"].price == 85000.0
        assert result["entry"].level_type == "major_support"
        assert result["entry"].priority == 3

    def test_level_with_priority(self):
        result = parser.parse("/teach level 85000 major_support priority=5")
        assert result["entry"].priority == 5

    def test_level_with_expiry(self):
        result = parser.parse("/teach level 85000 major_support expires=24h")
        assert result["entry"].expires_at is not None


class TestTeachRule:
    def test_layer2_rule(self):
        result = parser.parse("/teach rule layer2 require RSI divergence on 5m before any short entry")
        assert result["command"] == "teach"
        assert result["category"] == "rule"
        assert result["entry"].applies_to_layer == "layer2"
        assert "RSI divergence" in result["entry"].content


class TestTeachBias:
    def test_bearish_bias(self):
        result = parser.parse("/teach bias bearish distributing from 88k")
        assert result["category"] == "bias"
        assert "distributing" in result["entry"].content


class TestTeachAvoid:
    def test_avoid_with_range(self):
        result = parser.parse("/teach avoid 85000-86000 chop zone")
        assert result["category"] == "avoid"
        assert result["entry"].price == 85000
        assert result["entry"].price_upper == 86000


class TestTeachPattern:
    def test_pattern(self):
        result = parser.parse("/teach pattern 3 equal highs within 2% is high priority sweep target")
        assert result["category"] == "pattern"
        assert "equal highs" in result["entry"].content


class TestHelpText:
    def test_help_lists_commands(self):
        text = CommandParser.help_text()
        assert "/status" in text
        assert "/teach" in text
        assert "/help" in text
        assert "/explain" in text
