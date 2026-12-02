"""Static backward-compatibility checks for the reviewed licensing migration."""
from pathlib import Path


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "20261202060006_news_item_licensing_metadata.sql"
)


def test_licensing_migration_is_additive_transactional_and_bounded():
    sql = MIGRATION.read_text(encoding="utf-8")
    upper = sql.upper()
    assert upper.startswith("BEGIN;") and upper.rstrip().endswith("COMMIT;")
    assert "SET LOCAL LOCK_TIMEOUT = '5S';" in upper
    assert "SET LOCAL STATEMENT_TIMEOUT = '60S';" in upper
    assert "ALTER TABLE PUBLIC.NEWS_ITEMS" in upper
    assert "DROP TABLE" not in upper
    assert "DROP COLUMN" not in upper
    assert "DELETE FROM" not in upper
    assert "UPDATE PUBLIC.NEWS_ITEMS" not in upper
    assert "ALTER COLUMN" not in upper


def test_existing_rows_remain_valid_and_unverified_after_migration():
    sql = MIGRATION.read_text(encoding="utf-8")
    for column in (
        "source_id", "usage_basis", "license_url", "permission_status",
        "permission_evidence_reference", "permission_verified_at",
        "attribution_author", "attribution_source_url",
        "adaptation_disclosure", "image_rights_status", "source_policy_version",
    ):
        assert f"ADD COLUMN {column} " in sql
        assert f"ADD COLUMN {column} " + "text NOT NULL" not in sql
    assert "permission_status IS NULL" in sql
    assert "NULL marks a historical unverified row" in sql


def test_verified_new_rows_require_complete_attribution_snapshot():
    sql = MIGRATION.read_text(encoding="utf-8")
    for required in (
        "source_id IS NOT NULL", "usage_basis IS NOT NULL",
        "license_url IS NOT NULL", "permission_evidence_reference IS NOT NULL",
        "permission_verified_at IS NOT NULL", "attribution_source_url IS NOT NULL",
        "adaptation_disclosure IS NOT NULL", "image_rights_status IS NOT NULL",
        "source_policy_version IS NOT NULL",
    ):
        assert required in sql
