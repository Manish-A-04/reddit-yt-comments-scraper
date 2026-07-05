"""Optional proxy manager — loads from proxies.txt, rotates round-robin."""

from __future__ import annotations

import itertools
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class ProxyManager:
    def __init__(self, proxy_list_path: str = "proxies.txt", enabled: bool = False):
        self.enabled = enabled
        self._cycle: itertools.cycle | None = None
        self._proxies: list[str] = []

        if enabled:
            self._load_proxies(proxy_list_path)

    def _load_proxies(self, path: str) -> None:
        p = Path(path)
        if not p.exists():
            logger.warning(f"Proxy list not found at {path}. Disabling proxy.")
            self.enabled = False
            return

        self._proxies = [
            line.strip()
            for line in p.read_text().splitlines()
            if line.strip() and not line.startswith("#")
        ]

        if not self._proxies:
            logger.warning("Proxy list is empty. Disabling proxy.")
            self.enabled = False
            return

        self._cycle = itertools.cycle(self._proxies)
        logger.info(f"Loaded {len(self._proxies)} proxies.")

    def get_proxy(self) -> dict | None:
        """Return next proxy as httpx-compatible dict, or None if disabled."""
        if not self.enabled or self._cycle is None:
            return None

        raw = next(self._cycle)
        # Support formats: ip:port or user:pass@ip:port
        if not raw.startswith("http"):
            raw = f"http://{raw}"
        return {"http://": raw, "https://": raw}

    @property
    def count(self) -> int:
        return len(self._proxies)
