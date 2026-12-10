"""Run one approved private Himalayas staging and detail verification pass."""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone

import httpx

from lib.himalayas_ingestion import PAGE_INTERVAL, SOURCE, check_job, sample_gb
from lib.himalayas_staging import prepare_batch
from lib.settings import settings
from lib.supabase import get_supabase_client

DETAIL_LIMIT = 20


def stage(client: httpx.Client, storage, now: int, metrics: dict) -> None:
    sample = sample_gb(client, now)
    records = prepare_batch(sample, enabled=True)
    metrics.update(sampled=sample.records, duplicates=sample.duplicates,
                   expired=sample.expired, outside_uk=sample.outside_uk)
    metrics["staged"] = storage.rpc("himalayas_stage_batch", {"p_records": records}).execute().data
    rows = (
        storage.table("himalayas_staged_live")
        .select("source_url,publisher_updated_at,application_url,expires_at")
        .order("checked_at", nullsfirst=True).order("source_url").limit(DETAIL_LIMIT).execute().data
    )
    for row in rows:
        time.sleep(PAGE_INTERVAL)
        version = int(datetime.fromisoformat(row["publisher_updated_at"]).timestamp())
        expiry = int(datetime.fromisoformat(row["expires_at"]).timestamp())
        outcome = check_job(
            client, row["source_url"], int(time.time()), expected_version=version,
            expected_application_url=row["application_url"], expected_expiry=expiry,
        )
        if outcome == "closed":
            result = storage.rpc("himalayas_stage_withdrawal", {
                "p_url": row["source_url"], "p_version": row["publisher_updated_at"],
            }).execute()
            metrics["withdrawn"] += int(result.data is True)
        else:
            checked = datetime.now(timezone.utc).isoformat()
            (
                storage.table("himalayas_staging")
                .update({"checked_at": checked, "verified_open_at": checked if outcome == "open" else None})
                .eq("source_url", row["source_url"]).eq("publisher_updated_at", row["publisher_updated_at"])
                .is_("withdrawn_at", "null").execute()
            )
            metrics["verified_open" if outcome == "open" else "unknown"] += 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply or not settings.JOBSLEUTH_HIMALAYAS_STAGING_ENABLED:
        parser.error("Himalayas staging requires explicit opt-in and --apply")

    start = time.monotonic()
    metrics = {"source": SOURCE, "outcome": "success", "withdrawn": 0, "verified_open": 0, "unknown": 0}
    try:
        storage = get_supabase_client()
        with httpx.Client() as client:
            stage(client, storage, int(time.time()), metrics)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        metrics.update(outcome="rate_limited" if status == 429 else "http_error", status=status)
        retry_after = exc.response.headers.get("Retry-After", "")
        if status == 429 and retry_after.isascii() and retry_after.isdecimal() and len(retry_after) <= 9:
            metrics["retry_after_seconds"] = int(retry_after)
    except Exception:
        metrics["outcome"] = "failed"
    metrics["duration_ms"] = round((time.monotonic() - start) * 1000)
    print(json.dumps(metrics, sort_keys=True))
    if metrics["outcome"] != "success":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
