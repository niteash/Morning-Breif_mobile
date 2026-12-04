BEGIN;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

REVOKE ALL PRIVILEGES ON TABLE public.publisher_permission_records
  FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT ON TABLE public.publisher_permission_records TO service_role;

REVOKE ALL PRIVILEGES ON TABLE public.content_retention_jobs
  FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.content_retention_jobs TO service_role;

COMMIT;
