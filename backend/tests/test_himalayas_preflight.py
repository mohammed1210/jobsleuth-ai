import io
import json
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from unittest.mock import patch

import httpx

from lib.himalayas_ingestion import check_job, normalize, sample_gb
from scripts.probe_himalayas import main, probe


def guid(slug="synthetic-role"):
    return f"https://himalayas.app/companies/example-employer/jobs/{slug}"


def job(**changes):
    return {
        "guid": guid(),
        "title": "Synthetic developer",
        "companyName": "Example employer",
        "applicationLink": "https://example.com/apply?ref=original%2Bexact&x=1#form",
        "locationRestrictions": ["United Kingdom"],
        "timezoneRestrictions": [0, 1, 5.5],
        "pubDate": 90,
        "expiryDate": 200,
        "salaryPeriod": "hourly",
        "currency": "GBP",
        "minSalary": 19.5,
        "maxSalary": 24,
        **changes,
    }


def client_for(handler, **kwargs):
    return httpx.Client(transport=httpx.MockTransport(handler), **kwargs)


class HimalayasPreflightTests(unittest.TestCase):
    def test_summary_suppresses_content_and_filters_expired_or_outside_uk(self):
        payload = {"jobs": [
            job(),
            job(guid=guid("closed"), expiryDate=100),
            job(guid=guid("outside-uk"), locationRestrictions=["Canada"]),
            job(guid=guid("worldwide"), locationRestrictions=[]),
        ]}
        with client_for(lambda request: httpx.Response(200, json=payload)) as client:
            summary = probe(client, 100)
        self.assertEqual(summary["records"], 4)
        self.assertEqual(summary["unexpired_on_page"], 2)
        self.assertEqual(summary["expired_on_page"], 1)
        self.assertEqual(summary["outside_uk"], 1)
        self.assertFalse(summary["applied"])
        self.assertFalse(summary["missing_job_expiry"])
        output = json.dumps(summary)
        for value in ("Synthetic developer", "Example employer", "example.com", "synthetic-role"):
            self.assertNotIn(value, output)

    def test_normalization_preserves_source_credit_link_and_salary_period(self):
        vacancy = normalize(job(locationRestrictions=["United Kingdom", "Ireland", "Ireland"]))
        self.assertEqual(vacancy.source, "himalayas")
        self.assertEqual(vacancy.source_name, "Himalayas")
        self.assertEqual(vacancy.source_url, guid())
        self.assertEqual(vacancy.application_url, job()["applicationLink"])
        self.assertEqual(vacancy.location, "Remote · United Kingdom, Ireland")
        self.assertEqual(vacancy.timezone_offsets, (0, 1, 5.5))
        self.assertEqual(vacancy.salary.minimum, Decimal("19.5"))
        self.assertEqual(vacancy.salary.maximum, Decimal("24"))
        self.assertEqual(vacancy.salary.period, "hourly")
        self.assertEqual(vacancy.salary.currency, "GBP")
        self.assertEqual(normalize(job(locationRestrictions=[])).location, "Remote · Worldwide")

    def test_salary_never_infers_currency_period_or_bounds(self):
        euros = normalize(job(currency="EUR", minSalary=None, salaryPeriod="monthly")).salary
        self.assertEqual((euros.minimum, euros.maximum, euros.currency, euros.period),
                         (None, Decimal("24"), "EUR", "monthly"))
        for changes in ({"minSalary": 30}, {"salaryPeriod": None}, {"salaryPeriod": []},
                        {"minSalary": True, "maxSalary": float("inf")}, {"currency": "£"}):
            with self.subTest(changes=changes):
                self.assertIsNone(normalize(job(**changes)).salary)

    def test_bad_records_fail_closed(self):
        for changes in (
            {"expiryDate": True}, {"expiryDate": 1_790_000_000_000}, {"pubDate": None},
            {"applicationLink": "javascript:alert(1)"},
            {"applicationLink": "https://user:pass@example.com/apply"},
            {"applicationLink": "https://example.com:444/apply"},
            {"applicationLink": "https://example.com/a b"},
            {"guid": ""}, {"guid": "https://example.com/companies/example/jobs/role"},
            {"guid": guid() + "?ignored=1"}, {"locationRestrictions": None},
            {"timezoneRestrictions": [True]}, {"timezoneRestrictions": [1000]},
            {"companyName": " "},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                normalize(job(**changes))

    def test_paging_keeps_newest_duplicate_and_stops_only_on_empty_or_budget(self):
        pages = [
            [job()],
            [job(pubDate=100, expiryDate=100), job(guid=guid("other"))],
            [],
        ]
        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(200, json={"jobs": pages[int(request.url.params["page"]) - 1],
                                             "totalCount": 1})

        with client_for(respond) as client, patch("lib.himalayas_ingestion.sleep") as wait:
            sample = sample_gb(client, 100, max_pages=5)
            self.assertEqual(wait.call_count, 2)
            self.assertTrue(all(call.args == (2,) for call in wait.call_args_list))
        self.assertEqual([r.url.params["page"] for r in requests], ["1", "2", "3"])
        self.assertEqual((sample.pages, sample.records, sample.duplicates, sample.expired), (3, 3, 1, 1))
        self.assertEqual([record.external_id for record in sample.vacancies], [guid("other")])
        self.assertEqual(sample.stop_reason, "empty_page")

    def test_single_page_default_is_never_a_complete_snapshot(self):
        def respond(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.host, "himalayas.app")
            self.assertEqual(request.url.path, "/jobs/api/search")
            self.assertEqual(dict(request.url.params), {"country": "GB", "page": "1"})
            return httpx.Response(200, json={"jobs": [job()]})

        with client_for(respond) as client:
            self.assertEqual(probe(client, 100)["stop_reason"], "page_limit")
            with self.assertRaises(ValueError):
                sample_gb(client, 100, max_pages=6)
        with client_for(lambda request: httpx.Response(200, json={"jobs": []})) as client:
            result = probe(client, 100)
        self.assertEqual(result["records"], 0)
        self.assertEqual(result["scope"], "one_page_only")
        self.assertFalse(result["missing_job_expiry"])

    def test_equal_version_conflicts_and_oversized_pages_fail(self):
        for jobs in ([job(), job(expiryDate=500)], [job()] * 21):
            with self.subTest(size=len(jobs)), client_for(
                lambda request: httpx.Response(200, json={"jobs": jobs})
            ) as client, self.assertRaises(ValueError):
                probe(client, 100)

    def test_redirect_rate_limit_and_oversize_abort(self):
        for response, error in (
            (httpx.Response(302, headers={"Location": "https://example.com"}), httpx.HTTPStatusError),
            (httpx.Response(429), httpx.HTTPStatusError),
            (httpx.Response(200, content=b"x" * 1_500_001), ValueError),
        ):
            with self.subTest(status=response.status_code), client_for(
                lambda request: response, follow_redirects=True
            ) as client, self.assertRaises(error):
                probe(client, 100)

    def test_rate_limit_stops_without_retry_and_reports_only_safe_metadata(self):
        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(429, headers={"Retry-After": "73"}, text="Do not print this")

        output = io.StringIO()
        client = client_for(respond)
        with patch("scripts.probe_himalayas.httpx.Client", return_value=client), \
             patch("sys.argv", ["probe_himalayas", "--pages", "5"]), redirect_stdout(output), \
             self.assertRaises(SystemExit) as result:
            main()
        self.assertEqual(result.exception.code, 1)
        self.assertEqual(len(requests), 1)
        self.assertEqual(json.loads(output.getvalue()), {
            "source": "himalayas", "outcome": "rate_limited", "status": 429, "retry_after_seconds": 73,
        })

    def test_detail_uses_fixed_host_and_distinguishes_closed_from_unknown(self):
        cases = [(200, job(), "open"), (200, job(expiryDate=100), "closed"),
                 (410, None, "closed"), (404, None, "not_found")]
        for status, payload, expected in cases:
            def respond(request):
                self.assertEqual(str(request.url),
                                 "https://himalayas.app/jobs/api/companies/example-employer/jobs/synthetic-role")
                return httpx.Response(status, json={"job": payload})

            with self.subTest(status=status, expected=expected), client_for(respond) as client:
                self.assertEqual(check_job(client, guid(), 100), expected)

    def test_detail_must_match_staged_version_and_still_allow_gb(self):
        for payload, version in [(job(), 999), (job(locationRestrictions=["Canada"]), None)]:
            with client_for(lambda request: httpx.Response(200, json={"job": payload})) as client:
                self.assertEqual(check_job(client, guid(), 100, expected_version=version), "unverified")

    def test_detail_must_match_staged_application_url_and_expiry_even_at_same_version(self):
        staged = job()
        for detail, expected in (
            (staged, "open"),
            (job(applicationLink="https://example.com/apply?ref=corrected"), "unverified"),
            (job(expiryDate=250), "unverified"),
        ):
            with self.subTest(expected=expected, detail=detail), client_for(
                lambda request: httpx.Response(200, json={"job": detail})
            ) as client:
                self.assertEqual(check_job(
                    client, guid(), 100, expected_version=staged["pubDate"],
                    expected_application_url=staged["applicationLink"],
                    expected_expiry=staged["expiryDate"],
                ), expected)

    def test_detail_rejects_mismatched_identity_and_propagates_temporary_error(self):
        with client_for(lambda request: httpx.Response(
            200, json={"job": job(guid=guid("another"))}
        )) as client, self.assertRaisesRegex(ValueError, "identity mismatch"):
            check_job(client, guid(), 100)
        with client_for(lambda request: httpx.Response(503)) as client, self.assertRaises(httpx.HTTPStatusError):
            check_job(client, guid(), 100)


def test_staging_requires_activation_and_preserves_exact_payload():
    from dataclasses import replace

    import pytest

    from lib.himalayas_ingestion import Sample
    from lib.himalayas_staging import prepare_batch

    vacancy = normalize(job(minSalary=12.55, locationRestrictions=["United Kingdom"]))
    sample = Sample((vacancy,), 1, 1, 0, 0, 0, "page_limit")
    with pytest.raises(ValueError, match="disabled"):
        prepare_batch(sample)
    result, = prepare_batch(sample, enabled=True)
    assert result["source_url"] == vacancy.source_url
    assert result["application_url"] == vacancy.application_url
    assert result["salary"]["minimum"] == "12.55"
    assert result["countries"] == ("United Kingdom",)
    foreign = replace(vacancy, eligible_countries=("Canada",))
    with pytest.raises(ValueError, match="GB eligibility"):
        prepare_batch(replace(sample, vacancies=(foreign,)), enabled=True)
