"""Calls into the engine, which performs connector reads inside the cell."""
import os

import httpx

ENGINE_URL = os.environ.get("ENGINE_URL", "http://engine:7000")


class EngineError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def preview(connection: dict, locator: str, limit: int) -> dict:
    try:
        r = httpx.post(f"{ENGINE_URL}/v1/preview", json={"connection": connection, "locator": locator, "limit": limit},
                       timeout=20)
    except httpx.HTTPError:
        raise EngineError(502, "engine unavailable") from None
    if r.status_code == 400:
        raise EngineError(400, r.json().get("detail", "connector error"))
    if r.status_code != 200:
        raise EngineError(502, f"engine error (HTTP {r.status_code})")
    return r.json()
