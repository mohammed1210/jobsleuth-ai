-- Candidate migration for a dedicated database. Apply only with release approval.
begin;
set local lock_timeout = '5s';
create table public.billing_paid_usage (
    user_id uuid not null references auth.users(id) on delete cascade,
    feature text not null check (feature in ('paid_application_support', 'advanced_application_support')),
    utc_day date not null,
    used integer not null check (used between 1 and 10000),
    primary key (user_id, feature, utc_day)
);
alter table public.billing_paid_usage enable row level security;
revoke all on public.billing_paid_usage from public, anon, authenticated;
grant select, insert, update on public.billing_paid_usage to service_role;

create function public.billing_reserve_paid_usage(p_user_id uuid, p_feature text, p_limit integer)
returns boolean language plpgsql security invoker set search_path = '' as $$
begin
    if p_user_id is null or p_feature is null or p_feature not in
        ('paid_application_support', 'advanced_application_support') or
        p_limit is null or p_limit < 1 or p_limit > 10000 then
        raise exception 'Invalid paid usage reservation';
    end if;
    insert into public.billing_paid_usage (user_id, feature, utc_day, used)
    values (p_user_id, p_feature, (statement_timestamp() at time zone 'UTC')::date, 1)
    on conflict (user_id, feature, utc_day) do update
    set used = public.billing_paid_usage.used + 1
    where public.billing_paid_usage.used < p_limit;
    return found;
end $$;
revoke all on function public.billing_reserve_paid_usage(uuid,text,integer) from public, anon, authenticated;
grant execute on function public.billing_reserve_paid_usage(uuid,text,integer) to service_role;
commit;
