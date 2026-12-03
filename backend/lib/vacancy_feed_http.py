"""Bounded JSON reads for vacancy sources with fixed endpoints."""
import json

import httpx


def get_feed_json(
    client: httpx.Client,
    url: str,
    *,
    max_bytes: int,
    params: dict[str, str | int] | None = None,
    headers: dict[str, str] | None = None,
) -> object:
    with client.stream(
        "GET",
        url,
        params=params,
        headers={"Accept": "application/json", "Accept-Encoding": "identity", **(headers or {})},
        follow_redirects=False,
        timeout=20,
    ) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_bytes(chunk_size=64 * 1024):
            if len(body) + len(chunk) > max_bytes:
                raise ValueError("Vacancy feed response exceeds byte limit")
            body.extend(chunk)
    return json.loads(body)
