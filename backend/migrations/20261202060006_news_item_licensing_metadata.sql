BEGIN;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';

ALTER TABLE public.news_items
  ADD COLUMN source_id text,
  ADD COLUMN usage_basis text,
  ADD COLUMN license_url text,
  ADD COLUMN permission_status text,
  ADD COLUMN permission_evidence_reference text,
  ADD COLUMN permission_verified_at timestamptz,
  ADD COLUMN attribution_author text,
  ADD COLUMN attribution_source_url text,
  ADD COLUMN adaptation_disclosure text,
  ADD COLUMN image_rights_status text,
  ADD COLUMN source_policy_version text;

COMMENT ON COLUMN public.news_items.source_id IS
  'Stable reviewed RSS registry identifier; NULL marks a historical unverified row.';
COMMENT ON COLUMN public.news_items.permission_status IS
  'Commercial summarization permission snapshot. NULL is never eligible.';
COMMENT ON COLUMN public.news_items.permission_evidence_reference IS
  'Publisher policy or direct-permission evidence reviewed at permission_verified_at.';
COMMENT ON COLUMN public.news_items.adaptation_disclosure IS
  'Disclosure that must accompany an AI-generated adaptation.';
COMMENT ON COLUMN public.news_items.image_rights_status IS
  'Independent media-rights status; text permission never implies image permission.';
COMMENT ON COLUMN public.news_items.source_policy_version IS
  'Version/date identifier for the reviewed publisher policy snapshot.';

ALTER TABLE public.news_items
  ADD CONSTRAINT news_items_source_id_format_check
    CHECK (source_id IS NULL OR source_id ~ '^[a-z0-9]+(?:_[a-z0-9]+)*$') NOT VALID,
  ADD CONSTRAINT news_items_permission_status_check
    CHECK (
      permission_status IS NULL OR permission_status IN (
        'verified',
        'verified_publisher_default',
        'verified_item',
        'unverified',
        'revoked',
        'restricted',
        'excluded_third_party_text'
      )
    ) NOT VALID,
  ADD CONSTRAINT news_items_image_rights_status_check
    CHECK (
      image_rights_status IS NULL OR image_rights_status IN (
        'verified',
        'excluded_third_party_or_unverified',
        'restricted',
        'unverified'
      )
    ) NOT VALID,
  ADD CONSTRAINT news_items_licensing_completeness_check
    CHECK (
      permission_status IS NULL OR permission_status NOT IN (
        'verified', 'verified_publisher_default', 'verified_item'
      ) OR (
        source_id IS NOT NULL
        AND usage_basis IS NOT NULL
        AND license_url IS NOT NULL
        AND permission_evidence_reference IS NOT NULL
        AND permission_verified_at IS NOT NULL
        AND attribution_source_url IS NOT NULL
        AND adaptation_disclosure IS NOT NULL
        AND image_rights_status IS NOT NULL
        AND source_policy_version IS NOT NULL
      )
    ) NOT VALID;

COMMIT;
