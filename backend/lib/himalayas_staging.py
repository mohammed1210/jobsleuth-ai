"""Prepare a private staging batch. No scheduler, public export or database client."""
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal

from lib.himalayas_ingestion import Sample


def prepare_batch(sample: Sample, *, enabled: bool = False) -> list[dict]:
    if not enabled:
        raise ValueError("Himalayas staging is disabled")

    def iso(seconds: int) -> str:
        return datetime.fromtimestamp(seconds, timezone.utc).isoformat()

    records = []
    for job in sample.vacancies:
        if not job.eligible_in_uk:
            raise ValueError("Himalayas staging requires GB eligibility")
        salary = {
            field: str(value) if isinstance(value, Decimal) else value
            for field, value in asdict(job.salary).items()
        } if job.salary else None
        records.append({
            "source_url": job.source_url, "application_url": job.application_url,
            "title": job.title, "company": job.company, "countries": job.eligible_countries,
            "timezone_offsets": job.timezone_offsets, "salary": salary,
            "publisher_updated_at": iso(job.updated_at), "expires_at": iso(job.expires_at),
        })
    return records
