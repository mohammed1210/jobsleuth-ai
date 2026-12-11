from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient

from lib.settings import settings
from main import app
from routes import jobs
from scripts import ingest_himalayas

SOURCE_URL = "https://himalayas.app/companies/example/jobs/example"
APPLY_URL = "https://example.invalid/apply?ref=exact%2Bsource"
ROW = {
    "title": "Synthetic role", "company": "Example", "source_url": SOURCE_URL,
    "application_url": APPLY_URL, "countries": ["United Kingdom"], "timezone_offsets": [0, 1],
    "salary": {"minimum": "12000", "maximum": "17500", "currency": "GBP", "period": "annual"},
    "expires_at": "2030-01-02T00:00:00Z",
}


def test_anonymous_source_route_is_disabled_before_storage(monkeypatch):
    storage = Mock()
    monkeypatch.setattr(jobs, "get_supabase_client", storage)
    assert TestClient(app).get("/jobs/himalayas").status_code == 404
    storage.assert_not_called()


def test_source_route_returns_only_curated_data_with_exact_application_link(monkeypatch):
    monkeypatch.setattr(settings, "HIMALAYAS_PUBLIC_LISTINGS_ENABLED", True)
    storage = Mock()
    query = storage.table.return_value.select.return_value
    query.order.return_value = query
    query.limit.return_value.execute.return_value.data = [{**ROW, "verified_open_at": "private"}]
    monkeypatch.setattr(jobs, "get_supabase_client", lambda: storage)
    result = TestClient(app).get("/jobs/himalayas")
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == [{**ROW, "source": "Himalayas"}]
    storage.table.assert_called_once_with("himalayas_public_listings")
    query.limit.assert_called_once_with(50)


def test_ingest_does_not_contact_storage_without_explicit_opt_in(monkeypatch):
    import pytest

    monkeypatch.setattr("sys.argv", ["ingest_himalayas", "--apply"])
    get_storage = Mock()
    monkeypatch.setattr(ingest_himalayas, "get_supabase_client", get_storage)
    with pytest.raises(SystemExit) as exc:
        ingest_himalayas.main()
    assert exc.value.code == 2
    get_storage.assert_not_called()


def test_ingest_records_detail_status_without_inferring_withdrawal(monkeypatch):
    version = "2030-01-01T00:00:00Z"
    expiry = "2030-01-02T00:00:00Z"
    application_url = "https://example.invalid/apply?ref=exact%2Bsource"
    storage = Mock()
    query = storage.table.return_value.select.return_value
    query.order.return_value = query
    query.limit.return_value.execute.return_value.data = [
        {"source_url": SOURCE_URL + str(i), "publisher_updated_at": version,
         "application_url": application_url, "expires_at": expiry}
        for i in range(4)
    ]
    storage.rpc.return_value.execute.return_value.data = 1
    monkeypatch.setattr(ingest_himalayas, "sample_gb", lambda *_: SimpleNamespace(
        vacancies=(), records=0, duplicates=0, expired=0, outside_uk=0,
    ))
    monkeypatch.setattr(ingest_himalayas.time, "sleep", lambda _: None)
    check_job = Mock(side_effect=["open", "not_found", "closed", "unverified"])
    monkeypatch.setattr(ingest_himalayas, "check_job", check_job)
    metrics = {"withdrawn": 0, "verified_open": 0, "unknown": 0}
    storage.rpc.return_value.execute.side_effect = [SimpleNamespace(data=0), SimpleNamespace(data=True)]
    ingest_himalayas.stage(Mock(), storage, 1, metrics)
    assert metrics == {"sampled": 0, "duplicates": 0, "expired": 0, "outside_uk": 0,
                       "staged": 0, "withdrawn": 1, "verified_open": 1, "unknown": 2}
    assert check_job.call_args.kwargs == {
        "expected_version": 1893456000,
        "expected_application_url": application_url,
        "expected_expiry": 1893542400,
    }
    storage.rpc.assert_any_call("himalayas_stage_withdrawal", {
        "p_url": SOURCE_URL + "2", "p_version": version,
    })
    writes = storage.table.return_value.update.call_args_list
    assert writes[0].args[0]["verified_open_at"]
    assert writes[1].args[0]["verified_open_at"] is None
    assert writes[2].args[0]["verified_open_at"] is None
