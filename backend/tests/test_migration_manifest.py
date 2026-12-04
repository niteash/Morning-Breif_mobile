import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'migrations' / 'STAGING_MIGRATION_MANIFEST.json'
STAGE18 = ROOT / 'migrations' / '20261128113136_account_deletion_storage_hardening.sql'
STAGE19 = ROOT / 'migrations' / '20261202060006_news_item_licensing_metadata.sql'
STAGE19G4 = ROOT / 'migrations' / '20261203132725_content_retention_and_publisher_rights.sql'
STAGE19G4_HARDENING = (
    ROOT / 'migrations' / '20261204100250_content_retention_least_privilege.sql'
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_staging_manifest_is_complete_and_local_hashes_are_current():
    manifest = json.loads(MANIFEST.read_text())
    entries = manifest['entries']

    assert manifest['project_ref'] == 'wwtntxknfjagdjdgiaxu'
    assert manifest['last_applied_version'] == '20261204102936'
    assert manifest['authoritative_future_directory'] == 'backend/migrations'
    assert len(entries) == 24
    assert [entry['hosted_version'] for entry in entries] == sorted(
        entry['hosted_version'] for entry in entries
    )
    assert len({entry['hosted_version'] for entry in entries}) == 24
    assert entries[-1]['hosted_version'] == manifest['last_applied_version']
    for entry in entries:
        path = ROOT.parent / entry['local_path']
        assert path.is_file()
        assert sha256(path) == entry['local_sha256']
        expected = 'exact_match' if entry['hosted_sha256'] == entry['local_sha256'] else 'hash_mismatch'
        assert entry['verification'] == expected


def test_applied_release_artifacts_and_unrecorded_profile_exception_are_explicit():
    manifest = json.loads(MANIFEST.read_text())
    proposed = manifest['proposed_migrations']
    missing = manifest['unrecorded_schema_artifacts']

    assert proposed == []
    entries_by_name = {
        entry['hosted_name']: entry for entry in manifest['entries']
    }
    assert entries_by_name['account_deletion_storage_hardening'] == {
        'hosted_version': '20261129103949',
        'hosted_name': 'account_deletion_storage_hardening',
        'hosted_sha256': sha256(STAGE18),
        'local_path': (
            'backend/migrations/'
            '20261128113136_account_deletion_storage_hardening.sql'
        ),
        'local_sha256': sha256(STAGE18),
        'verification': 'exact_match',
    }
    assert entries_by_name['news_item_licensing_metadata'] == {
        'hosted_version': '20261202175641',
        'hosted_name': 'news_item_licensing_metadata',
        'hosted_sha256': sha256(STAGE19),
        'local_path': (
            'backend/migrations/'
            '20261202060006_news_item_licensing_metadata.sql'
        ),
        'local_sha256': sha256(STAGE19),
        'verification': 'exact_match',
    }
    assert entries_by_name['content_retention_and_publisher_rights'] == {
        'hosted_version': '20261204073936',
        'hosted_name': 'content_retention_and_publisher_rights',
        'hosted_sha256': sha256(STAGE19G4),
        'local_path': (
            'backend/migrations/'
            '20261203132725_content_retention_and_publisher_rights.sql'
        ),
        'local_sha256': sha256(STAGE19G4),
        'verification': 'exact_match',
    }
    assert entries_by_name['content_retention_least_privilege'] == {
        'hosted_version': '20261204102936',
        'hosted_name': 'content_retention_least_privilege',
        'hosted_sha256': sha256(STAGE19G4_HARDENING),
        'local_path': (
            'backend/migrations/'
            '20261204100250_content_retention_least_privilege.sql'
        ),
        'local_sha256': sha256(STAGE19G4_HARDENING),
        'verification': 'exact_match',
    }
    assert len(missing) == 1
    assert missing[0]['name'] == 'add_user_profile_fields_and_avatars'
    assert missing[0]['verification'] == 'catalog_equivalent_deployed_sql_unverified'
