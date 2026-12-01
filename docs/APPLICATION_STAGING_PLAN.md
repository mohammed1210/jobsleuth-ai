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
```

These four values can be in the browser bundle. Leave Stripe public values unset. Store the Vercel automation bypass only as a secret in the smoke runner, scoped to the protected preview. Do not send the bypass header to Railway or Supabase. [Vercel automation bypass](https://vercel.com/docs/deployment-protection/methods-to-bypass-deployment-protection/protection-bypass-automation)

### Synthetic identity and evidence seed

Create two confirmed test identities in the isolated Auth project through its administrator interface. Use unique random passwords in the test secret store and reserved addresses such as `jobsleuth-smoke-a@example.test` and `jobsleuth-smoke-b@example.test`. Do not send mail. Seed one manual Evidence Bank example per owner using the authenticated evidence endpoint, with each user's verified staging token.

| Owner | Card title | Situation | Candidate action | Outcome |
| --- | --- | --- | --- | --- |
| A | Staging smoke dispatch records | The depot was checking the handover log. | I reviewed dispatch records and identified a missing transfer. | The dispatch team reconciled the transfer before handover. |
| B | Staging smoke pupil attendance | The attendance lead was preparing a term review. | I reviewed pupil attendance records and flagged unexplained entries. | The attendance lead followed up with families. |

After a separate pilot approval, pre-create five distinct pilot identities with synthetic data only. Keep the two smoke identities out of enrolment. Disable public signup and keep payments inactive. The current pilot excludes optional provider-backed CV and evidence imports that still depend on the retiring model. [Release gates](APPLICATION_RELEASE_READINESS.md)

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
