"""共享 HTTP 客户端工厂：按基础地址与超时重复使用连接，引擎关闭时统一释放。"""

from __future__ import annotations

import httpx


class LLMClientFactory:
    def __init__(self) -> None:
        self._clients: dict[tuple[str, float], httpx.Client] = {}

    def get(self, base_url: str, timeout: float) -> httpx.Client:
        key = (base_url.rstrip("/"), float(timeout))
        client = self._clients.get(key)
        if client is None:
            client = httpx.Client(timeout=float(timeout))
            self._clients[key] = client
        return client

    def close(self) -> None:
        for client in self._clients.values():
            client.close()
        self._clients.clear()
