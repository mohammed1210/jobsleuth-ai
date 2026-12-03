"""Read-only adapter for the licensed Himalayas remote vacancies feed."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from time import sleep
from typing import Literal
from urllib.parse import SplitResult, urlsplit

import httpx

from lib.vacancy_feed_http import get_feed_json

SOURCE = "himalayas"
SOURCE_NAME = "Himalayas"
SOURCE_URL = "https://himalayas.app"
SEARCH_URL = f"{SOURCE_URL}/jobs/api/search"
MAX_BYTES = 1_500_000
MAX_PAGES = 5
PAGE_INTERVAL = 2
SALARY_PERIODS = {"hourly", "weekly", "fortnightly", "monthly", "annual"}
JOB_PATH = re.compile(r"/companies/[a-zA-Z0-9_-]{1,200}/jobs/[a-zA-Z0-9_-]{1,300}")


@dataclass(frozen=True)
class Salary:
    minimum: Decimal | None
    maximum: Decimal | None
    currency: str
    period: str


@dataclass(frozen=True)
class Vacancy:
    source: str
    source_name: str
    external_id: str
    title: str
    company: str
    source_url: str
    application_url: str
    eligible_countries: tuple[str, ...]
    timezone_offsets: tuple[float, ...]
    updated_at: int
    expires_at: int
    salary: Salary | None

    @property
    def eligible_in_uk(self) -> bool:
        return not self.eligible_countries or "United Kingdom" in self.eligible_countries

    @property
    def location(self) -> str:
        return "Remote · " + (", ".join(self.eligible_countries) or "Worldwide")


@dataclass(frozen=True)
class Sample:
    vacancies: tuple[Vacancy, ...]
    pages: int
    records: int
    duplicates: int
    expired: int
    outside_uk: int
    stop_reason: Literal["empty_page", "page_limit"]


def _required_text(row: dict, field: str, maximum: int) -> str:
    value = row.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"Invalid Himalayas {field}")
    return value.strip()


def _https_url(value: object) -> SplitResult:
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ValueError("Invalid Himalayas URL")
    if any(char.isspace() or ord(char) < 33 or ord(char) == 127 or char == "\\" for char in value):
        raise ValueError("Invalid Himalayas URL")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or any(char in parsed.netloc for char in "@%")
        or parsed.port not in (None, 443)
    ):
        raise ValueError("Invalid Himalayas URL")
    return parsed


def _job_path(guid: object) -> str:
    parsed = _https_url(guid)
    if parsed.netloc != "himalayas.app" or parsed.query or parsed.fragment or not JOB_PATH.fullmatch(parsed.path):
        raise ValueError("Invalid Himalayas job identifier")
    return parsed.path


def _timestamp(row: dict, field: str) -> int:
    value = row.get(field)
    # Limit to Unix seconds compatible with a four-digit calendar year.
    if type(value) is not int or not 0 < value <= 253402300799:
        raise ValueError(f"Invalid Himalayas {field}")
    return value


def _amount(value: object) -> Decimal | None:
    if type(value) not in (int, float):
        return None
    amount = Decimal(str(value))
    return amount if amount.is_finite() and amount > 0 else None


def _salary(row: dict) -> Salary | None:
    currency = row.get("currency")
    period = row.get("salaryPeriod")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        return None
    if not isinstance(period, str) or period not in SALARY_PERIODS:
        return None
    minimum = _amount(row.get("minSalary"))
    maximum = _amount(row.get("maxSalary"))
    if minimum is None and maximum is None:
        return None
    if minimum is not None and maximum is not None and minimum > maximum:
        return None
    return Salary(minimum, maximum, currency, period)


def normalize(row: object) -> Vacancy:
    if not isinstance(row, dict):
        raise ValueError("Invalid Himalayas vacancy")
    guid = row.get("guid")
    _job_path(guid)
    application_url = row.get("applicationLink")
    _https_url(application_url)
    countries = row.get("locationRestrictions")
    if not isinstance(countries, list) or any(
        not isinstance(country, str) or not country.strip() or len(country) > 100 for country in countries
    ):
        raise ValueError("Invalid Himalayas country restrictions")
    offsets = row.get("timezoneRestrictions")
    if not isinstance(offsets, list) or any(
        type(offset) not in (int, float) or not -12 <= offset <= 14 or not isfinite(offset)
        for offset in offsets
    ):
        raise ValueError("Invalid Himalayas timezone restrictions")
    return Vacancy(
        source=SOURCE,
        source_name=SOURCE_NAME,
        external_id=guid,
        title=_required_text(row, "title", 300),
        company=_required_text(row, "companyName", 200),
        source_url=guid,
        application_url=application_url,
        eligible_countries=tuple(dict.fromkeys(country.strip() for country in countries)),
        timezone_offsets=tuple(dict.fromkeys(offsets)),
        updated_at=_timestamp(row, "pubDate"),
        expires_at=_timestamp(row, "expiryDate"),
        salary=_salary(row),
    )


def sample_gb(client: httpx.Client, now: int, *, max_pages: int = 1) -> Sample:
    """Sample shifting results. Even an empty page cannot certify a snapshot."""
    if type(max_pages) is not int or not 1 <= max_pages <= MAX_PAGES:
        raise ValueError(f"Page limit must be between 1 and {MAX_PAGES}")
    by_id: dict[str, Vacancy] = {}
    records = duplicates = 0
    stop_reason: Literal["empty_page", "page_limit"] = "page_limit"
    for page in range(1, max_pages + 1):
        if page > 1:
            sleep(PAGE_INTERVAL)
        payload = get_feed_json(
            client, SEARCH_URL, params={"country": "GB", "page": page}, max_bytes=MAX_BYTES,
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise ValueError("Unexpected Himalayas response")
        jobs = payload["jobs"]
        if len(jobs) > 20:
            raise ValueError("Himalayas page exceeds documented limit")
        if not jobs:
            stop_reason = "empty_page"
            break
        records += len(jobs)
        for raw in jobs:
            job = normalize(raw)
            previous = by_id.get(job.external_id)
            if previous is not None:
                duplicates += 1
                if job.updated_at == previous.updated_at and job != previous:
                    raise ValueError("Conflicting Himalayas records with the same update time")
                if job.updated_at <= previous.updated_at:
                    continue
            by_id[job.external_id] = job
    eligible = [job for job in by_id.values() if job.eligible_in_uk]
    vacancies = tuple(job for job in eligible if job.expires_at > now)
    return Sample(vacancies, page, records, duplicates, len(eligible) - len(vacancies),
                  len(by_id) - len(eligible), stop_reason)


def check_job(
    client: httpx.Client, guid: str, now: int,
) -> Literal["open", "closed", "not_found"]:
    """Check a known provider identity without following its application URL."""
    url = f"{SOURCE_URL}/jobs/api{_job_path(guid)}"
    try:
        payload = get_feed_json(client, url, max_bytes=MAX_BYTES)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 410:
            return "closed"
        if exc.response.status_code == 404:
            return "not_found"
        raise
    job = normalize(payload.get("job") if isinstance(payload, dict) else None)
    if job.external_id != guid:
        raise ValueError("Himalayas detail identity mismatch")
    return "open" if job.expires_at > now else "closed"
