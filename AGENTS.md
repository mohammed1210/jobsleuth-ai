# JobSleuth engineering

- Read [GOALS.md](GOALS.md), [PLANS.md](PLANS.md) and the [engineering log](docs/ENGINEERING_LOG.md) for the Application Engine work.
- Use an isolated branch and synthetic candidate and vacancy data. Keep billing, ingestion, and deployment changes outside the Application Engine branch.
- Run backend pytest, frontend smoke tests, and the mocked Playwright journey before publishing Application Engine changes.
- Preserve account scope, explicit eligibility confirmation, and evidence grounding at each service boundary. Require an explicit user action for application analysis and drafting.
- Keep automated evaluation offline by default. Use the opt-in live harness only with approval for API costs and a dedicated evaluation key.
- Never use production credentials or databases for this programme. Publish review changes as a pull request without merging or deploying.
