-- REVIEW ONLY. Do not apply without an approved staging migration window.
-- Requires the existing account-deletion, product-experience, profile-image,
-- breaking-news, and production-hardening migrations.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '120s';
SET LOCAL idle_in_transaction_session_timeout = '60s';

-- A stale JWT must not retain access to private profile images after the
-- durable deletion marker is created.
ALTER POLICY "Users can read own profile images" ON storage.objects
  USING (
    bucket_id = 'profile-images'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    AND (SELECT morning_brief_private.my_account_is_active())
  );
ALTER POLICY "Users can upload own profile images" ON storage.objects
  WITH CHECK (
    bucket_id = 'profile-images'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    AND storage.extension(name) IN ('jpg', 'jpeg', 'png', 'webp')
    AND (SELECT morning_brief_private.my_account_is_active())
  );
ALTER POLICY "Users can update own profile images" ON storage.objects
  USING (
    bucket_id = 'profile-images'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    AND (SELECT morning_brief_private.my_account_is_active())
  )
  WITH CHECK (
    bucket_id = 'profile-images'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    AND storage.extension(name) IN ('jpg', 'jpeg', 'png', 'webp')
    AND (SELECT morning_brief_private.my_account_is_active())
  );
ALTER POLICY "Users can delete own profile images" ON storage.objects
  USING (
    bucket_id = 'profile-images'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
    AND (SELECT morning_brief_private.my_account_is_active())
  );

-- Tables introduced after the original deletion migration need the same
-- stale-token fence. Existing ownership policies remain authoritative.
DO $policies$
DECLARE target text;
BEGIN
  FOREACH target IN ARRAY ARRAY[
    'briefing_requests', 'story_feedback', 'listening_progress',
    'pronunciation_reports'
  ] LOOP
    EXECUTE format(
      'CREATE POLICY account_must_be_active ON public.%I AS RESTRICTIVE FOR ALL TO authenticated USING ((SELECT morning_brief_private.my_account_is_active())) WITH CHECK ((SELECT morning_brief_private.my_account_is_active()))',
      target
    );
  END LOOP;
END
$policies$;

-- Service-role writes must not recreate account-linked rows while deletion is
-- pending. The existing trigger function derives ownership only from id/user_id.
DO $guards$
DECLARE target text;
BEGIN
  FOREACH target IN ARRAY ARRAY[
    'account_trials', 'article_bookmarks', 'briefing_requests',
    'story_feedback', 'listening_progress', 'breaking_news_deliveries',
    'purchase_entitlements', 'pronunciation_reports'
  ] LOOP
    EXECUTE format(
      'CREATE TRIGGER account_write_guard BEFORE INSERT OR UPDATE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.reject_deleted_account_write()',
      target
    );
  END LOOP;
END
$guards$;

-- RevenueCat can deliver delayed or retried events concurrently with account
-- deletion. Serialize the identifier-bearing write with the Auth row lock used
-- by request_account_deletion. If the durable deletion marker already exists,
-- or Auth has already been removed, retain the operational event but not the
-- account UUID.
CREATE FUNCTION public.anonymize_inactive_billing_event()
RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE candidate uuid := NEW.app_user_id;
BEGIN
  IF candidate IS NULL THEN
    RETURN NEW;
  END IF;
  PERFORM 1 FROM auth.users WHERE id = candidate FOR KEY SHARE;
  IF NOT FOUND OR NOT public.account_is_active(candidate) THEN
    NEW.app_user_id := NULL;
  END IF;
  RETURN NEW;
END
$$;
REVOKE ALL ON FUNCTION public.anonymize_inactive_billing_event()
  FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER anonymize_inactive_billing_event
  BEFORE INSERT OR UPDATE OF app_user_id ON public.billing_events
  FOR EACH ROW EXECUTE FUNCTION public.anonymize_inactive_billing_event();

-- Inventory is lease-bound and path-scoped. Object bytes and Storage metadata
-- are removed by the Storage API in the worker, never by this function.
CREATE FUNCTION public.deletion_profile_image_paths(
  p_user_id uuid,
  p_lease_token uuid
) RETURNS SETOF text
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  UPDATE public.account_deletion_jobs
     SET lease_until = clock_timestamp() + interval '5 minutes'
   WHERE user_id = p_user_id
     AND lease_token = p_lease_token
     AND state = 'processing'
     AND lease_until > clock_timestamp();
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Deletion lease lost' USING ERRCODE = '40001';
  END IF;
  RETURN QUERY
    SELECT name
      FROM storage.objects
     WHERE bucket_id = 'profile-images'
       AND name LIKE p_user_id::text || '/%'
     ORDER BY name
     LIMIT 100;
END
$$;
REVOKE ALL ON FUNCTION public.deletion_profile_image_paths(uuid, uuid)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.deletion_profile_image_paths(uuid, uuid)
  TO service_role;

-- The worker repeats anonymization under its exact live lease immediately
-- before completion. This is idempotent and complements the write-time trigger.
CREATE FUNCTION public.anonymize_deletion_billing_events(
  p_user_id uuid,
  p_lease_token uuid
) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE affected integer;
BEGIN
  UPDATE public.account_deletion_jobs
     SET lease_until = clock_timestamp() + interval '5 minutes'
   WHERE user_id = p_user_id
     AND lease_token = p_lease_token
     AND state = 'processing'
     AND lease_until > clock_timestamp();
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Deletion lease lost' USING ERRCODE = '40001';
  END IF;
  UPDATE public.billing_events
     SET app_user_id = NULL
   WHERE app_user_id = p_user_id;
  GET DIAGNOSTICS affected = ROW_COUNT;
  RETURN affected;
END
$$;
REVOKE ALL ON FUNCTION public.anonymize_deletion_billing_events(uuid, uuid)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.anonymize_deletion_billing_events(uuid, uuid)
  TO service_role;

-- Re-recording the same request remains idempotent. Active delivery and
-- generation queue rows are removed before the marker is inserted so no new
-- provider work can be claimed for the account. Billing events retain their
-- bounded operational history but lose the account identifier immediately.
CREATE OR REPLACE FUNCTION public.request_account_deletion(p_user_id uuid)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE job public.account_deletion_jobs;
BEGIN
  PERFORM 1 FROM auth.users WHERE id = p_user_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Account not found' USING ERRCODE = '22023';
  END IF;

  SELECT * INTO job
    FROM public.account_deletion_jobs
   WHERE user_id = p_user_id;
  IF FOUND THEN
    DELETE FROM public.notification_deliveries WHERE user_id = p_user_id;
    DELETE FROM public.breaking_news_deliveries WHERE user_id = p_user_id;
    DELETE FROM public.briefing_requests WHERE user_id = p_user_id;
    DELETE FROM public.briefing_generation_jobs WHERE user_id = p_user_id;
    UPDATE public.billing_events SET app_user_id = NULL WHERE app_user_id = p_user_id;
    RETURN to_jsonb(job);
  END IF;

  UPDATE public.device_tokens
     SET is_active = false, updated_at = clock_timestamp()
   WHERE user_id = p_user_id;
  DELETE FROM public.notification_deliveries WHERE user_id = p_user_id;
  DELETE FROM public.breaking_news_deliveries WHERE user_id = p_user_id;
  DELETE FROM public.briefing_requests WHERE user_id = p_user_id;
  DELETE FROM public.briefing_generation_jobs WHERE user_id = p_user_id;
  UPDATE public.billing_events SET app_user_id = NULL WHERE app_user_id = p_user_id;

  INSERT INTO public.account_deletion_jobs(user_id)
    VALUES (p_user_id)
    RETURNING * INTO job;
  RETURN to_jsonb(job);
END
$$;

-- Completion now proves that both approved private buckets and every current
-- account-owned application table are empty. Shared news and category rows are
-- deliberately excluded.
CREATE OR REPLACE FUNCTION public.finish_account_deletion(
  p_user_id uuid,
  p_lease_token uuid,
  p_success boolean
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE job public.account_deletion_jobs;
BEGIN
  SELECT * INTO job
    FROM public.account_deletion_jobs
   WHERE user_id = p_user_id
   FOR UPDATE;
  IF NOT FOUND
     OR job.lease_token IS DISTINCT FROM p_lease_token
     OR job.state <> 'processing'
     OR job.lease_until <= clock_timestamp() THEN
    RETURN false;
  END IF;

  IF p_success THEN
    IF EXISTS (SELECT 1 FROM auth.users WHERE id = p_user_id)
       OR EXISTS (SELECT 1 FROM storage.objects WHERE bucket_id = 'briefings' AND name LIKE p_user_id::text || '/%')
       OR EXISTS (SELECT 1 FROM storage.objects WHERE bucket_id = 'profile-images' AND name LIKE p_user_id::text || '/%')
       OR EXISTS (SELECT 1 FROM public.profiles WHERE id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.user_categories WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.briefings WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.device_tokens WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.briefing_generation_jobs WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.notification_deliveries WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.account_trials WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.article_bookmarks WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.briefing_requests WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.story_feedback WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.listening_progress WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.breaking_news_deliveries WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.purchase_entitlements WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.pronunciation_reports WHERE user_id = p_user_id)
       OR EXISTS (SELECT 1 FROM public.billing_events WHERE app_user_id = p_user_id) THEN
      RAISE EXCEPTION 'Account cleanup is incomplete' USING ERRCODE = '22023';
    END IF;
    DELETE FROM public.account_deletion_jobs WHERE user_id = p_user_id;
  ELSE
    UPDATE public.account_deletion_jobs
       SET state = CASE WHEN attempts >= 20 THEN 'failed' ELSE 'pending' END,
           available_at = clock_timestamp() + interval '5 minutes',
           lease_token = NULL,
           lease_until = NULL
     WHERE user_id = p_user_id;
  END IF;
  RETURN true;
END
$$;

REVOKE ALL ON FUNCTION public.request_account_deletion(uuid)
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.finish_account_deletion(uuid, uuid, boolean)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.request_account_deletion(uuid) TO service_role;
GRANT EXECUTE ON FUNCTION public.finish_account_deletion(uuid, uuid, boolean)
  TO service_role;

-- Exhaustion never removes the deletion fence. An operator may requeue only
-- the exact terminal record they inspected; no broad retry and no client grant.
CREATE FUNCTION public.retry_exhausted_account_deletion(
  p_user_id uuid,
  p_requested_at timestamptz
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  UPDATE public.account_deletion_jobs
     SET state = 'pending',
         attempts = 0,
         available_at = clock_timestamp(),
         lease_token = NULL,
         lease_until = NULL
   WHERE user_id = p_user_id
     AND requested_at = p_requested_at
     AND state = 'failed'
     AND attempts = 20
     AND lease_token IS NULL
     AND lease_until IS NULL;
  RETURN FOUND;
END
$$;
REVOKE ALL ON FUNCTION public.retry_exhausted_account_deletion(uuid, timestamptz)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.retry_exhausted_account_deletion(uuid, timestamptz)
  TO service_role;

-- A failed marker is an authorization fence, not disposable queue history.
-- Retention may remove one only after Auth is already absent and both approved
-- storage namespaces are empty. Otherwise deleting it could reactivate a user.
CREATE OR REPLACE FUNCTION public.run_production_retention(
  p_request_days integer DEFAULT 30,
  p_notification_days integer DEFAULT 30,
  p_billing_days integer DEFAULT 90,
  p_deletion_days integer DEFAULT 30
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE result jsonb := '{}'::jsonb; affected integer;
BEGIN
  IF p_request_days NOT BETWEEN 7 AND 365
     OR p_notification_days NOT BETWEEN 7 AND 365
     OR p_billing_days NOT BETWEEN 30 AND 730
     OR p_deletion_days NOT BETWEEN 7 AND 365 THEN
    RAISE EXCEPTION 'Retention values are outside allowed bounds';
  END IF;

  DELETE FROM public.briefing_requests
   WHERE state IN ('ready', 'failed')
     AND updated_at < clock_timestamp() - make_interval(days => p_request_days);
  GET DIAGNOSTICS affected = ROW_COUNT;
  result := result || jsonb_build_object('briefing_requests', affected);

  DELETE FROM public.notification_deliveries
   WHERE state IN ('sent', 'dead', 'cancelled')
     AND coalesce(sent_at, available_at, created_at)
       < clock_timestamp() - make_interval(days => p_notification_days);
  GET DIAGNOSTICS affected = ROW_COUNT;
  result := result || jsonb_build_object('notification_deliveries', affected);

  DELETE FROM public.billing_events
   WHERE received_at < clock_timestamp() - make_interval(days => p_billing_days);
  GET DIAGNOSTICS affected = ROW_COUNT;
  result := result || jsonb_build_object('billing_events', affected);

  DELETE FROM public.account_deletion_jobs AS job
   WHERE job.state = 'failed'
     AND job.available_at < clock_timestamp() - make_interval(days => p_deletion_days)
     AND NOT EXISTS (SELECT 1 FROM auth.users WHERE id = job.user_id)
     AND NOT EXISTS (
       SELECT 1 FROM storage.objects
        WHERE bucket_id = 'briefings'
          AND name LIKE job.user_id::text || '/%'
     )
     AND NOT EXISTS (
       SELECT 1 FROM storage.objects
        WHERE bucket_id = 'profile-images'
          AND name LIKE job.user_id::text || '/%'
     )
     AND NOT EXISTS (
       SELECT 1 FROM public.billing_events WHERE app_user_id = job.user_id
     );
  GET DIAGNOSTICS affected = ROW_COUNT;
  RETURN result || jsonb_build_object('account_deletion_jobs', affected);
END
$$;
REVOKE ALL ON FUNCTION public.run_production_retention(integer, integer, integer, integer)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.run_production_retention(integer, integer, integer, integer)
  TO service_role;

COMMIT;
