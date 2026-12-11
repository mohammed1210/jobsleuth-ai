set role service_role;
do $$
declare
    job jsonb := jsonb_build_object(
        'source_url','https://himalayas.app/companies/example/jobs/test',
        'application_url','https://example.invalid/apply?ref=exact','title','Synthetic',
        'company','Example','countries',jsonb_build_array('United Kingdom'),'timezone_offsets','[]'::jsonb,
        'publisher_updated_at','2026-12-01T10:00:00Z','expires_at',now() + interval '2 days');
    original_version timestamptz := (job->>'publisher_updated_at')::timestamptz;
begin
    if public.himalayas_stage_batch(jsonb_build_array(job)) <> 1
       or public.himalayas_stage_batch(jsonb_build_array(job)) <> 0 then
        raise exception 'Replay changed the row';
    end if;
    if exists (select 1 from public.himalayas_public_listings) then
        raise exception 'Unverified advert was listed';
    end if;
    update public.himalayas_staging set verified_open_at = now() - interval '24 hours';
    if exists (select 1 from public.himalayas_public_listings) then
        raise exception 'Stale verification was listed';
    end if;
    update public.himalayas_staging set verified_open_at = now();
    if not exists (select 1 from public.himalayas_public_listings
        where application_url = job->>'application_url' and countries = array['United Kingdom']) then
        raise exception 'Verified advert lost exact application link or geography';
    end if;
    if public.himalayas_stage_batch('[]') <> 0
       or not exists (select 1 from public.himalayas_staging where withdrawn_at is null) then
        raise exception 'Empty feed withdrew an advert';
    end if;
    if public.himalayas_stage_batch(jsonb_build_array(job || '{"publisher_updated_at":"2026-12-02T10:00:00Z"}')) <> 1
       or public.himalayas_stage_batch(jsonb_build_array(job)) <> 0
       or public.himalayas_stage_withdrawal(job->>'source_url', original_version) then
        raise exception 'Stale observation changed a newer advert';
    end if;
    if exists (select 1 from public.himalayas_public_listings) then
        raise exception 'New version inherited an earlier verification';
    end if;
    if not public.himalayas_stage_withdrawal(job->>'source_url', '2026-12-02T10:00:00Z')
       or public.himalayas_stage_batch(jsonb_build_array(job || '{"publisher_updated_at":"2026-12-03T10:00:00Z"}')) <> 0 then
        raise exception 'Withdrawn advert was reopened';
    end if;
    if exists (select 1 from public.himalayas_staged_live) then
        raise exception 'Withdrawn advert is visible';
    end if;
    if public.himalayas_stage_batch(jsonb_build_array(job || jsonb_build_object(
        'source_url','https://himalayas.app/companies/example/jobs/expired','expires_at',now()))) <> 0 then
        raise exception 'Expired advert was inserted';
    end if;
    insert into public.himalayas_staging
        (source_url, application_url, title, company, countries, timezone_offsets, publisher_updated_at, expires_at)
    values ('https://himalayas.app/companies/example/jobs/aged','https://example.invalid/apply',
        'Aged','Example','{}','{}',original_version,now());
    if exists (select 1 from public.himalayas_staged_live) or exists (select 1 from public.himalayas_public_listings) then
        raise exception 'Expiry leaked into the private live view';
    end if;
    begin
        perform public.himalayas_stage_batch(jsonb_build_array(job ||
            '{"source_url":"https://himalayas.app/companies/example/jobs/restricted","countries":["Canada"]}'));
        raise exception 'Country constraint was bypassed';
    exception when check_violation then null;
    end;
end $$;
reset role;

do $$
begin
    if has_table_privilege('authenticated', 'public.himalayas_staging', 'SELECT')
       or has_table_privilege('anon', 'public.himalayas_staged_live', 'SELECT')
       or has_table_privilege('authenticated', 'public.himalayas_public_listings', 'SELECT')
       or has_function_privilege('anon', 'public.himalayas_stage_batch(jsonb)', 'EXECUTE')
       or has_function_privilege('authenticated', 'public.himalayas_stage_withdrawal(text,timestamptz)', 'EXECUTE') then
        raise exception 'Unexpected browser role access';
    end if;
end $$;
