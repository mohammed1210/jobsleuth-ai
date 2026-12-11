-- REVIEW CANDIDATE ONLY. Do not run against production without explicit approval.
-- Convert to a tracked Supabase migration after isolated PostgreSQL verification.
-- Existing duplicates or null owners deliberately abort; no data is deleted.
begin;
set local lock_timeout = '5s';
alter table public.subscriptions alter column user_id set not null;
alter table public.subscriptions add column billing_revision bigint not null default 0;
alter table public.subscriptions add column stripe_subscription_created bigint;
alter table public.subscriptions add constraint subscriptions_one_per_user unique (user_id);

-- Keep checkout coordination separate from owner-visible subscriptions.
create table public.billing_checkout_reservations (
    user_id uuid primary key references auth.users(id) on delete cascade,
    attempt_id uuid not null default pg_catalog.gen_random_uuid(),
    started_at timestamptz not null default pg_catalog.clock_timestamp(),
    plan text not null,
    price_id text not null,
    frontend_url text not null,
    stripe_customer_id text unique,
    stripe_session_id text unique
);
alter table public.billing_checkout_reservations enable row level security;
revoke all on table public.billing_checkout_reservations from public, anon, authenticated;
grant select, insert, update on table public.billing_checkout_reservations to service_role;

create function public.billing_checkout_reserve(
    p_user_id uuid, p_plan text, p_price text, p_frontend text, p_finished_session text
) returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    subscription public.subscriptions%rowtype;
    booking public.billing_checkout_reservations%rowtype;
begin
    if p_user_id is null or p_plan is null or p_plan not in ('career_plus', 'pro')
       or p_price is null or p_price !~ '^price_[A-Za-z0-9_]+$'
       or p_frontend is null or p_frontend = '' then
        raise exception 'Invalid checkout reservation';
    end if;
    perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_user_id::text, 0));
    select * into subscription from public.subscriptions where user_id = p_user_id;
    if subscription.stripe_subscription_id is not null
       and subscription.status not in ('canceled', 'incomplete_expired') then
        return pg_catalog.jsonb_build_object('outcome', 'existing_subscription');
    end if;
    insert into public.billing_checkout_reservations
        (user_id, plan, price_id, frontend_url, stripe_customer_id)
    values (p_user_id, p_plan, p_price, p_frontend, subscription.stripe_customer_id)
    on conflict (user_id) do nothing;

    select * into booking from public.billing_checkout_reservations
        where user_id = p_user_id for update;
    if subscription.stripe_customer_id is not null
       and booking.stripe_customer_id is distinct from subscription.stripe_customer_id then
        raise exception 'Checkout customer ownership conflict';
    end if;

    -- The backend verifies the exact expired or terminal session with Stripe.
    -- A concurrent stale retry cannot reset the replacement reservation.
    if p_finished_session is not null and booking.stripe_session_id = p_finished_session then
        update public.billing_checkout_reservations set
            attempt_id = pg_catalog.gen_random_uuid(),
            started_at = pg_catalog.clock_timestamp(),
            stripe_session_id = null,
            plan = p_plan, price_id = p_price, frontend_url = p_frontend
        where user_id = p_user_id returning * into booking;
    end if;

    return pg_catalog.jsonb_build_object(
        'outcome', 'reserved', 'attempt_id', booking.attempt_id,
        'started_epoch', pg_catalog.floor(extract(epoch from booking.started_at))::bigint,
        'plan', booking.plan, 'price_id', booking.price_id, 'frontend_url', booking.frontend_url,
        'stripe_customer_id', booking.stripe_customer_id, 'stripe_session_id', booking.stripe_session_id,
        'terminal_subscription_id', subscription.stripe_subscription_id
    );
end;
$$;

create function public.billing_checkout_store_stripe_ids(
    p_user_id uuid, p_attempt uuid, p_customer text, p_session text
) returns boolean
language plpgsql
security invoker
set search_path = ''
as $$
begin
    if (p_customer is null and p_session is null)
       or (p_customer is not null and p_customer !~ '^cus_[A-Za-z0-9_]+$')
       or (p_session is not null and p_session !~ '^cs_[A-Za-z0-9_]+$') then
        return false;
    end if;
    update public.billing_checkout_reservations set
        stripe_customer_id = coalesce(stripe_customer_id, p_customer),
        stripe_session_id = coalesce(stripe_session_id, p_session)
    where user_id = p_user_id and attempt_id = p_attempt
       and (p_customer is null or stripe_customer_id is null or stripe_customer_id = p_customer)
       and (p_session is null or stripe_session_id is null or stripe_session_id = p_session)
       and (p_session is null or stripe_customer_id is not null);
    return found;
end;
$$;

revoke all on function public.billing_checkout_reserve(uuid,text,text,text,text)
    from public, anon, authenticated;
revoke all on function public.billing_checkout_store_stripe_ids(uuid,uuid,text,text)
    from public, anon, authenticated;
grant execute on function public.billing_checkout_reserve(uuid,text,text,text,text),
    public.billing_checkout_store_stripe_ids(uuid,uuid,text,text) to service_role;

create function public.billing_sync_subscription(
    p_user_id uuid, p_customer text, p_subscription text,
    p_subscription_created bigint, p_plan text, p_status text,
    p_expected_revision bigint
) returns text
language plpgsql
security invoker
set search_path = ''
as $$
declare
    current_row public.subscriptions%rowtype;
    reserved_customer text;
    safe_plan text;
begin
    if p_user_id is null or p_customer is null or p_customer = ''
       or p_subscription is null or p_subscription = ''
       or p_subscription_created is null or p_subscription_created <= 0
       or p_status is null or p_plan is null
       or p_plan not in ('free', 'career_plus', 'pro') then
        raise exception 'Invalid subscription synchronization parameters';
    end if;
    safe_plan := case when p_status in ('active', 'trialing') then p_plan else 'free' end;
    -- Serialize both the first insert and updates for the same user, including
    -- separate workers/replicas. A hash collision only serializes extra users.
    perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_user_id::text, 0));
    select stripe_customer_id into reserved_customer from public.billing_checkout_reservations
        where user_id = p_user_id for update;
    if reserved_customer is not null and reserved_customer <> p_customer then
        raise exception 'Checkout customer ownership conflict';
    end if;
    select * into current_row from public.subscriptions
        where user_id = p_user_id for update;
    if not found then
        if p_expected_revision is not null then return 'retry'; end if;
        insert into public.subscriptions
            (user_id, stripe_customer_id, stripe_subscription_id, stripe_subscription_created,
             plan, status, billing_revision, updated_at)
        values (p_user_id, p_customer, p_subscription, p_subscription_created,
                safe_plan, p_status, 1, pg_catalog.clock_timestamp());
        return 'applied';
    end if;
    if current_row.billing_revision is distinct from p_expected_revision then
        return 'retry';
    end if;
    if current_row.stripe_customer_id is not null and current_row.stripe_customer_id <> p_customer then
        raise exception 'Subscription customer ownership conflict';
    end if;
    if current_row.stripe_subscription_id = p_subscription then
        if current_row.stripe_subscription_created is not null
           and current_row.stripe_subscription_created <> p_subscription_created then
            raise exception 'Subscription creation timestamp mismatch';
        end if;
        if current_row.status = 'canceled' and p_status <> 'canceled' then
            return 'ignored';
        end if;
    elsif current_row.stripe_subscription_id is not null then
        -- Never guess which subscription wins if the legacy row is unversioned
        -- or both subscriptions were created within the same Stripe second.
        if current_row.stripe_subscription_created is null
           or current_row.stripe_subscription_created = p_subscription_created then
            raise exception 'Ambiguous subscription replacement requires reconciliation';
        end if;
        if current_row.stripe_subscription_created > p_subscription_created then
            return 'ignored';
        end if;
    end if;
    if current_row.stripe_customer_id = p_customer
       and current_row.stripe_subscription_id = p_subscription
       and current_row.stripe_subscription_created = p_subscription_created
       and current_row.plan = safe_plan and current_row.status = p_status then
        return 'ignored';
    end if;
    update public.subscriptions set
        stripe_customer_id = p_customer,
        stripe_subscription_id = p_subscription,
        stripe_subscription_created = p_subscription_created,
        plan = safe_plan, status = p_status,
        billing_revision = current_row.billing_revision + 1,
        updated_at = pg_catalog.clock_timestamp()
    where id = current_row.id;
    return 'applied';
end;
$$;
revoke all on function public.billing_sync_subscription(uuid,text,text,bigint,text,text,bigint)
    from public, anon, authenticated;
grant execute on function public.billing_sync_subscription(uuid,text,text,bigint,text,text,bigint)
    to service_role;
commit;
