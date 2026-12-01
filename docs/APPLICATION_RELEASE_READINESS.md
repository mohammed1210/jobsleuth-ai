# Application Engine release readiness

## Decision

GPT‑6.1 Terra remains the provisional staging writer. The Phase 6 live journey confirmed Terra access for extraction and semantic matching. A runner binding defect suppressed all three expected writer calls. The offline replay of captured outputs verifies the fix, restored compound criteria, and the mandatory teaching qualification gate. The live writing, final coverage and word-cap gates for the complete journey remain open.

Hold the five-user pilot until a fresh live run is explicitly approved and passes, the independent writing review is complete, the final patch is reviewed, and the hosted checks pass on a verified isolated staging pair. The first live writer comparison and its 18/18 offline audit replay still stand. [Engineering scorecard](ENGINEERING_LOG.md#2026-12-01--assignment-001-phase-6) · [Isolated staging plan and smoke](APPLICATION_STAGING_PLAN.md)

## Isolated staging configuration

Configure these overrides in staging only, after the release owner supplies an isolated instance and approves provider use. Leave `OPENAI_API_KEY` unset for non-chargeable checks. Bind a scoped staging project credential through protected backend configuration for the approved run. The evaluation runner reads its separate `JOBSLEUTH_EVAL_OPENAI_API_KEY`.

```dotenv
OPENAI_APPLICATION_MODEL=gpt-6.1-terra
OPENAI_VACANCY_MODEL=gpt-6.1-terra
BILLING_CHECKOUT_ENABLED=false
ENABLE_DEBUG_ROUTES=false
SCRAPE_PROVIDER=off
FEATURE_SCRAPE_INTERNAL=false
```

- Set staging-only backend and frontend URLs, an exact staging `ALLOWED_ORIGINS`, and an isolated Supabase project's URL and publishable key. If a server service role is used, provision a staging-only key in the backend secret store. Seed two synthetic owners and use synthetic Evidence Bank cards and adverts. Leave payments, email and ingestion credentials unset for this pilot.
- The extraction and matching adapters use Chat Completions with JSON object and strict JSON schema output respectively. Both send `max_completion_tokens` and omit sampling overrides. The writer uses Responses with strict output and low reasoning. Production adapter ceilings are 2,200, 4,800 and 5,000 output tokens respectively. Extraction and matching time out after 30 seconds and drafting after 45 seconds, with SDK retries disabled. Evaluation uses lower caps and a separate envelope. Verify exact runtime model IDs against the dedicated project's access before pilot traffic. [Journey and budget](LIVE_APPLICATION_EVALUATION.md)
- OpenAI lists 11 December 2026 for the current writer default `gpt-5-mini` and 14 January 2027 for the legacy GPT‑4o mini snapshot used by the vacancy default. Use explicit staging overrides now. Treat GPT‑6 Luna as the next cost-first extraction/matching candidate. Evidence import, candidate-profile CV extraction, resume tools and AI scoring also use `gpt-4o-mini` directly. Keep those optional provider paths outside this paste-vacancy pilot until separately migrated or verified. [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations) · [Luna model](https://developers.openai.com/api/docs/models/gpt-6-luna)
- Keep provider timeouts, API errors and fallback reasons visible in aggregate metrics. Exercise a provider timeout, a rejected model output and a missing key with synthetic inputs. Confirm that an available deterministic result is labelled as an excerpt and that a failed regeneration preserves the accepted text and audit.

## Before approval

- Record the exact PR commit, reviewer disposition, both green CI runs and the isolated Postgres RLS result. Require all security-critical findings to be resolved.
- Obtain a second reviewer’s signed-off ratings on the downloadable anonymised packet before disclosing the model key. Reconcile differences in criterion coverage, factual accuracy and quality against the source evidence. Get fresh explicit approval for a corrected live journey. The Phase 6 approval covered one pass and its remaining request capacity is closed. Confirm costs and latency after an end-to-end pass. [Live evaluation and cost model](LIVE_APPLICATION_EVALUATION.md)
- Select or create authorised staging-only resources before setting variables. Run the non-chargeable hosted staging smoke on the pinned deployment pair, then walk through sign-out and account switching in the protected preview. Confirm owner A cannot read or update owner B's evidence or see their stored draft. [Staging and rollback plan](APPLICATION_STAGING_PLAN.md)
- Verify an advert or criteria edit moves the old text into recovery and leaves the new draft clear. Change a CV or evidence card while analysis is pending and check that a stale request cannot replace the newer result. Verify a failed regeneration leaves the previously accepted text and audit in place.
- Check a qualifying applicant, an applicant who fails eligibility, a negated action, a manager-owned outcome, and an unfamiliar compound requirement. Review generated prose and fallback labelling against the underlying facts. Include a short-cap document and verify both the actual word count and the audited coverage.
- Record the known-good backend and frontend versions as a pair, plus the last known-good supported model configuration. No database migration accompanies this change. The release owner must explicitly accept pilot scope, stop conditions and rollback ownership.

## Production verification after a separately authorised release

1. Confirm the deployed frontend and backend revisions match the approved pair, health checks pass and the selected model is recorded in release metadata. Keep payments in their existing state.
2. Use only authorised synthetic accounts and synthetic adverts. Run the approved non-chargeable smoke checks first. Run any provider-backed smoke only under a separately approved budget. Do not use customer records to diagnose results.
3. Verify extraction, eligibility stop, evidence ranking, complete draft, fallback label, refresh, recovery and two-account isolation on the approved synthetic flow. Capture only aggregate counts, error categories, timings and revision IDs in shared logs.
4. Observe error, fallback and p95 writer latency trends and the evaluation project's usage. A cross-account disclosure, fabricated material claim, unlabelled fallback or broken eligibility stop suspends the rollout immediately. Also pause if repeated errors prevent signing in, loading drafts or using the workflow. The owner approves resumption after reproduction and a successful recheck.

## Rollback

1. The release owner stops enrolment and disables access to the affected flow through the existing feature controls where available. Preserve the incident time, revisions, provider status and aggregate error evidence.
2. If the provider alone failed, restore the recorded supported staging model settings after verifying project access. If no supported model has passed checks, unset the staging provider key and verify that drafting switches to the labelled deterministic excerpt or an explicit no-draft state. For an application regression, restore the recorded known-good frontend and backend pair together. Check model retirement dates before restoring any older configuration.
3. Leave database schema, policies, ownership and billing settings in place. This PR requires no data migration. Do not clear browser session storage. Older builds may hide newer drafts keyed to advert and criteria. Retain the newer build's recovery path when restoring access and record any known compatibility issue.
4. Re-run the synthetic smoke and account boundary check. The release owner confirms normal health and the resolution of the cause before reopening enrolment.

## Five-user external pilot

Run an invite-only, moderated pilot in a non-production environment after the owner accepts the live evaluation and authorises access. Use five unique temporary test identities with isolated data. Supply synthetic cards and adverts. Collect behaviour and feedback separately from CVs, drafts or contact details. Explain that participants should neither enter real applicant data nor submit the drafts to any employer. Revoke pilot access and delete disposable test records at close under the agreed retention schedule.

| Participant | Assigned flow | What to observe |
| --- | --- | --- |
| P1 | Paste a clinic advert and draft a cover letter | Clear reason for the recommendation and a credible role-specific body |
| P2 | Select synthetic Evidence Bank cards and draft a 100-word supporting statement | Appropriate evidence selection, word-cap compliance and usable audit |
| P3 | Complete a Civil Service behaviour response and switch sections | Retained edits and distinct evidence for each section |
| P4 | Read a vacancy with a mandatory credential and an unknown answer, then use a qualifying fixture with split evidence | Eligibility clarity and separate examples for independently supported components |
| P5 | Edit the advert after drafting, restore the old text, and sign out before the moderator enters a second synthetic account | Draft provenance, recovery and isolation |

Give each participant the same starting instructions. Ask them to think aloud, record whether they completed the assigned flow without intervention and collect 1–5 ratings for trust, relevance and professional quality. Ask which evidence claim they verified and what would prevent them using the draft. Record participant code, fixture, elapsed time, help needed, outcome, ratings and defect category. Summarise counts rather than extrapolating from five people.

Proposed exit gate requires at least four participants completing their qualifying task without intervention and at least four rating role relevance and quality at 4 or above. Pause immediately for any fabricated material claim, cross-account exposure, missed eligibility stop, misleading fallback or lost draft. Record and retest any common blocker before widening access. The owner signs off the pilot results and release scope separately.
