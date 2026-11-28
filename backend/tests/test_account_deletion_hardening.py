from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROPOSAL = ROOT / 'schema_proposals' / '20261128_account_deletion_storage_hardening.sql'
MIGRATION = ROOT / 'migrations' / '20261128113136_account_deletion_storage_hardening.sql'


def proposal_sql() -> str:
    return MIGRATION.read_text()


def test_reviewed_proposal_matches_immutable_migration_artifact():
    assert PROPOSAL.read_bytes() == MIGRATION.read_bytes()


def test_profile_image_cleanup_is_private_service_only_and_storage_api_driven():
    sql = proposal_sql()
    service = (ROOT / 'app' / 'services' / 'account_deletion.py').read_text()

    assert "('profile-images', 'deletion_profile_image_paths')" in service
    assert "storage.from_(bucket).remove(paths)" in service
    assert "bucket_id = 'profile-images'" in sql
    assert "name LIKE p_user_id::text || '/%'" in sql
    assert 'REVOKE ALL ON FUNCTION public.deletion_profile_image_paths(uuid, uuid)' in sql
    assert 'GRANT EXECUTE ON FUNCTION public.deletion_profile_image_paths(uuid, uuid)' in sql
    assert 'TO service_role' in sql
    assert 'DELETE FROM STORAGE.OBJECTS' not in sql.upper()


def test_stale_tokens_and_newer_account_tables_are_fenced():
    sql = proposal_sql()

    assert sql.count('morning_brief_private.my_account_is_active()') >= 7
    for table in (
        'account_trials', 'article_bookmarks', 'briefing_requests',
        'story_feedback', 'listening_progress', 'breaking_news_deliveries',
        'purchase_entitlements', 'pronunciation_reports',
    ):
        assert f"'{table}'" in sql
    assert "DELETE FROM public.breaking_news_deliveries WHERE user_id = p_user_id" in sql
    assert "DELETE FROM public.briefing_requests WHERE user_id = p_user_id" in sql
    assert "DELETE FROM public.briefing_generation_jobs WHERE user_id = p_user_id" in sql


def test_completion_verifies_all_current_account_linked_records_without_shared_news():
    sql = proposal_sql()

    expected = {
        'profiles': 'id',
        'user_categories': 'user_id',
        'briefings': 'user_id',
        'device_tokens': 'user_id',
        'briefing_generation_jobs': 'user_id',
        'notification_deliveries': 'user_id',
        'account_trials': 'user_id',
        'article_bookmarks': 'user_id',
        'briefing_requests': 'user_id',
        'story_feedback': 'user_id',
        'listening_progress': 'user_id',
        'breaking_news_deliveries': 'user_id',
        'purchase_entitlements': 'user_id',
        'pronunciation_reports': 'user_id',
        'billing_events': 'app_user_id',
    }
    for table, owner_column in expected.items():
        assert f'public.{table} WHERE {owner_column} = p_user_id' in sql

    assert 'UPDATE public.billing_events SET app_user_id = NULL' in sql
    assert 'DELETE FROM public.news_items' not in sql
    assert 'DELETE FROM public.categories' not in sql


def test_proposal_is_review_only_and_transactional():
    sql = proposal_sql().strip()

    assert sql.startswith('-- REVIEW ONLY.')
    assert 'BEGIN;' in sql
    assert "SET LOCAL lock_timeout = '5s';" in sql
    assert "SET LOCAL statement_timeout = '120s';" in sql
    assert "SET LOCAL idle_in_transaction_session_timeout = '60s';" in sql
    assert sql.endswith('COMMIT;')


def test_retention_cannot_remove_a_failed_marker_while_account_data_remains():
    sql = proposal_sql()
    retention = sql.split('CREATE OR REPLACE FUNCTION public.run_production_retention', 1)[1]

    assert "job.state = 'failed'" in retention
    assert 'NOT EXISTS (SELECT 1 FROM auth.users WHERE id = job.user_id)' in retention
    assert "bucket_id = 'briefings'" in retention
    assert "bucket_id = 'profile-images'" in retention
    assert 'public.billing_events WHERE app_user_id = job.user_id' in retention


def test_late_billing_events_are_database_anonymized_and_lease_swept():
    sql = proposal_sql()
    service = (ROOT / 'app' / 'services' / 'account_deletion.py').read_text()
    billing = (ROOT / 'app' / 'routes' / 'billing.py').read_text()

    assert 'FOR KEY SHARE' in sql
    assert 'CREATE TRIGGER anonymize_inactive_billing_event' in sql
    assert 'BEFORE INSERT OR UPDATE OF app_user_id ON public.billing_events' in sql
    assert 'NEW.app_user_id := NULL' in sql
    assert 'anonymize_deletion_billing_events' in service
    assert service.index('anonymize_deletion_billing_events') < service.index('finish_account_deletion')
    assert "select('app_user_id')" in billing


def test_new_security_definers_are_fixed_path_and_service_only():
    sql = proposal_sql()
    for signature in (
        'public.anonymize_inactive_billing_event()',
        'public.anonymize_deletion_billing_events(uuid, uuid)',
        'public.retry_exhausted_account_deletion(uuid, timestamptz)',
    ):
        assert f'REVOKE ALL ON FUNCTION {signature}' in sql
    assert sql.count('SET search_path = pg_catalog, public') >= 7
    assert 'GRANT EXECUTE ON FUNCTION public.anonymize_deletion_billing_events(uuid, uuid)' in sql
    assert 'GRANT EXECUTE ON FUNCTION public.retry_exhausted_account_deletion(uuid, timestamptz)' in sql


def test_exhausted_recovery_preserves_marker_and_requires_exact_terminal_record():
    sql = proposal_sql()
    recovery = sql.split('CREATE FUNCTION public.retry_exhausted_account_deletion', 1)[1]

    assert "state = 'failed'" in recovery
    assert 'attempts = 20' in recovery
    assert 'requested_at = p_requested_at' in recovery
    assert 'lease_token IS NULL' in recovery
    assert 'lease_until IS NULL' in recovery
    assert 'DELETE FROM public.account_deletion_jobs' not in recovery.split('CREATE OR REPLACE FUNCTION', 1)[0]
