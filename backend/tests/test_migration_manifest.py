import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'migrations' / 'STAGING_MIGRATION_MANIFEST.json'
STAGE18 = ROOT / 'migrations' / '20261128113136_account_deletion_storage_hardening.sql'


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_staging_manifest_is_complete_and_local_hashes_are_current():
    manifest = json.loads(MANIFEST.read_text())
    entries = manifest['entries']

    assert manifest['project_ref'] == 'wwtntxknfjagdjdgiaxu'
    assert manifest['last_applied_version'] == '20261125151816'
    assert manifest['authoritative_future_directory'] == 'backend/migrations'
    assert len(entries) == 20
    assert [entry['hosted_version'] for entry in entries] == sorted(
        entry['hosted_version'] for entry in entries
    )
    assert len({entry['hosted_version'] for entry in entries}) == 20
    for entry in entries:
        path = ROOT.parent / entry['local_path']
        assert path.is_file()
        assert sha256(path) == entry['local_sha256']
        expected = 'exact_match' if entry['hosted_sha256'] == entry['local_sha256'] else 'hash_mismatch'
        assert entry['verification'] == expected


def test_stage18_artifact_and_unrecorded_profile_exception_are_explicit():
    manifest = json.loads(MANIFEST.read_text())
    proposed = manifest['proposed_migrations']
    missing = manifest['unrecorded_schema_artifacts']

    assert proposed == [{
        'local_version': '20261128113136',
        'name': 'account_deletion_storage_hardening',
        'local_path': 'backend/migrations/20261128113136_account_deletion_storage_hardening.sql',
        'local_sha256': sha256(STAGE18),
        'verification': 'reviewed_not_applied',
        'required_hosted_predecessor': '20261125151816',
    }]
    assert len(missing) == 1
    assert missing[0]['name'] == 'add_user_profile_fields_and_avatars'
    assert missing[0]['verification'] == 'catalog_equivalent_deployed_sql_unverified'
