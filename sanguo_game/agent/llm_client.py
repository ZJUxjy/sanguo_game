"""
sanguo_game.agent.llm_client -- Multi-backend LLM wrapper.

Supports OpenAI and Anthropic API backends.  Provider and model are
configured via ``sanguo_game.config`` or constructor overrides.
API keys are validated at *call* time, not at init time, so that the
client can be constructed even when keys are absent (useful for tests).
"""

from __future__ import annotations

import json
import logging
import os
from typing import List, Optional

from sanguo_game.config import (
    ANTHROPIC_API_KEY,
    LLM_DEFAULT_PROVIDER,
    LLM_MODELS,
    OPENAI_API_KEY,
)

logger = logging.getLogger(__name__)


class LLMClient:
    """LLM API wrapper supporting OpenAI and Anthropic backends."""

    def __init__(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        """Initialize LLM client.

        Parameters
        ----------
        provider:
            "openai" or "anthropic".  Falls back to
            ``LLM_DEFAULT_PROVIDER`` from config.
        model:
            Model identifier.  Falls back to ``LLM_MODELS["default"]``.
        base_url:
            Custom API base URL (e.g. proxy endpoint).  Falls back to
            ``OPENAI_API_BASE`` or ``ANTHROPIC_API_BASE`` env var.
        api_key:
            API key override.  Falls back to ``OPENAI_API_KEY`` or
            ``ANTHROPIC_API_KEY`` env var.
        """
        self.provider = provider or LLM_DEFAULT_PROVIDER
        self.model = model or LLM_MODELS["default"]
        self.base_url = base_url
        self.api_key = api_key
        self._openai_client = None
        self._anthropic_client = None

    def _get_openai_client(self):
        """Lazily create and cache the OpenAI client."""
        if self._openai_client is None:
            key = self.api_key or OPENAI_API_KEY
            if not key:
                raise RuntimeError(
                    "OPENAI_API_KEY is not set. "
                    "Please set the OPENAI_API_KEY environment variable."
                )
            try:
                from openai import OpenAI  # type: ignore[import-untyped]
            except ImportError as exc:
                raise ImportError(
                    "The 'openai' package is required for the OpenAI backend. "
                    "Install it with: pip install openai"
                ) from exc
            url = self.base_url or os.environ.get("OPENAI_API_BASE")
            kwargs = {"api_key": key}
            if url:
                kwargs["base_url"] = url
            self._openai_client = OpenAI(**kwargs)
        return self._openai_client

    def _get_anthropic_client(self):
        """Lazily create and cache the Anthropic client."""
        if self._anthropic_client is None:
            key = self.api_key or ANTHROPIC_API_KEY
            if not key:
                raise RuntimeError(
                    "ANTHROPIC_API_KEY is not set. "
                    "Please set the ANTHROPIC_API_KEY environment variable."
                )
            try:
                import anthropic  # type: ignore[import-untyped]
            except ImportError as exc:
                raise ImportError(
                    "The 'anthropic' package is required for the Anthropic backend. "
                    "Install it with: pip install anthropic"
                ) from exc
            url = self.base_url or os.environ.get("ANTHROPIC_API_BASE")
            kwargs = {"api_key": key}
            if url:
                kwargs["base_url"] = url
            self._anthropic_client = anthropic.Anthropic(**kwargs)
        return self._anthropic_client

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chat(
        self,
        messages: List[dict],
        tools: Optional[List[dict]] = None,
        temperature: float = 0.7,
        max_tokens: int = 2000,
    ) -> dict:
        """Send a chat completion request.

        Returns
        -------
        dict
            ``{"content": str, "tool_calls": [{"name": str, "arguments": dict}]}``
            Handles both OpenAI and Anthropic API formats.

        Raises
        ------
        ValueError
            If the provider is unsupported.
        RuntimeError
            If the required API key is missing.
        """
        if self.provider == "openai":
            return self._chat_openai(messages, tools, temperature, max_tokens)
        elif self.provider == "anthropic":
            return self._chat_anthropic(messages, tools, temperature, max_tokens)
        else:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")

    def parse_tool_call(self, response: dict) -> Optional[dict]:
        """Extract first tool call from a response dict, if present.

        Returns ``{"name": str, "arguments": dict}`` or ``None``.
        """
        tool_calls = response.get("tool_calls", [])
        if not tool_calls:
            return None
        first = tool_calls[0]
        return {
            "name": first.get("name", ""),
            "arguments": first.get("arguments", {}),
        }

    # ------------------------------------------------------------------
    # OpenAI backend
    # ------------------------------------------------------------------

    def _chat_openai(
        self,
        messages: List[dict],
        tools: Optional[List[dict]],
        temperature: float,
        max_tokens: int,
    ) -> dict:
        client = self._get_openai_client()

        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools

        response = client.chat.completions.create(**kwargs)
        return self._parse_openai_response(response)

    @staticmethod
    def _parse_openai_response(response) -> dict:
        """Normalise an OpenAI ChatCompletion into our canonical dict."""
        choice = response.choices[0]
        message = choice.message

        content = message.content or ""

        tool_calls_list: List[dict] = []
        if message.tool_calls:
            for tc in message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except (json.JSONDecodeError, TypeError):
                    args = {}
                tool_calls_list.append({
                    "name": tc.function.name,
                    "arguments": args,
                })

        return {"content": content, "tool_calls": tool_calls_list}

    # ------------------------------------------------------------------
    # Anthropic backend
    # ------------------------------------------------------------------

    def _chat_anthropic(
        self,
        messages: List[dict],
        tools: Optional[List[dict]],
        temperature: float,
        max_tokens: int,
    ) -> dict:
        client = self._get_anthropic_client()

        # Anthropic API separates system message from the conversation.
        # We also need to convert OpenAI-style tool_call/tool messages to
        # Anthropic's content block format.
        system_text = ""
        conv_messages: List[dict] = []
        for msg in messages:
            if msg["role"] == "system":
                system_text += msg.get("content", "") + "\n"
            elif msg["role"] == "assistant" and msg.get("tool_calls"):
                # Convert OpenAI assistant tool_calls to Anthropic tool_use content blocks
                content_blocks = []
                if msg.get("content"):
                    content_blocks.append({"type": "text", "text": msg["content"]})
                for tc in msg["tool_calls"]:
                    func = tc.get("function", {})
                    content_blocks.append({
                        "type": "tool_use",
                        "id": tc.get("id", ""),
                        "name": func.get("name", ""),
                        "input": json.loads(func.get("arguments", "{}")) if isinstance(func.get("arguments"), str) else func.get("arguments", {}),
                    })
                conv_messages.append({"role": "assistant", "content": content_blocks})
            elif msg["role"] == "tool":
                # Convert OpenAI tool result to Anthropic user message with tool_result block
                conv_messages.append({
                    "role": "user",
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": msg.get("tool_call_id", ""),
                        "content": msg.get("content", ""),
                    }],
                })
            else:
                conv_messages.append(msg)

        kwargs: dict = {
            "model": self.model,
            "messages": conv_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if system_text.strip():
            kwargs["system"] = system_text.strip()
        if tools:
            kwargs["tools"] = self._convert_tools_to_anthropic(tools)

        response = client.messages.create(**kwargs)
        return self._parse_anthropic_response(response)

    @staticmethod
    def _convert_tools_to_anthropic(tools: List[dict]) -> List[dict]:
        """Convert OpenAI-format tool schemas to Anthropic format.

        OpenAI: {"type": "function", "function": {"name", "description", "parameters"}}
        Anthropic: {"name", "description", "input_schema"}
        """
        anthropic_tools = []
        for tool in tools:
            func = tool.get("function", tool)
            anthropic_tools.append({
                "name": func.get("name", ""),
                "description": func.get("description", ""),
                "input_schema": func.get("parameters", {"type": "object", "properties": {}}),
            })
        return anthropic_tools

    @staticmethod
    def _parse_anthropic_response(response) -> dict:
        """Normalise an Anthropic Message into our canonical dict."""
        content = ""
        tool_calls_list: List[dict] = []

        for block in response.content:
            if block.type == "text":
                content += block.text
            elif block.type == "tool_use":
                tool_calls_list.append({
                    "name": block.name,
                    "arguments": block.input if isinstance(block.input, dict) else {},
                })

        return {"content": content, "tool_calls": tool_calls_list}
