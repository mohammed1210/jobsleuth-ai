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
