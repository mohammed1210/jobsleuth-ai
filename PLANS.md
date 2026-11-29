# Application Engine V2 delivery plan

| Workstream | This branch | Follow-up evidence needed |
| --- | --- | --- |
| Foundation | Baseline, contributor guidance, programme goals and shared log | Establish pilot release criteria from customer feedback |
| Automated evaluation | 20 synthetic candidates, 50 synthetic advert variants, six hand-labelled multi-essential roles, offline API benchmarks and mocked Chromium journeys in CI | Broaden credential and hard-gate labels. Improve the measured 14/18 end-to-end prose coverage |
| Evidence lifecycle (#116) | Show loaded and analysed card counts. Refresh on focus/visibility, keep the old analysis with a stale warning, and require explicit reanalysis | Measure usability during a pilot with isolated test accounts |
| Transfer and compound matching (#118) | Reuse a shared deadline support check and handle an explicitly offered office-administration alternative | Validate other credential/experience phrasings and semantic recall against expanded labels |
| Application drafting (#106) | Preserve text and provenance per application component, revoke stale requests, and check final prose before reporting coverage | Evaluate prose quality, evidence relevance, grounded achievement claims, and coverage in multi-criterion live drafts |
| Release confidence | Exercise account switching and signed-out state with mocks and retain existing backend regressions | Verify database RLS against a fresh isolated project in CI and review live evaluation results before external testing |

Use existing FastAPI handlers and evidence schemas as the integration boundary. Revisit evidence retrieval or semantic orchestration once the benchmark identifies reproducible failures that current scoped references and safeguards cannot address.
