from datetime import datetime, timezone
from decimal import Decimal
import json

import httpx
import pytest

from lib.apprenticeship_preflight import normalize, preview

NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


def advert(**changes):
    return {
        "vacancyReference": "10000042",
        "title": "Synthetic apprentice",
        "employerName": "Example employer",
        "vacancyUrl": "https://www.findapprenticeship.service.gov.uk/apprenticeship/10000042",
        "applicationUrl": "https://example.invalid/apply?ref=original%2Bvalue",
        "closingDate": "2026-12-03T14:00:00+01:00",
        "isNationalVacancy": False,
        "addresses": [{"postcode": "ls1 1aa"}, {"postcode": "BD1 1AA"}, {"postcode": "LS1 1AA"}],
        "wage": {"wageType": "Custom", "wageAmount": 321.50, "wageUnit": "Weekly"},
        "employerContactEmail": "private@example.invalid",
        **changes,
    }


def test_normalizes_multi_location_exact_apply_url_and_explicit_pay():
    raw = advert()
    result = normalize(raw)
    assert result.reference == raw["vacancyReference"]
    assert result.publisher_url == raw["vacancyUrl"]
    assert result.application_url == raw["applicationUrl"]
    assert result.postcodes == ("LS1 1AA", "BD1 1AA")
    assert result.closes_at == datetime(2026, 12, 3, 13, tzinfo=timezone.utc)
    assert result.wage_gbp == Decimal("321.50")
    assert result.wage_period == "weekly"


@pytest.mark.parametrize("wage", [
    {"wageType": "ApprenticeshipMinimum", "wageUnit": "Annually", "wageAmount": 5320},
    {"wageType": "Custom", "wageUnit": "Unspecified", "wageAmount": 5320},
    {"wageType": "Custom", "wageUnit": "Monthly", "wageAmount": True},
])
def test_no_salary_inferred_from_opaque_or_invalid_publisher_fields(wage):
    result = normalize(advert(wage=wage))
    assert result.wage_gbp is None
    assert result.wage_period is None


@pytest.mark.parametrize("change", [
    {"vacancyReference": " "},
    {"vacancyUrl": "https://example.invalid/apprenticeship/1"},
    {"applicationUrl": "javascript:alert(1)"},
    {"closingDate": "2026-12-03T14:00:00"},
])
def test_rejects_missing_identity_unsafe_link_or_ambiguous_expiry(change):
    with pytest.raises(ValueError):
        normalize(advert(**change))


def test_versioned_one_page_preview_preserves_privacy_and_scope():
    def respond(request):
        assert request.method == "GET"
        assert request.url.host == "api.apprenticeships.education.gov.uk"
        assert request.url.path == "/vacancies/vacancy"
        assert dict(request.url.params) == {"PageNumber": "1", "PageSize": "20"}
        assert request.headers["X-Version"] == "2"
        assert request.headers["Ocp-Apim-Subscription-Key"] == "fixture-key"
        return httpx.Response(200, json={"vacancies": [
            advert(isNationalVacancy=True, addresses=None, applicationUrl=None),
            advert(vacancyReference="10000043", closingDate=NOW.isoformat()),
        ], "total": 1000})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        report = preview(client, "fixture-key", NOW)
    assert report == {
        "source": "dfe_apprenticeships", "scope": "one_page_only", "records": 2,
        "unexpired": 1, "expired": 1, "nationwide": 1, "with_application_link": 0,
        "with_explicit_wage": 1, "missing_job_expiry": False,
    }
    assert "example.invalid" not in json.dumps(report)
    assert "fixture-key" not in json.dumps(report)


def test_redirect_does_not_forward_key_and_throttle_is_not_empty_inventory():
    for status in (302, 429):
        requests = []

        def respond(request):
            requests.append(request.url.host)
            return httpx.Response(status, headers={"Location": "https://example.invalid"})

        with httpx.Client(transport=httpx.MockTransport(respond), follow_redirects=True) as client:
            with pytest.raises(httpx.HTTPStatusError):
                preview(client, "fixture-key", NOW)
        assert requests == ["api.apprenticeships.education.gov.uk"]


def test_blank_key_stops_before_contact():
    def unexpected(request):
        raise AssertionError("No key was approved")

    with httpx.Client(transport=httpx.MockTransport(unexpected)) as client:
        with pytest.raises(ValueError, match="approved Display Advert API key"):
            preview(client, "", NOW)
