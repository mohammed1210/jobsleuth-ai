-- Review candidate for a dedicated database. Browser roles cannot read source rows.
begin;
set local lock_timeout = '5s';

create table public.himalayas_staging (
    source_url text primary key check (source_url ~ '^https://himalayas[.]app/companies/[a-zA-Z0-9_-]+/jobs/[a-zA-Z0-9_-]+$'),
    application_url text not null check (application_url like 'https://%'),
    title text not null,
    company text not null,
    countries text[] not null check (
        array_position(countries, null) is null
        and (cardinality(countries) = 0 or 'United Kingdom' = any(countries))
    ),
    timezone_offsets numeric[] not null,
    salary jsonb,
    publisher_updated_at timestamptz not null,
    expires_at timestamptz not null,
    observed_at timestamptz not null default now(),
    checked_at timestamptz,
    verified_open_at timestamptz,
    withdrawn_at timestamptz
);
alter table public.himalayas_staging enable row level security;
revoke all on public.himalayas_staging from public, anon, authenticated;
grant select, insert, update on public.himalayas_staging to service_role;

create view public.himalayas_staged_live with (security_invoker = true) as
select * from public.himalayas_staging
where expires_at > now() and withdrawn_at is null;
revoke all on public.himalayas_staged_live from public, anon, authenticated;
grant select on public.himalayas_staged_live to service_role;

create view public.himalayas_public_listings with (security_invoker = true) as
select source_url, application_url, title, company, countries, timezone_offsets, salary,
       publisher_updated_at, expires_at
from public.himalayas_staged_live
where verified_open_at > now() - interval '24 hours';
revoke all on public.himalayas_public_listings from public, anon, authenticated;
grant select on public.himalayas_public_listings to service_role;

create function public.himalayas_stage_batch(p_records jsonb) returns integer
language plpgsql security invoker set search_path = '' as $$
declare changed integer;
begin
    if jsonb_typeof(p_records) is distinct from 'array' or jsonb_array_length(p_records) > 100 then
        raise exception 'Invalid staging batch';
    end if;
    insert into public.himalayas_staging
        (source_url, application_url, title, company, countries, timezone_offsets, salary,
         publisher_updated_at, expires_at)
    select source_url, application_url, title, company, countries, timezone_offsets, salary,
           publisher_updated_at, expires_at
    from jsonb_to_recordset(p_records) as record(
        source_url text, application_url text, title text, company text, countries text[],
        timezone_offsets numeric[], salary jsonb, publisher_updated_at timestamptz, expires_at timestamptz
    )
    where expires_at > now()
    on conflict (source_url) do update set
        application_url = excluded.application_url, title = excluded.title, company = excluded.company,
        countries = excluded.countries, timezone_offsets = excluded.timezone_offsets, salary = excluded.salary,
        publisher_updated_at = excluded.publisher_updated_at, expires_at = excluded.expires_at,
        observed_at = now(), checked_at = null, verified_open_at = null
    where public.himalayas_staging.withdrawn_at is null
      and excluded.publisher_updated_at > public.himalayas_staging.publisher_updated_at;
    get diagnostics changed = row_count;
    return changed;
end $$;

-- Supply the stored version captured before checking an individual provider detail.
create function public.himalayas_stage_withdrawal(p_url text, p_version timestamptz) returns boolean
language plpgsql security invoker set search_path = '' as $$
begin
    update public.himalayas_staging set withdrawn_at = now()
    where source_url = p_url and publisher_updated_at = p_version and withdrawn_at is null;
    return found;
end $$;

revoke all on function public.himalayas_stage_batch(jsonb),
    public.himalayas_stage_withdrawal(text,timestamptz) from public, anon, authenticated;
grant execute on function public.himalayas_stage_batch(jsonb),
    public.himalayas_stage_withdrawal(text,timestamptz) to service_role;
commit;
