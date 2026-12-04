# Billing release and recovery gate

The application defaults to disabled Checkout. This candidate has been exercised with synthetic Stripe responses, signed synthetic events and disposable PostgreSQL. The SQL transaction is a review candidate pending verification of the dedicated project's schema.

## What this candidate guarantees

- Checkout uses the authenticated UUID and one unambiguous server-approved price. A service-role-only reservation serialises the first checkout across backend workers and records the chosen parameters. Customer creation and session creation use distinct Stripe idempotency keys derived from that reservation. A retry after a database outage uses the same Stripe parameters and keys.
- An open Checkout Session belongs to the verified account and customer and is resumed. A live subscription is managed through the account-owned portal. A replacement attempt is allowed after Stripe confirms the previous session expired, or after the matching completed subscription is recorded in a terminal state. An unconfirmed creation can only be retried for 20 hours. Any older unresolved attempt requires reconciliation because Stripe may prune its idempotency key.
- The webhook validates signing and Stripe mode, defers an unsettled checkout event, and evaluates canonical subscription state after delayed payment. The database checks subscription ownership and revision in one transaction. Replaying the same canonical state leaves the revision and timestamp unchanged. An older subscription cannot replace a newer stored subscription. [Stripe idempotency](https://docs.stripe.com/api/idempotent_requests), [Subscription webhooks](https://docs.stripe.com/billing/subscriptions/webhooks)

## Entitlement enforcement

The authenticated `/users/me/plan` route reads the verified user's canonical subscription. With `BILLING_PAID_ACTIONS_ENABLED=true` and a configured provider, the server requires `paid_application_support` for provider-backed `POST /resume/improve` and `advanced_application_support` for provider-backed `POST /cover-letter`. The guard rechecks the authenticated owner's stored plan before constructing the provider client. It returns 401 for unverified callers, 403 for insufficient entitlement and 503 when storage cannot establish an unambiguous subscription. Active and trialing status qualify under the current plan policy.

Keep this flag false until the owner approves the proposed route-to-plan mapping, usage caps and provider data-handling terms. Both routes return their existing deterministic fallback when provider access is disabled or unavailable. Vacancy discovery and the guided Apply endpoints retain their existing access. No public pricing claim should advertise these provider actions before approval.

Quota design and enforcement remain a launch gate. Define the per-plan allowances first. Reserve usage atomically by verified account and operation ID before incurring costs, and define how failed or repeated operations are counted. Use [the Sandbox runbook](SANDBOX_LIFECYCLE.md) for lifecycle acceptance and synthetic provider checks.

## Stripe Sandbox scenarios

Use a dedicated Stripe Sandbox and disposable JobSleuth database with synthetic accounts, GBP recurring prices, a sandbox-scoped restricted key and a sandbox signing secret. Verify the endpoint and credentials belong to that Sandbox before sending events. The automatic tests use a local simulated provider and do not contact Stripe.

| Scenario | Pass condition in Sandbox |
| --- | --- |
| Concurrent first checkout | Both attempts resolve to one customer and one session or a retryable response. A conflicting plan is refused while the original session is open. |
| Interrupted customer or session persistence | Retry reaches the same Stripe resource. An out-of-window unknown creation is held for reconciliation. |
| Cancel or abandon checkout | Expired session can be replaced while retaining its customer. Checkout success redirect alone never grants a plan. |
| Trial and payment | A paid or no-payment-required Checkout result reconciles the canonical status. Unsettled asynchronous payment grants no plan from that Checkout event. Settlement and failure are validated against invoice and subscription updates. |
| Renewal, failure and recovery | Active plan is granted after verified renewal, failed lifecycle states follow the agreed grace policy, and a verified recovery restores the correct tier. |
| Replay and cancellation | Duplicated and reordered signed events yield the final canonical state. Redelivering an identical state leaves the revision unchanged. An old cancellation cannot revoke a replacement subscription. |
| Isolation | Invalid signatures, wrong Stripe mode, mismatched customers and another account's portal requests are denied. An unauthenticated request cannot open Checkout. |

No dedicated Sandbox was enrolled or exercised during this phase. The candidate pins the Stripe SDK major used for its current API request shape. Compare the configured Stripe webhook API version with the fixture shapes before Sandbox testing. [Stripe Sandboxes](https://docs.stripe.com/sandboxes), [Webhook delivery](https://docs.stripe.com/webhooks)

## Before approval

1. Identify the dedicated Supabase project from its configured project reference. Compare catalog metadata with `supabase/schema.sql`, including uniqueness, RLS and the role and sequence grants. The historical initial migration does not create this table. Scope any row-level reconciliation to a separately authorised operator.
2. Audit any preexisting Stripe customers, legacy checkout sessions, duplicate owners and same-second subscription replacements through an approved reconciliation process. A rejected ambiguous event does not remove an existing entitlement. Hold older in-flight checkout sessions until safely resolved.
3. Rehearse the additive transaction as a tracked migration with the exact role privileges. It adds owner uniqueness, revision and a backend-only reservation table. Confirm the bounded lock timeout, rollback point, and compatible order of database and application releases.
4. Keep Checkout disabled while applying the approved migration and verifying the RPC is callable by service_role and denied to anon/authenticated. Verify health, owner-bound reads and synthetic entitlement checks on the approved backend release. An independent approval is required before switching on billing.

## Recovery

- Before commit, roll the failed transaction back. Abort on duplicate owners, nullable owners or unexpected grants instead of changing existing customer rows to satisfy constraints.
- If the application release fails after a successful migration, disable Checkout, suspend the affected webhook writer only with an approved delivery and replay plan, and restore the compatible approved backend revision. Preserve the reservations, revisions and ownership constraints so retry identity is retained.
- Follow a written Stripe reconciliation before retrying an ambiguous migration or an expired idempotency window. Dropping the reservation or restoring older subscription state can create a second customer or regrant stale entitlements.
