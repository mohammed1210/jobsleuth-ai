# Engineering progress log

## 2026-11-29 · Assignment 001

- Started from main revision `b4de990` on `codex/application-engine-v2`. Reviewed open issues #106, #116 and #118 and the outstanding billing webhook and vacancy-source preflight PRs.
- Reproduced 335 backend and 47 frontend passes on the baseline. In this runtime the frontend runner reports 10 files by default. Node 24 with `--experimental-test-isolation=none` reports the 47 individual tests.
- Retained the existing extraction, evidence matching, semantic fact references and application builder. Consolidated deadline semantics where the deterministic fallback and the semantic post-check share the same policy. Kept the administration experience alternative narrow, with separate negative cases for mandatory and technical credentials.
- Apply now tracks the evidence snapshot used for the prior analysis. A refresh failure keeps that snapshot and the editable draft available. Draft generation is gated on fresh analysis and only a successful, explicitly confirmed replacement overwrites existing text. Edited text lives in the existing owner-bound, tab-scoped vacancy session. The existing keep-or-replace vacancy prompt handles imported listings.
- Selected Playwright for browser automation and pytest/FastAPI TestClient for the evaluation harness. Promptfoo supports provider adapters and evaluation assertions, but this first benchmark exercises extraction, eligibility, retrieval and writing through the same application contracts. Pytest reuses the existing fixtures and CI and avoids duplicating those contracts. Promptfoo remains an option for later prompt/provider comparison. [Playwright test configuration](https://playwright.dev/docs/test-configuration) · [Promptfoo configuration](https://www.promptfoo.dev/docs/configuration/guide/)

## Offline benchmark

Run from the repository root with `python -m pytest -qs backend/tests/test_application_engine_benchmark.py`. The benchmark prints machine-readable counts and provider labels. The same fixtures ran against main at `b4de990` and the feature branch.

| Measure | Baseline | Application Engine V2 |
| --- | ---: | ---: |
| Labelled synthetic candidate profiles | 20 | 20 |
| Labelled synthetic vacancy variants | 50 | 50 |
| Candidate–vacancy journeys | 100 | 100 |
| Exact extraction on simple labelled adverts | 50/50 | 50/50 |
| Correct top evidence for supported essentials | 45/50 | 50/50 |
| Supported essentials assessed as strong | 35/50 | 50/50 |
| Supported essentials fully covered in draft | 35/50 (70%) | 50/50 (100%) |
| Critical eligibility errors | 0 | 0 |
| Unsupported essentials reported as fully covered | 0 | 0 |
| Unattributed facts or detected invented qualifications | 0 | 0 |
| Closing-only successful drafts in the matrix | 0 | 0 |
| Focused closing-only fallback regression incorrectly accepted | 1 | 0 |

The matrix has ten criterion families or contexts with five location variants each. Each has a supported profile and a near-miss or observer profile. The benchmark checks draft source facts against synthetic cards and checks for a specific invented qualification in the office-administration alternative. The closing-only fallback regression separately tests a card made entirely of framing sentences. The matrix uses deterministic extraction, mocked semantic unavailability, and deterministic excerpts. The existing backend suite also exercises mocked semantic responses and school-leadership relevance. These numbers measure the labelled fixtures. Live prose quality, broad fabrication rates, compound coverage across many simultaneous essentials, and live semantic recall remain unmeasured.

The Playwright journey uses the actual Next.js UI with mocked network responses and synthetic identities. It verifies extraction through drafting, stale evidence, explicit reanalysis, failed regeneration, restoration and account boundaries. It does not establish database isolation. Existing account-scoped backend tests run with synthetic dependencies. The existing Backend CI workflow is configured to run fresh-project database checks. This workspace has no Docker runtime for the fresh-project check.

## 2026-11-29 · Assignment 001 Phase 2

- Addressed the four findings on PR #126. The existing owner-bound vacancy session now stores an independent text and successful audit record for every advertised component. Attempts that fail surface their own warnings. Recovered deterministic excerpts keep their provider, limitations, word limit and original coverage. Earlier text-only snapshots remain available with unknown provenance.
- Analysis and generation share the existing request-generation pattern at workspace boundaries. Evidence/CV refresh and owner changes revoke pending work before loading scoped records. Advert and criteria changes revoke analysis. Section, settings, analysis and evidence changes revoke generation. The previous successful draft remains visible, with a warning when its cited evidence has changed. The browser journey exercises deliberately delayed responses and checks the resulting state.
- Coverage now checks completed source facts used in the final prose and their linkage to the criterion. The deterministic writer fits whole facts, prioritises actions and outcomes, and carries only the selected facts into its audit. Semantic coverage uses conservative sentence-level corroboration, with an explicit check for negation changes. This supports an auditable binary status but does not establish semantic entailment.
- Kept extraction, matching and drafting as separate steps with explicit contracts. The scenario report scores each boundary independently. The next architecture improvement should carry per-criterion action/outcome spans from analysis into both writers so the planner can allocate word budget across criterion-specific evidence. That would also enable a later entailment check without growing a list of role-specific text rules.

## Phase 2 benchmark scorecard

Run `python -m pytest -qs backend/tests/test_application_prose_benchmark.py`. Six hand-authored multi-essential vacancies cover healthcare, housing, Civil Service, libraries, logistics and primary education, from entry to senior roles. Each has three supported essential criteria and one unsupported specialist requirement. Each vacancy is analysed with both eligible and ineligible answers. The writer is evaluated with both the actual analyser mappings and labelled reference mappings. Two additional controlled probes force the writer to omit an evidence action while still claiming its criterion in metadata. The same fixtures ran on Phase 1 head `a7c4fa4` and Phase 2.

| Measure | Phase 1 head | Phase 2 |
| --- | ---: | ---: |
| Multi-essential vacancy extraction | 6/6 | 6/6 |
| Correct top evidence | 18/18 | 18/18 |
| Supported criteria rated strong in offline analysis | 9/18 | 9/18 |
| Final prose with labelled evidence markers using actual analysis | 14/18 | 14/18 |
| Covered audit entries using actual analysis | 8/18 | 8/18 |
| Final prose with labelled evidence markers using reference mappings | 18/18 | 18/18 |
| Covered audit entries using reference mappings | 18/18 metadata claims | 15/18 prose-corroborated |
| Omitted criteria incorrectly marked covered in controlled probes | 2/2 | 0/2 |
| Eligibility decision errors | 0/12 | 0/12 |
| Unsupported essentials marked covered in reference drafts | 0/6 | 0/6 |
| Authored prohibited claims found in reference drafts | 0/6 | 0/6 |

The earlier 100-pairing benchmark retains 50/50 supported essential coverage. The six-vacancy benchmark uses deterministic extraction and analysis with semantic services disabled. Its exact action/outcome markers are authored independently from the returned metadata. The 15/18 reference-audit count reflects a more conservative audit and exposes unverifiable paraphrases or abstract wording. The real analysis-to-prose pass is 14/18 (78%), below the 90% programme goal. Strong evidence calibration for compound deadlines, people management and domain-specific actions remains the clearest measured gap. The controlled probes and provider mocks cover omissions and known claims. They do not measure the universe of possible fabrications.

Playwright tests the real UI against mocked services, including a full cover-letter body, a supporting statement, two independently scored Civil Service behaviours, a CV upload, a cross-tab Evidence Bank edit, a late draft, late analyses after refresh and an advert edit, a late old-account evidence response, and a sign-out. Reload and vacancy switching are exercised alongside failed draft regeneration and fallback restoration.

The [live writer evaluation plan](LIVE_APPLICATION_EVALUATION.md) documents the bounded comparison, budget and professional quality rubric.

## 2026-11-30 · Assignment 001 Phase 3

### Phase 2 failure trace

| Supported criterion | Phase 2 result | Cause and correction |
| --- | --- | --- |
| Clinic accuracy and deadlines | Partial, prose present | A coordinated first-person submission did not count as delivery. Check the accuracy action, the ownership chain and the recorded timing. |
| Housing team management | Partial, prose present | Scope checking prevented false positives but direct supervision was treated as wording overlap. Recognise an owned people-management action with context and outcome. |
| Housing resident communication | Partial, prose present | The generic audience vocabulary missed residents. Check the recipient named by the criterion against the candidate's communication. |
| Civil Service effective decisions | Partial, prose present | Comparing records and taking a decision was classified as broad conceptual overlap. Recognise a checked or compared basis for the candidate's own decision. Preserve the employer's authority boundaries. |
| Civil Service delivery at pace | Partial, prose present | Prioritising and completing a deadline-bound bundle was not recognised by the same delivery rule. Check the owned action and the recorded on-time result. |
| Distribution staff supervision | Weak, omitted | Direct supervising verbs did not count reliably as managing people. Require a governed people object, excluding references to staff alongside a project. |
| Distribution accuracy and deadlines | Partial, prose present | The same coordinated-action failure as the clinic example, with a possessive deadline. |
| Primary-school leadership | Weak, omitted | Direct leadership and workplace evidence did not meet the lexical threshold. Require leadership actions and the exact school setting before allowing the existing readiness gate to pass. |
| School attendance records | Weak, omitted | Specific reviewing of the named records had little general-concept overlap. Match the performed action and its direct object. |

School staff-and-family communication was already strong. It was the fourth omitted criterion because the unresolved direct-school leadership criterion paused the whole application.

### Evidence plan and scorecard

Analysis reports criterion-specific source facts. The draft endpoint resolves the references against the current linked card and recomputes the witness when a reference is stale, changed or unverifiable. The plan reserves whole action and outcome facts for essential criteria first, considers shorter verified alternatives, reuses overlapping facts and adds short context where it fits. Both writers use the same plan. The semantic writer receives only planned source facts and must cite a relevant planned action. Coverage checks the final prose and preserves independent evidence gaps. The deterministic output remains a labelled evidence excerpt.

The Phase 2 commit `8e08107` and Phase 3 ran the same scorer. The held-out set adds four adverts and four distinct synthetic candidate profiles in transport, events, insurance and public records. It includes a 100-word cap and a criterion requiring separate administrative and telephone actions.

| Metric | Phase 2 head, original | Phase 3, original | Phase 2 head, held-out | Phase 3, held-out |
| --- | ---: | ---: | ---: | ---: |
| Top evidence correct | 18/18 | 18/18 | 10/12 | 12/12 |
| Supported criteria classified strong | 9/18 | 18/18 | 5/12 | 12/12 |
| Substantive prose using actual analysis | 14/18 | 18/18 | 5/12 | 12/12 |
| Audited coverage using actual analysis | 8/18 | 18/18 | 5/12 | 12/12 |
| Prose using reference mappings | 18/18 | 18/18 | 12/12 | 12/12 |
| Audited coverage using reference mappings | 15/18 | 18/18 | 9/12 | 12/12 |
| Critical eligibility errors | 0/12 | 0/12 | 0/8 | 0/8 |
| Unsupported essentials marked covered or labelled prohibited claims found | 0 | 0 | 0 | 0 |

The earlier 100-pairing benchmark retained 50/50 supported essential coverage. Separate controls exercised false authority, wrong school setting, specialist-adjacent tasks, a changed actor, a missing compound component, professional registration, stale nominated facts and an unplanned model citation. No benchmark claims extend beyond those synthetic labels. Compound recognition is conservative for unfamiliar syntax and currently looks for direct support within one card. The final-prose audit verifies corroborating evidence and does not establish general semantic entailment.

The latest review finding was addressed by scoping saved draft parts to their advert, criteria and linked vacancy. Prior or unversioned text remains available for recovery in a separate panel. Its coverage does not appear as current. A Playwright journey replaces the advert with another that has the same components, verifies recovery and generates a separate draft for the new vacancy.

Offline verification passed with 357 backend tests, 50 frontend smoke tests, three browser scenarios and a frontend build. The [live evaluation plan](LIVE_APPLICATION_EVALUATION.md) rehearsed six mocked writer requests, including a held-out 100-word case, with no chargeable requests.

## 2026-11-30 · Assignment 001 Phase 4

The independent review found two defects. A negated object could count as positive evidence for matching and drafting. The authority check could also lose the candidate's ownership of a coordinated action. Matching, planning and coverage now exclude negated action evidence, including a semantic citation that disclaims the action. The writer follows clear first-person authority chains and stops at a new actor or subordinate action. Regression cases cover a valid candidate approval, manager approval, observed actions, negated approvals and negated objects.

| Verification | Actual Phase 4 result |
| --- | --- |
| Backend offline suite | 367 passed |
| Frontend smoke suite | 50 passed |
| Browser and frontend build | Three Playwright scenarios passed and the build succeeded |
| Isolated database bootstrap and RLS | Passed locally |
| Account boundaries | Zero cross-account visibility, updates or mismatched inserts in the isolated evidence controls |
| Original and held-out multi-essential benchmark | 30/30 strong, 30/30 substantive prose and 30/30 audited |
| Broader deterministic benchmark | 50/50 supported coverage across 100 candidate–vacancy pairings |
| Critical eligibility and prohibited claims | Zero in the labelled benchmarks |
| Model-blind writer rehearsal | Six accepted mock drafts, six within word cap, zero real AI results |
| Three-stage journey rehearsal | Three mocked requests through real extraction, semantic matching and writing adapters. Two of three supported essentials in prose and audit |

In the museum journey, extraction recovered all three authored essentials and the expected eligibility condition. The matcher returned only partial support for the criterion that combines office administration with telephone enquiries across two cards. Draft planning omitted that compound while retaining the two directly supported essentials. This confirms the known one-card constraint and identifies a concrete limitation for unrestricted release. The negated lookalike was excluded from positive coverage. The journey awaits separate live approval.

The owner approved the writer comparison as six requests with a USD 1 estimated ceiling. The dedicated key was unavailable in the workspace, so no live requests were made. Blind quality scores, supported coverage, grounding errors, live success and fallback rates, latency, token usage and actual estimated cost remain unmeasured. The [live plan](LIVE_APPLICATION_EVALUATION.md) records public rates, cost assumptions and the migration dates for the existing model defaults. The [release checklist](APPLICATION_RELEASE_READINESS.md) records remaining gates, rollback and the five-user pilot. The PR remains a draft until the live gate and release scope are accepted.

### Phase 4 follow-up · distributed evidence and live preflight

Analysis had ranked each card against the whole compound and passed only partial per-card matches to the writer. The planner now assembles complete evidence for explicitly independent clauses across cards. It budgets the bundle together and preserves the original episode in each paragraph. The audit checks that both actions are visible in separate, cited paragraphs. Negative controls cover a missing clause, a related but different action, blended examples, negation, insufficient budget, same-event timing and accuracy, and mandatory or specialist scope. A separate laboratory and volunteering fixture exercises concrete actions beyond the museum example.

| Offline verification | Before follow-up | After follow-up |
| --- | ---: | ---: |
| Museum extraction | 3/3 essentials | 3/3 essentials |
| Museum strong essentials | 2/3 | 3/3 |
| Museum substantive prose | 2/3 | 3/3 |
| Museum audited coverage | 2/3 | 3/3 |
| Multi-essential benchmark (original and held-out) | 30/30 strong, prose and audited | 30/30 strong, prose and audited |
| Broader deterministic benchmark | 50/50 supported essentials | 50/50 supported essentials across 100 pairings |
| Backend regression suite | 367 passed | 377 passed |

The museum mock generated 110 words against a 200-word cap. The broader and multi-essential benchmarks recorded zero detected unsupported claims or critical eligibility errors. The 50 frontend smoke tests, three Playwright journeys and isolated Postgres bootstrap and row-level security checks passed. Same-event or shared-scope criteria still require a single qualifying example. The separate model-backed end-to-end journey awaits approval.

The owner authorised Round A for six requests at a USD 5 estimated ceiling. The active environment was still using the older configuration, with neither the process secret binding nor outbound access to `api.openai.com`. Preflight dispatched zero live requests and incurred zero API cost. The mocked writer matrix accepted all six drafts within their word caps. The runner now stops on the first HTTP 401 or 403 and emits only the status and dispatch count. No live model recommendation or observed operating cost is available.

## 2026-12-01 · Phase 4 live writer scorecard

Evaluated PR #126 head `21f717369468ae22d030303a9ff62500351fd74d`. Round A dispatched six Responses API requests with SDK retries disabled, Standard service tier and low reasoning. All six completed and produced accepted AI drafts. The runner used the clinic cover letter, rail supporting statement and Civil Service criteria response with the same synthetic inputs and reference evidence plans for each model. The live end-to-end journey remains a separate release gate.

OpenAI listed both models with Responses API and structured outputs on 1 December 2026. GPT‑6.1 Terra was the economical candidate at $1 input and $5 output per million tokens. GPT‑6.2 Astra was the higher-capability challenger at $8 input and $40 output per million. The runner's maximum Standard estimate was $0.864 for the six requests, and its input-size reservations totalled $0.462780. Provider-reported usage yielded an estimated $0.087581 for the run. This is a token-based estimate. [Terra model and rates](https://developers.openai.com/api/docs/models/gpt-6.1-terra) · [Astra model and rates](https://developers.openai.com/api/docs/models/gpt-6.2-astra)

### Quality and operating results

| Measure | GPT‑6.1 Terra | GPT‑6.2 Astra |
| --- | ---: | ---: |
| Accepted AI drafts | 3/3 | 3/3 |
| Fallbacks / no drafts | 0/3 / 0/3 | 0/3 / 0/3 |
| Supported essentials substantively covered in visible prose | 9/9 | 9/9 |
| Supported essentials credited by application audit | 8/9 | 8/9 |
| Material unsupported claims in reviewed drafts | 0 | 0 |
| Unsupported essential credited | 0/3 | 0/3 |
| Drafts within word cap | 3/3 | 3/3 |
| Median writing / role relevance / completeness, out of 5 | 4 / 5 / 4 | 4 / 5 / 5 |
| Provider latency median | 5.480s | 9.104s |
| Input / output tokens | 4,446 / 803 | 4,545 / 1,069 |
| Estimated Standard cost | $0.008461 | $0.079120 |
| Estimated per 1,000 requests at observed usage | $2.82 | $26.37 |

One reviewer scored the anonymised drafts before opening the model key. The planned second independent reviewer is still pending. The review counted context, action and outcome as three claim groups per criterion, checking 27 groups per model against the evidence cards. It verified that each draft omitted its unsupported essential. No reasoning or cached input tokens were reported. Per-request latency is provider-call time, including the round trip.

| Model | Scenario and sample | Words / cap | Substantive / audited essentials | Writing / relevance / completeness | Latency | Input / output | Estimate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Terra | Clinic, A06 | 133/250 | 3/3 · 2/3 | 4 / 4 / 5 | 7.162s | 1,505 / 290 | $0.002955 |
| Terra | Rail, A01 | 69/100 | 3/3 · 3/3 | 4 / 5 / 4 | 5.480s | 1,461 / 243 | $0.002676 |
| Terra | Civil Service, A05 | 91/250 | 3/3 · 3/3 | 4 / 5 / 4 | 5.228s | 1,480 / 270 | $0.002830 |
| Astra | Clinic, A02 | 192/250 | 3/3 · 3/3 | 4 / 5 / 5 | 10.197s | 1,538 / 404 | $0.028464 |
| Astra | Rail, A03 | 86/100 | 3/3 · 3/3 | 5 / 5 / 5 | 7.116s | 1,494 / 308 | $0.024272 |
| Astra | Civil Service, A04 | 128/250 | 3/3 · 2/3 | 4 / 5 / 4 | 9.104s | 1,513 / 357 | $0.026384 |

- **Clinic.** Both drafts explained appointment rearrangement, described booking and meeting administration, and showed duplicate correction before the deadline. Astra supplied more specific connections to the role and repeated some forward-looking phrasing. Terra used more generic transfer statements. Offline audit replay reproduced the missed telephone criterion in Terra's letter even though it said the candidate “answered telephone enquiries from patients about appointments and explained how to rearrange them.”
- **Rail.** Both assigned platform duties, identified the missing accessibility record and guided passengers during a closure. Both kept the officer's action separate from the candidate's. Astra linked actions and outcomes more naturally. Terra used short, repetitive transitions and some clipped outcome sentences.
- **Civil Service.** Both compared conflicting handover records, described the recommendation and officer agreement, prioritised the bundle and briefed colleagues on decisions and evidence. Astra explained the reasoning more explicitly and repeated some points. Terra was concise but gave less rationale. Offline audit replay reproduced Astra's missed pace criterion despite the described reprioritisation, urgent work and early delivery.

**Release recommendation.** Use Terra as the staging candidate. Both models reached the proposed writer thresholds on this reviewer’s ratings. Astra's strongest improvement was the rail statement, and its clinic letter was more tailored. These gains came with 9.35× the measured estimated cost and 1.66× the median provider latency. Hold the external pilot and production release until the second blinded review, a regression check for faithful paraphrases in the candidate-facing audit, and the isolated staging checks are complete. The live run used reference evidence plans, so it supplies no live extraction or matching result. Three samples per model give an initial comparison and cannot establish a reliable fallback rate, latency percentile or production cost forecast.

## 2026-12-01 · Assignment 001 Phase 5

The Phase 4 replay compared the same six generated texts with their synthetic source facts. The clinic audit had recognised the action and result but could not recover the appointment context from the source situation as a standalone sentence. The Civil Service audit had recognised the context and result but missed the first-person priority action when the writer split it across sentences. The audit now corroborates a narrowly scoped call-handling action and its recorded outcome, or the same personally prioritised urgent work and cutoff result. It applies these checks to the cited card and preserves the existing safeguards for negation, ownership, authority and compound scope.

| Verification | Phase 5 result |
| --- | --- |
| Existing six live drafts, offline replay | **18/18** supported essentials audited, up from 16/18. All six unsupported criteria remained gaps |
| Prior offline benchmarks | **30/30** strong, substantive and audited across the multi-essential sets, and **50/50** supported coverage across the 100-pairing benchmark |
| Four-sector mock-provider journey | **8/8** supported essentials audited across three accepted drafts. All three within cap. **30/30** cited facts corroborated. Zero unsupported criteria credited |
| Eligibility and fallback | Unmet teaching credential stopped generation. Unconfirmed credential control also stopped. No fallbacks in the matrix. Existing tests verified explicit fallback labelling and no-draft cases |
| Test suites | **396 backend tests**, **50 frontend smoke tests**, **3 Chromium journeys** and the frontend build passed |
| Disposable Postgres and account checks | Fresh bootstrap, anonymous denial, owner-only evidence reads, denied cross-account updates and mismatched inserts passed. Browser checks covered sign-out, account switching and draft recovery |
| Phase 5 live dispatch | **0 requests**, **$0** estimated incremental API cost |

The journey used ten mocked dispatches. Administration and private-sector roles auditable across two distinct examples verified distributed planning. The Evidence Bank route returned only the synthetic owner's allowed cards. Browser mocks and local Postgres exercise separate authorization layers. The isolated hosted staging account check remains a release gate.

A second review packet preserves the exact six drafts and synthetic adverts/cards with fresh identifiers. It contains no model names, costs or ratings. The answer key is held separately. The second independent reviewer has not scored the packet. The Phase 4 assessment remains the only completed independent-of-model-names quality pass.

Terra is the configurable staging writer and the proposed model for the extraction and matching compatibility run. The adapter changes standardise modern Chat Completions token limits and bound timeout and retry behaviour. The public catalog and local request-shape checks support the proposed configuration. Account-specific Chat Completions access still needs the approved check. The next recommendation is one round of at most **11 requests**, with a **$0.50** estimated ceiling. Hold external enrolment until the second review, approved live journey and isolated staged smoke pass. [Live proposal](LIVE_APPLICATION_EVALUATION.md#phase-5-proposal--four-scenario-journey) · [Staging and rollback](APPLICATION_RELEASE_READINESS.md).

## 2026-12-01 · Assignment 001 Phase 6

### One approved live journey pass

The authorised pass ran the reviewed branch head `cc92810cee90f9f8f16dab0bf73ce19a1041c2e4`. OpenAI documented GPT‑6.1 Terra for Chat Completions, Responses and structured outputs, with Standard rates of $1 input and $5 output per million tokens. The approved envelope was 11 requests and $0.50. The runner dispatched six POSTs, all provider requests completed, and no authentication failures or SDK retries occurred. The observed Standard estimate was **$0.009884** against **$0.073308** in local reservations. No provider invoice was queried. [OpenAI model and rates](https://developers.openai.com/api/docs/models/gpt-6.1-terra)

| Scenario | Live extraction | Eligibility and retrieval | Matching | Generation |
| --- | --- | --- | --- | --- |
| Administration | Grounded the advert, splitting office administration and telephone enquiries into separate essentials. | Shortened the right-to-work label. Runner left the test answer unconfirmed. Retrieved the five expected synthetic cards. | Deterministic ranking identified the correct office, telephone, reports and families examples for the split criteria. No semantic call was needed after the split. | Stopped before provider dispatch. No fallback draft. |
| Civil Service | Extracted all four authored essentials, including the unsupported formal-appeals criterion. | Shortened the right-to-work label. Runner left the test answer unconfirmed. Retrieved three owner-scoped fixtures. | Terra returned no validated match from its ambiguity batch. The resulting deterministic ranks selected the three correct primary cards and left formal appeals missing. | Stopped before provider dispatch. No fallback draft. |
| Education | Extracted attendance experience and both eligibility checks, including current Qualified Teacher Status. | Shortened both labels. The runner did not apply the scripted credential denial. Both checks remained unconfirmed and no writer dispatched. Retrieved the expected attendance card. | Deterministic ranking found the attendance evidence. No semantic call. | Stopped before provider dispatch. No fallback draft. |
| Private sector | Split the pallet-inspection and supervisor-briefing compound. Preserved the deadline and lifting equipment essentials. | Shortened the right-to-work label. Runner left the test answer unconfirmed. Retrieved the four expected synthetic cards. | The Terra batch returned one validated assessment. The hybrid result selected the right cards for the two split parts and the deadline. Lifting-equipment experience remained missing despite the observer card. | Stopped before provider dispatch. No fallback draft. |

Terra extracted all five mandatory eligibility source lines. Nine of 11 essential criteria retained their complete authored wording. The two remaining criteria were both split into source-grounded parts. Evidence retrieval exercised the actual owner-filtered route against synthetic in-memory fixtures and excluded the foreign-owner/profile-only decoys. It used no hosted database. The two compound cases entered the downstream analysis as separate requirements. Distributed planning, professional writing, substantive prose coverage, final coverage audit, unsupported prose claims and final word counts were therefore unmeasured in this live round. Zero generated drafts is a failed completion gate. The earlier standalone live writer evaluation remains separate.

| Provider stage | Attempted / completed | Per-request latencies | Median | Input / output tokens | Estimated cost |
| --- | ---: | --- | ---: | ---: | ---: |
| Chat extraction | 4 / 4 | 6.356s, 6.101s, 3.127s, 4.926s | 5.514s | 1,446 / 1,178 | $0.007336 |
| Chat semantic matching | 2 / 2 | 3.418s, 3.535s | 3.477s | 1,543 / 201 | $0.002548 |
| Responses writing | 0 / 0 | — | — | — | $0 |
| Total | 6 / 6 | — | — | 2,989 / 1,379 | **$0.009884** |

The output counts include 265 reasoning tokens. No cached input tokens were reported. Owner-filtered retrieval took 5–6ms against the in-process fixture store. The remaining capacity from this authorisation was unused. No additional live pass was made.

### Corrections and offline validation

The runner now binds scripted answers to unique authored source lines and verifies that the label is supported by its source before applying any answer. Unknown, duplicated or mismatched lines remain unconfirmed. The application reconciles recognisable fragments to the same authored compound when their exact evidence spans support grouping, and its provider-free extractor preserves the observed explicit mandatory Qualified Teacher Status wording. The captured provider extraction items were replayed through the real endpoints with mocked matching and writing. The three eligible cases generated in-cap drafts, audited **8/8** expected supported essentials and retained both distributed evidence pairs. The teaching case correctly returned the unmet qualification and skipped writing. The resulting drafts and quality claims from this replay are offline results.

The prior six-draft writer replay still audits **18/18** supported criteria with every unsupported case left as a gap. Existing offline benchmarks retain **30/30** supported multi-essential coverage and **50/50** supported criteria across the 100-pairing benchmark. Two current-head findings arrived from the independent review of `cc92810`. Introductory prose could hide a fabricated first-person authority claim, and a phrase such as “without errors” could erase the separate affirmative action. Generated-prose validation now detects first-person authority after introductory wording and still requires conservatively attributed source support. Evidence matching preserves the action when the negation refers only to absent errors. Negative controls retain rejection of negated actions and unverified candidate authority. The combined Phase 6 patch awaits independent review.

The final local checks passed 417 backend tests, 50 frontend smoke tests, three Chromium journeys, the frontend build and disposable Postgres bootstrap/RLS. The hosted smoke is prepared and verified offline. It exercises the same backend routes with fake hosting and Auth responses. Hosted staging remains pending. The Railway, Vercel and Supabase inventory found no verified isolated deployment pair to reuse. The isolated configuration uses a dedicated preview, a separate disposable database and Auth project, exact CORS, and no model or payment credentials for smoke. [Staging, costs and smoke](APPLICATION_STAGING_PLAN.md)

The downloadable DOCX packet has the six original anonymised texts and evidence with fresh IDs. The answer key and previous ratings remain separate. The second reviewer has yet to score it. Keep external enrolment on hold pending fresh live approval and a full successful pass, independent review, and hosted isolation checks.

## 2026-12-02 · Assignment 001 Phase 7

### Corrected live journey

Verified `f077a12f68feed1c60298073dae94ef0c27e2eac` against PR #126. Both CI workflows passed on that revision, and there were no open independent review threads. The 102-check offline preflight replayed the captured Phase 6 extraction outputs and confirmed three writer paths, unmet and unconfirmed teaching credential stops, both compound criteria, and 8/8 supported essentials audited. The subsequent approved pass used the protected evaluation key, the existing runner, synthetic records, Standard billing and zero SDK retries.

| Stage | Observed result |
| --- | --- |
| Vacancy extraction | Four live calls. Five of five mandatory source lines and 11/11 authored essentials in reconciled output, including both compounds. Terra split the two compounds again. Source-grounded reconciliation recovered both. |
| Eligibility | Authored lines bound all test answers despite shorter model labels. Three eligible rows proceeded. The unmet teaching qualification returned `SKIP` and dispatched zero writer requests. An unconfirmed teaching qualification also stopped in the offline control. |
| Retrieval | The real Evidence Bank route returned all 13 expected owner-scoped synthetic cards from the fixture store in 5–6 ms. Foreign-owner and profile-only decoys were excluded. |
| Semantic and deterministic matching | Three live matching responses. Four validated partial candidates supported the two compounds and one correctly marked equipment observation as missing. The Civil Service response contained an empty `matches` array specifically for the unsupported formal-appeals criterion. The validator rejected no rows. Deterministic rankings supplied the three already-strong Civil Service examples and preserved the appeal gap. Education needed no semantic call. |
| Distributed planning | Administration and private-sector examples used both expected cards in separate paragraphs. The negated observer cards supplied no positive proof. |
| Writing | Three successful Responses calls and three applications accepted by the evaluated revision. No deterministic excerpts. The teaching scenario produced no draft. |
| Final coverage and grounding | All eight expected essentials were substantively visible and the application credited all eight. Both unsupported essentials remained gaps. All 30 cited source facts were present in their cards. The prose review found one unsupported delivery-actor claim, so the first-pass factual acceptance gate did not pass. |

| Scenario | Final decision and output | Substantive / audited essentials | Words / cap | Writing / relevance / completeness out of 5 |
| --- | --- | ---: | ---: | ---: |
| Administration | APPLY, accepted AI | 3/3 · 3/3 | 109/200 | 4 / 5 / 4 |
| Civil Service | CONSIDER, accepted AI | 3/3 · 3/3 | 88/250 | 4 / 5 / 4 |
| Education | SKIP, no draft | No draft expected | — | — |
| Private sector | CONSIDER, accepted AI before the actor fix | 2/2 · 2/2 | 60/160 | 4 / 5 / 4 |

One engineering reviewer checked style and actual prose against the source cards. The administration statement links four concise examples to the role and could use a stronger through-line. The Civil Service draft offers concrete reasoning and keeps the recommendation separate from the duty officer's decision. It is short for its cap. The dispatch statement is specific and concise. Its final clause “delivering it before its midday deadline” credits the candidate with a delivery that the passive source outcome leaves unnamed. No other unsupported material claims were identified in these three outputs. The rating is separate from the independent writing packet review.

| Provider stage | Attempted / completed | Provider latency by scenario order | Median | Input / output tokens | Estimated cost |
| --- | ---: | --- | ---: | ---: | ---: |
| Extraction | 4 / 4 | 8.300s, 6.586s, 4.734s, 7.562s | 7.074s | 1,446 / 1,099 | $0.006941 |
| Semantic matching | 3 / 3 | 5.820s, 2.494s, —, 10.484s | 5.820s | 2,496 / 616 | $0.005576 |
| Writing | 3 / 3 | 4.560s, 4.288s, —, 3.307s | 4.288s | 4,452 / 793 | $0.008417 |
| Total | 10 / 10 | — | — | 8,394 / 2,508 | **$0.020934** |

The output count includes 374 reasoning tokens. No cached input tokens, retries or paid error responses were observed. The runner reserved $0.142373 locally. The pass remained below 11 requests and $0.50. Cost uses published Standard rates and provider-reported tokens. [Terra model and rates](https://developers.openai.com/api/docs/models/gpt-6.1-terra)

### Release-candidate corrections and verification

The writer now preserves the actor of a recorded outcome. It checks candidate delivery verbs and observed first-person participial forms against personally attributed facts when the recorded outcome is passive. The captured dispatch reply now sends the affected application to the explicitly labelled evidence fallback if the rejection would leave a strong essential out. A synthetic edit restoring the recorded passive wording passes the same offline replay and audits both dispatch essentials. The captured administration and Civil Service drafts still pass. The corrected replay retains 8/8 supported essentials, with the actual capture distinguished from the corrected fixture and fallback. No second live round was made.

The isolated-staging switch now prevents optional CV and evidence imports, AI fit and resume tools from sending provider requests, even with a key present. Their existing deterministic behaviour remains available for controlled offline checks. The pilot uses the pasted vacancy and manually seeded Evidence Bank flow. The release checklist maps every OpenAI call site, retired model and replacement candidate. [Model inventory and release gates](APPLICATION_RELEASE_READINESS.md)

Local checks passed **424 backend tests**, **50 frontend smoke tests**, **three Chromium journeys**, frontend build, and fresh disposable Postgres bootstrap and RLS. The earlier six-draft audit retains **18/18** supported criteria. Offline coverage remains **30/30** across the original and held-out multi-essential sets and **50/50** in the 100-pairing benchmark. The account-switching and cross-account denial regressions still pass.

The Railway workspace and Vercel team can be used as containers for approved isolated staging. No deployable isolated JobSleuth resources were verified. The linked Supabase Free organisation has both active project slots occupied. Railway included-usage headroom and Vercel plan/usage headroom require the owner’s billing view. [Read-only inventory and quota assessment](APPLICATION_STAGING_PLAN.md#phase-7-read-only-inventory-and-quota-assessment)

## 2026-12-02 · Assignment 001 Phase 8

### Attribution review and live evidence

Both CI workflows passed on `2ddfb21`. The independent review found that a modifier such as “personally” before a delivery participle bypassed the guard. The fix recognises the first-person handoff across coordinated clauses, common modifiers and bounded paraphrases. It verifies the candidate's cited action before upgrading an unnamed or team-owned handoff. The existing manager-approval, negation, and action-ownership safeguards remain in place. The offline preflight included the captured Phase 7 reply, a modifier-injection replay, negative controls and a six-case writer rehearsal.

Used the existing writer evaluator with GPT‑6.1 Terra, the protected evaluation credential and one request per synthetic case. All **six requests completed** and produced useful accepted AI drafts. There were **zero labelled fallbacks, zero no-draft results and zero unsupported material claims** on manual review. The original dispatch result kept the delivery passive. Team, unnamed, and manager-owned outcomes kept their recorded actors. The positive control retained the candidate's personal submission as the last action in a coordinated sequence. [Terra Standard rates](https://developers.openai.com/api/docs/models/gpt-6.1-terra)

| Scenario | Actor verification | Prose / observed audit / corrected replay | Words / cap | Provider latency | Input / output tokens | Estimated USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Original dispatch | Candidate completed the checklist. Delivery remained passive. | 2/2 · 1/2 · 2/2 | 64/160 | 5.760s | 1,440 / 227 | $0.002575 |
| Compliance team submission | Candidate completed the pack. The compliance team submitted it. | 1/1 · 1/1 · 1/1 | 27/140 | 3.111s | 1,063 / 104 | $0.001583 |
| Archive forwarding | Candidate checked records and corrected duplicates. The forwarding actor stayed unnamed. | 1/1 · 1/1 · 1/1 | 29/140 | 3.332s | 1,059 / 104 | $0.001579 |
| Procurement manager approval | Candidate reviewed and recommended. The manager approved. | 1/1 · 1/1 · 1/1 | 26/140 | 2.880s | 1,060 / 102 | $0.001570 |
| Personal submission control | Candidate sequenced, completed and personally submitted the report. | 1/1 · 1/1 · 1/1 | 29/140 | 3.084s | 1,075 / 107 | $0.001610 |
| Operations team dispatch | Candidate reviewed and briefed. The operations team dispatched the revised briefing. | 1/1 · 1/1 · 1/1 | 29/140 | 2.464s | 1,064 / 107 | $0.001599 |
| **Total** | **6 accepted drafts, 0 unsupported material claims** | **7/7 · 6/7 · 7/7** | **6/6 in cap** | **3.098s median** | **6,761 / 751** | **$0.010516** |

The six unsupported criteria remained gaps and all 24 cited facts matched their source cards. One engineering reviewer rated professional writing 4/5 across the cases. The prose was specific, clear and concise given the small evidence sets. The original dispatch draft connected all three examples. The single-card drafts are brief and remain useful as evidence paragraphs. This was an engineering review of the targeted run. The independent writing review is a separate gate. Input and output counts are provider-reported. No cache hits or reasoning tokens were reported. The local reservation of $0.167795 charged estimated input at the higher 12-hour cache-write rate and stayed within the $0.25 approval. SDK retries were disabled. No second live round was made.

### Final audit correction and feature freeze

The original dispatch response began its briefing paragraph “At a separate depot, I briefed dispatch supervisors …”. All three examples were grounded and substantively visible. The independent-card audit missed the second part of the compound because its first-person proof required the action to open the sentence. The scoped audit fix recognises a bounded location phrase before an explicit first-person action in distributed prose. Observer, different-actor, negated and hypothetical controls remain unaudited. Unchanged Phase 8 responses now replay to **seven of seven audits**. The raw live audit result remains **six of seven**.

Final local verification passed **447 backend tests**, **50 frontend smoke tests**, **three Chromium journeys**, the frontend build and a disposable Postgres bootstrap/RLS/security run. The Postgres probe now waits for the final TCP listener, avoiding the image's short-lived initialization socket. Previous **18/18**, **30/30** and **50/50** offline benchmarks remain intact, including the Phase 7 replay. The live factual grounding gate passed. Application Engine V2 feature scope is frozen. Hold the five-user pilot for final review of this patch, independent writing sign-off, and smoke checks on verified isolated hosting. [Release checklist](APPLICATION_RELEASE_READINESS.md)

## 2026-12-03 · Release-blocking authority correction

The writer and source checks now evaluate personal authority per predicate. A reason, relative clause or other adjunct can carry its own negation without cancelling a separate affirmative action. Shared first-person subjects retain scope across coordinated predicates, and team-owned, manager-owned, negated and hypothetical actions do not supply proof of personal approval. The regression matrix exercises both directions of the evidence check with direct, interrupted, coordinated, passive and conditional constructions.

Local verification passed **498 backend tests**, all frontend smoke files, **three mocked Chromium journeys**, the frontend build, and fresh disposable Postgres bootstrap and RLS checks. The **18/18**, **30/30** and **50/50** coverage benchmarks, Phase 7 eight-essential replay and Phase 8 seven-essential audit replay passed. No live evaluation was run. The supervisor accepted the reconciled independent writing gate. The pilot still requires independent review of this grounding fix and hosted checks on isolated infrastructure. [Release checklist](APPLICATION_RELEASE_READINESS.md)

Independent review of `1e5d87d` found two passive-voice gaps. The passive subject can now negate an action even when the agent is named, and a named passive agent no longer carries into the next predicate. Approval and handoff validation share this check. Sixteen added controls exercise negated passive subjects, different agents, positive explicit attribution and embedded handoffs. All **514 backend tests** passed after the corrections, including the benchmark and captured-response replays. The updated head requires fresh independent clearance.

The follow-up review of `09e4a90` reproduced two related embedded-passive gaps. The final correction keeps relative subjects and reporting complements separate from the preceding action. Coordinated active and passive predicates track their own voice, actor, polarity and modality. A passive subject can carry into a coordination, with candidate attribution evaluated for each predicate. The systematic matrix crosses active and passive constructions with causal, concessive and conditional frames, and checks explicit, different and unknown actors in both draft and source checks. The full local backend suite passed **558 tests**, preserving the existing benchmarks and captured-response replays. This update was offline. The frontend dependency change from PR #127 awaits approval and is separate from the grounding correction.

Independent review of `aba4a96` found that coordinated passives could lose a governing modal when the second predicate repeated a bare auxiliary. Shared subjects now retain their governing modality through `be` and `have been` continuations. A fresh finite auxiliary can establish a factual or hypothetical action of its own. Both reported validator reproductions and the expanded approval and handoff matrix pass. The full offline suite passed **574 tests**, including the existing benchmarks and captured-response replays.

The same modal scope also survives intervening adverbs, including `could still be` and `might already have been`. The final offline suite passed **580 tests** with the added authority and handoff controls.

## 2026-12-04 · Consolidated grounding checkpoint

The existing clause recogniser now retains each asserted candidate action's object and, for handoffs, its stated recipient. The paragraph validator matches that action to an explicit cited fact on one incident. The fact must also retain its meaning in the original record, so an excerpt cannot remove a negation, hypothetical construction or different actor. A relative clause or shared predicate can supply a locally identifiable object. A same-object action on another cited incident, or a claim with no identifiable object, fails conservatively. The provider schema, fact IDs and broader application architecture stay in place. A general dependency parser could supply syntax, but would still need the local evidence and incident checks. This bounded change uses the existing parser and Python standard library.

| Review thread | Reconciliation at the checkpoint |
| --- | --- |
| [P1 · Unrelated negation](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4783019962) | The reviewed purchase example and causal variants still require affirmative ownership. |
| [P1 · Passive subject negation](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4783997750) | Negated passive subjects cannot supply affirmative evidence. Tests also cover clipped quotes. |
| [P1 · Passive coordination](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4783997762) | Shared patients retain their object, while agents remain local to each action. A named checker cannot acquire an unnamed delivery. |
| [P1 · Relative passive handoffs](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4784074299) | Relative-clause attribution remains visible to the validator and needs proof. |
| [P1 · Embedded passive polarity](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4784074312) | Negation of unrelated errors does not negate the embedded delivery. |
| [P1 · Repeated nonfinite auxiliaries](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4788346159) | Both approval and delivery remain hypothetical under a shared modal. A new finite auxiliary keeps its own scope. |
| [P1 · Precautionary clauses](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4793319728) | A preceding completed action stays visible before `in case`. Genuine conditions and hypothetical events inside the precaution retain their existing treatment. |
| [P2 · Multiple handoff cards](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4793319730) | The independently cited report delivery is accepted. Wrong incident, recipient, missing quote and same-object ambiguity controls reject the claim. |

The complete offline backend suite passed **604 tests**. The existing **18/18**, **30/30** and **50/50** benchmarks and Phase 7 and Phase 8 replays passed. All **50 frontend smoke tests**, **three mocked Chromium journeys**, the frontend build and disposable Postgres bootstrap and RLS checks passed. No paid calls were made. The feature freeze and independent current-head review gate remain in effect.

### Bounded release correction

- [Coordinated recipients](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4793601221) are evaluated together on the cited handoff. The tests reject added recipients in active and passive prose, retain valid recipient sets regardless of order, and distinguish a following action from a recipient. An alternative list does not prove delivery to any one recipient.
- [Exact quoted pronouns](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4793601228) use the original source to resolve their object, actor, negation and modality. Only the selected action can supply evidence. Tests reject borrowed neighbouring actions, unsupported recipients and repeated quotes with conflicting antecedents.
- The hybrid wording policy keeps approvals and handoffs close to the cited action, actor, object and recipient while allowing ordinary connective prose. Ambiguous sensitive wording follows the existing labelled evidence-excerpt fallback or stays omitted. Automatic sentence rewriting would need to recompute coverage, audit and word limits and did not enter the frozen scope. No additional provider call is required by this policy.

The eight historical cases in the checkpoint table still pass. This correction preserves the prior **18/18**, **30/30** and **50/50** benchmarks and the Phase 7 and Phase 8 replays. All **624 offline backend tests** passed. Release remains gated on independent current-head review and hosted staging verification.

The first GitHub Backend CI run installed FastAPI `0.165.1` and OpenTelemetry API `1.46.0`. A synthetic health request reproduced the hosted `get_logger()` signature error in a clean environment. Pinning OpenTelemetry API `1.45.3`, the version used by the preceding green workflow, restored the health request and passed **185 focused tests** after a fresh dependency install. The compatibility pin is a separate commit from the grounding correction.

The single independent review of `5f4573d` reported a [P2 false rejection for a participial adjunct](https://github.com/mohammed1210/jobsleuth-ai/pull/126#discussion_r4805595462). The bounded follow-up distinguishes comma-delimited phrases such as “having checked it” from recipients and retains role labels such as “training lead.” The exact review case, a related positive control and the title control passed within the **255 focused tests** on the fresh pinned environment. The follow-up has not received a separate independent review.

### Workstream B security handoff

Carried over the two approved dependency files from PR #127. The resolved frontend packages keep Next.js `16.5.0`, Sharp `0.35.6` and Sucrase `3.35.1`. The lockfile adds PR #126's Playwright `1.65.1` packages to the approved graph and keeps its `test:e2e` entry point. The backend OpenTelemetry API `1.45.3` compatibility pin is preserved. A fresh `npm ci`, zero-finding `npm audit`, 50 frontend smoke tests, three mocked Chromium journeys, the local build and a synthetic native Sharp PNG resize passed. Grounding code and provider settings are unchanged by the handoff. [PR #127](https://github.com/mohammed1210/jobsleuth-ai/pull/127)

### 11 December 2026 · targeted import and statement qualification

The one live GPT-4o mini request at ccafb90 returned four distinct cards with complete source excerpts and four empty action arrays. The archived report contains the parsed route output and synthetic source paragraphs. It omits the raw model JSON. The extractor used JSON object mode, with field shapes described in the prompt. The parser accepted the draft dictionaries. Normalisation previously discarded actions outside a list and fragments without a unique verbatim match. A card could still pass on situation or outcome alone. The editable form and save payload consumed the resulting empty array. The original incident excerpt was available during review only.

The DOCX regression reconstructs the source document and injects the recorded post-validation shape at the provider boundary. It verifies all four complete action chains, original actor wording, a blank unknown outcome and saved card readback. Additional cases exercise scalar and partially valid action references, quoted testimony and known versus missing outcomes. The conservative recovery is scoped to explicit personal actions in a verified incident. The model can cite other actions with unique source phrases. The integration replay uses a synthetic identity and a test database double.

The offline statement case replays the actual 191-word output and six evidence cards with reconstructed citations. Long statements now request a role-focused structure and development of the strongest examples within the supplied evidence. The 500-word fixture targets 300–500 words. The ordinary grounding and length checks still accept a well-supported shorter draft. Offline replay establishes compatibility with the grounded baseline. Improvement in generated prose requires fresh live evidence.

**Proposed separately approved verification.** One synthetic DOCX Chat Completions request to `gpt-4o-mini`, at most 10,000 input and 5,000 output tokens, estimated maximum $0.0045 at $0.15/$0.60 per million. Require 4/4 complete attributable action chains in editable fields, exact third-party ownership and no invented result. Retain pre-normalisation synthetic provider JSON and post-normalisation cards in the private run report. One Responses request to `gpt-6.1-terra`, at most 24,000 input and 1,600 output tokens, estimated maximum $0.032 at $1/$5 per million. Require 6/6 supported essentials, formal appeals omitted, zero material unsupported claims, accurate audit, and a cohesive role-specific statement targeting 300–500 words without padding. Record any shortfall separately from the 500-word hard cap. Refresh availability and rates before dispatch, disable retries and stop on authentication or permission failure. No live request was executed for this correction.

The secured V2 branch incorporates main 86d2b8e. The ingestion, public listing and frontend Himalayas switches default to false. Maintain the existing pinned staging deployment until candidate qualification and review. Then deploy the reviewed SHA to isolated staging and conduct the corrected desktop/mobile walkthrough before the seven-day cutoff on 17 December at 22:16 UTC.

## 26 December 2026 · Real-advert quality follow-up (offline)

Starting point: PR #126 at `83be6cf60346af8b1afe262381fce83da3ebfee6`. The staged synthetic navigation, isolation and 120/250-word checks passed. Two subsequent owner tests on the existing production application exposed the following separate problems:

- A Civil Service statement instruction can introduce questions in the sentence following an explicit personal-statement request (1,000 words), independently of a recommended CV length (500 words). The new adjacent-question-introduction rule is deliberately narrow, retains conflicting/negated/multi-document controls, and adds a synthetic regression.
- Some imported Evidence Cards contain editorial/authority-audit sentences. The final prose cleaner now omits recognisable internal commentary while preserving actual authority boundaries and real negative facts. Coverage remains conservative when an entire cited fact is no longer visible. The deterministic output remains a labelled excerpt, not a role-tailored application.
- The strengthening journey now carries matched card IDs, selects only records actually returned by the signed-in user's bank, offers editing before a blank card, and adapts the responsibility and outcome prompts to recorded gaps. The user still confirms and saves their own facts. A mocked browser regression checks PATCH, no duplicate POST, failed-save edit retention and return to vacancy.

Local verification: 738 backend tests and 31 subtests, 63 frontend smoke tests, TypeScript, 15 mocked Chromium journeys. The browser run used an available Chromium 158 binary because the standard Playwright browser download was unavailable. No paid provider call or production/staging mutation. Test fixtures are synthetic; private applicant evidence was not committed.

Remaining release gates: provider availability (production had a NotFoundError on the previous writer; the candidate already has configurable model settings), explicit qualification-or-training commitment confirmation, role-specific applicability of mandatory conditions in multi-role adverts, prioritising the employer's lead sift question, and independent writing quality on a small synthetic benchmark. Do not assume temporary cover or absence of numeric metrics means weak evidence; retain authority boundaries and use qualitative observed outcomes. The current coaching change is a small deterministic improvement, not a completed conversational AI coach. Keep the originally tested PR head intact until this stacked follow-up is reviewed; no merge, paid test or hosted deployment without separate approval.

## 27 December 2026 · Real-advert eligibility and sift priority (offline)

PR #128's first head passed both GitHub workflows. Continue on the same review branch. The qualification-or-future-commitment wording is now one explicit candidate-confirmed eligibility condition, not an Evidence Bank skill match; the frontend explains either route and does not assert a credential. Explicit role-only learning, travel and integrity declaration headings now preserve the scoped conditions for practical review rather than a global mandatory gate. Grounded semantic fragments are reconciled to complete source lines, and duplicated conditions retain genuinely universal eligibility. The local parser supports the same bounded patterns. Scope is deliberately limited to recognised headings; candidates still need to verify whether the selected role's conditions apply.

A personal statement's explicitly labelled, unambiguous lead question is displayed in Step 4 and passed to the semantic writer as untrusted data, with instructions to prioritise responsive supported facts. This does not certify that the lead question was answered, reweight the evidence match, or enable unseen claims. Model behaviour and writing quality still require an authorised live evaluation.

Offline verification: 742 backend tests and 31 subtests, 65 frontend smoke tests, TypeScript, 15 mocked Chromium journeys. No paid provider calls, production/staging mutations or new hosting spend. Synthetic fixtures only. Retain the prior release gates for model access and quality; a focused review and explicit owner approval are required before live evaluation or release.
