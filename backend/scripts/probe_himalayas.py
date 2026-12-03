"""Print aggregate results from a bounded, read-only Himalayas GB sample."""
from __future__ import annotations

import argparse
import json
import time

import httpx

from lib.himalayas_ingestion import MAX_PAGES, SOURCE, sample_gb


def probe(client: httpx.Client, now: int, *, max_pages: int = 1) -> dict:
    sample = sample_gb(client, now, max_pages=max_pages)
    return {
        "source": SOURCE,
        "country_filter": "GB",
        "scope": "one_page_only" if max_pages == 1 else "bounded_sample",
        "pages": sample.pages,
        "records": sample.records,
        "duplicate_records": sample.duplicates,
        "unexpired_on_page": len(sample.vacancies),
        "expired_on_page": sample.expired,
        "outside_uk": sample.outside_uk,
        "stop_reason": sample.stop_reason,
        "applied": False,
        "missing_job_expiry": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, choices=range(1, MAX_PAGES + 1), default=1)
    args = parser.parse_args()
    started = time.monotonic()
    try:
        with httpx.Client() as client:
            result = probe(client, int(time.time()), max_pages=args.pages)
        result["duration_ms"] = round((time.monotonic() - started) * 1000)
        print(json.dumps(result, sort_keys=True))
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        result = {"source": SOURCE, "outcome": "rate_limited" if status == 429 else "http_error",
                  "status": status}
        retry_after = exc.response.headers.get("Retry-After", "")
        if status == 429 and retry_after.isascii() and retry_after.isdecimal() and len(retry_after) <= 9:
            result["retry_after_seconds"] = int(retry_after)
        print(json.dumps(result, sort_keys=True))
        raise SystemExit(1) from None
    except httpx.HTTPError:
        print(json.dumps({"source": SOURCE, "outcome": "transport_error"}))
        raise SystemExit(1) from None
    except ValueError:
        print(json.dumps({"source": SOURCE, "outcome": "schema_error"}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
