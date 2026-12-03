# Application Engine release readiness

## Decision

**Application Engine V2 feature scope is frozen.** Use GPT‑6.1 Terra for the restricted Apply staging path. Phase 7 proved live extraction, matching and writing through the journey, with one unsupported delivery attribution. Phase 8's targeted live run produced six accepted AI drafts with faithful personal, team and manager attribution and zero unsupported material claims. The original dispatch audit missed one grounded compound criterion. The final patch credits it on the unchanged captured response, and replay now counts 7/7 without loosening observer, negation, actor or hypothetical controls.

The Engineering Supervisor accepted the reconciled independent writing review on 3 December 2026. Both models met the writing gate. Keep the PR in draft and hold the five-user pilot for independent review of the final grounding correction and successful hosted checks on verified isolated staging. The six-request Phase 8 approval has been used. Further provider calls require separate approval. [Final grounding scorecard](ENGINEERING_LOG.md#2026-12-02--assignment-001-phase-8) · [Staging inventory and quota](APPLICATION_STAGING_PLAN.md#phase-7-read-only-inventory-and-quota-assessment)

## Isolated staging configuration

Configure these overrides in staging only, after the release owner supplies an isolated instance and approves provider use. Leave `OPENAI_API_KEY` unset for non-chargeable checks. Bind a scoped staging project credential through protected backend configuration for the approved run. The evaluation runner reads its separate `JOBSLEUTH_EVAL_OPENAI_API_KEY`.

```dotenv
ISOLATED_STAGING=true
OPENAI_APPLICATION_MODEL=gpt-6.1-terra
OPENAI_VACANCY_MODEL=gpt-6.1-terra
BILLING_CHECKOUT_ENABLED=false
ENABLE_DEBUG_ROUTES=false
SCRAPE_PROVIDER=off
FEATURE_SCRAPE_INTERNAL=false
```

- Set staging-only backend and frontend URLs, an exact staging `ALLOWED_ORIGINS`, and an isolated Supabase project's URL and publishable key. If a server service role is used, provision a staging-only key in the backend secret store. Seed two synthetic owners and use synthetic Evidence Bank cards and adverts. Leave payments, email and ingestion credentials unset for this pilot.
- The extraction and matching adapters use Chat Completions with JSON object and strict JSON schema output respectively. Both send `max_completion_tokens` and omit sampling overrides. The writer uses Responses with strict output and low reasoning. Production adapter ceilings are 2,200, 4,800 and 5,000 output tokens respectively. Extraction and matching time out after 30 seconds and drafting after 45 seconds, with SDK retries disabled. Evaluation uses lower caps and a separate envelope. Verify exact runtime model IDs against the dedicated project's access before pilot traffic. [Journey and budget](LIVE_APPLICATION_EVALUATION.md)
- Keep provider timeouts, API errors and fallback reasons visible in aggregate metrics. Exercise a provider timeout, a rejected model output and a missing key with synthetic inputs. Confirm that an available deterministic result is labelled as an excerpt and that a failed regeneration preserves the accepted text and audit.

## OpenAI feature and retirement inventory

Phase 7 validated Terra's JSON object extraction, strict-schema batch matching and strict Responses drafting with the dedicated evaluation credential. Keep both configurable staging overrides above and verify access with the staging project before a future approved smoke. GPT‑6 Luna is an economical migration candidate for optional Chat Completions paths. Qualify each response contract with synthetic tests, modern completion caps and route-appropriate authorization before exposing it. [Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) · [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [OpenAI retirement schedule](https://developers.openai.com/api/docs/deprecations)

| Feature and call site | Current model or configuration | Pilot decision and replacement |
| --- | --- | --- |
| Grounded Apply writer, `lib/application_ai.py` | `OPENAI_APPLICATION_MODEL` defaults to `gpt-5-mini`, scheduled to shut down 11 December 2026. | Set `gpt-6.1-terra`. Its targeted live writer passed the handoff-grounding check. The final compound-audit adjustment was verified against the captured response offline. |
| Vacancy extraction and batch matching, `lib/vacancy_ai.py` and `lib/evidence_semantic_batch.py` | `OPENAI_VACANCY_MODEL` defaults to `gpt-4o-mini`. The catalog schedules its `gpt-4o-mini-2024-07-18` snapshot for 14 January 2027. | Set `gpt-6.1-terra` for both. Keep deterministic handling for legitimate empty semantic matches. Evaluate Luna separately if reducing cost later. |
| Single-criterion semantic helper, `lib/evidence_semantic.py` | Hard-coded `gpt-4o-mini`. The batch route imports shared validation utilities. The single-criterion provider call has no application caller. | Keep the provider path unused. Reuse the configured batch adapter if this call path is revisited. |
| CV upload, `routes/candidate_profile.py`, and prior-application evidence import, `routes/evidence_bank.py` | Both hard-code `gpt-4o-mini`. | Isolated staging uses the existing offline parsers even with a provider key present. Keep both import flows outside the moderated pilot. Assess Luna against each source fidelity and schema contract before enabling paid imports. |
| AI fit, resume improvement and generic cover letter, `routes/ai_scoring.py` and `routes/resume_tools.py` | All three hard-code `gpt-4o-mini`. | Isolated staging suppresses these provider calls and keeps the existing fallbacks. Set `NEXT_PUBLIC_FEATURE_AI_FIT=false` and `NEXT_PUBLIC_FEATURE_RESUME_TOOLS=false` on the preview. Keep these flows outside the pilot. Qualify Luna and protect provider-backed routes before wider exposure. |
| Alternate resume suggestions and cover letter, `routes/resumes.py`, and legacy scoring, `routes/scoring.py` / `services/scoring.py` | Hard-coded `gpt-3.5-turbo`, shut down 23 October 2026. The scoring adapter also uses the older SDK entry point. These routes are unmounted. | Keep unmounted. OpenAI lists GPT‑5.6 Terra as the retirement replacement. Assess whether to retire the duplicate code or migrate to the current SDK and an approved configurable model before mounting it. |

## Before approval

- Record the exact PR commit, reviewer disposition, both green CI runs and the isolated Postgres RLS result. Require all security-critical findings to be resolved.
- The second reviewer’s ratings were recorded before the model key was opened. Both models reconciled to median writing, relevance and completeness of 4/5/4 in the second review, with 18/18 supported essentials covered across the six drafts, zero detected material unsupported claims, six properly omitted unsupported specialist requirements and six drafts within their caps. Use observed latency and cost as a synthetic baseline. Any provider-backed smoke on hosted staging requires separate approval. [Live evaluation and cost model](LIVE_APPLICATION_EVALUATION.md)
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
