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

## Round B · separate extraction-to-draft journey

The museum visitor services fixture couples office administration and telephone enquiries into one essential. Separate genuine cards prove the two components and a lookalike card explicitly disclaims both. Two other essentials have direct evidence. The offline rehearsal now verifies strong matching, substantive prose and audited coverage for all three essentials. Run the real endpoints together after separate approval. Inspect extraction source fidelity, confirmed eligibility, semantic rankings, final prose and the audit. Record each stage's provider or fallback and verify that the compound prose keeps both episodes distinct.

```sh
python -m backend.scripts.evaluate_application_journey \
  --chat-model gpt-4o-mini,0.15,0.60 --writer-model gpt-6.1-terra,1,5 \
  --max-estimated-usd 1 --output /tmp/jobsleuth-journey-review.json
```

This command is offline. `--allow-live-journey` additionally requires separate approval for at most three requests, a dedicated key, explicit model rates and a budget. The writer approval applies only to Round A. GPT-4o mini is scheduled to retire on 14 January 2027. Use the existing model only while available for the separately authorised baseline. OpenAI lists GPT-6 Luna as its replacement. Verify the candidate with the actual chat adapter and its structured-output parameters before setting `OPENAI_VACANCY_MODEL` for a release. [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations) Output caps are 1,200 tokens for extraction, 2,000 for matching and 1,600 for drafting. The provisional reservation at the listed rates is at most USD 0.04112. If the combined compound remains unaddressed, report the limitation even when the other criteria and safeguards check out. Reviewers should also verify that separate episodes have not been merged into a fabricated joint achievement.
