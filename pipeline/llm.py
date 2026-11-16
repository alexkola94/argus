#!/usr/bin/env python3
"""LLM client. Default route: Anthropic Messages API (DeepSeek /anthropic).

Extracts only `text` content blocks (skips `thinking`), with thinking disabled
to keep cost and latency low. Config-driven via config.py, retries with
exponential backoff, logs latency + token usage, exits non-zero on hard failure.

Usage:
    python3 pipeline/llm.py --test            # one short Greek translation
    python3 -c "from llm import chat; print(chat([{'role':'user','content':'hi'}]))"
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import List, Dict

import config

_CACHE_KEY = "cache_creation_input_tokens"
_READ_KEY = "cache_read_input_tokens"


def _build_anthropic_body(cfg, messages, max_tokens, temperature):
    body = {
        "model": cfg["model"],
        "max_tokens": int(max_tokens or cfg["max_tokens"]),
        "messages": messages,
    }
    # Claude models reject both fields (checked 2026-11-16 on claude-sonnet-5-5);
    # the DeepSeek/OpenAI-compatible routes still want them.
    if not str(cfg["model"]).startswith("claude-"):
        body["thinking"] = {"type": "disabled"}
        if temperature is not None:
            body["temperature"] = temperature
    return body


def _build_gateway_body(cfg, messages, max_tokens, temperature):
    body = {
        "messages": messages,
        "stream": False,
        "skipPolishing": True,
        "model": cfg["model"],
    }
    if max_tokens:
        body["maxTokens"] = max_tokens
    if temperature is not None:
        body["temperature"] = temperature
    return body


def _extract_text(parsed):
    """Pull out string content blocks; ignore thinking/tool_use/thinking_delta."""
    parts = []
    for block in parsed.get("content", []):
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "\n".join(p for p in parts if p).strip()


def _parse_usage(parsed, route):
    usage = parsed.get("usage", {}) or {}
    return {
        "route": route,
        "model": parsed.get("model") or "",
        "output_tokens": usage.get("output_tokens", 0),
        "input_tokens": usage.get("input_tokens", 0),
        "cache_creation": usage.get(_CACHE_KEY, 0),
        "cache_read": usage.get(_READ_KEY, 0),
    }


def _request(cfg, messages, max_tokens=None, temperature=None):
    route = cfg["route"]
    if route == "anthropic":
        url = f"{cfg['base_url'].rstrip('/')}/v1/messages"
        body = _build_anthropic_body(cfg, messages, max_tokens, temperature)
        headers = {
            "x-api-key": cfg["api_key"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
    elif route == "gateway":
        url = f"{cfg['base_url'].rstrip('/')}/v1/chat"
        body = _build_gateway_body(cfg, messages, max_tokens, temperature)
        headers = {"content-type": "application/json"}
        if cfg.get("gateway_tenant"):
            headers["X-Tenant-Id"] = cfg["gateway_tenant"]
        if cfg.get("gateway_secret"):
            headers["X-Gateway-Secret"] = cfg["gateway_secret"]
    elif route == "openai":
        url = f"{cfg['base_url'].rstrip('/')}/v1/chat/completions"
        body = {
            "model": cfg["model"],
            "messages": messages,
            "max_tokens": int(max_tokens or cfg["max_tokens"]),
        }
        if temperature is not None:
            body["temperature"] = temperature
        headers = {
            "Authorization": f"Bearer {cfg['api_key']}",
            "content-type": "application/json",
        }
    else:
        raise ValueError(f"unknown LLM route: {route}")

    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=cfg["timeout_s"]) as resp:
        raw = resp.read().decode("utf-8", errors="replace")

    if route == "gateway":
        # NDJSON stream: aggregate `content` from each line, stop at done:true.
        text_parts, model, usage = [], "", {}
        for line in raw.splitlines():
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError:
                continue
            if chunk.get("content"):
                text_parts.append(chunk["content"])
            if chunk.get("done"):
                model = chunk.get("model", model)
                usage = {"output_tokens": chunk.get("evalCount", 0)}
                break
        text = "".join(text_parts).strip()
        parsed = {"content": [{"type": "text", "text": text}], "model": model, "usage": usage}
        return _extract_text(parsed), _parse_usage(parsed, route)

    parsed = json.loads(raw)
    return _extract_text(parsed), _parse_usage(parsed, route)


def chat(messages: List[Dict[str, str]], max_tokens=None, temperature=None):
    """Send messages, return the assistant text. Retries with backoff."""
    cfg = config.load()
    last_err = None
    for attempt in range(cfg["max_retries"] + 1):
        try:
            start = time.time()
            text, info = _request(cfg, messages, max_tokens, temperature)
            if not text:
                raise RuntimeError("empty LLM text (model returned no content)")
            info["attempt"] = attempt + 1
            info["latency_s"] = round(time.time() - start, 2)
            sys.stderr.write(f"[llm] {info}\n")
            return text
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError,
                TimeoutError, RuntimeError) as exc:
            last_err = exc
            if attempt < cfg["max_retries"]:
                wait = 2 ** attempt
                sys.stderr.write(f"[llm] retry {attempt + 1}/{cfg['max_retries']} after {wait}s: {exc}\n")
                time.sleep(wait)
    raise RuntimeError(f"LLM failed after retries: {last_err}")


def main():
    if "--test" in sys.argv:
        text = chat([{"role": "user", "content": "Translate into Greek, one short sentence: welcome to weekly AI news."}],
                    max_tokens=120, temperature=0.2)
        print("GREEK:", text)
        return
    print("usage: python3 pipeline/llm.py --test", file=sys.stderr)


if __name__ == "__main__":
    main()
