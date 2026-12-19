"""Thin client for an OpenAI-compatible chat completions endpoint.

Configuration comes from the environment:

  LLM_BASE_URL  default http://localhost:8000/v1  (a local vLLM server)
  LLM_MODEL     default Qwen/Qwen2.5-7B-Instruct
  LLM_API_KEY   default EMPTY
"""
from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_BASE_URL = "http://localhost:8000/v1"
DEFAULT_MODEL = "Qwen/Qwen2.5-7B-Instruct"
TEMPERATURE = 0


class ChatClient:
    def __init__(self, base_url: str | None = None, model: str | None = None,
                 api_key: str | None = None, timeout: float = 600.0):
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL)).rstrip("/")
        self.model = model or os.environ.get("LLM_MODEL", DEFAULT_MODEL)
        self.api_key = api_key or os.environ.get("LLM_API_KEY", "EMPTY")
        self._http = httpx.Client(timeout=timeout)

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        """Send one chat turn and return the assistant message."""
        response = self._http.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "messages": messages,
                "tools": tools,
                "temperature": TEMPERATURE,
                "parallel_tool_calls": False,
                "max_tokens": 512,
            },
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]
