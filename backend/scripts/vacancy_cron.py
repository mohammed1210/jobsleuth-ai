"""Run one bounded vacancy refresh in a dedicated Railway job."""
import argparse
from datetime import datetime, timedelta, timezone
import fcntl
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import re
import signal
import time

import httpx
from postgrest import SyncPostgrestClient

from lib import dfe_ingestion as dfe
from scripts import ingest_himalayas

TARGET = "https://uqvhnqhbushhtkthwrhk.supabase.co"
PUBLIC_JOBS = "https://jobsleuth-ai-production.up.railway.app/jobs"
DFE_FIELDS = ("id,source,source_board,external_id,is_active,last_seen_at,expires_at,"
              "url,salary,salary_min,salary_max,title,company,location,description,role_type")
DFE_COMPARE = set(DFE_FIELDS.split(",")) - {
    "id", "source", "source_board", "external_id", "last_seen_at", "expires_at"
}


def utcnow():
    return datetime.now(timezone.utc)


def stamp(value):
    return datetime.fromisoformat(value) if value else None


def emit(**receipt):
    print(json.dumps(receipt, sort_keys=True), flush=True)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identity(row):
    return row["source"], row["source_board"], row["external_id"]


def snapshot(db, http, label):
    rows = []
    for start in range(0, 5000, 500):
        response = db.table("jobs").select(DFE_FIELDS, count="exact").order("id").range(
            start, start + 499
        ).execute()
        rows.extend(response.data)
        if len(rows) == response.count:
            break
    else:
        raise ValueError("Inventory snapshot incomplete")
    jobs = {identity(row): row for row in rows}
    live = db.table("live_jobs").select("id", count="exact").limit(1).execute().count
    observed = utcnow()
    expired = sum(bool(row["expires_at"]) and stamp(row["expires_at"]) <= observed for row in rows)
    timestamps = [stamp(row["last_seen_at"]) for row in rows if row["last_seen_at"]]
    api_count = None
    try:
        public = http.get(PUBLIC_JOBS, params={"per_page": 1})
        public.raise_for_status()
        api_count = public.json()["total"]
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    emit(step=label, stored=len(rows), eligible=live, expired=expired,
         duplicate_identities=len(rows)-len(jobs), public_api=api_count,
         last_ingestion=max(timestamps).isoformat() if timestamps else None)
    return jobs, len(jobs) == len(rows) and live is not None and live == api_count


def reconcile(before, after, batch):
    shared = before.keys() & after.keys()
    added = after.keys() - before.keys()
    deleted = before.keys() - after.keys()
    refreshed = {key for key in shared
                 if stamp(before[key]["last_seen_at"]) != stamp(after[key]["last_seen_at"])}
    deactivated = sum(before[key]["is_active"] and not after[key]["is_active"] for key in shared)
    changed_outside = sum(before[key] != after[key] for key in shared - batch.keys())
    replaced = sum(before[key]["id"] != after[key]["id"] for key in shared)
    emit(step="delta", inserted=len(added), refreshed=len(refreshed), deleted=len(deleted),
         deactivated=deactivated, changed_outside_batch=changed_outside, replaced_ids=replaced)
    require(not (deleted or deactivated or replaced or changed_outside), "Unexpected inventory change")
    require(added == batch.keys() - before.keys() and refreshed == batch.keys() & before.keys(),
            "Batch identity reconciliation failed")
    for key, row in batch.items():
        require(all(after[key][field] == row[field] for field in DFE_COMPARE)
                and all(stamp(after[key][field]) == stamp(row[field])
                        for field in ("expires_at", "last_seen_at")), "Persisted fields differ")


def refresh_dfe(db, http, save, state):
    require(all(os.environ.get(flag) == "true" for flag in (
        "JOBSLEUTH_INGEST_ENABLED", "JOBSLEUTH_DFE_INGEST_ENABLED",
        "JOBSLEUTH_DFE_OGL_TERMS_ACK", "JOBSLEUTH_DFE_PILOT_ENABLED")), "DfE gates are off")
    before, matched = snapshot(db, http, "before")
    require(matched, "Baseline inventory and public count differ")
    rows, _, _ = dfe.fetch_pilot(http, utcnow())
    rows = [row for row in rows if row["is_active"] and stamp(row["expires_at"]) > utcnow()]
    require(all(not any(mark in (row["salary"] or "") for mark in ("Â£", "\ufffd"))
                for row in rows), "Suspicious salary encoding")
    batch = {identity(row): row for row in rows}
    require(len(batch) == len(rows) and len(rows) <= 100, "Invalid page-one batch")
    if not rows:
        emit(step="no_open_adverts")
        return
    state["paused"] = True
    save(state)
    try:
        receipt = dfe.persist(db, rows)
    finally:
        after, matched = snapshot(db, http, "after")
        reconcile(before, after, batch)
        require(matched, "Final inventory and public count differ")
    require(receipt["upserted"] == len(rows), "Write receipt mismatch")
    state["paused"] = False


def retry_delay(value, now):
    if value and value.isascii() and value.isdecimal() and len(value) <= 9:
        return timedelta(seconds=int(value))
    try:
        return max(timedelta(), parsedate_to_datetime(value) - now)
    except (ValueError, TypeError, OverflowError):
        return None


def refresh_himalayas(db, http, save, state):
    require(os.environ.get("JOBSLEUTH_HIMALAYAS_STAGING_ENABLED") == "true", "Himalayas gate is off")
    metrics = {"withdrawn": 0, "verified_open": 0, "unknown": 0}
    state["paused"] = True
    save(state)
    try:
        ingest_himalayas.stage(http, db, int(time.time()), metrics)
        response = db.table("himalayas_public_listings").select(
            "source_url", count="exact"
        ).limit(1).execute()
        require(response.count is not None, "Private inventory count missing")
        emit(step="himalayas", private_listings=response.count, **metrics)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            now = utcnow()
            delay = retry_delay(exc.response.headers.get("Retry-After"), now)
            if delay is not None:
                state.update(paused=False, retry_not_before=(now + delay).isoformat())
                save(state)
            emit(step="throttled", automatic_resume=delay is not None)
        raise
    state["paused"] = False


PING_PATTERN = re.compile(
    r"https://hc-ping[.]com/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/?"
)


def monitoring_url():
    value = os.environ.get("HEALTHCHECKS_PING_URL", "")
    require(PING_PATTERN.fullmatch(value), "Healthchecks UUID URL missing or invalid")
    return value.rstrip("/")


def ping(url, event):
    suffix = {"start": "/start", "fail": "/fail", "success": ""}[event]
    try:
        with httpx.Client(timeout=5, follow_redirects=False) as client:
            response = client.get(url + suffix)
            response.raise_for_status()
            require(response.text.strip() == "OK", "Healthchecks did not acknowledge ping")
    except httpx.HTTPError:
        # HTTPX errors can include the full secret URL.
        raise ValueError("Healthchecks HTTPS ping failed") from None
    emit(step="healthchecks", event=event, delivered=True)


def journal_directory():
    directory = Path(os.environ["RAILWAY_VOLUME_MOUNT_PATH"])
    require(directory.is_absolute() and directory.is_mount(), "Durable state volume is missing")
    return directory


def sync_json(path, state):
    pending = path.with_suffix(".tmp")
    with pending.open("w") as file:
        json.dump(state, file)
        file.flush()
        os.fsync(file.fileno())
    pending.replace(path)
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def probe(source, mode):
    # A probe has no database client and never calls either provider.
    path = journal_directory() / f"{source}-monitoring-probe.json"
    marker = {"source": source, "probe": "vacancy-journal-v1"}
    if mode == "probe-write":
        sync_json(path, marker)
        ping(monitoring_url(), "success")
    else:
        require(json.loads(path.read_text()) == marker, "Probe journal did not survive restart")
        ping(monitoring_url(), "fail")
    emit(step=mode, source=source, journal_verified=True)


def run(source):
    require(os.environ.get("SUPABASE_URL", "").rstrip("/") == TARGET, "Unexpected database target")
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    require(bool(key), "Missing database binding")
    directory = journal_directory()
    state_file = directory / f"{source}.json"

    def save(state):
        sync_json(state_file, state)

    with (directory / f"{source}.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = json.loads(state_file.read_text()) if state_file.exists() else {}
        require(not state.get("paused"), "Previous write requires reconciliation")
        now = utcnow()
        delayed_until = stamp(state.get("retry_not_before"))
        require(delayed_until is None or delayed_until <= now, "Provider backoff is active")
        # Limit each source to its UTC-day request budget, including manual starts.
        attempts = [value for value in state.get("starts", [])
                    if stamp(value).date() == now.date()]
        require(len(attempts) < (1 if source == "dfe" else 4), "Daily request budget reached")
        state["starts"] = attempts + [now.isoformat()]
        save(state)
        headers = {"apikey": key}
        if not key.startswith("sb_secret_"):
            headers["Authorization"] = "Bearer " + key
        rest = TARGET + "/rest/v1"
        with httpx.Client(base_url=rest, headers=headers, timeout=15) as database, \
             SyncPostgrestClient(rest, http_client=database, retry_enabled=False) as db, \
             httpx.Client(timeout=15, headers={"User-Agent": "JobSleuth-LicensedFeedVerifier/1.0"}) as http:
            worker = refresh_dfe if source == "dfe" else refresh_himalayas
            worker(db, http, save, state)
        state["last_success"] = utcnow().isoformat()
        state.pop("retry_not_before", None)
        save(state)
        emit(step="verified_success", source=source, completed_at=state["last_success"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=("dfe", "himalayas"))
    parser.add_argument("--mode", choices=("run", "probe-write", "probe-fail"), default="run")
    args = parser.parse_args()
    signal.alarm(300)
    try:
        if args.mode != "run":
            probe(args.source, args.mode)
            return
        url = monitoring_url()
        ping(url, "start")
        try:
            run(args.source)
        except Exception:
            try:
                ping(url, "fail")
            except ValueError:
                emit(step="healthchecks", event="fail", delivered=False)
            raise
        ping(url, "success")
    except Exception as exc:
        emit(step="failed", source=args.source, reason=str(exc) if type(exc) is ValueError else type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
