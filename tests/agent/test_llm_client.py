"""Tests for agent/llm_client.py -- LLM client schema formatting (mock API calls)."""

from __future__ import annotations

import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

from sanguo_game.agent.llm_client import LLMClient


# ---------------------------------------------------------------------------
# Mock anthropic module for tests (the real package may not be installed)
# ---------------------------------------------------------------------------

_mock_anthropic = MagicMock()
sys.modules.setdefault("anthropic", _mock_anthropic)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


class _FakeFunction:
    """Mimics openai.types.chat.chat_completion_message_tool_call.Function."""

    def __init__(self, name: str, arguments: str):
        self.name = name
        self.arguments = arguments


class _FakeToolCall:
    """Mimics openai.types.chat.chat_completion_message_tool_call."""

    def __init__(self, name: str, arguments: dict):
        self.id = "call_123"
        self.type = "function"
        self.function = _FakeFunction(name, json.dumps(arguments))


class _FakeMessage:
    """Mimics openai.types.chat.chat_completion_message."""

    def __init__(self, content: str, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls


class _FakeChoice:
    def __init__(self, message: _FakeMessage):
        self.message = message
        self.finish_reason = "stop"


class _FakeResponse:
    """Mimics openai.types.chat.chat_completion."""

    def __init__(self, content: str = "", tool_calls=None):
        self.choices = [_FakeChoice(_FakeMessage(content, tool_calls))]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestLLMClientInit:
    """Test LLMClient construction."""

    def test_default_config(self):
        client = LLMClient()
        assert client.provider == "openai"
        assert client.model == "gpt-4o"

    def test_custom_provider(self):
        client = LLMClient(provider="anthropic")
        assert client.provider == "anthropic"

    def test_custom_model(self):
        client = LLMClient(model="gpt-3.5-turbo")
        assert client.model == "gpt-3.5-turbo"

    def test_init_does_not_require_api_key(self):
        """API key validation happens at call time, not init time."""
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            # Should not raise
            client = LLMClient(provider="openai")
            assert client is not None


class TestLLMClientOpenAI:
    """Test OpenAI backend with mocked API calls."""

    def test_chat_returns_content(self):
        """Simple text response without tool calls."""
        fake_response = _FakeResponse(content="你好，我是曹操。")

        mock_create = MagicMock(return_value=fake_response)
        mock_client = MagicMock()
        mock_client.chat.completions.create = mock_create

        with patch("sanguo_game.agent.llm_client.OPENAI_API_KEY", "test-key"):
            with patch("openai.OpenAI", return_value=mock_client):
                client = LLMClient(provider="openai")
                result = client.chat([{"role": "user", "content": "你好"}])

        assert result["content"] == "你好，我是曹操。"
        assert result["tool_calls"] == []

    def test_chat_with_tool_call(self):
        """Response containing a tool call."""
        tool_call = _FakeToolCall(
            name="march_army",
            arguments={"army_id": "army_1", "target_location": "luoyang"},
        )
        fake_response = _FakeResponse(
            content="", tool_calls=[tool_call]
        )

        mock_create = MagicMock(return_value=fake_response)
        mock_client = MagicMock()
        mock_client.chat.completions.create = mock_create

        with patch("sanguo_game.agent.llm_client.OPENAI_API_KEY", "test-key"):
            with patch("openai.OpenAI", return_value=mock_client):
                client = LLMClient(provider="openai")
                result = client.chat(
                    messages=[{"role": "user", "content": "行军"}],
                    tools=[{"type": "function", "function": {"name": "march_army"}}],
                )

        assert len(result["tool_calls"]) == 1
        assert result["tool_calls"][0]["name"] == "march_army"
        assert result["tool_calls"][0]["arguments"]["army_id"] == "army_1"

    def test_chat_multiple_tool_calls(self):
        """Response with multiple tool calls."""
        tc1 = _FakeToolCall("recruit_troops", {"city_id": "xuchang", "amount": 1000})
        tc2 = _FakeToolCall("develop_city", {"city_id": "xuchang", "project": "farm"})

        fake_response = _FakeResponse(content="", tool_calls=[tc1, tc2])
        mock_create = MagicMock(return_value=fake_response)
        mock_client = MagicMock()
        mock_client.chat.completions.create = mock_create

        with patch("sanguo_game.agent.llm_client.OPENAI_API_KEY", "test-key"):
            with patch("openai.OpenAI", return_value=mock_client):
                client = LLMClient(provider="openai")
                result = client.chat(
                    messages=[{"role": "user", "content": "行动"}],
                    tools=[],
                )

        assert len(result["tool_calls"]) == 2
        assert result["tool_calls"][0]["name"] == "recruit_troops"
        assert result["tool_calls"][1]["name"] == "develop_city"

    def test_missing_api_key_raises_at_call_time(self):
        """RuntimeError when OPENAI_API_KEY is empty."""
        with patch("sanguo_game.agent.llm_client.OPENAI_API_KEY", ""):
            client = LLMClient(provider="openai")
            with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
                client.chat([{"role": "user", "content": "test"}])

    def test_unsupported_provider(self):
        client = LLMClient(provider="nonexistent")
        with pytest.raises(ValueError, match="Unsupported"):
            client.chat([{"role": "user", "content": "test"}])


class TestLLMClientAnthropic:
    """Test Anthropic backend with mocked API calls."""

    def test_chat_returns_content(self):
        class FakeTextBlock:
            type = "text"
            text = "我是刘备，汉室宗亲。"

        class FakeResponse:
            content = [FakeTextBlock()]

        mock_create = MagicMock(return_value=FakeResponse())
        mock_client = MagicMock()
        mock_client.messages.create = mock_create

        with patch("sanguo_game.agent.llm_client.ANTHROPIC_API_KEY", "test-key"):
            with patch.dict(sys.modules, {"anthropic": MagicMock(Anthropic=MagicMock(return_value=mock_client))}):
                client = LLMClient(provider="anthropic", model="claude-3")
                result = client.chat([{"role": "user", "content": "你好"}])

        assert result["content"] == "我是刘备，汉室宗亲。"
        assert result["tool_calls"] == []

    def test_chat_with_tool_use(self):
        class FakeToolBlock:
            type = "tool_use"
            name = "scout"
            input = {"faction_id": "liu_bei", "target": "xiangyang", "scout_depth": "light"}

        class FakeResponse:
            content = [FakeToolBlock()]

        mock_create = MagicMock(return_value=FakeResponse())
        mock_client = MagicMock()
        mock_client.messages.create = mock_create

        with patch("sanguo_game.agent.llm_client.ANTHROPIC_API_KEY", "test-key"):
            with patch.dict(sys.modules, {"anthropic": MagicMock(Anthropic=MagicMock(return_value=mock_client))}):
                client = LLMClient(provider="anthropic")
                result = client.chat([{"role": "user", "content": "侦察"}])

        assert len(result["tool_calls"]) == 1
        assert result["tool_calls"][0]["name"] == "scout"
        assert result["tool_calls"][0]["arguments"]["target"] == "xiangyang"

    def test_system_message_separated(self):
        """Anthropic API separates system message from conversation."""

        class FakeTextBlock:
            type = "text"
            text = "OK"

        class FakeResponse:
            content = [FakeTextBlock()]

        mock_create = MagicMock(return_value=FakeResponse())
        mock_client = MagicMock()
        mock_client.messages.create = mock_create

        with patch("sanguo_game.agent.llm_client.ANTHROPIC_API_KEY", "test-key"):
            with patch.dict(sys.modules, {"anthropic": MagicMock(Anthropic=MagicMock(return_value=mock_client))}):
                client = LLMClient(provider="anthropic")
                client.chat([
                    {"role": "system", "content": "你是曹操"},
                    {"role": "user", "content": "你好"},
                ])

        # Verify that "system" kwarg was passed to create()
        call_kwargs = mock_create.call_args[1]
        assert "system" in call_kwargs
        assert "你是曹操" in call_kwargs["system"]

    def test_missing_api_key_raises_at_call_time(self):
        with patch("sanguo_game.agent.llm_client.ANTHROPIC_API_KEY", ""):
            client = LLMClient(provider="anthropic")
            with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
                client.chat([{"role": "user", "content": "test"}])


class TestParseToolCall:
    """Test the parse_tool_call helper."""

    def test_no_tool_calls(self):
        client = LLMClient()
        result = client.parse_tool_call({"content": "hello", "tool_calls": []})
        assert result is None

    def test_with_tool_call(self):
        client = LLMClient()
        response = {
            "content": "",
            "tool_calls": [{
                "name": "march_army",
                "arguments": {"army_id": "a1", "target": "xuchang"},
            }],
        }
        result = client.parse_tool_call(response)
        assert result is not None
        assert result["name"] == "march_army"
        assert result["arguments"]["army_id"] == "a1"

    def test_returns_first_tool_call_only(self):
        client = LLMClient()
        response = {
            "content": "",
            "tool_calls": [
                {"name": "first", "arguments": {}},
                {"name": "second", "arguments": {}},
            ],
        }
        result = client.parse_tool_call(response)
        assert result["name"] == "first"


class TestOpenAISchemaFormatting:
    """Test that the client correctly passes tool schemas to the OpenAI API."""

    def test_tools_passed_to_api(self):
        fake_response = _FakeResponse(content="done")
        mock_create = MagicMock(return_value=fake_response)
        mock_client = MagicMock()
        mock_client.chat.completions.create = mock_create

        tools = [
            {
                "type": "function",
                "function": {
                    "name": "march_army",
                    "description": "March army",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ]

        with patch("sanguo_game.agent.llm_client.OPENAI_API_KEY", "test-key"):
            with patch("openai.OpenAI", return_value=mock_client):
                client = LLMClient(provider="openai")
                client.chat(
                    messages=[{"role": "user", "content": "go"}],
                    tools=tools,
                )

        call_kwargs = mock_create.call_args[1]
        assert "tools" in call_kwargs
        assert call_kwargs["tools"] == tools

    def test_no_tools_not_passed(self):
        fake_response = _FakeResponse(content="done")
        mock_create = MagicMock(return_value=fake_response)
        mock_client = MagicMock()
        mock_client.chat.completions.create = mock_create

        with patch("sanguo_game.agent.llm_client.OPENAI_API_KEY", "test-key"):
            with patch("openai.OpenAI", return_value=mock_client):
                client = LLMClient(provider="openai")
                client.chat(messages=[{"role": "user", "content": "go"}])

        call_kwargs = mock_create.call_args[1]
        assert "tools" not in call_kwargs
