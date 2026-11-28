"""Exercise Stage 18C SQL against a disposable local PostgreSQL database."""
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, urlparse


url = os.environ.get('DATABASE_TEST_URL', '')
parsed = urlparse(url)
socket_host = parse_qs(parsed.query).get('host', [''])[0]
local_target = parsed.hostname in {'127.0.0.1', 'localhost'} or (
    parsed.hostname is None and socket_host.startswith('/tmp/')
)
if not local_target or not parsed.path.startswith('/morning_brief_test'):
    raise SystemExit('Set DATABASE_TEST_URL to a disposable localhost morning_brief_test* database')
root = Path(__file__).resolve().parent


def sql(statement, ok=True):
    result = subprocess.run(
        ['psql', url, '-XAt', '-v', 'ON_ERROR_STOP=1', '-c', statement],
        capture_output=True, text=True,
    )
    if ok and result.returncode:
        raise AssertionError(result.stderr)
    if not ok:
        assert result.returncode != 0, 'Expected statement to fail'
    return result.stdout.strip()


if sql("SELECT count(*) FROM information_schema.tables WHERE table_schema='public'") != '0':
    raise SystemExit('Use a fresh empty disposable database')
sql(root.joinpath('fixture.sql').read_text())
sql(root.parent.joinpath('migrations/001_reliable_writes.sql').read_text())
sql(root.parent.joinpath('migrations/20261109024013_durable_notification_delivery.sql').read_text())
sql(root.parent.joinpath('migrations/20261109025525_recoverable_account_deletion.sql').read_text())
sql(root.parent.joinpath('migrations/20261113173705_private_account_availability.sql').read_text())
sql(root.joinpath('stage18c_fixture.sql').read_text())
sql(root.parent.joinpath('migrations/20261128113136_account_deletion_storage_hardening.sql').read_text())

functions = (
    'anonymize_inactive_billing_event()',
    'anonymize_deletion_billing_events(uuid,uuid)',
    'retry_exhausted_account_deletion(uuid,timestamp with time zone)',
)
for function in functions:
    assert sql(f"SELECT pg_get_userbyid(proowner)=current_user FROM pg_proc WHERE oid='public.{function}'::regprocedure") == 't'
    assert 'search_path=pg_catalog, public' in sql(
        f"SELECT array_to_string(proconfig, ',') FROM pg_proc WHERE oid='public.{function}'::regprocedure")
for role in ('anon', 'authenticated'):
    for function in functions:
        assert sql(f"SELECT has_function_privilege('{role}','public.{function}','EXECUTE')") == 'f'
assert sql("SELECT has_function_privilege('service_role','public.anonymize_deletion_billing_events(uuid,uuid)','EXECUTE')") == 't'
assert sql("SELECT has_function_privilege('service_role','public.retry_exhausted_account_deletion(uuid,timestamp with time zone)','EXECUTE')") == 't'
print('PASS: Stage 18C function ownership, fixed search paths and grants')

x = '00000000-0000-4000-8000-000000000018'
y = '00000000-0000-4000-8000-000000000019'
sql(f"INSERT INTO auth.users(id) VALUES('{x}'),('{y}'); INSERT INTO profiles(id) VALUES('{x}'),('{y}')")
sql(f"INSERT INTO storage.objects(bucket_id,name) VALUES('profile-images','{x}/avatar.jpg'),('profile-images','{y}/avatar.jpg')")


def request_with_delay(user_id):
    return sql(f"BEGIN; SET ROLE service_role; SELECT request_account_deletion('{user_id}'); SELECT pg_sleep(0.5); COMMIT")


with ThreadPoolExecutor(max_workers=2) as pool:
    deletion = pool.submit(request_with_delay, x)
    time.sleep(0.1)
    event = pool.submit(sql, f"SET ROLE service_role; INSERT INTO billing_events(event_id,event_type,app_user_id) VALUES('late','TEST','{x}')")
    deletion.result()
    event.result()
assert sql("SELECT app_user_id IS NULL FROM billing_events WHERE event_id='late'") == 't'


def event_with_delay():
    return sql(f"BEGIN; SET ROLE service_role; INSERT INTO billing_events(event_id,event_type,app_user_id) VALUES('overlap','TEST','{y}'); SELECT pg_sleep(0.5); COMMIT")


with ThreadPoolExecutor(max_workers=2) as pool:
    event = pool.submit(event_with_delay)
    time.sleep(0.1)
    deletion = pool.submit(sql, f"SET ROLE service_role; SELECT request_account_deletion('{y}')")
    event.result()
    deletion.result()
assert sql("SELECT app_user_id IS NULL FROM billing_events WHERE event_id='overlap'") == 't'
assert sql("SELECT count(*) FROM billing_events") == '2'
print('PASS: both billing/deletion lock orderings preserve events without user UUIDs')

assert sql(f"SET ROLE authenticated; SET request.jwt.claim.sub='{x}'; SELECT count(*) FROM storage.objects WHERE bucket_id='profile-images'").splitlines()[-1] == '0'
assert sql(f"SET ROLE authenticated; SET request.jwt.claim.sub='{y}'; SELECT count(*) FROM storage.objects WHERE bucket_id='profile-images'").splitlines()[-1] == '0'
assert sql("SELECT count(*) FROM storage.objects WHERE bucket_id='profile-images'") == '2'
print('PASS: stale authenticated sessions lose profile-image access without cross-user deletion')

# Only the exact inspected terminal marker can be requeued.
z = '00000000-0000-4000-8000-000000000020'
sql(f"INSERT INTO auth.users(id) VALUES('{z}'); INSERT INTO account_deletion_jobs(user_id,state,attempts,available_at) VALUES('{z}','failed',20,clock_timestamp())")
exhausted = sql(f"SELECT user_id::text||'|'||requested_at::text FROM account_deletion_jobs WHERE user_id='{z}'")
user_id, requested_at = exhausted.split('|', 1)
assert sql(f"SET ROLE service_role; SELECT retry_exhausted_account_deletion('{user_id}',timestamptz '2000-01-01')").splitlines()[-1] == 'f'
assert sql(f"SET ROLE service_role; SELECT retry_exhausted_account_deletion('{user_id}',timestamptz '{requested_at}')").splitlines()[-1] == 't'
assert sql(f"SELECT state||':'||attempts FROM account_deletion_jobs WHERE user_id='{user_id}'") == 'pending:0'
assert sql(f"SELECT account_is_active('{user_id}')") == 'f'
print('PASS: exact operator recovery requeues work without removing the deletion fence')

sql(f"UPDATE account_deletion_jobs SET state='failed',attempts=20,available_at=clock_timestamp()-interval '31 days' WHERE user_id='{z}'; INSERT INTO storage.objects(bucket_id,name) VALUES('profile-images','{z}/retained.jpg')")
sql("SET ROLE service_role; SELECT run_production_retention()")
assert sql(f"SELECT count(*) FROM account_deletion_jobs WHERE user_id='{z}'") == '1'
sql(f"DELETE FROM auth.users WHERE id='{z}'")
sql("SET ROLE service_role; SELECT run_production_retention()")
assert sql(f"SELECT count(*) FROM account_deletion_jobs WHERE user_id='{z}'") == '1'
print('PASS: retention cannot remove a failed fence while Auth or private Storage remains')
