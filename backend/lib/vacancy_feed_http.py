"""Bounded JSON reads for vacancy sources with fixed endpoints."""
import json
from urllib.parse import SplitResult, urlsplit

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


def validate_https_url(value: object) -> SplitResult:
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ValueError("Invalid vacancy link")
    if any(char.isspace() or ord(char) < 33 or ord(char) == 127 or char == "\\" for char in value):
        raise ValueError("Invalid vacancy link")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or any(char in parsed.netloc for char in "@%")
        or parsed.port not in (None, 443)
    ):
        raise ValueError("Invalid vacancy link")
    return parsed
