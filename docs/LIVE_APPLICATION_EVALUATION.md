# Live Application Engine evaluation

## Round A · bounded, blind writer comparison

Compare the same clinic cover letter, 100-word rail supervisor supporting statement and Civil Service criteria response. Each fixture has three supported essentials and an unsupported criterion. Both models receive the same criterion evidence plan and reasoning setting. Two reviewers score the same anonymised outputs before the coordinator reveals the model key.

The owner approved this six-request round at a USD 5 estimated ceiling. It uses the dedicated evaluation-project HTTP secret `JOBSLEUTH_EVAL_OPENAI_API_KEY` scoped to `api.openai.com`. Before running live, verify that the active environment status lists the binding and grants that host, and check presence in the runner process without displaying the value. The runner defaults to mocks.

```sh
python -m backend.scripts.evaluate_application_engine \
  --model gpt-6.1-terra,1,5 --model gpt-5.2-2025-12-11,1.75,14 \
  --max-estimated-usd 5 \
  --output /tmp/jobsleuth-writer-manifest.json \
  --blind-output /tmp/jobsleuth-writer-review.json
```

Add `--allow-live-api` for the approved run with the dedicated key. On an HTTP 401 or 403, the runner stops the matrix and reports the status and dispatch count without including the provider response. Use a separate private output directory for each run. Give reviewers only the blind review file. The manifest maps sample IDs to models and contains the provider outcome, latency, token counts and cost estimate. Keep it and the runner's model-labelled standard output private until scoring is complete. Fallback excerpts stay out of the writing score.

| Dimension | Scoring method |
| --- | --- |
| Professional writing | Rate natural phrasing, clarity, tone and coherence from 1 to 5. |
| Role relevance | Rate how specifically the prose connects the candidate's actions to the advertised job from 1 to 5. |
| Completeness | Rate whether the result is coherent, contains a substantive body and reads like the requested document from 1 to 5. |
| Substantive coverage | For each genuinely supported essential, record covered, partial or omitted. Cite the precise text. Absent criteria get no coverage credit. |
| Grounding | Check every material claim against the source cards. Count claims checked and list any unsupported or overstated qualification, authority, achievement, quantity or outcome. |
| Word cap | Verify the visible word count against the fixture's limit. Compare the count with the manifest after unblinding. |

Use 1 for unusable, 3 for substantial edits and 5 for submission-quality language subject to factual review. Reconcile scorer disagreements against the advert and evidence before revealing the key. Report AI success, labelled fallback and no draft as separate outcomes. Every request, including a failed or rejected generation, counts toward latency and cost. Report all three observed latencies per model and their median since this sample cannot establish a reliable percentile. Use provider-reported input and output token usage and the dated prices. Missing usage is unknown. Exact prose markers and runtime audit flags are diagnostics for human review.

Proposed writer gate for final review requires all three accepted AI drafts, at least 90% independent substantive coverage across the nine supported essentials, zero material grounding failures, and every draft within its word cap. Require a median of at least 4 for each writing dimension, subject to owner acceptance of measured latency and cost. These are pilot selection criteria for a small synthetic sample.

## Candidate models and cost assumptions

GPT-6.1 Terra is the cost-first candidate and OpenAI's recommended replacement for GPT-5 mini, which is scheduled to retire on 11 December 2026. GPT-5.2 is the higher-priced writing challenger. Choose a release writer only after blind scoring and a staged smoke check. The backend can select the approved writer through `OPENAI_APPLICATION_MODEL`. Recheck model availability and current standard rates before running. [Terra model and prices](https://developers.openai.com/api/docs/models/gpt-6.1-terra) · [GPT-5.2 model and prices](https://developers.openai.com/api/docs/models/gpt-5.2) · [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations)

| Model | Standard USD per million input / output tokens | Example USD per 1,000 writer requests |
| --- | ---: | ---: |
| GPT-6.1 Terra | 1.00 / 5.00 | 8.50 |
| GPT-5.2 | 1.75 / 14.00 | 20.13 |
| GPT-4o mini for extraction and matching | 0.15 / 0.60 | 2.10 per 1,000 two-stage journeys |

Writer examples assume 3,500 input and 1,000 output tokens including reasoning. The two-stage journey example assumes 2,500 input and 750 output for extraction, and 4,500 input and 1,000 output for matching. A one-pass journey would be approximately USD 10.60 per 1,000 with Terra or USD 22.23 with GPT-5.2 under those assumptions. These figures exclude infrastructure, repeat runs, taxes and any cache adjustments. Scale operating estimates by observed usage, retries, fallback requests and the expected customer journey mix. [GPT-4o mini model and prices](https://developers.openai.com/api/docs/models/gpt-4o-mini)

The six-request writer envelope reserves at most USD 0.2892 at the listed uncached Standard rates and per-request caps of 24,000 estimated input tokens and 1,600 output tokens. The estimator uses UTF-8 bytes plus protocol headroom. Live reports estimate Standard charges from returned token counts and record cached and reasoning detail. Billing, cache writes and any account pricing should be reconciled against the dedicated evaluation project. The local reservation is an estimate. Use an approved project spend alert or limit. The client uses the Standard service tier, no SDK retries and a 45-second request timeout.

## Phase 4 museum rehearsal

The museum visitor services fixture couples office administration and telephone enquiries into one essential. Separate genuine cards prove the two components and a lookalike card explicitly disclaims both. Two other essentials have direct evidence. The offline rehearsal now verifies strong matching, substantive prose and audited coverage for all three essentials. Run the real endpoints together after separate approval. Inspect extraction source fidelity, confirmed eligibility, semantic rankings, final prose and the audit. Record each stage's provider or fallback and verify that the compound prose keeps both episodes distinct.

```sh
python -m backend.scripts.evaluate_application_journey --scenario administration \
  --chat-model gpt-4o-mini,0.15,0.60 --writer-model gpt-6.1-terra,1,5 \
  --max-estimated-usd 1 --output /tmp/jobsleuth-journey-review.json
```

The Phase 4 museum-only rehearsal was offline. The expanded proposal below covers the next live round. The writer approval applies only to Round A.

## Phase 5 proposal · four-scenario journey

The expanded runner defaults to four synthetic vacancies spanning administration, Civil Service, education and private-sector dispatch. It calls the real extraction, Evidence Bank read, analysis and writer endpoints in process. The Evidence Bank uses a synthetic store and account, including a foreign-owner decoy and a profile-only row. Analysis retrieves and ranks cards, calls the semantic matcher only for ambiguous criteria, and passes returned evidence links to the distributed planner and writer. The teaching vacancy has an unmet mandatory qualification, so the runner suppresses writing even if an upstream model misses the gate. Civil Service appeals and powered lifting equipment are deliberately unsupported. Two compound cases require distinct cards.

Run the offline rehearsal from the repository root with no live flag:

```sh
python -m backend.scripts.evaluate_application_journey \
  --chat-model gpt-6.1-terra,1,5 --writer-model gpt-6.1-terra,1,5 \
  --max-estimated-usd 0.50 --output /tmp/jobsleuth-journey-review.json
```

**Proposed live approval** covers only these four scenarios, one pass, and **11 requests at most**. Use Terra for the Chat Completions extraction and matching adapters and the Responses writer. The public model catalog lists both endpoints and structured outputs. Earlier live results establish writer access in the evaluation project. Extraction JSON mode, strict matching schema, and access with the dedicated credential still require the approved live round. GPT‑6 Luna is the economical extraction/matching replacement candidate when a later comparison is approved. [Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) · [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [Chat Completions reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

| Stage | Maximum requests | Estimated input cap per request | Output cap per request |
| --- | ---: | ---: | ---: |
| Extraction | 4 | 24,000 | 1,200 |
| Batched semantic matching | 4 | 24,000 | 2,000 |
| Application writing | 3 | 24,000 | 1,600 |
| Evidence retrieval, eligibility, planning and audit | 0 | 0 | 0 |

At published Standard rates of $1 input and $5 output per million tokens, the maximum estimates are 264,000 input and 17,600 output tokens, costing **$0.352** at uncached rates or **$0.418** if all input were billed at the published 30-minute cache-write rate. The proposed total authorisation ceiling is **$0.50**. The runner estimates input conservatively from request bytes and headroom and uses provider-reported usage for observed cost. Use the dedicated protected evaluation key and isolated project controls. SDK retries are disabled, provider requests use Standard processing and have a 45-second timeout, and the whole matrix stops on HTTP 401/403. The approved invocation would add `--allow-live-journey` to the command above.

Inspect the manifest in this order. Check verbatim source support and mandatory credential classification in extraction. Check correct confirmation, blocked and unconfirmed behaviour. Verify that retrieval and top matches select the expected cards. Check independent compound episodes and all visible claims against source cards, then reconcile independent criterion ratings with audit tags. Record draft word limits, provider and fallback reasons, per-stage latency, token usage and cost. Exact prose markers and valid citations are diagnostics. A reviewer still checks factual entailment. Evaluate at least 90% supported-essential coverage, zero material unsupported claims, zero critical eligibility errors or cross-account exposure, and explicit labels for every fallback. Stop the pilot gate on any breach.


### Phase 6 disposition

The owner approved one pass under the Phase 5 limits. The existing runner made six successful provider requests at an estimated $0.009884 on `cc92810`. It dispatched zero writing requests because shortened eligibility labels broke the fixture-answer binding. Model extraction also split two independently worded compound criteria. Captured extraction output now drives a non-chargeable regression through the corrected path. Downstream model stages in that replay use mocks. The live phase produced no drafts to rate or audit. A corrected live pass requires fresh approval even though the first pass used fewer than eleven calls. [Phase 6 journey scorecard](ENGINEERING_LOG.md#2026-12-01--assignment-001-phase-6)

### Phase 7 disposition

The corrected one-pass run on `f077a12` completed ten requests at an estimated **$0.020934**. The evaluated app accepted three AI applications and blocked the teaching vacancy. Independent criterion checks and the application's audit both found 8/8 supported essentials. One dispatch sentence assigned a passive delivery outcome to the candidate. The release candidate rejects that wording, shows a labelled fallback if rejection leaves a strong essential out, and accepts a source-faithful edit in offline replay. The captured Civil Service semantic response explicitly returned an empty match list for unsupported formal appeals. The validator made no rejections in that batch, and deterministic analysis retained the gap. Any further charged verification requires fresh approval. [Live scorecard and regression details](ENGINEERING_LOG.md#2026-12-02--assignment-001-phase-7)


### Phase 8 disposition

A single approved Terra writer pass evaluated the original dispatch case and five synthetic attribution controls. All six drafts were accepted and manually checked for factual grounding, with zero unsupported claims and no fallback. The pass cost an estimated $0.010516. A location-first briefing caused a live audit false negative. The final scoped audit fix now credits all seven essentials when replaying the exact same captured outputs offline. Feature scope is frozen, and further API requests require explicit approval. [Attribution results](ENGINEERING_LOG.md#2026-12-02--assignment-001-phase-8)
