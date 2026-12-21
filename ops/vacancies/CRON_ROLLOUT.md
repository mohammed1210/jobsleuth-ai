# Vacancy worker rollout

Two finite production-only Railway workers in the existing JobSleuth project can run the same reviewed revision. Keep the production API and the separate staging service on their existing configuration. Pin the worker revision. Set the worker build command from backend/ to `python -m pip install -r requirements-vacancy-cron.txt` so unattended writes use the tested PostgREST client with retries disabled.

| Worker | Start command from backend | Railway schedule UTC |
|---|---|---|
| DfE | `python -m scripts.vacancy_cron dfe` | `15 6 * * *` |
| Himalayas | `python -m scripts.vacancy_cron himalayas` | `15 1,7,13,19 * * *` |

Use one replica, 1 vCPU and 0.5 GB RAM maximum, restart policy Never, and a small durable volume for each worker's run journal and lock. No public domain or health check. The launcher exits or times out at five minutes. Set production-only Railway references `SUPABASE_URL=${{jobsleuth-ai.SUPABASE_URL}}` and `SUPABASE_SERVICE_ROLE_KEY=${{jobsleuth-ai.SUPABASE_SERVICE_ROLE_KEY}}`. Confirm resolution without exposing the values. Put the DfE acknowledgement and pilot gates only on the DfE worker, and put the staging gate only on the Himalayas worker.

Before activating either schedule, confirm an existing delivery destination for failed-job and missing-success alerts. Run a synthetic failure and verify alert delivery. A nonzero exit or JSON log alone does not meet the alert gate. Configure a 30-hour DfE and 12-hour Himalayas missing-success alert. Test that Railway volumes survive an actual job restart and that a held lock or durable pause blocks a second invocation.

Apply the already-reviewed Himalayas staging SQL to the dedicated production database only after preflight. Check schema shape and privileges after applying. Run the seed through the final worker's own attempt journal so it counts toward the UTC-day cap. Verify the provider fields and private listing count before enabling the recurring schedule. Record the current healthy Railway and Vercel rollback targets before public display. The first seed may expose at most 20 verified listings. The reviewed endpoint caps accumulated listings at 50.

Disable the affected worker schedule on a failed reconciliation, unresolved write or unexpected cost. A durable pause requires investigation before the next write. For a public display problem, disable the Railway backend flag first, then remove the Vercel frontend flag, using the recorded rollback targets if necessary. Keep DfE full-feed writes blocked.

## Healthchecks.io

Use two Hobbyist checks with Email enabled. Set the check schedules to the table above in UTC and give each a 15-minute grace period. Use new per-check UUID URLs. Set the matching `HEALTHCHECKS_PING_URL` directly as a sealed variable on each worker. Keep the secret out of scripts, logs and issue comments.

During qualification leave Railway cron schedules unset and use the intended workers and volumes. Deploy first using `--mode probe-write`, then replace the worker process on the same volume using `--mode probe-fail`. The first operation stores a synthetic marker and sends a bodyless HTTPS success signal. The second loads the marker and sends a bodyless failure signal. Confirm the Healthchecks event log and actual receipt of the Down email for each worker.

Then briefly change both Healthchecks check schedules to every two minutes, with one minute of grace. Seed a success through each worker's `probe-write`, and leave both Railway schedules off. Verify the overdue email and check event after the missed window. Restore the real UTC check times and grace period, and pause their checks until activation. Probe modes never access the vacancy providers or Supabase.

The live worker signals start before opening its database connection, sends failure for exceptions, and sends success only after the durable journal records a reconciled refresh. An abrupt process exit or a worker that never runs is detected by Healthchecks using grace and schedule. A missing binding or unacknowledged start blocks writes. The two checks require owner secret binding and hosted acceptance before enabling the schedules.
