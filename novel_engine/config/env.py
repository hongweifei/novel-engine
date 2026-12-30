"""本地密钥文件。密钥写入 .env，不进入配置堆叠与版本库。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values, set_key

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"


def env_path() -> Path:
    override = os.environ.get("NOVEL_ENV_FILE")
    return Path(override).resolve() if override else ENV_FILE


def read_key(name: str) -> str:
    value = os.environ.get(name, "")
    if value:
        return value
    path = env_path()
    if not path.exists():
        return ""
    return str(dotenv_values(path).get(name) or "")


def key_source(name: str) -> str:
    if os.environ.get(name):
        return "env"
    path = env_path()
    if path.exists() and dotenv_values(path).get(name):
        return "file"
    return "none"


def write_key(name: str, value: str) -> None:
    secret = value.strip()
    path = env_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)
    set_key(str(path), name, secret, quote_mode="always")
    os.environ[name] = secret
