-- Synthetic disposable PostgreSQL integration fixture. Never use live data.
set role service_role;
do $$
declare
    u uuid := '00000000-0000-4000-8000-000000000001';
    ans text;
begin
    if has_function_privilege('anon', 'public.billing_sync_subscription(uuid,text,text,bigint,text,text,bigint)', 'EXECUTE')
       or has_function_privilege('authenticated', 'public.billing_sync_subscription(uuid,text,text,bigint,text,text,bigint)', 'EXECUTE')
       or not has_function_privilege('service_role', 'public.billing_sync_subscription(uuid,text,text,bigint,text,text,bigint)', 'EXECUTE') then
        raise exception 'Unexpected RPC permissions';
    end if;
    ans := public.billing_sync_subscription(u,'cus_one','sub_one',100,'pro','active',null);
    if ans <> 'applied' then raise exception 'First insert failed'; end if;
    ans := public.billing_sync_subscription(u,'cus_one','sub_one',100,'pro','active',null);
    if ans <> 'retry' then raise exception 'Concurrent insert not rejected'; end if;
    ans := public.billing_sync_subscription(u,'cus_one','sub_one',100,'pro','canceled',1);
    if ans <> 'applied' then raise exception 'Cancellation failed'; end if;
    ans := public.billing_sync_subscription(u,'cus_one','sub_one',100,'pro','active',1);
    if ans <> 'retry' then raise exception 'Stale revision not rejected'; end if;
    ans := public.billing_sync_subscription(u,'cus_one','sub_one',100,'pro','active',2);
    if ans <> 'ignored' then raise exception 'Canceled subscription resurrected'; end if;
    ans := public.billing_sync_subscription(u,'cus_one','sub_two',200,'career_plus','active',2);
    if ans <> 'applied' then raise exception 'Replacement failed'; end if;
    ans := public.billing_sync_subscription(u,'cus_one','sub_one',100,'free','canceled',3);
    if ans <> 'ignored' then raise exception 'Old cancellation revoked replacement'; end if;
    ans := public.billing_sync_subscription(u,'cus_one','sub_one',100,'pro','active',3);
    if ans <> 'ignored' then raise exception 'Older active subscription replaced new one'; end if;
    begin
        perform public.billing_sync_subscription(u,'cus_other','sub_three',300,'pro','active',3);
        raise exception 'Expected ownership rejection' using errcode='ZX001';
    exception when sqlstate 'P0001' then null;
    end;
    begin
        perform public.billing_sync_subscription(u,'cus_one','sub_three',200,'pro','active',3);
        raise exception 'Expected ambiguous replacement rejection' using errcode='ZX001';
    exception when sqlstate 'P0001' then null;
    end;
    if not exists (select 1 from public.subscriptions where user_id=u and plan='career_plus'
        and stripe_subscription_id='sub_two' and billing_revision=3) then
        raise exception 'Unexpected final entitlement';
    end if;
    if (select count(*) from public.subscriptions where user_id=u) <> 1 then
        raise exception 'Duplicate records';
    end if;
end $$;

reset role;

set role service_role;
do $$
declare
    u uuid := '00000000-0000-4000-8000-000000000003';
    first jsonb;
    second jsonb;
    attempt uuid;
    rotated uuid;
    revision bigint;
begin
    if has_table_privilege('authenticated', 'public.billing_checkout_reservations', 'SELECT')
       or has_table_privilege('anon', 'public.billing_checkout_reservations', 'SELECT')
       or has_function_privilege('anon', 'public.billing_checkout_reserve(uuid,text,text,text,text)', 'EXECUTE')
       or has_function_privilege('authenticated', 'public.billing_checkout_store_stripe_ids(uuid,uuid,text,text)', 'EXECUTE')
    then
        raise exception 'Checkout storage and RPC must be backend-only';
    end if;

    first := public.billing_checkout_reserve(u, 'pro', 'price_test_pro', 'https://example.invalid', null);
    attempt := (first->>'attempt_id')::uuid;
    second := public.billing_checkout_reserve(u, 'career_plus', 'price_other', 'https://other.invalid', null);
    if second <> first then raise exception 'Reservation changed across retries'; end if;
    if not public.billing_checkout_store_stripe_ids(u, attempt, 'cus_reservation', null)
       or not public.billing_checkout_store_stripe_ids(u, attempt, 'cus_reservation', null)
       or public.billing_checkout_store_stripe_ids(u, attempt, 'cus_conflict', null) then
        raise exception 'Customer assignment must be idempotent and immutable';
    end if;
    if not public.billing_checkout_store_stripe_ids(u, attempt, null, 'cs_original')
       or public.billing_checkout_store_stripe_ids(u, attempt, null, 'cs_conflict') then
        raise exception 'Checkout session assignment must be immutable';
    end if;
    second := public.billing_checkout_reserve(u, 'career_plus', 'price_other', 'https://example.invalid', 'cs_original');
    rotated := (second->>'attempt_id')::uuid;
    if rotated = attempt or second->>'stripe_customer_id' <> 'cus_reservation'
       or second->>'price_id' <> 'price_other' or second->>'stripe_session_id' is not null
       or public.billing_checkout_store_stripe_ids(u, attempt, null, 'cs_stale') then
        raise exception 'Reservation did not rotate safely';
    end if;
    first := public.billing_checkout_reserve(u, 'career_plus', 'price_other', 'https://example.invalid', 'cs_original');
    if first <> second then raise exception 'Stale rotation replaced current booking'; end if;

    begin
        perform public.billing_sync_subscription(u,'cus_conflict','sub_attempt',200,'pro','active',null);
        raise exception 'Expected checkout ownership rejection' using errcode='ZX001';
    exception when sqlstate 'P0001' then null;
    end;
    if public.billing_sync_subscription(u,'cus_reservation','sub_attempt',200,'pro','active',null) <> 'applied'
       or public.billing_sync_subscription(u,'cus_reservation','sub_attempt',200,'pro','active',1) <> 'ignored' then
        raise exception 'Retry must leave identical Stripe state unchanged';
    end if;
    select billing_revision into revision from public.subscriptions where user_id = u;
    if revision <> 1 then raise exception 'Replay changed the billing revision'; end if;
    second := public.billing_checkout_reserve(u, 'career_plus', 'price_other', 'https://example.invalid', null);
    if second->>'outcome' <> 'existing_subscription' then
        raise exception 'Existing paid subscription did not block a second checkout';
    end if;
end $$;

reset role;
