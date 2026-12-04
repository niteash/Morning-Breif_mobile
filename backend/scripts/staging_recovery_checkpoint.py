#!/usr/bin/env python3
"""Create, verify, or restore a NayThit staging recovery checkpoint.

Hosted export is intentionally opt-in. It reads only the fixed staging project and
never changes its database or Storage. Restore is restricted to a local disposable
PostgreSQL 17 database whose name starts with ``naythit_restore_test_``.
"""

from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import mimetypes
import os
import re
import shutil
import stat
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from pathlib import PurePosixPath
from urllib.parse import urlparse

import requests


PROJECT_REF = "wwtntxknfjagdjdgiaxu"
PROJECT_NAME = "morning-brief-staging"
EXPECTED_DB_HOST = f"db.{PROJECT_REF}.supabase.co"
CURRENT_MIGRATION_HEAD = "20261204102936"
REVIEWED_CHECKPOINT_HEADS = frozenset({
    "20261125151816",
    "20261129103949",
    "20261202175641",
    CURRENT_MIGRATION_HEAD,
})
EXPORT_AUTHORIZATION = f"AUTHORIZED_STAGING_EXPORT:{PROJECT_REF}"
RESTORE_AUTHORIZATION = "AUTHORIZED_DISPOSABLE_LOCAL_RESTORE"
PRIVATE_BUCKETS = ("briefings", "profile-images")
REQUIRED_FILES = (
    "roles.sql",
    "schema.sql",
    "data.sql",
    "history_schema.sql",
    "history_data.sql",
    "managed_customizations.sql",
    "repo_migrations.sha256",
    "table_counts.json",
)
REPO_ROOT = Path(__file__).resolve().parents[2]


class CheckpointError(RuntimeError):
    """A recovery safety or integrity requirement was not met."""


def _run(
    command: list[str],
    *,
    environment: dict[str, str] | None = None,
    stdout_path: Path | None = None,
    cwd: Path | None = None,
) -> str:
    output = None
    if stdout_path is not None:
        output = stdout_path.open("wb")
    try:
        result = subprocess.run(
            command,
            check=False,
            stdout=output or subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            text=output is None,
            cwd=cwd,
        )
    finally:
        if output is not None:
            output.close()
    if result.returncode:
        # Provider output can contain connection details. Report only the command
        # identity and exit status, never stderr or environment values.
        raise CheckpointError(
            f"Command {Path(command[0]).name} failed with exit status {result.returncode}"
        )
    if stdout_path is not None:
        os.chmod(stdout_path, 0o600)
        return ""
    return str(result.stdout).strip()


def _major_version(executable: str) -> int:
    output = _run([executable, "--version"])
    match = re.search(r"\b(\d+)(?:\.\d+)+\b", output)
    if not match:
        raise CheckpointError(f"Could not determine {executable} version")
    return int(match.group(1))


def _require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise CheckpointError(f"Required tool is unavailable: {name}")
    return path


def _require_secure_file(path: Path) -> None:
    if not path.is_file() or path.is_symlink():
        raise CheckpointError(f"Required private file is missing or unsafe: {path.name}")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise CheckpointError(f"Private file must be owner-only (0600): {path.name}")


def _service_config(path: Path, service: str) -> dict[str, str]:
    _require_secure_file(path)
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(path)
    if service not in parser:
        raise CheckpointError("Requested PostgreSQL service is not configured")
    return {key: value.strip() for key, value in parser[service].items()}


def validate_staging_service(path: Path, service: str) -> None:
    values = _service_config(path, service)
    if values.get("host", "").lower() != EXPECTED_DB_HOST:
        raise CheckpointError("PostgreSQL service does not target NayThit staging")
    if values.get("dbname", "postgres") != "postgres":
        raise CheckpointError("Staging PostgreSQL service must target database postgres")
    if values.get("sslmode") not in {"verify-full", "require"}:
        raise CheckpointError("Staging PostgreSQL service must require TLS")


def validate_local_restore_service(path: Path, service: str) -> None:
    values = _service_config(path, service)
    host = values.get("host", "").lower()
    database = values.get("dbname", "")
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise CheckpointError("Restore target must be a local disposable database")
    if not database.startswith("naythit_restore_test_"):
        raise CheckpointError("Restore database name must start with naythit_restore_test_")


def verify_management_identity(access_token: str) -> dict:
    response = requests.get(
        f"https://api.supabase.com/v1/projects/{PROJECT_REF}",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=25,
    )
    if response.status_code != 200:
        raise CheckpointError(
            f"Staging project identity check returned HTTP {response.status_code}"
        )
    project = response.json()
    if (
        project.get("id") != PROJECT_REF
        or project.get("name") != PROJECT_NAME
        or project.get("status") != "ACTIVE_HEALTHY"
    ):
        raise CheckpointError("Supabase project identity or health does not match staging")
    return {
        "id": project["id"],
        "name": project["name"],
        "region": project.get("region"),
        "status": project["status"],
        "database_version": (project.get("database") or {}).get("version"),
    }


def _psql_environment(service_file: Path) -> dict[str, str]:
    return {
        **os.environ,
        "PGSERVICEFILE": str(service_file.resolve()),
        "PGCONNECT_TIMEOUT": "15",
    }


def _psql(
    executable: str,
    service: str,
    service_file: Path,
    query: str,
) -> str:
    return _run(
        [
            executable,
            "--no-psqlrc",
            "--set",
            "ON_ERROR_STOP=1",
            "--tuples-only",
            "--no-align",
            "--dbname",
            f"service={service}",
            "--command",
            query,
        ],
        environment=_psql_environment(service_file),
    )


def _safe_table_name(schema: str, table: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", schema):
        raise CheckpointError("Unsafe schema identifier returned by database")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", table):
        raise CheckpointError("Unsafe table identifier returned by database")
    return f'"{schema}"."{table}"'


def collect_table_counts(
    psql: str,
    service: str,
    service_file: Path,
) -> dict[str, int]:
    rows = _psql(
        psql,
        service,
        service_file,
        """
        SELECT n.nspname || E'\\t' || c.relname
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r','p')
          AND n.nspname IN ('public','auth','storage','supabase_migrations')
          AND NOT (n.nspname = 'storage' AND c.relname IN ('buckets_vectors','vector_indexes'))
        ORDER BY n.nspname, c.relname;
        """,
    )
    counts: dict[str, int] = {}
    for line in rows.splitlines():
        if not line:
            continue
        schema, table = line.split("\t", 1)
        qualified = _safe_table_name(schema, table)
        value = _psql(
            psql,
            service,
            service_file,
            f"SELECT pg_catalog.count(*) FROM {qualified};",
        )
        counts[f"{schema}.{table}"] = int(value)
    return counts


MANAGED_CUSTOMIZATIONS_QUERY = r"""
WITH policy_ddl AS (
  SELECT 1 AS section, n.nspname, c.relname, p.polname,
         pg_catalog.format(
           'DROP POLICY IF EXISTS %I ON %I.%I;%sCREATE POLICY %I ON %I.%I AS %s FOR %s TO %s%s%s;',
           p.polname, n.nspname, c.relname, chr(10), p.polname, n.nspname, c.relname,
           CASE WHEN p.polpermissive THEN 'PERMISSIVE' ELSE 'RESTRICTIVE' END,
           CASE p.polcmd WHEN 'r' THEN 'SELECT' WHEN 'a' THEN 'INSERT'
             WHEN 'w' THEN 'UPDATE' WHEN 'd' THEN 'DELETE' ELSE 'ALL' END,
           pg_catalog.coalesce((SELECT pg_catalog.string_agg(
              CASE role_oid WHEN 0 THEN 'PUBLIC' ELSE pg_catalog.quote_ident(r.rolname) END,
              ', ' ORDER BY role_oid)
            FROM pg_catalog.unnest(p.polroles) role_oid
            LEFT JOIN pg_catalog.pg_roles r ON r.oid = role_oid), 'PUBLIC'),
           CASE WHEN p.polqual IS NULL THEN '' ELSE
             ' USING (' || pg_catalog.pg_get_expr(p.polqual, p.polrelid) || ')' END,
           CASE WHEN p.polwithcheck IS NULL THEN '' ELSE
             ' WITH CHECK (' || pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) || ')' END
         ) AS ddl
  FROM pg_catalog.pg_policy p
  JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
  JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname IN ('auth','storage')
), trigger_ddl AS (
  SELECT 2 AS section, n.nspname, c.relname, t.tgname AS polname,
         pg_catalog.format(
           'DROP TRIGGER IF EXISTS %I ON %I.%I;%s%s;',
           t.tgname, n.nspname, c.relname, chr(10), pg_catalog.pg_get_triggerdef(t.oid, true)
         ) AS ddl
  FROM pg_catalog.pg_trigger t
  JOIN pg_catalog.pg_class c ON c.oid = t.tgrelid
  JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
  JOIN pg_catalog.pg_proc f ON f.oid = t.tgfoid
  JOIN pg_catalog.pg_namespace fn ON fn.oid = f.pronamespace
  WHERE NOT t.tgisinternal
    AND n.nspname IN ('auth','storage')
    AND fn.nspname NOT IN ('auth','storage','supabase_functions')
)
SELECT ddl FROM (
  SELECT * FROM policy_ddl UNION ALL SELECT * FROM trigger_ddl
) customizations
ORDER BY section, nspname, relname, polname;
"""


def write_managed_customizations(
    psql: str,
    service: str,
    service_file: Path,
    destination: Path,
) -> None:
    ddl = _psql(psql, service, service_file, MANAGED_CUSTOMIZATIONS_QUERY)
    destination.write_text(
        "-- Generated read-only from staging auth/storage custom policies and triggers.\n"
        "-- Restore only into a disposable Supabase environment with platform schemas.\n"
        + ddl
        + "\n",
        encoding="utf-8",
    )
    os.chmod(destination, 0o600)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _files_for_manifest(root: Path) -> dict[str, dict[str, int | str]]:
    files: dict[str, dict[str, int | str]] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise CheckpointError("Checkpoint contains a symbolic link")
        if not path.is_file() or path.name in {"checkpoint.json", "SHA256SUMS"}:
            continue
        if stat.S_IMODE(path.stat().st_mode) & 0o077:
            raise CheckpointError(f"Checkpoint file is not owner-only: {path.name}")
        relative = path.relative_to(root).as_posix()
        files[relative] = {"sha256": _sha256(path), "bytes": path.stat().st_size}
    return files


def _write_manifest(root: Path, metadata: dict) -> None:
    files = _files_for_manifest(root)
    manifest = {**metadata, "files": files}
    manifest_path = root / "checkpoint.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chmod(manifest_path, 0o600)
    sums = "".join(
        f"{entry['sha256']}  {name}\n" for name, entry in sorted(files.items())
    )
    (root / "SHA256SUMS").write_text(sums, encoding="utf-8")
    os.chmod(root / "SHA256SUMS", 0o600)


def verify_checkpoint(root: Path) -> dict:
    if not root.is_dir() or root.is_symlink():
        raise CheckpointError("Checkpoint directory is missing or unsafe")
    manifest_path = root / "checkpoint.json"
    _require_secure_file(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("project_ref") != PROJECT_REF or manifest.get("project_name") != PROJECT_NAME:
        raise CheckpointError("Checkpoint identity is not NayThit staging")
    if manifest.get("migration_head") not in REVIEWED_CHECKPOINT_HEADS:
        raise CheckpointError("Checkpoint migration head is unexpected")
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise CheckpointError("Checkpoint file manifest is invalid")
    for name in REQUIRED_FILES:
        if name not in files:
            raise CheckpointError(f"Checkpoint is missing required file: {name}")
    if not any(
        name.startswith("platform_config/supabase/config.") for name in files
    ):
        raise CheckpointError("Checkpoint is missing non-secret platform configuration")
    for bucket in PRIVATE_BUCKETS:
        prefix = f"storage/{bucket}/"
        if not any(name.startswith(prefix) for name in files):
            raise CheckpointError(f"Checkpoint has no objects for private bucket: {bucket}")
        expected = (manifest.get("private_bucket_metadata") or {}).get(bucket, {}).get(
            "object_count"
        )
        actual_count = sum(name.startswith(prefix) for name in files)
        if expected != actual_count:
            raise CheckpointError(f"Private bucket object count does not match: {bucket}")
    actual = _files_for_manifest(root)
    if actual != files:
        raise CheckpointError("Checkpoint hash, size, or file set does not match manifest")
    expected_sums = "".join(
        f"{entry['sha256']}  {name}\n" for name, entry in sorted(files.items())
    )
    sums_path = root / "SHA256SUMS"
    _require_secure_file(sums_path)
    if sums_path.read_text(encoding="utf-8") != expected_sums:
        raise CheckpointError("SHA256SUMS does not match checkpoint manifest")
    return manifest


def _write_repo_migration_hashes(destination: Path) -> None:
    migrations = REPO_ROOT / "backend" / "migrations"
    lines = []
    for path in sorted(migrations.glob("*.sql")):
        lines.append(f"{_sha256(path)}  {path.name}\n")
    destination.write_text("".join(lines), encoding="utf-8")
    os.chmod(destination, 0o600)


def _safe_object_name(value: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts or "\x00" in value:
        raise CheckpointError("Storage returned an unsafe object name")
    return path


def _export_storage(root: Path) -> None:
    url = os.getenv("STAGING_SUPABASE_URL", "").strip().rstrip("/")
    if url != f"https://{PROJECT_REF}.supabase.co":
        raise CheckpointError("STAGING_SUPABASE_URL does not match NayThit staging")
    service_key = os.getenv("STAGING_SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not service_key:
        raise CheckpointError("STAGING_SUPABASE_SERVICE_ROLE_KEY is required")
    from supabase import create_client

    client = create_client(url, service_key)

    def download_prefix(bucket: str, prefix: str, destination: Path) -> int:
        offset = 0
        downloaded = 0
        while True:
            rows = client.storage.from_(bucket).list(
                prefix,
                {
                    "limit": 1000,
                    "offset": offset,
                    "sortBy": {"column": "name", "order": "asc"},
                },
            )
            if not isinstance(rows, list):
                raise CheckpointError("Storage listing returned an invalid result")
            for row in rows:
                name = row.get("name") if isinstance(row, dict) else None
                if not isinstance(name, str):
                    raise CheckpointError("Storage listing contains an invalid name")
                object_name = f"{prefix}/{name}" if prefix else name
                if row.get("id") is None:
                    downloaded += download_prefix(bucket, object_name, destination)
                    continue
                relative = _safe_object_name(object_name)
                local = destination.joinpath(*relative.parts)
                local.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                payload = client.storage.from_(bucket).download(object_name)
                if not isinstance(payload, bytes):
                    raise CheckpointError("Storage download returned invalid content")
                with local.open("xb") as output:
                    output.write(payload)
                os.chmod(local, 0o600)
                downloaded += 1
            if len(rows) < 1000:
                break
            offset += len(rows)
        return downloaded

    storage = root / "storage"
    storage.mkdir(mode=0o700)
    for bucket in PRIVATE_BUCKETS:
        destination = storage / bucket
        destination.mkdir(mode=0o700)
        if download_prefix(bucket, "", destination) == 0:
            raise CheckpointError(f"Expected private bucket is unexpectedly empty: {bucket}")


def collect_bucket_metadata(
    psql: str,
    service: str,
    service_file: Path,
) -> dict[str, dict[str, int | bool]]:
    rows = _psql(
        psql,
        service,
        service_file,
        """
        SELECT b.id || E'\\t' || b.public::text || E'\\t' ||
               pg_catalog.count(o.id)::text || E'\\t' ||
               pg_catalog.coalesce(pg_catalog.sum((o.metadata->>'size')::bigint), 0)::text
        FROM storage.buckets b
        LEFT JOIN storage.objects o ON o.bucket_id = b.id
        GROUP BY b.id, b.public
        ORDER BY b.id;
        """,
    )
    metadata: dict[str, dict[str, int | bool]] = {}
    for line in rows.splitlines():
        bucket, public, count, total_bytes = line.split("\t")
        metadata[bucket] = {
            "public": public == "true",
            "object_count": int(count),
            "total_bytes": int(total_bytes),
        }
    if set(metadata) != set(PRIVATE_BUCKETS):
        raise CheckpointError("Hosted Storage bucket set differs from reviewed staging set")
    if any(item["public"] for item in metadata.values()):
        raise CheckpointError("A reviewed private Storage bucket is public")
    if any(item["object_count"] <= 0 for item in metadata.values()):
        raise CheckpointError("A reviewed private Storage bucket is unexpectedly empty")
    return metadata


def create_checkpoint(args: argparse.Namespace) -> None:
    if os.getenv("NAYTHIT_STAGING_EXPORT_AUTHORIZATION") != EXPORT_AUTHORIZATION:
        raise CheckpointError("Separate staging user-data export authorization is required")
    access_token = os.getenv("SUPABASE_ACCESS_TOKEN", "").strip()
    if not access_token:
        raise CheckpointError("SUPABASE_ACCESS_TOKEN is required")
    output = args.output.resolve()
    if output.exists():
        raise CheckpointError("Checkpoint destination already exists")
    if output == REPO_ROOT or REPO_ROOT in output.parents:
        raise CheckpointError("Checkpoints must be written outside the Git repository")

    service_file = args.pg_service_file.resolve()
    validate_staging_service(service_file, args.pg_service)
    identity = verify_management_identity(access_token)
    supabase = _require_tool("supabase")
    psql = _require_tool("psql")
    if _major_version(psql) < 17:
        raise CheckpointError("PostgreSQL 17-compatible psql is required")
    cli_version = _run([supabase, "--version"])
    _run([supabase, "db", "dump", "--help"])

    output.mkdir(mode=0o700, parents=False)
    environment = {
        **os.environ,
        "SUPABASE_ACCESS_TOKEN": access_token,
        "SUPABASE_YES": "true",
    }
    try:
        dump_commands = (
            ("roles.sql", ["--role-only"]),
            ("schema.sql", []),
            (
                "data.sql",
                [
                    "--data-only",
                    "--use-copy",
                    "--exclude",
                    "storage.buckets_vectors",
                    "--exclude",
                    "storage.vector_indexes",
                    "--exclude",
                    "supabase_migrations.schema_migrations",
                ],
            ),
            ("history_schema.sql", ["--schema", "supabase_migrations"]),
            (
                "history_data.sql",
                ["--data-only", "--use-copy", "--schema", "supabase_migrations"],
            ),
        )
        for filename, flags in dump_commands:
            _run(
                [
                    supabase,
                    "db",
                    "dump",
                    f"--remote={PROJECT_REF}",
                    "--file",
                    str(output / filename),
                    *flags,
                ],
                environment=environment,
            )
            os.chmod(output / filename, 0o600)

        write_managed_customizations(
            psql, args.pg_service, service_file, output / "managed_customizations.sql"
        )
        counts = collect_table_counts(psql, args.pg_service, service_file)
        (output / "table_counts.json").write_text(
            json.dumps(counts, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        os.chmod(output / "table_counts.json", 0o600)
        _write_repo_migration_hashes(output / "repo_migrations.sha256")

        bucket_metadata = collect_bucket_metadata(
            psql, args.pg_service, service_file
        )

        # The database dump contains Storage metadata, not object bytes. Export
        # private objects separately through the supported Storage API.
        _export_storage(output)

        # Capture non-secret hosted Auth/API configuration. Supabase masks secret
        # values; recovery operators must re-provision secrets separately.
        config_root = output / "platform_config" / "supabase"
        config_root.mkdir(mode=0o700, parents=True)
        with tempfile.TemporaryDirectory(prefix="naythit-config-") as temporary:
            temporary_root = Path(temporary)
            _run([supabase, "init"], environment=environment, cwd=temporary_root)
            _run(
                [
                    supabase,
                    "config",
                    "pull",
                    f"--remote={PROJECT_REF}",
                    "--remote-label",
                    "staging",
                    "--yes",
                ],
                environment=environment,
                cwd=temporary_root,
            )
            candidates = list((temporary_root / "supabase").glob("config.*"))
            if len(candidates) != 1 or candidates[0].suffix not in {
                ".toml",
                ".json",
                ".jsonc",
            }:
                raise CheckpointError("Supabase config pull produced an unexpected file set")
            shutil.copyfile(candidates[0], config_root / candidates[0].name)
            os.chmod(config_root / candidates[0].name, 0o600)

        migration_head = _psql(
            psql,
            args.pg_service,
            service_file,
            "SELECT version FROM supabase_migrations.schema_migrations ORDER BY version DESC LIMIT 1;",
        )
        server_version = _psql(
            psql, args.pg_service, service_file, "SHOW server_version;"
        )
        _write_manifest(
            output,
            {
                "format": 1,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "project_ref": PROJECT_REF,
                "project_name": PROJECT_NAME,
                "project_identity": identity,
                "migration_head": migration_head,
                "server_version": server_version,
                "supabase_cli_version": cli_version,
                "private_buckets": list(PRIVATE_BUCKETS),
                "private_bucket_metadata": bucket_metadata,
            },
        )
        verify_checkpoint(output)
    except Exception:
        # An incomplete directory can contain sensitive data. Keep it owner-only for
        # operator inspection/removal; never silently destroy evidence.
        os.chmod(output, 0o700)
        raise
    print(f"Verified staging recovery checkpoint created at {output}")


def _validate_local_supabase_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise CheckpointError("Storage restore target must be local")
    return value.rstrip("/")


def _verify_restored_counts(
    psql: str,
    service: str,
    service_file: Path,
    expected: dict[str, int],
) -> None:
    actual = collect_table_counts(psql, service, service_file)
    mismatches = {
        table: (count, actual.get(table))
        for table, count in expected.items()
        if actual.get(table) != count
    }
    if mismatches:
        raise CheckpointError(
            f"Restored table-count verification failed for {len(mismatches)} table(s)"
        )


def _restore_storage(root: Path) -> None:
    target_url = _validate_local_supabase_url(
        os.getenv("TARGET_SUPABASE_URL", "").strip()
    )
    service_key = os.getenv("TARGET_SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not service_key:
        raise CheckpointError("TARGET_SUPABASE_SERVICE_ROLE_KEY is required")
    from supabase import create_client

    client = create_client(target_url, service_key)
    for bucket in PRIVATE_BUCKETS:
        bucket_root = root / "storage" / bucket
        for path in sorted(bucket_root.rglob("*")):
            if not path.is_file():
                continue
            object_name = path.relative_to(bucket_root).as_posix()
            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            client.storage.from_(bucket).upload(
                object_name,
                path.read_bytes(),
                {"content-type": content_type, "upsert": "true"},
            )
            restored = client.storage.from_(bucket).download(object_name)
            if hashlib.sha256(restored).hexdigest() != _sha256(path):
                raise CheckpointError("Restored Storage object hash mismatch")


def restore_checkpoint(args: argparse.Namespace) -> None:
    if os.getenv("NAYTHIT_LOCAL_RESTORE_AUTHORIZATION") != RESTORE_AUTHORIZATION:
        raise CheckpointError("Disposable local restore authorization is required")
    root = args.checkpoint.resolve()
    manifest = verify_checkpoint(root)
    service_file = args.pg_service_file.resolve()
    validate_local_restore_service(service_file, args.pg_service)
    psql = _require_tool("psql")
    if _major_version(psql) < 17:
        raise CheckpointError("PostgreSQL 17-compatible psql is required")
    environment = _psql_environment(service_file)
    existing = _psql(
        psql,
        args.pg_service,
        service_file,
        "SELECT pg_catalog.to_regclass('public.profiles') IS NULL;",
    )
    if existing != "t":
        raise CheckpointError("Disposable restore target already contains NayThit schema")

    _run(
        [
            psql,
            "--no-psqlrc",
            "--single-transaction",
            "--set",
            "ON_ERROR_STOP=1",
            "--dbname",
            f"service={args.pg_service}",
            "--file",
            str(root / "roles.sql"),
            "--command",
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;",
            "--command",
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon, authenticated;",
            "--command",
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;",
            "--file",
            str(root / "schema.sql"),
            "--command",
            "SET session_replication_role = replica;",
            "--file",
            str(root / "data.sql"),
            "--file",
            str(root / "history_schema.sql"),
            "--file",
            str(root / "history_data.sql"),
            "--command",
            "SET session_replication_role = origin;",
            "--file",
            str(root / "managed_customizations.sql"),
        ],
        environment=environment,
    )
    _restore_storage(root)
    counts = json.loads((root / "table_counts.json").read_text(encoding="utf-8"))
    _verify_restored_counts(psql, args.pg_service, service_file, counts)
    restored_head = _psql(
        psql,
        args.pg_service,
        service_file,
        "SELECT version FROM supabase_migrations.schema_migrations ORDER BY version DESC LIMIT 1;",
    )
    if restored_head != manifest["migration_head"]:
        raise CheckpointError("Restored migration history does not match checkpoint")
    print("Verified checkpoint restore in disposable local environment")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("--output", required=True, type=Path)
    create.add_argument("--pg-service-file", required=True, type=Path)
    create.add_argument("--pg-service", default="naythit_staging")
    create.set_defaults(handler=create_checkpoint)
    verify = subparsers.add_parser("verify")
    verify.add_argument("checkpoint", type=Path)
    verify.set_defaults(handler=lambda args: verify_checkpoint(args.checkpoint.resolve()))
    restore = subparsers.add_parser("restore")
    restore.add_argument("checkpoint", type=Path)
    restore.add_argument("--pg-service-file", required=True, type=Path)
    restore.add_argument("--pg-service", default="naythit_restore")
    restore.set_defaults(handler=restore_checkpoint)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.handler(args)
    if args.command == "verify":
        print("Checkpoint integrity verified")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        raise SystemExit(
            f"Recovery checkpoint operation failed ({type(error).__name__}); no secrets printed"
        )
