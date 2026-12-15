"""Bounded local and OpenAI-compatible chat adapters."""

from __future__ import annotations

import ipaddress
import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit


MAX_REPLY = 2 * 1024 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


def validate_endpoint(endpoint: str, kind: str) -> str:
    parsed = urlsplit(endpoint)
    if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
        raise ValueError("Provider endpoint must be an origin without credentials or path.")
    if kind == "llama_cpp":
        if parsed.scheme != "http" or not parsed.hostname:
            raise ValueError("Local llama.cpp requires a loopback HTTP origin.")
        try:
            loopback = ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            loopback = parsed.hostname == "localhost"
        if not loopback:
            raise ValueError("Local llama.cpp must bind to loopback.")
    elif kind == "openai_compatible":
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("Remote OpenAI-compatible providers require HTTPS.")
    else:
        raise ValueError(f"Unknown provider kind: {kind}")
    if parsed.port is not None and not 1 <= parsed.port <= 65535:
        raise ValueError("Invalid provider port.")
    return endpoint.rstrip("/")


def chat(kind: str, endpoint: str, model: str, messages: list[dict], *,
         api_key_env: str | None = None, timeout: float = 30,
         max_tokens: int = 512) -> str:
    origin = validate_endpoint(endpoint, kind)
    if not model or len(model) > 256 or not 1 <= len(messages) <= 16:
        raise ValueError("Invalid model or message count.")
    if not 1 <= timeout <= 120:
        raise ValueError("Provider timeout must be 1–120 seconds.")
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 64 <= max_tokens <= 2048:
        raise ValueError("Generation budget must be 64–2,048 tokens.")
    safe_messages = []
    for item in messages:
        if item.get("role") not in ("system", "user", "assistant") or not isinstance(item.get("content"), str):
            raise ValueError("Messages need supported roles and text content.")
        if len(item["content"]) > 32_000:
            raise ValueError("Message exceeds the 32,000-character limit.")
        safe_messages.append({"role": item["role"], "content": item["content"]})
    headers = {"Content-Type": "application/json"}
    if kind == "openai_compatible":
        if not api_key_env or not api_key_env.startswith("OPTYCORE_"):
            raise ValueError("Remote provider needs an OPTYCORE_ API-key environment variable name.")
        key = os.environ.get(api_key_env)
        if not key:
            raise ValueError(f"API-key environment variable is missing: {api_key_env}")
        headers["Authorization"] = f"Bearer {key}"
    payload = json.dumps({"model": model, "messages": safe_messages, "stream": False,
                          "max_tokens": max_tokens, "temperature": 0}, separators=(",", ":")).encode()
    request = urllib.request.Request(origin + "/v1/chat/completions", data=payload, headers=headers,
                                     method="POST")
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    remaining = timeout
    while True:
        try:
            with opener.open(request, timeout=remaining) as response:
                if response.status != 200:
                    raise ValueError(f"Provider returned HTTP {response.status}.")
                raw = response.read(MAX_REPLY + 1)
            break
        except (urllib.error.URLError, TimeoutError) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                message = f"Provider returned HTTP {exc.code}."
                starting = exc.code == 503
                exc.close()
            else:
                message = f"Provider connection failed: {type(exc).__name__}."
                starting = isinstance(getattr(exc, "reason", None), ConnectionRefusedError)
            remaining = deadline - time.monotonic()
            # A local runner may still be loading when the desktop accepts work.
            if kind != "llama_cpp" or not starting or remaining <= 0.25:
                raise ValueError(message) from exc
            time.sleep(0.25)
            remaining = max(0.001, deadline - time.monotonic())
    if len(raw) > MAX_REPLY:
        raise ValueError("Provider response exceeds 2 MiB.")
    try:
        data = json.loads(raw)
        result = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ValueError("Provider response has no chat message.") from exc
    if not isinstance(result, str) or len(result) > 32_000:
        raise ValueError("Provider answer is empty or too large.")
    return result
