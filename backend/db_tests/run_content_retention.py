"""Apply and exercise content retention on an empty disposable localhost database."""
import os
import subprocess
from pathlib import Path
from urllib.parse import urlparse

url = os.environ.get("DATABASE_TEST_URL", "")
parsed = urlparse(url)
if parsed.hostname not in {"127.0.0.1", "localhost"} or not parsed.path.startswith("/morning_brief_test"):
    raise SystemExit("Set DATABASE_TEST_URL to a disposable localhost morning_brief_test* database")
root = Path(__file__).resolve().parents[1]


def sql(statement, *, ok=True):
    result = subprocess.run(
        ["psql", url, "-XAt", "-v", "ON_ERROR_STOP=1", "-c", statement],
        capture_output=True, text=True,
    )
    if ok and result.returncode:
        raise AssertionError(result.stderr)
    if not ok and result.returncode == 0:
        raise AssertionError("Expected SQL statement to fail")
    return result.stdout.strip()


assert sql("SELECT count(*) FROM information_schema.tables WHERE table_schema='public'") == "0"
sql("""
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon NOLOGIN; END IF; END $$;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF; END $$;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN CREATE ROLE service_role NOLOGIN BYPASSRLS; END IF; END $$;
ALTER ROLE service_role NOLOGIN BYPASSRLS;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT ALL PRIVILEGES ON TABLES TO anon, authenticated, service_role;
CREATE SCHEMA auth; CREATE TABLE auth.users(id uuid PRIMARY KEY);
CREATE TABLE public.account_deletion_jobs(user_id uuid PRIMARY KEY, state text);
CREATE TABLE public.news_items(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), description text, content text,
  title text NOT NULL, source text NOT NULL, url text NOT NULL,
  source_id text, permission_status text, permission_evidence_reference text,
  attribution_author text, attribution_source_url text, adaptation_disclosure text,
  license_url text, usage_basis text, image_rights_status text, source_policy_version text
);
CREATE TABLE public.briefings(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  script text, source_metadata jsonb, chapters jsonb, audio_url text, updated_at timestamptz DEFAULT now()
);
""")
sql(root.joinpath("migrations/20261203132725_content_retention_and_publisher_rights.sql").read_text())
assert sql(
    "SELECT has_table_privilege('service_role', "
    "'publisher_permission_records', 'UPDATE, DELETE, TRUNCATE')"
) == "t"
sql(root.joinpath("migrations/20261204100250_content_retention_least_privilege.sql").read_text())

assert sql("""
SELECT has_table_privilege('service_role', 'publisher_permission_records', 'SELECT, INSERT')
   AND NOT has_table_privilege(
     'service_role', 'publisher_permission_records',
     'UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER'
   )
   AND has_table_privilege(
     'service_role', 'content_retention_jobs', 'SELECT, INSERT, UPDATE, DELETE'
   )
   AND NOT has_table_privilege(
     'service_role', 'content_retention_jobs', 'TRUNCATE, REFERENCES, TRIGGER'
   )
   AND NOT has_any_column_privilege(
     'service_role', 'publisher_permission_records', 'UPDATE'
   )
   AND NOT has_any_column_privilege(
     'service_role', 'content_retention_jobs', 'REFERENCES'
   )
""") == "t"
for role in ("anon", "authenticated"):
    assert sql(f"""
    SELECT NOT has_table_privilege(
      '{role}', 'publisher_permission_records',
      'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER'
    ) AND NOT has_table_privilege(
      '{role}', 'content_retention_jobs',
      'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER'
    )
    """) == "t"
for function in (
    "claim_content_retention(integer,integer)",
    "complete_content_retention_job(uuid,uuid,boolean)",
    "fail_content_retention_job(uuid,uuid,text)",
    "enqueue_orphan_audio_cleanup(uuid,text,timestamp with time zone)",
):
    assert sql(
        f"SELECT has_function_privilege('service_role', '{function}', 'EXECUTE') "
        f"AND NOT has_function_privilege('anon', '{function}', 'EXECUTE') "
        f"AND NOT has_function_privilege('authenticated', '{function}', 'EXECUTE')"
    ) == "t"

u = "00000000-0000-4000-8000-000000000001"
v = "00000000-0000-4000-8000-000000000002"
permission = "10000000-0000-4000-8000-000000000001"
news = "20000000-0000-4000-8000-000000000001"
briefing = "30000000-0000-4000-8000-000000000001"
blocked = "30000000-0000-4000-8000-000000000002"
sql(f"INSERT INTO auth.users VALUES ('{u}'),('{v}')")
sql(f"""SET ROLE service_role; INSERT INTO publisher_permission_records(
 id,source_id,publisher_legal_name,status,permission_basis,evidence_reference,evidence_sha256,
 policy_version,attribution_template,effective_at,verified_at,verified_by,
 commercial_ai_summary_allowed,burmese_translation_allowed,tts_audio_allowed,
 advertising_supported_allowed,paid_subscription_allowed,raw_excerpt_retention_days,
 generated_artifact_retention_days,metadata_retention_days)
 VALUES ('{permission}','source','Publisher','verified','direct_written_permission','private/evidence',
 repeat('a',64),'v1','Publisher + canonical URL',now()-interval '1 day',now(),'operator',
 true,true,true,true,true,30,90,365)""")
sql(f"SET ROLE service_role; SELECT id FROM publisher_permission_records WHERE id='{permission}'")
sql(f"SET ROLE service_role; UPDATE publisher_permission_records SET policy_version='v2' WHERE id='{permission}'", ok=False)
sql(f"SET ROLE service_role; DELETE FROM publisher_permission_records WHERE id='{permission}'", ok=False)
sql("SET ROLE service_role; TRUNCATE publisher_permission_records", ok=False)
sql("SET ROLE service_role; UPDATE content_retention_jobs SET updated_at=updated_at WHERE false")
sql("SET ROLE service_role; DELETE FROM content_retention_jobs WHERE false")
sql("SET ROLE service_role; TRUNCATE content_retention_jobs", ok=False)
sql(f"""INSERT INTO news_items(id,title,source,url,description,content,permission_record_id,
 excerpt_expires_at,metadata_expires_at) VALUES
 (gen_random_uuid(),'Rejected','Publisher','https://example.invalid/full','excerpt','full article',
 '{permission}',now()-interval '1 second',now()+interval '300 days')""", ok=False)
sql(f"""INSERT INTO news_items(id,title,source,url,description,content,permission_record_id,
 excerpt_expires_at,metadata_expires_at) VALUES
 ('{news}','Title','Publisher','https://example.invalid/story','excerpt',NULL,
 '{permission}',now()-interval '1 second',now()+interval '300 days')""")
sql(f"""INSERT INTO briefings(id,user_id,script,source_metadata,chapters,audio_url,
 content_expires_at,audio_expires_at) VALUES
 ('{briefing}','{u}','script','{{}}','[]','{u}/day/audio.mp3',now()-interval '1 second',now()-interval '1 second'),
 ('{blocked}','{v}','script','{{}}','[]','{v}/day/audio.mp3',now()-interval '1 second',now()-interval '1 second')""")
sql(f"INSERT INTO account_deletion_jobs VALUES ('{v}','pending')")

rows = sql("SET ROLE service_role; SELECT job_type FROM claim_content_retention(10,300) ORDER BY job_type")
assert rows.splitlines()[-3:] == ["briefing_audio", "briefing_content", "news_excerpt"]
news_job = sql("SELECT id||'|'||lease_token FROM content_retention_jobs WHERE job_type='news_excerpt'").split("|")
assert sql(f"SET ROLE service_role; SELECT complete_content_retention_job('{news_job[0]}','{news_job[1]}',false)").splitlines()[-1] == "t"
assert sql(f"SELECT (description IS NULL AND content IS NULL AND title='Title' AND url='https://example.invalid/story') FROM news_items WHERE id='{news}'") == "t"

audio_job = sql("SELECT id||'|'||lease_token FROM content_retention_jobs WHERE job_type='briefing_audio'").split("|")
sql(f"SET ROLE service_role; SELECT complete_content_retention_job('{audio_job[0]}','{audio_job[1]}',false)", ok=False)
assert sql(f"SET ROLE service_role; SELECT complete_content_retention_job('{audio_job[0]}','{audio_job[1]}',true)").splitlines()[-1] == "t"
assert sql(f"SELECT (audio_url IS NULL AND audio_cleanup_state='removed') FROM briefings WHERE id='{briefing}'") == "t"
content_job = sql("SELECT id FROM content_retention_jobs WHERE job_type='briefing_content'")
sql(f"UPDATE content_retention_jobs SET lease_until=now()-interval '1 second' WHERE id='{content_job}'")
reclaimed = sql("SET ROLE service_role; SELECT job_type FROM claim_content_retention(1,300)")
assert reclaimed.splitlines()[-1] == "briefing_content"
assert sql(f"SELECT count(*) FROM content_retention_jobs WHERE owner_id='{v}'") == "0"

sql("SET ROLE authenticated; SELECT * FROM publisher_permission_records", ok=False)
sql("SET ROLE authenticated; SELECT * FROM content_retention_jobs", ok=False)
sql("SET ROLE authenticated; SELECT claim_content_retention(1,300)", ok=False)
print("PASS: retention leases, least privilege, immutable publisher evidence, Storage confirmation, deletion priority, and service-only access")
