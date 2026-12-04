import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest


SCRIPT = Path(__file__).parents[1] / "scripts" / "staging_recovery_checkpoint.py"
SPEC = importlib.util.spec_from_file_location("staging_recovery_checkpoint", SCRIPT)
checkpoint = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(checkpoint)


def _private_file(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    os.chmod(path, 0o600)
    return path


def test_staging_service_requires_exact_project_host_and_tls(tmp_path):
    good = _private_file(
        tmp_path / "pg_service.conf",
        "[naythit_staging]\n"
        f"host={checkpoint.EXPECTED_DB_HOST}\n"
        "dbname=postgres\nsslmode=verify-full\npassword=not-a-real-secret\n",
    )
    checkpoint.validate_staging_service(good, "naythit_staging")

    wrong = _private_file(
        tmp_path / "wrong.conf",
        "[naythit_staging]\nhost=db.production.supabase.co\n"
        "dbname=postgres\nsslmode=verify-full\n",
    )
    with pytest.raises(checkpoint.CheckpointError, match="does not target NayThit staging"):
        checkpoint.validate_staging_service(wrong, "naythit_staging")


@pytest.mark.parametrize(
    "host,database",
    [
        (checkpoint.EXPECTED_DB_HOST, "naythit_restore_test_one"),
        ("localhost", "postgres"),
        ("example.com", "naythit_restore_test_one"),
    ],
)
def test_restore_service_rejects_remote_or_non_disposable_targets(tmp_path, host, database):
    service = _private_file(
        tmp_path / f"{database}.conf",
        f"[restore]\nhost={host}\ndbname={database}\npassword=not-a-real-secret\n",
    )
    with pytest.raises(checkpoint.CheckpointError):
        checkpoint.validate_local_restore_service(service, "restore")


def test_restore_service_accepts_only_local_prefixed_database(tmp_path):
    service = _private_file(
        tmp_path / "local.conf",
        "[restore]\nhost=127.0.0.1\ndbname=naythit_restore_test_20261128\n",
    )
    checkpoint.validate_local_restore_service(service, "restore")


def _fixture_checkpoint(tmp_path: Path) -> Path:
    root = tmp_path / "snapshot"
    root.mkdir(mode=0o700, parents=True)
    for name in checkpoint.REQUIRED_FILES:
        _private_file(root / name, f"fixture {name}\n")
    for bucket in checkpoint.PRIVATE_BUCKETS:
        directory = root / "storage" / bucket
        directory.mkdir(parents=True, mode=0o700)
        _private_file(directory / "fixture.bin", bucket)
    platform = root / "platform_config" / "supabase"
    platform.mkdir(parents=True, mode=0o700)
    _private_file(platform / "config.toml", "project_id = 'fixture'\n")
    checkpoint._write_manifest(
        root,
        {
            "format": 1,
            "project_ref": checkpoint.PROJECT_REF,
            "project_name": checkpoint.PROJECT_NAME,
            "migration_head": "20261125151816",
            "private_bucket_metadata": {
                bucket: {"public": False, "object_count": 1, "total_bytes": len(bucket)}
                for bucket in checkpoint.PRIVATE_BUCKETS
            },
        },
    )
    return root


def test_checkpoint_integrity_detects_tampering_and_symlinks(tmp_path):
    root = _fixture_checkpoint(tmp_path)
    checkpoint.verify_checkpoint(root)
    (root / "schema.sql").write_text("tampered", encoding="utf-8")
    with pytest.raises(checkpoint.CheckpointError, match="does not match manifest"):
        checkpoint.verify_checkpoint(root)

    root = _fixture_checkpoint(tmp_path / "second")
    link = root / "storage" / "briefings" / "unsafe-link"
    link.symlink_to(root / "schema.sql")
    with pytest.raises(checkpoint.CheckpointError, match="symbolic link"):
        checkpoint.verify_checkpoint(root)


def test_manifest_uses_sha256_and_contains_no_secret_values(tmp_path):
    root = _fixture_checkpoint(tmp_path)
    manifest = json.loads((root / "checkpoint.json").read_text())
    expected = hashlib.sha256((root / "schema.sql").read_bytes()).hexdigest()
    assert manifest["files"]["schema.sql"]["sha256"] == expected
    serialized = json.dumps(manifest)
    assert "not-a-real-secret" not in serialized
    assert "SUPABASE_ACCESS_TOKEN" not in serialized


def test_create_requires_separate_export_authorization(monkeypatch, tmp_path):
    monkeypatch.delenv("NAYTHIT_STAGING_EXPORT_AUTHORIZATION", raising=False)
    args = type("Args", (), {
        "output": tmp_path / "outside-repo",
        "pg_service_file": tmp_path / "missing",
        "pg_service": "naythit_staging",
    })()
    with pytest.raises(checkpoint.CheckpointError, match="Separate staging user-data"):
        checkpoint.create_checkpoint(args)


@pytest.mark.parametrize(
    "value",
    ["../another-user/file", "/absolute/file", "folder/../../escape", ""],
)
def test_storage_object_names_cannot_escape_checkpoint(value):
    with pytest.raises(checkpoint.CheckpointError, match="unsafe object name"):
        checkpoint._safe_object_name(value)


def test_restore_requires_separate_local_restore_authorization(monkeypatch, tmp_path):
    monkeypatch.delenv("NAYTHIT_LOCAL_RESTORE_AUTHORIZATION", raising=False)
    args = type("Args", (), {
        "checkpoint": tmp_path / "missing",
        "pg_service_file": tmp_path / "missing",
        "pg_service": "restore",
    })()
    with pytest.raises(checkpoint.CheckpointError, match="Disposable local restore"):
        checkpoint.restore_checkpoint(args)


def test_gate4_recovery_heads_preserve_verified_checkpoint_and_current_schema():
    assert checkpoint.CURRENT_MIGRATION_HEAD == "20261204102936"
    assert "20261202175641" in checkpoint.REVIEWED_CHECKPOINT_HEADS
    assert checkpoint.CURRENT_MIGRATION_HEAD in checkpoint.REVIEWED_CHECKPOINT_HEADS
