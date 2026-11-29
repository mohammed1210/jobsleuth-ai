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

## Optional live evaluation

After approval for API costs, supply a dedicated evaluation key through `JOBSLEUTH_EVAL_OPENAI_API_KEY` and run `python -m backend.scripts.evaluate_application_engine --allow-live-api --sector 2`. This mounts only the analysis and draft routes, uses synthetic fixtures, and evaluates one advert against two candidates. The report includes actual providers so a fallback cannot be mistaken for a model result. The opt-in guard was tested without a key. No live model was called.
