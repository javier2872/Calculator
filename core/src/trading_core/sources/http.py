"""Descargas HTTP sencillas con la biblioteca estándar."""

from __future__ import annotations

import json


def get_text(url: str, user_agent: str = "trading-core/0.1", timeout: int = 30) -> str:
    from urllib.request import Request, urlopen

    req = Request(url, headers={"User-Agent": user_agent})  # noqa: S310 - URLs fijas de cada fuente
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - URLs fijas de cada fuente
        return resp.read().decode("utf-8")


def get_json(url: str, user_agent: str = "trading-core/0.1", timeout: int = 30) -> dict:
    return json.loads(get_text(url, user_agent, timeout))
