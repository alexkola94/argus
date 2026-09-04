#!/usr/bin/env python3
"""Shared config loader. Precedence: real env (systemd EnvironmentFile) >
config.env in repo > /etc/openclaw-agent.env fallback (root-only)."""
import os
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
_CONFIG_ENV = _REPO / "config.env"
_ROOT_ENV = Path("/etc/openclaw-agent.env")


def _load_dotenv(path):
    if not (path and Path(path).is_file()):
        return {}
    try:
        raw = Path(path).read_text()
    except (OSError, PermissionError):
        return {}  # unreadable (e.g. root-only file when not root) -> skip
    out = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def get_env(name, default=None):
    """Return config value for name, resolving env -> config.env -> root env."""
    if os.environ.get(name):
        return os.environ[name]
    if name in _load_dotenv(_CONFIG_ENV):
        return _load_dotenv(_CONFIG_ENV)[name]
    if name in _load_dotenv(_ROOT_ENV):
        return _load_dotenv(_ROOT_ENV)[name]
    return default


def load():
    """Return dict of resolved settings used by the pipeline."""
    route = get_env("LLM_ROUTE", "anthropic").strip().lower()
    cfg = {
        "route": route,
        "base_url": get_env("ANTHROPIC_BASE_URL", "https://api.deepseek.com/anthropic")
        if route in ("anthropic",)
        else get_env("GATEWAY_URL", "http://gateway:8080"),
        "api_key": get_env("ANTHROPIC_API_KEY", ""),
        "model": get_env("ANTHROPIC_MODEL", "deepseek-v4-flash-vision-exp"),
        "max_tokens": int(get_env("LLM_MAX_TOKENS", "1200")),
        "timeout_s": int(get_env("LLM_TIMEOUT_S", "90")),
        "max_retries": int(get_env("LLM_MAX_RETRIES", "3")),
        "gateway_secret": get_env("GATEWAY_SECRET", ""),
        "gateway_tenant": get_env("GATEWAY_TENANT", ""),
    }
    return cfg
