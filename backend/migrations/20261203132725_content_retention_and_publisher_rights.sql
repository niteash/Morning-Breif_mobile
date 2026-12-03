BEGIN;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '90s';

-- Append-only evidence ledger. Evidence documents themselves belong in a
-- private bucket; this table stores only stable references and hashes.
CREATE TABLE public.publisher_permission_records (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  source_id text NOT NULL,
  publisher_legal_name text NOT NULL,
  status text NOT NULL,
  permission_basis text NOT NULL,
  evidence_reference text NOT NULL,
  evidence_sha256 text NOT NULL,
  policy_version text NOT NULL,
  license_url text,
  attribution_template text NOT NULL,
  effective_at timestamptz NOT NULL,
  expires_at timestamptz,
  revoked_at timestamptz,
  verified_at timestamptz NOT NULL,
  verified_by text NOT NULL,
  commercial_ai_summary_allowed boolean NOT NULL DEFAULT false,
  burmese_translation_allowed boolean NOT NULL DEFAULT false,
  tts_audio_allowed boolean NOT NULL DEFAULT false,
  advertising_supported_allowed boolean NOT NULL DEFAULT false,
  paid_subscription_allowed boolean NOT NULL DEFAULT false,
  third_party_text_allowed boolean NOT NULL DEFAULT false,
  image_reuse_allowed boolean NOT NULL DEFAULT false,
  raw_excerpt_retention_days integer NOT NULL,
  generated_artifact_retention_days integer NOT NULL,
  metadata_retention_days integer NOT NULL,
  evidence_retention_until timestamptz,
  revocation_terms text,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CONSTRAINT publisher_permission_source_format_check
    CHECK (source_id ~ '^[a-z0-9]+(?:_[a-z0-9]+)*$'),
  CONSTRAINT publisher_permission_status_check
    CHECK (status IN ('verified', 'suspended', 'revoked', 'expired')),
  CONSTRAINT publisher_permission_basis_check
    CHECK (permission_basis IN ('direct_written_permission', 'published_licence')),
  CONSTRAINT publisher_permission_evidence_hash_check
    CHECK (evidence_sha256 ~ '^[0-9a-f]{64}$'),
  CONSTRAINT publisher_permission_time_check
    CHECK (expires_at IS NULL OR expires_at > effective_at),
  CONSTRAINT publisher_permission_revocation_check
    CHECK (revoked_at IS NULL OR revoked_at >= effective_at),
  CONSTRAINT publisher_permission_retention_check
    CHECK (
      raw_excerpt_retention_days BETWEEN 1 AND 30
      AND generated_artifact_retention_days BETWEEN 1 AND 90
      AND metadata_retention_days BETWEEN 1 AND 365
    )
);

CREATE INDEX publisher_permission_active_idx
  ON public.publisher_permission_records(source_id, effective_at DESC, verified_at DESC)
  WHERE status = 'verified' AND revoked_at IS NULL;

ALTER TABLE public.publisher_permission_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.publisher_permission_records FORCE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.publisher_permission_records FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON TABLE public.publisher_permission_records TO service_role;

COMMENT ON TABLE public.publisher_permission_records IS
  'Append-only, service-only publisher permission evidence. Seven-year evidence retention is proposed and remains subject to legal approval.';

ALTER TABLE public.news_items
  ADD COLUMN permission_record_id uuid REFERENCES public.publisher_permission_records(id) ON DELETE RESTRICT,
  ADD COLUMN excerpt_expires_at timestamptz,
  ADD COLUMN metadata_expires_at timestamptz,
  ADD COLUMN excerpt_purged_at timestamptz;

ALTER TABLE public.news_items
  ADD CONSTRAINT news_items_retention_order_check
    CHECK (
      excerpt_expires_at IS NULL OR metadata_expires_at IS NULL
      OR metadata_expires_at >= excerpt_expires_at
    ) NOT VALID,
  ADD CONSTRAINT news_items_permission_retention_check
    CHECK (
      permission_record_id IS NULL
      OR (excerpt_expires_at IS NOT NULL AND metadata_expires_at IS NOT NULL)
    ) NOT VALID,
  ADD CONSTRAINT news_items_no_full_content_for_licensed_rows_check
    CHECK (permission_record_id IS NULL OR content IS NULL) NOT VALID;

CREATE INDEX news_items_excerpt_expiry_idx
  ON public.news_items(excerpt_expires_at, id)
  WHERE excerpt_expires_at IS NOT NULL AND (description IS NOT NULL OR content IS NOT NULL);
CREATE INDEX news_items_metadata_expiry_idx
  ON public.news_items(metadata_expires_at, id)
  WHERE metadata_expires_at IS NOT NULL;

ALTER TABLE public.briefings
  ADD COLUMN content_expires_at timestamptz,
  ADD COLUMN audio_expires_at timestamptz,
  ADD COLUMN content_purged_at timestamptz,
  ADD COLUMN audio_purged_at timestamptz,
  ADD COLUMN audio_cleanup_state text NOT NULL DEFAULT 'available';

ALTER TABLE public.briefings
  ADD CONSTRAINT briefings_audio_cleanup_state_check
    CHECK (audio_cleanup_state IN ('available', 'pending', 'processing', 'retry', 'removed', 'unavailable')),
  ADD CONSTRAINT briefings_retention_order_check
    CHECK (
      content_expires_at IS NULL OR audio_expires_at IS NULL
      OR audio_expires_at >= content_expires_at
    ) NOT VALID;

CREATE INDEX briefings_content_expiry_idx
  ON public.briefings(content_expires_at, id)
  WHERE content_expires_at IS NOT NULL AND (script IS NOT NULL OR source_metadata IS NOT NULL);
CREATE INDEX briefings_audio_expiry_idx
  ON public.briefings(audio_expires_at, id)
  WHERE audio_expires_at IS NOT NULL AND audio_url IS NOT NULL;

CREATE TABLE public.content_retention_jobs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  job_type text NOT NULL,
  entity_id uuid NOT NULL,
  owner_id uuid REFERENCES auth.users(id) ON DELETE CASCADE,
  storage_bucket text,
  storage_path text,
  due_at timestamptz NOT NULL,
  state text NOT NULL DEFAULT 'pending',
  attempts integer NOT NULL DEFAULT 0,
  available_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  lease_token uuid,
  lease_until timestamptz,
  last_error_code text,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  completed_at timestamptz,
  CONSTRAINT content_retention_job_type_check
    CHECK (job_type IN ('news_excerpt', 'briefing_content', 'briefing_audio', 'orphan_audio')),
  CONSTRAINT content_retention_job_state_check
    CHECK (state IN ('pending', 'processing', 'retry', 'completed', 'failed')),
  CONSTRAINT content_retention_attempts_check CHECK (attempts BETWEEN 0 AND 12),
  CONSTRAINT content_retention_storage_check CHECK (
    (job_type IN ('briefing_audio', 'orphan_audio') AND storage_bucket = 'briefings' AND storage_path IS NOT NULL)
    OR (job_type IN ('news_excerpt', 'briefing_content') AND storage_bucket IS NULL AND storage_path IS NULL)
  )
);

CREATE UNIQUE INDEX content_retention_entity_job_idx
  ON public.content_retention_jobs(job_type, entity_id)
  WHERE job_type <> 'orphan_audio';
CREATE UNIQUE INDEX content_retention_orphan_path_idx
  ON public.content_retention_jobs(job_type, storage_path)
  WHERE job_type = 'orphan_audio';
CREATE INDEX content_retention_claim_idx
  ON public.content_retention_jobs(available_at, due_at, id)
  WHERE state IN ('pending', 'retry');

ALTER TABLE public.content_retention_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.content_retention_jobs FORCE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.content_retention_jobs FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.content_retention_jobs TO service_role;

CREATE FUNCTION public.claim_content_retention(
  p_limit integer DEFAULT 25,
  p_lease_seconds integer DEFAULT 300
) RETURNS SETOF public.content_retention_jobs
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  IF p_limit NOT BETWEEN 1 AND 100 OR p_lease_seconds NOT BETWEEN 60 AND 900 THEN
    RAISE EXCEPTION 'Invalid content retention claim bounds';
  END IF;

  UPDATE public.content_retention_jobs
     SET state = CASE WHEN attempts >= 12 THEN 'failed' ELSE 'retry' END,
         available_at = clock_timestamp(),
         lease_token = NULL,
         lease_until = NULL,
         last_error_code = 'lease_expired',
         updated_at = clock_timestamp()
   WHERE state = 'processing' AND lease_until <= clock_timestamp();

  INSERT INTO public.content_retention_jobs(job_type, entity_id, due_at)
  SELECT 'news_excerpt', n.id, n.excerpt_expires_at
    FROM public.news_items n
   WHERE n.excerpt_expires_at <= clock_timestamp()
     AND (n.description IS NOT NULL OR n.content IS NOT NULL)
  ON CONFLICT DO NOTHING;

  INSERT INTO public.content_retention_jobs(job_type, entity_id, owner_id, due_at)
  SELECT 'briefing_content', b.id, b.user_id, b.content_expires_at
    FROM public.briefings b
   WHERE b.content_expires_at <= clock_timestamp()
     AND (b.script IS NOT NULL OR b.source_metadata IS NOT NULL)
     AND NOT EXISTS (
       SELECT 1 FROM public.account_deletion_jobs d WHERE d.user_id = b.user_id
     )
  ON CONFLICT DO NOTHING;

  INSERT INTO public.content_retention_jobs(
    job_type, entity_id, owner_id, storage_bucket, storage_path, due_at
  )
  SELECT 'briefing_audio', b.id, b.user_id, 'briefings', b.audio_url, b.audio_expires_at
    FROM public.briefings b
   WHERE b.audio_expires_at <= clock_timestamp()
     AND b.audio_url IS NOT NULL
     AND NOT EXISTS (
       SELECT 1 FROM public.account_deletion_jobs d WHERE d.user_id = b.user_id
     )
  ON CONFLICT DO NOTHING;

  RETURN QUERY
  WITH candidates AS (
    SELECT j.id
      FROM public.content_retention_jobs j
     WHERE j.state IN ('pending', 'retry')
       AND j.available_at <= clock_timestamp()
       AND j.due_at <= clock_timestamp()
       AND (j.owner_id IS NULL OR NOT EXISTS (
         SELECT 1 FROM public.account_deletion_jobs d WHERE d.user_id = j.owner_id
       ))
     ORDER BY j.due_at, j.id
     FOR UPDATE SKIP LOCKED
     LIMIT p_limit
  )
  UPDATE public.content_retention_jobs j
     SET state = 'processing',
         attempts = j.attempts + 1,
         lease_token = gen_random_uuid(),
         lease_until = clock_timestamp() + make_interval(secs => p_lease_seconds),
         last_error_code = NULL,
         updated_at = clock_timestamp()
    FROM candidates c
   WHERE j.id = c.id
  RETURNING j.*;
END
$$;

CREATE FUNCTION public.complete_content_retention_job(
  p_job_id uuid,
  p_lease_token uuid,
  p_storage_deleted boolean DEFAULT false
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE job public.content_retention_jobs;
BEGIN
  SELECT * INTO job
    FROM public.content_retention_jobs
   WHERE id = p_job_id
   FOR UPDATE;

  IF NOT FOUND OR job.state <> 'processing'
     OR job.lease_token IS DISTINCT FROM p_lease_token
     OR job.lease_until <= clock_timestamp() THEN
    RETURN false;
  END IF;
  IF job.owner_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.account_deletion_jobs d WHERE d.user_id = job.owner_id
  ) THEN
    RETURN false;
  END IF;

  IF job.job_type = 'news_excerpt' THEN
    UPDATE public.news_items
       SET description = NULL, content = NULL, excerpt_purged_at = clock_timestamp()
     WHERE id = job.entity_id AND excerpt_expires_at <= clock_timestamp();
  ELSIF job.job_type = 'briefing_content' THEN
    UPDATE public.briefings
       SET script = NULL, source_metadata = NULL, chapters = NULL,
           content_purged_at = clock_timestamp(), updated_at = clock_timestamp()
     WHERE id = job.entity_id AND content_expires_at <= clock_timestamp();
  ELSIF job.job_type IN ('briefing_audio', 'orphan_audio') THEN
    IF NOT p_storage_deleted THEN
      RAISE EXCEPTION 'Storage deletion confirmation is required';
    END IF;
    IF job.job_type = 'briefing_audio' THEN
      UPDATE public.briefings
         SET audio_url = NULL, audio_purged_at = clock_timestamp(),
             audio_cleanup_state = 'removed', updated_at = clock_timestamp()
       WHERE id = job.entity_id AND audio_url = job.storage_path
         AND audio_expires_at <= clock_timestamp();
    END IF;
  END IF;

  UPDATE public.content_retention_jobs
     SET state = 'completed', completed_at = clock_timestamp(),
         lease_token = NULL, lease_until = NULL, updated_at = clock_timestamp()
   WHERE id = job.id;
  RETURN true;
END
$$;

CREATE FUNCTION public.fail_content_retention_job(
  p_job_id uuid,
  p_lease_token uuid,
  p_error_code text
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  IF p_error_code IS NULL OR p_error_code !~ '^[a-z0-9_]{1,64}$' THEN
    RAISE EXCEPTION 'Invalid retention error code';
  END IF;
  UPDATE public.content_retention_jobs
     SET state = CASE WHEN attempts >= 12 THEN 'failed' ELSE 'retry' END,
         available_at = clock_timestamp() + make_interval(mins => 5 * LEAST(attempts, 12)),
         lease_token = NULL,
         lease_until = NULL,
         last_error_code = p_error_code,
         updated_at = clock_timestamp()
   WHERE id = p_job_id
     AND state = 'processing'
     AND lease_token = p_lease_token
     AND lease_until > clock_timestamp();
  RETURN FOUND;
END
$$;

CREATE FUNCTION public.enqueue_orphan_audio_cleanup(
  p_user_id uuid,
  p_storage_path text,
  p_due_at timestamptz DEFAULT clock_timestamp()
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE result uuid;
BEGIN
  IF p_storage_path IS NULL OR p_storage_path NOT LIKE p_user_id::text || '/%'
     OR p_storage_path ~ '(^|/)(\.|\.\.)(/|$)'
     OR p_storage_path ~ '[%?#\\]' THEN
    RAISE EXCEPTION 'Unsafe orphan audio path';
  END IF;
  INSERT INTO public.content_retention_jobs(
    job_type, entity_id, owner_id, storage_bucket, storage_path, due_at
  ) VALUES (
    'orphan_audio', gen_random_uuid(), p_user_id, 'briefings', p_storage_path, p_due_at
  )
  ON CONFLICT DO NOTHING
  RETURNING id INTO result;
  IF result IS NULL THEN
    SELECT id INTO result FROM public.content_retention_jobs
     WHERE job_type = 'orphan_audio' AND storage_path = p_storage_path;
  END IF;
  RETURN result;
END
$$;

REVOKE ALL ON FUNCTION public.claim_content_retention(integer, integer)
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.complete_content_retention_job(uuid, uuid, boolean)
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.fail_content_retention_job(uuid, uuid, text)
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.enqueue_orphan_audio_cleanup(uuid, text, timestamptz)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.claim_content_retention(integer, integer) TO service_role;
GRANT EXECUTE ON FUNCTION public.complete_content_retention_job(uuid, uuid, boolean) TO service_role;
GRANT EXECUTE ON FUNCTION public.fail_content_retention_job(uuid, uuid, text) TO service_role;
GRANT EXECUTE ON FUNCTION public.enqueue_orphan_audio_cleanup(uuid, text, timestamptz) TO service_role;

COMMIT;
