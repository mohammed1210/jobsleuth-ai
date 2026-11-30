# Application Engine release readiness

## Decision

PR #126 can be reviewed for its offline engineering changes. Independently worded capabilities can now use separate Evidence Bank examples. Criteria that share timing, authority or setting still need an example that demonstrates the combined scope. Final release sign-off requires the approved live writer run, blind ratings and selection of an available writer model. The end-to-end model journey has a separate approval. This checklist is for a future authorised release.

## Before approval

- Record the exact PR commit, reviewer disposition, both green CI runs and the isolated Postgres RLS result. Require all security-critical findings to be resolved.
- Confirm the write path uses the approved model and an isolated evaluation or staging project, with spend and latency monitoring. Record the migration deadline for the extraction and matching model, then verify the approved configuration in staging. Evaluate usage from the first run before setting an operating forecast. [Live evaluation and cost model](LIVE_APPLICATION_EVALUATION.md)
- Rehearse on an isolated staging account pair with separate synthetic Evidence Banks. Confirm owner A cannot read or update owner B's evidence or see their stored draft after a sign-in switch.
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
2. Restore the recorded known-good frontend and backend pair together. If the deployment is healthy and only the provider model failed, restore the separately verified supported model setting or pause model-backed drafting. Avoid relying on an unavailable or retired model.
3. Leave database schema, policies, ownership and billing settings in place. This PR requires no data migration. Do not clear browser session storage. Older builds may hide newer drafts keyed to advert and criteria. Retain the newer build's recovery path when restoring access and record any known compatibility issue.
4. Re-run the synthetic smoke and account boundary check. The release owner confirms normal health and the resolution of the cause before reopening enrolment.

## Five-user external pilot

Run an invite-only, moderated pilot in a non-production environment after the owner accepts the live evaluation and authorises access. Use five unique temporary test identities with isolated data. Supply synthetic cards and adverts. Collect behaviour and feedback separately from CVs, drafts or contact details. Explain that participants should neither enter real applicant data nor submit the drafts to any employer. Revoke pilot access and delete disposable test records at close under the agreed retention schedule.

| Participant | Assigned flow | What to observe |
| --- | --- | --- |
| P1 | Paste a clinic advert and draft a cover letter | Clear reason for the recommendation and a credible role-specific body |
| P2 | Upload a synthetic CV and draft a 100-word supporting statement | Appropriate use of CV signals, word-cap compliance and usable audit |
| P3 | Complete a Civil Service behaviour response and switch sections | Retained edits and distinct evidence for each section |
| P4 | Read a vacancy with a mandatory credential and an unknown answer, then use a qualifying fixture with split evidence | Eligibility clarity and separate examples for independently supported components |
| P5 | Edit the advert after drafting, restore the old text, and sign out before the moderator enters a second synthetic account | Draft provenance, recovery and isolation |

Give each participant the same starting instructions. Ask them to think aloud, record whether they completed the assigned flow without intervention and collect 1–5 ratings for trust, relevance and professional quality. Ask which evidence claim they verified and what would prevent them using the draft. Record participant code, fixture, elapsed time, help needed, outcome, ratings and defect category. Summarise counts rather than extrapolating from five people.

Proposed exit gate requires at least four participants completing their qualifying task without intervention and at least four rating role relevance and quality at 4 or above. Pause immediately for any fabricated material claim, cross-account exposure, missed eligibility stop, misleading fallback or lost draft. Record and retest any common blocker before widening access. The owner signs off the pilot results and release scope separately.
