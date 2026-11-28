-- Additional disposable-only objects required by the Stage 18C proposal.
-- Apply only after backend/db_tests/run.py to a localhost morning_brief_test* DB.
CREATE FUNCTION storage.foldername(text) RETURNS text[]
LANGUAGE sql IMMUTABLE AS $$ SELECT string_to_array($1, '/') $$;
CREATE FUNCTION storage.extension(text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$ SELECT split_part($1, '.', array_length(string_to_array($1, '.'), 1)) $$;
ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY;
GRANT USAGE ON SCHEMA storage TO authenticated, service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON storage.objects TO authenticated, service_role;
CREATE POLICY "Users can read own profile images" ON storage.objects
  FOR SELECT TO authenticated
  USING (bucket_id='profile-images' AND (storage.foldername(name))[1]=auth.uid()::text);
CREATE POLICY "Users can upload own profile images" ON storage.objects
  FOR INSERT TO authenticated
  WITH CHECK (bucket_id='profile-images' AND (storage.foldername(name))[1]=auth.uid()::text
    AND storage.extension(name) IN ('jpg','jpeg','png','webp'));
CREATE POLICY "Users can update own profile images" ON storage.objects
  FOR UPDATE TO authenticated
  USING (bucket_id='profile-images' AND (storage.foldername(name))[1]=auth.uid()::text)
  WITH CHECK (bucket_id='profile-images' AND (storage.foldername(name))[1]=auth.uid()::text
    AND storage.extension(name) IN ('jpg','jpeg','png','webp'));
CREATE POLICY "Users can delete own profile images" ON storage.objects
  FOR DELETE TO authenticated
  USING (bucket_id='profile-images' AND (storage.foldername(name))[1]=auth.uid()::text);

CREATE TABLE account_trials(user_id uuid PRIMARY KEY, created_at timestamptz DEFAULT now());
CREATE TABLE article_bookmarks(user_id uuid NOT NULL, article_id uuid NOT NULL DEFAULT gen_random_uuid());
CREATE TABLE briefing_requests(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  briefing_date date NOT NULL DEFAULT current_date,
  state text NOT NULL DEFAULT 'queued',
  progress integer NOT NULL DEFAULT 0,
  message text,
  error_code text,
  lease_token uuid,
  lease_until timestamptz,
  attempts integer NOT NULL DEFAULT 0,
  finished_at timestamptz,
  updated_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE story_feedback(user_id uuid NOT NULL, id uuid PRIMARY KEY DEFAULT gen_random_uuid());
CREATE TABLE listening_progress(user_id uuid NOT NULL, id uuid PRIMARY KEY DEFAULT gen_random_uuid());
CREATE TABLE breaking_news_deliveries(user_id uuid NOT NULL, id uuid PRIMARY KEY DEFAULT gen_random_uuid());
CREATE TABLE purchase_entitlements(user_id uuid PRIMARY KEY, active boolean DEFAULT false);
CREATE TABLE pronunciation_reports(user_id uuid NOT NULL, id uuid PRIMARY KEY DEFAULT gen_random_uuid());
CREATE TABLE billing_events(
  event_id text PRIMARY KEY, event_type text NOT NULL, app_user_id uuid,
  environment text NOT NULL DEFAULT 'unknown', received_at timestamptz DEFAULT now(),
  processed_at timestamptz, error_code text);
ALTER TABLE briefing_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE story_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE listening_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE pronunciation_reports ENABLE ROW LEVEL SECURITY;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO service_role;
