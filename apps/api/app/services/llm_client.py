"""LLM provider abstraction layer.

Selects the concrete LLM backend based on the LLM_PROVIDER environment variable:
  - "anthropic"     (default) — delegates directly to the Anthropic AsyncAnthropic SDK.
  - "azure_foundry" — calls the Azure Foundry endpoint using httpx with the identical
                      Anthropic Messages API request/response shape (different base URL
                      + auth header only).

All callers interact only with LLMClient — no provider-specific imports leak out.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, AsyncGenerator

import httpx
from anthropic import AsyncAnthropic

if TYPE_CHECKING:
    from app.core.config import Settings


# ---------------------------------------------------------------------------
# Dataclass adapters that mirror the Anthropic SDK event shape
# ---------------------------------------------------------------------------

@dataclass
class _ContentBlock:
    """Mirrors anthropic.types.ContentBlock (text or tool_use)."""
    type: str
    id: str = ""
    name: str = ""
    text: str = ""


@dataclass
class _Delta:
    """Mirrors anthropic.types.Delta (text_delta, input_json_delta, or stop)."""
    type: str
    text: str = ""
    partial_json: str = ""
    stop_reason: str | None = None


@dataclass
class _StreamEvent:
    """Unified event that mirrors the Anthropic SDK streaming event shape."""
    type: str                              # "content_block_start" | "content_block_delta" | "message_delta"
    content_block: _ContentBlock = field(default_factory=lambda: _ContentBlock(type=""))
    delta: _Delta = field(default_factory=lambda: _Delta(type=""))


# ---------------------------------------------------------------------------
# Azure Foundry streaming context manager
# ---------------------------------------------------------------------------

@asynccontextmanager
async def _azure_stream(
    *,
    endpoint: str,
    api_key: str,
    model: str,
    max_tokens: int,
    system: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
) -> AsyncGenerator[_StreamEvent, None]:
    """Parse Azure Foundry SSE stream and yield SDK-compatible events."""

    url = endpoint.rstrip("/") + "/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
        "accept": "text/event-stream",
    }
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
        "tools": tools,
        "stream": True,
    }

    async def _generate() -> AsyncGenerator[_StreamEvent, None]:
        async with httpx.AsyncClient(timeout=120) as http_client:
            async with http_client.stream("POST", url, headers=headers, json=body) as resp:
                resp.raise_for_status()
                async for raw_line in resp.aiter_lines():
                    if not raw_line.startswith("data: "):
                        continue
                    payload_str = raw_line[len("data: "):]
                    if payload_str.strip() in ("", "[DONE]"):
                        continue
                    try:
                        payload = json.loads(payload_str)
                    except json.JSONDecodeError:
                        continue

                    event_type: str = payload.get("type", "")

                    if event_type == "content_block_start":
                        blk = payload.get("content_block", {})
                        yield _StreamEvent(
                            type="content_block_start",
                            content_block=_ContentBlock(
                                type=blk.get("type", ""),
                                id=blk.get("id", ""),
                                name=blk.get("name", ""),
                                text=blk.get("text", ""),
                            ),
                        )

                    elif event_type == "content_block_delta":
                        delta = payload.get("delta", {})
                        yield _StreamEvent(
                            type="content_block_delta",
                            delta=_Delta(
                                type=delta.get("type", ""),
                                text=delta.get("text", ""),
                                partial_json=delta.get("partial_json", ""),
                            ),
                        )

                    elif event_type == "message_delta":
                        delta = payload.get("delta", {})
                        yield _StreamEvent(
                            type="message_delta",
                            delta=_Delta(
                                type="message_delta",
                                stop_reason=delta.get("stop_reason"),
                            ),
                        )

    # Yield from the inner async generator so the outer asynccontextmanager
    # signature matches what agent.py expects: `async with ... as stream`.
    yield _generate()  # type: ignore[misc]


# ---------------------------------------------------------------------------
# LLMClient
# ---------------------------------------------------------------------------

class LLMClient:
    """Single surface for all LLM calls. Provider selected by LLM_PROVIDER env var.

    Usage (streaming)::

        async with client.stream_messages(model=..., max_tokens=..., system=...,
                                          messages=..., tools=...) as stream:
            async for event in stream:
                if event.type == "content_block_start":
                    ...

    Usage (non-streaming, for the weekly nudge agent)::

        message = await client.create_message(model=..., max_tokens=...,
                                               system=..., messages=..., tools=...)
    """

    def __init__(
        self,
        *,
        provider: str,
        anthropic_api_key: str = "",
        azure_foundry_endpoint: str = "",
        azure_foundry_api_key: str = "",
        azure_foundry_deployment: str = "",
    ) -> None:
        self._provider = provider
        self._anthropic_api_key = anthropic_api_key
        self._azure_endpoint = azure_foundry_endpoint
        self._azure_api_key = azure_foundry_api_key
        self._azure_deployment = azure_foundry_deployment

        if provider == "anthropic":
            self._anthropic_client = AsyncAnthropic(api_key=anthropic_api_key)
        else:
            self._anthropic_client = None  # type: ignore[assignment]

    # ------------------------------------------------------------------
    # Streaming
    # ------------------------------------------------------------------

    def stream_messages(
        self,
        *,
        model: str,
        max_tokens: int,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ):
        """Return an async context manager that yields stream events.

        For provider=anthropic: delegates directly to the Anthropic SDK stream,
        which yields native SDK event objects (100% identical behavior to today).

        For provider=azure_foundry: wraps httpx SSE parsing in an adapter that
        yields _StreamEvent objects with the same .type / .content_block / .delta
        attributes as the Anthropic SDK events.
        """
        if self._provider == "anthropic":
            return self._anthropic_client.messages.stream(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,  # type: ignore[arg-type]
                tools=tools,        # type: ignore[arg-type]
            )

        # azure_foundry path
        effective_model = self._azure_deployment or model
        return _azure_stream(
            endpoint=self._azure_endpoint,
            api_key=self._azure_api_key,
            model=effective_model,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            tools=tools,
        )

    # ------------------------------------------------------------------
    # Non-streaming (weekly nudge agent)
    # ------------------------------------------------------------------

    async def create_message(
        self,
        *,
        model: str,
        max_tokens: int,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> Any:
        """Non-streaming variant for batch calls (weekly nudge agent).

        Returns the raw Anthropic-shaped response object/dict.
        """
        if self._provider == "anthropic":
            return await self._anthropic_client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,  # type: ignore[arg-type]
                tools=tools,        # type: ignore[arg-type]
            )

        # azure_foundry — plain POST (non-streaming)
        effective_model = self._azure_deployment or model
        url = self._azure_endpoint.rstrip("/") + "/v1/messages"
        headers = {
            "x-api-key": self._azure_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body: dict[str, Any] = {
            "model": effective_model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
            "tools": tools,
        }
        async with httpx.AsyncClient(timeout=120) as http_client:
            resp = await http_client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            return resp.json()


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def get_llm_client(settings: "Settings") -> LLMClient:
    """Return the LLMClient configured for the current provider setting."""
    provider = settings.llm_provider  # "anthropic" | "azure_foundry"

    if provider == "anthropic":
        return LLMClient(
            provider="anthropic",
            anthropic_api_key=settings.anthropic_api_key.get_secret_value(),
        )

    if provider == "azure_foundry":
        return LLMClient(
            provider="azure_foundry",
            azure_foundry_endpoint=settings.azure_foundry_endpoint,
            azure_foundry_api_key=settings.azure_foundry_api_key.get_secret_value(),
            azure_foundry_deployment=settings.azure_foundry_deployment,
        )

    raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}. Must be 'anthropic' or 'azure_foundry'.")
