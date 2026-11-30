# Bounded live application writer evaluation

## Offline rehearsal

Run from the repository root in an isolated environment with no production credentials.

```sh
python -m backend.scripts.evaluate_application_engine \
  --model synthetic-a,1,2 --model synthetic-b,2,4 \
  --output /tmp/jobsleuth-synthetic-review.json
```

This rehearsal uses synthetic rates and responses for six comparisons. The real writer's evidence planner, structured-output validation and application quality checks still run. The mocked response uses only the planner's approved criterion-specific facts. Usage and cost based on billed tokens remain blank. The optional packet contains only synthetic inputs' resulting prose and diagnostics.

## First authorised live round

1. Choose two models supporting the existing Responses API structured-output and reasoning options. Record model snapshots when available and verify their input and output prices at approval time.
2. Use a separate evaluation project with an approved spend alarm or limit and a dedicated key in `JOBSLEUTH_EVAL_OPENAI_API_KEY`. Supply explicit model rates and the approved estimated-dollar ceiling. For example, after populating the three shell variables from the approval record:

   ```sh
   python -m backend.scripts.evaluate_application_engine --allow-live-api \
     --model "$JOBSLEUTH_EVAL_MODEL_A" --model "$JOBSLEUTH_EVAL_MODEL_B" \
     --max-estimated-usd "$JOBSLEUTH_EVAL_MAX_USD" \
     --output /tmp/jobsleuth-live-writer-review.json
   ```

3. Compare the same three cases for each model: a clinic cover letter, a held-out 100-word rail supervisor supporting statement and a Civil Service criteria response. Each uses three supported essentials and one labelled gap. Extraction and matching are held constant through labelled reference evidence. Both models receive the same source plan. Note whether a compressed response preserves the action, outcome and authority needed for each criterion. Authentication is mocked, and only the application writer route is mounted.
4. Inspect actual provider, fallback reason, wall-clock and provider latency, input/output tokens, cached and reasoning-token details, and estimated cost at the supplied rates. Reservations use a UTF-8 byte estimate plus protocol headroom. Limits are six requests, 24,000 estimated input tokens and 1,600 output tokens per request, with SDK retries disabled and a 45-second per-request timeout. The estimate is a local control, not a provider billing guarantee. Missing usage is recorded as unknown.
5. Review drafts independently of model names with two reviewers. Score each dimension from 1 to 5. A 1 denotes unusable output, 3 denotes useful output needing material edits, and 5 denotes professional output requiring only a factual check. Record the exact phrases that justify each score.

| Dimension | Review standard |
| --- | --- |
| Grounding | Check every material qualification, duty, decision, outcome and number against the supplied facts. Mark any unsupported claim and any change in who did the work. |
| Coverage | Mark each essential as substantively addressed, partial or omitted in the final prose. Treat exact markers and audit links as evidence for review. |
| Role relevance | Check the link between each example and the target role. Flag generic praise and unsupported motivation. |
| Professional quality | Assess natural phrasing, coherence, specificity and readability. Check the role-appropriate opening and closing for letters and the situation, action and result for behaviours. |
| Readiness | Confirm the actual word limit, suitability for the requested document, and the severity of any remaining edits. |

Exclude deterministic fallbacks from model prose scores and report the fallback rate separately. Report verified material claims and independently assessed supported-essential coverage by model, together with latency and costs. Investigate every fabrication and prioritise a model only after reviewing all cases. Three cases support an initial decision about whether to widen the study. Live extraction, semantic retrieval and performance on a pilot population require separate evaluation.

The comparison runner defaults to offline. No chargeable run has been performed.
