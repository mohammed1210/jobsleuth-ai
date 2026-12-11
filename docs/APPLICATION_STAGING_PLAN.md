# Isolated JobSleuth staging plan

This configuration is for the Application Engine V2 branch and its reviewed commit. No hosting resources were provisioned. Read-only inventory found the Railway `job-sleuth` project with a production environment, the Vercel `jobsleuth-ai` project without a custom staging environment, and one JobSleuth Supabase project. No existing combination was verified as isolated. Reuse the hosting workspaces if authorised and within quota. Create or select distinct staging targets and a disposable Supabase project before supplying any credentials.

## Target configuration

| Control | Railway API | Vercel frontend | Supabase database and Auth |
| --- | --- | --- | --- |
| Scope | `staging` environment and a dedicated `jobsleuth-staging` API service. Start with one replica, one EU region, zero volumes, zero cron jobs. | `jobsleuth-staging` project, Preview deployments with Deployment Protection. Use an internal approved member or an automation bypass scoped to this project. | Fresh disposable project in a nearby EU region, with a distinct project ref, signing keys, and test-only Auth identities. |
| Source | Same reviewed SHA as frontend. Branch `codex/application-engine-v2`. Root `backend`. Apply the documented settings in `backend/railway.toml`; when a config path is required set `/backend/railway.toml` explicitly. | Same SHA, Next.js preset, root `frontend`, `npm ci`, `npm run build`, Node.js 24. Use a manually scoped Preview deployment from the selected commit, with preview-only variables. | Use the reviewed schema from the branch. Do a fresh bootstrap without cloning production or copying customer data. |
| Runtime | Python 3.11. Build `pip install -r requirements.txt`. Start `uvicorn main:app --host 0.0.0.0 --port $PORT`. Health `/health`, timeout 300 seconds. Let Railway supply `PORT`. | Choose a stable protected `jobsleuth-staging*.vercel.app` preview URL. Pin that exact URL in the API configuration and Auth settings. | Apply [fresh project bootstrap](../ops/supabase/fresh_project_bootstrap.sql), then [schema verification](../ops/supabase/verify_fresh_project.sql). Verify RLS and Auth against the fresh project. |
| Routing | Use a dedicated `jobsleuth-staging*.up.railway.app` hostname. Set only the exact preview Origin. Require valid staging Auth tokens on private routes. | Keep production assignment and production domains unused. Deploy the staging project with Preview scope and avoid promotion. Keep ordinary production project env vars out of staging. | Site URL equals the protected preview origin. Allow its exact `/auth/callback` redirect. Enable email/password sign-in for pre-created users and disable public signup. Leave external OAuth and SMTP unset. |

Set the preview alias before wiring Auth and CORS. The application uses the same staged API configuration for browser requests. If the alias changes, update the Vercel build variable, Railway allowlist and Supabase redirect together. Confirm that the paired deployment SHAs match before emitting any synthetic requests. [Railway configuration](https://docs.railway.com/guides/config-as-code) · [Vercel protection](https://vercel.com/docs/deployment-protection) · [Supabase redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls)

### Railway staging variables

```dotenv
ISOLATED_STAGING=true
NIXPACKS_PYTHON_VERSION=3.11
SUPABASE_URL=https://<disposable-project-ref>.supabase.co
SUPABASE_KEY=<staging publishable or anon key>
SUPABASE_SERVICE_ROLE_KEY=<same staging project's backend-only service role key>
FRONTEND_URL=https://jobsleuth-staging-<preview-id>.vercel.app
ALLOWED_ORIGINS=https://jobsleuth-staging-<preview-id>.vercel.app
OPENAI_APPLICATION_MODEL=gpt-6.1-terra
OPENAI_VACANCY_MODEL=gpt-6.1-terra
BILLING_CHECKOUT_ENABLED=false
ENABLE_DEBUG_ROUTES=false
SCRAPE_PROVIDER=off
FEATURE_SCRAPE_INTERNAL=false
```

Keep `OPENAI_API_KEY` absent during hosted smoke. Binding a staging-only provider key for any later charged run requires new approval and scoped spend controls. Keep all Stripe, webhook, email, and ingestion credentials absent. The protected Cloud evaluation credential stays in Cloud for authorised runner use. The service role belongs only in Railway. `ISOLATED_STAGING` removes the generic Vercel/GitHub preview-origin exceptions on that backend.

### Vercel Preview variables

```dotenv
NEXT_PUBLIC_BACKEND_URL=https://jobsleuth-staging-<api-id>.up.railway.app
NEXT_PUBLIC_SUPABASE_URL=https://<disposable-project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_KEY=<same staging publishable or anon key>
NEXT_PUBLIC_SITE_URL=https://jobsleuth-staging-<preview-id>.vercel.app
NEXT_PUBLIC_FEATURE_AI_FIT=false
NEXT_PUBLIC_FEATURE_RESUME_TOOLS=false
```

These values can be in the browser bundle. Leave Stripe public values unset. Store the Vercel automation bypass only as a secret in the smoke runner, scoped to the protected preview. Do not send the bypass header to Railway or Supabase. [Vercel automation bypass](https://vercel.com/docs/deployment-protection/methods-to-bypass-deployment-protection/protection-bypass-automation)

### Synthetic identity and evidence seed

Create two confirmed test identities in the isolated Auth project through its administrator interface. Use unique random passwords in the test secret store and reserved addresses such as `jobsleuth-smoke-a@example.test` and `jobsleuth-smoke-b@example.test`. Do not send mail. Seed one manual Evidence Bank example per owner using the authenticated evidence endpoint, with each user's verified staging token.

| Owner | Card title | Situation | Candidate action | Outcome |
| --- | --- | --- | --- | --- |
| A | Staging smoke dispatch records | The depot was checking the handover log. | I reviewed dispatch records and identified a missing transfer. | The dispatch team reconciled the transfer before handover. |
| B | Staging smoke pupil attendance | The attendance lead was preparing a term review. | I reviewed pupil attendance records and flagged unexplained entries. | The attendance lead followed up with families. |

After a separate pilot approval, pre-create five distinct pilot identities with synthetic data only. Keep the two smoke identities out of enrolment. Disable public signup and keep payments inactive. The current pilot excludes CV and evidence imports, AI fit and resume tools. Isolated staging suppresses their provider requests even when the core Apply adapter has a configured key. [Release gates](APPLICATION_RELEASE_READINESS.md)

## Hosted smoke and sign-off

The staging-only smoke tool checks the preview protection and presentation route, health, exact CORS, anonymous denial, two-account Auth and Evidence Bank isolation, denial of a cross-account update, a mandatory teaching credential stop and a labelled, within-cap deterministic application. It rejects redirects, requires dedicated staging hostnames and refuses to run without the backend's isolation marker and confirmation that provider and Stripe credentials are absent.

Set `STAGING_BACKEND_URL`, `STAGING_VERCEL_URL`, `STAGING_SUPABASE_REF`, `STAGING_SUPABASE_PUBLISHABLE_KEY`, `STAGING_VERCEL_BYPASS`, and `STAGING_SMOKE_{A,B}_{EMAIL,PASSWORD}` in the isolated test runner. Verify the Supabase project ref and both URLs against the staging dashboards before executing. Run from the checked-out repository root:

```sh
python -m backend.scripts.smoke_staging_application
```

The HTTP smoke was verified offline against actual FastAPI routes and fake hosting/Auth responses. Once hosting is approved, run it after every staged pair and before enrolment. Record status and commit only. Also run the checked-in mocked Chromium journeys and perform a protected-browser sign-in, sign-out and account-switch walkthrough using the two test identities on that exact Vercel preview. Verify the empty/new owner draft state, unavailable billing and visible fallback label. Keep traces, cookies and tokens out of shared logs. The hosted run awaits verified isolated targets.

## Cost estimate and approval

| Resource | Estimated incremental cost for a small staging run |
| --- | --- |
| Railway single replica | At illustrative averages of 0.25 GB RAM and 0.10 vCPU, ~$4.50 per 30 days or ~$1.05 for seven days before egress. An existing workspace's unused included usage may cover it. A new eligible Hobby subscription starts at $5/month and Pro at $20/month. Confirm workspace allowance and set a usage alert before provisioning. |
| Vercel protected preview | Potentially $0 incremental under an existing eligible Pro team and usage credit, with no new paid seats or add-ons. A new Pro team starts at $20/month for one paid seat. Hobby is restricted to non-commercial use. |
| Disposable Supabase | $0 at Free plan quotas if an active project slot is available. An added Micro project under an existing Pro organisation can start around $10/month beyond available compute credits. A separate Pro organisation starts at $25/month. |
| Model calls | $0 for the hosted smoke. Any future live provider verification requires separate approval and an explicit model budget. |

For a new eligible Railway Hobby and Vercel Pro setup with an available Supabase Free slot, the illustrative fixed minimum is $25/month before overage. A new Railway Pro and Supabase Pro combination with Vercel Pro starts around $65/month. Reuse can bring the incremental spend to zero within existing allowances. Current subscription headroom was unverified. No purchases or upgrades were made. [Railway pricing](https://docs.railway.com/pricing) · [Vercel pricing](https://vercel.com/pricing) · [Supabase pricing](https://supabase.com/pricing)

## Rollback and cleanup

1. Stop staging enrolment and block preview access. Record the failed and last-known-good frontend/API SHAs, model settings and test result. Leave production targets outside the operation.
2. Restore the known-good protected preview and Railway staging build as a pair. Set the exact preview origin and callback again. For provider-only trouble, remove the staging key and verify the labelled fallback or explicit no-draft path. Check model retirement dates before restoring any former model.
3. Re-run the hosted smoke with provider and payment keys absent. Verify owner scope and draft recovery before reopening staging.
4. When the authorised pilot ends, revoke test sessions and bypass access, rotate/revoke staging-only keys, and retire synthetic accounts and records. With approval for deletion, remove the disposable Supabase project and stale Vercel previews, and stop the Railway staging service. Confirm no resources remain billable and retain only aggregate validation results.

## Phase 7 read-only inventory and quota assessment

| Provider | Verified account state | Safe reuse and owner action |
| --- | --- | --- |
| Railway | The workspace `mohammed1210's Projects` has four projects. `job-sleuth` has only a `production` environment and service `jobsleuth-ai`. `vivacious-embrace` is a production ingestion worker, `welcoming-manifestation` is a production Postgres service, and `propnexus-backend` is outside this product. The connected inventory exposes neither billing plan nor included-credit headroom. | Reuse the workspace only. The owner should confirm one available service/environment slot and at least **$1.05 plus egress** in unused included resources for an illustrative seven-day staging window. Approve a clean staging environment/service created with synthetic-only variables. Avoid copying a production environment or switching an existing service. |
| Vercel | The `mohammed-abbas-projects-8ab7e126` team has one matching project, `jobsleuth-ai`, with Preview Deployment Protection enabled. It has no custom environments and reports a custom-environment allowance of zero. Team metadata omitted the plan. Billing-charge lookup returned `costs_not_found`, which leaves spend and usage headroom unverified. | Reuse the team and ordinary protected Preview capability, subject to plan entitlement, using a separate `jobsleuth-staging` project with its own preview variables. The owner should confirm commercial-use eligibility, project/build headroom, automation bypass and no additional paid seat. Standard Preview does not require a custom-environment slot. |
| Supabase | The linked organisation is **Free** with **2/2 active project slots** occupied by `jobsleuth-ai` and `Propnexus`. Both are healthy and outside staging. The owner/administrator limit applies across Free organisations. | No database or Auth project is available to reuse. The owner can identify an already-authorised disposable project, free a slot by retiring an unrelated project after separate approval, or approve a separate paid staging project. Do not pause or reuse either active database. |

**Incremental cost remains conditional.** An existing Railway/Vercel subscription can cover their staging components if the owner confirms quota headroom. Hosted staging at $0 is currently blocked by the Supabase slot limit and unverified hosting allowances. A paid disposable Supabase project can add about **$10/month** on an existing eligible Pro organisation with exhausted compute credits, or **$25/month** for a separate Pro organisation. No eligible Pro Supabase organisation was visible. The practical zero-cost path today is continuing local/disposable validation until an isolated Free slot is authorised. [Railway plan and usage pricing](https://docs.railway.com/pricing/plans) · [Vercel plan pricing](https://vercel.com/pricing) · [Supabase Free quotas](https://supabase.com/docs/guides/platform/billing-on-supabase)
