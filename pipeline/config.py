#!/usr/bin/env python3
"""Shared config loader. Precedence: real env (systemd EnvironmentFile) >
/etc/srv-secrets/argus.env > /etc/openclaw-agent.env fallback (root-only)."""
import os
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
_CONFIG_ENV = Path("/etc/srv-secrets/argus.env")  # root-only; was <repo>/config.env (a link to it until 2026-11-30)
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
