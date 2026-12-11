"""Read-only contract for an approved Find an apprenticeship Display Advert v2 key."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

import httpx

from lib.vacancy_feed_http import get_feed_json, validate_https_url

URL = "https://api.apprenticeships.education.gov.uk/vacancies/vacancy"
SOURCE_HOSTS = {"www.findapprenticeship.service.gov.uk", "findapprenticeship.service.gov.uk"}
PAGE_SIZE = 20
WAGE_PERIODS = {"Weekly": "weekly", "Monthly": "monthly", "Annually": "annual"}


@dataclass(frozen=True)
class Apprenticeship:
    reference: str
    title: str
    employer: str
    publisher_url: str
    application_url: str | None
    nationwide: bool
    postcodes: tuple[str, ...]
    closes_at: datetime
    wage_gbp: Decimal | None
    wage_period: str | None


def normalize(row: object) -> Apprenticeship:
    if not isinstance(row, dict):
        raise ValueError("Malformed apprenticeship advert")
    reference = row.get("vacancyReference")
    if not isinstance(reference, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,60}", reference):
        raise ValueError("Missing or malformed apprenticeship reference")
    title = row.get("title")
    employer = row.get("employerName")
    if not all(isinstance(value, str) and 0 < len(value.strip()) <= 300 for value in (title, employer)):
        raise ValueError("Incomplete apprenticeship identity")
    publisher_url = row.get("vacancyUrl")
    publisher = validate_https_url(publisher_url)
    if publisher.hostname not in SOURCE_HOSTS or not publisher.path.startswith("/apprenticeship/"):
        raise ValueError("Unexpected apprenticeship publisher link")
    application_url = row.get("applicationUrl")
    if application_url is not None:
        validate_https_url(application_url)
    raw_closing = row.get("closingDate")
    if not isinstance(raw_closing, str):
        raise ValueError("Missing apprenticeship closing date")
    closes_at = datetime.fromisoformat(raw_closing)
    if closes_at.utcoffset() is None:
        raise ValueError("Apprenticeship closing date requires a timezone")

    nationwide = row.get("isNationalVacancy")
    addresses = row.get("addresses")
    if type(nationwide) is not bool or (addresses is not None and not isinstance(addresses, list)):
        raise ValueError("Malformed apprenticeship locations")
    postcodes = tuple(dict.fromkeys(
        place["postcode"].strip().upper()
        for place in addresses or []
        if isinstance(place, dict) and isinstance(place.get("postcode"), str) and place["postcode"].strip()
    ))
    wage, period = None, None
    advertised_wage = row.get("wage")
    if isinstance(advertised_wage, dict) and advertised_wage.get("wageType") == "Custom":
        unit = advertised_wage.get("wageUnit")
        raw_amount = advertised_wage.get("wageAmount")
        if isinstance(unit, str) and unit in WAGE_PERIODS and type(raw_amount) in (int, float):
            amount = Decimal(str(raw_amount))
            if amount.is_finite() and amount > 0:
                wage, period = amount, WAGE_PERIODS[unit]
    return Apprenticeship(reference, title.strip(), employer.strip(), publisher_url,
                          application_url, nationwide, postcodes,
                          closes_at.astimezone(timezone.utc), wage, period)


def preview(client: httpx.Client, api_key: str, now: datetime) -> dict:
    """Bounded provider check for operators; no raw records, content or writes."""
    if not api_key or not api_key.strip():
        raise ValueError("An approved Display Advert API key is required")
    if now.utcoffset() is None:
        raise ValueError("Apprenticeship preview requires a timezone-aware clock")
    response = get_feed_json(
        client, URL, max_bytes=1_500_000, params={"PageNumber": 1, "PageSize": PAGE_SIZE},
        headers={"X-Version": "2", "Ocp-Apim-Subscription-Key": api_key},
    )
    if not isinstance(response, dict) or not isinstance(response.get("vacancies"), list):
        raise ValueError("Unexpected apprenticeship response")
    items = response["vacancies"]
    if len(items) > PAGE_SIZE:
        raise ValueError("Apprenticeship response exceeds page size")
    jobs = [normalize(item) for item in items]
    if len({job.reference for job in jobs}) != len(jobs):
        raise ValueError("Duplicate apprenticeship reference in page")
    active = [job for job in jobs if job.closes_at > now]
    return {
        "source": "dfe_apprenticeships", "scope": "one_page_only", "records": len(jobs),
        "unexpired": len(active), "expired": len(jobs) - len(active),
        "nationwide": sum(job.nationwide for job in active),
        "with_application_link": sum(job.application_url is not None for job in active),
        "with_explicit_wage": sum(job.wage_gbp is not None for job in active),
        "missing_job_expiry": False,
    }
