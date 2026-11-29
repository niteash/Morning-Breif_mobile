
-- REVIEW ONLY. Do not apply without explicit staging database approval.
-- Request-specific cancellation for untouched queued briefing requests.
BEGIN;

CREATE FUNCTION public.cancel_stale_briefing_request(
  p_id uuid,
  p_user_id uuid,
  p_briefing_date date
) RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
  IF p_id IS NULL OR p_user_id IS NULL OR p_briefing_date IS NULL THEN
    RETURN false;
  END IF;

  UPDATE public.briefing_requests
     SET state = 'failed',
         progress = 100,
         error_code = 'cancelled_stale_request',
         message = 'Stale queued request cancelled by an operator',
         lease_token = NULL,
         lease_until = NULL,
         finished_at = pg_catalog.clock_timestamp(),
         updated_at = pg_catalog.clock_timestamp()
   WHERE id = p_id
     AND user_id = p_user_id
     AND briefing_date = p_briefing_date
     AND state = 'queued'
     AND attempts = 0
     AND lease_token IS NULL
     AND lease_until IS NULL;

  RETURN FOUND;
END;
$$;

REVOKE ALL ON FUNCTION public.cancel_stale_briefing_request(uuid, uuid, date)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.cancel_stale_briefing_request(uuid, uuid, date)
  TO service_role;

COMMIT;

-- This function never updates or deletes public.briefings. A false return means
-- at least one reviewed identity/state/attempt/lease precondition changed; the
-- operator must stop and inspect instead of weakening the guard.
