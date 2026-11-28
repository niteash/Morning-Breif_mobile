# Stage 18H — manual staging recovery checkpoint

Status on 28 November 2026: **NO-GO**. Tooling is prepared, but no hosted user data or
private Storage object was exported and no checkpoint was restore-tested. Preparation is
not backup readiness.

## Verified source identity

- Supabase project ref: `wwtntxknfjagdjdgiaxu`
- Project name: `morning-brief-staging`
- Region: `ap-southeast-1`
- Status: `ACTIVE_HEALTHY`
- PostgreSQL: 17.11
- Migration ledger head: `20261125151816`
- Stage 18 migration `20261128113136` is absent.
- Edge Functions: none.

The checkpoint script verifies the same ref, name, health, database host, database name,
TLS mode, server version, and migration head immediately before accepting an export. It
cannot target production.

The two private buckets currently requiring byte-level export are:

| Bucket | Public | Object count | Bytes at preflight | Restriction |
|---|---:|---:|---:|---|
| `briefings` | no | 13 | 18,799,632 | `audio/mpeg`, 20 MiB/object |
| `profile-images` | no | 2 | 295,074 | JPEG/PNG/WebP, 5 MiB/object |

Counts are metadata-only observations. Object names and content were not read.

## Why one dump is insufficient

`supabase db dump` excludes Supabase-managed schema definitions (`auth`, `storage`, and
extension schemas) by default. The default schema dump also excludes data and custom roles.
The official manual recovery sequence therefore requires separate roles, schema, and
data dumps. The data dump includes application rows, Auth data, Storage metadata, and
other database-backed state, but it does **not** include the actual Storage object bytes.

NayThit's checkpoint contains:

1. `roles.sql` — custom roles.
2. `schema.sql` — application schema, functions, grants, RLS, triggers and permissions.
3. `data.sql` — application/Auth/Storage metadata and data, using `COPY`; vector Storage
   tables are excluded as recommended by Supabase.
4. `history_schema.sql` and `history_data.sql` — hosted migration history.
5. `managed_customizations.sql` — exact custom policies and application-owned triggers on
   managed `auth`/`storage` tables, generated from `pg_catalog` read-only.
6. `platform_config/` — non-secret hosted configuration pulled by the current Supabase
   CLI. Provider secrets remain masked and require secure reconfiguration.
7. `repo_migrations.sha256` — hashes of authoritative checked-in migration artifacts.
8. `table_counts.json` — exact row counts across `public`, `auth`, `storage`, and
   `supabase_migrations` for restore comparison.
9. `storage/briefings/` and `storage/profile-images/` — private object bytes downloaded
   through the supported Storage API.
10. `checkpoint.json` and `SHA256SUMS` — project identity, versions, complete file set,
    sizes, and SHA-256 integrity values.

Auth users, identities, sessions and password hashes in the data dump are highly
sensitive. JWT signing keys, API keys, OAuth provider secrets, database passwords,
management tokens, project root encryption keys, provider dashboards, log history,
Railway variables, and external RevenueCat/Google/Azure/Gemini records are not made
recoverable by this checkpoint. They require separate provider recovery procedures.

## Prerequisites

Before any export, the authorized operator must have:

- explicit approval to extract staging user data and private Storage objects;
- the current Supabase CLI, with `db dump`, `config pull`, and `--remote=<ref>` support;
- Docker available for CLI database tooling;
- PostgreSQL 17-or-newer `psql` for catalog capture and restore;
- a Supabase management access token, staging service-role key, and database password;
- an encrypted, owner-controlled destination outside the Git repository and outside
  ordinary cloud-sync folders;
- a `0600` PostgreSQL service file outside the repository.

Local preparation completed on 28 November 2026:

- PostgreSQL client/server 17.12 is installed at
  `/opt/homebrew/opt/postgresql@17/bin`;
- Supabase CLI 3.4.0 is installed and exposes `db dump`, `config pull`, and the reviewed
  `--remote=<ref>` target syntax;
- FileVault is on for the APFS data volume;
- `/Users/nikki/.naythit-recovery` and its `checkpoints` directory are `0700` and outside
  Git and the normal Desktop/Documents sync locations;
- the private PostgreSQL service file is `0600`;
- a PostgreSQL 17.12 server listens only on `127.0.0.1:55432`, with the empty disposable
  database `naythit_restore_test_stage18h`; and
- the restore-target guard accepted that service and rejects remote hosts or database
  names without the `naythit_restore_test_` prefix.

The Docker 29.8.0 client is installed, but the Docker daemon is not running. A complete
Supabase restore rehearsal requires the local Auth/Storage/API services as well as
PostgreSQL, so starting a disposable local Supabase stack remains a prerequisite after
export authorization. A vanilla PostgreSQL database alone is not accepted as proof of a
complete recovery rehearsal.

Example private service file (placeholders only):

```ini
[naythit_staging]
host=db.wwtntxknfjagdjdgiaxu.supabase.co
port=5432
dbname=postgres
user=postgres
password=<staging database password>
sslmode=verify-full
```

Set file mode to `0600`. Never place it in Git, shell history, tickets, or reports.

## Authorized snapshot procedure

The following is a future operator procedure, not authorization to execute it now:

```sh
export SUPABASE_ACCESS_TOKEN='<management token>'
export STAGING_SUPABASE_URL='https://wwtntxknfjagdjdgiaxu.supabase.co'
export STAGING_SUPABASE_SERVICE_ROLE_KEY='<staging secret key>'
export NAYTHIT_STAGING_EXPORT_AUTHORIZATION='AUTHORIZED_STAGING_EXPORT:wwtntxknfjagdjdgiaxu'

.venv/bin/python backend/scripts/staging_recovery_checkpoint.py create \
  --pg-service-file '/path/on/encrypted-volume/pg_service.conf' \
  --pg-service naythit_staging \
  --output '/path/on/encrypted-volume/naythit-staging-YYYYMMDDTHHMMSSZ'
```

Unset all credential and authorization variables immediately afterward. The script:

- refuses a destination inside this repository;
- creates a new `0700` directory and never overwrites one;
- never prints provider errors or credentials;
- writes files as `0600`;
- preserves an incomplete owner-only directory for incident inspection rather than
  silently deleting sensitive evidence;
- verifies every file hash before reporting success.

Reverify later with no hosted access:

```sh
.venv/bin/python backend/scripts/staging_recovery_checkpoint.py verify \
  '/path/on/encrypted-volume/naythit-staging-YYYYMMDDTHHMMSSZ'
```

## Disposable restore rehearsal

Never restore over staging or production. Prepare a fresh local Supabase/PostgreSQL 17
stack and a database named `naythit_restore_test_<timestamp>`. The local PostgreSQL
service file must point only to `localhost`, `127.0.0.1`, or `::1` and be `0600`.

```sh
export NAYTHIT_LOCAL_RESTORE_AUTHORIZATION='AUTHORIZED_DISPOSABLE_LOCAL_RESTORE'
export TARGET_SUPABASE_URL='http://127.0.0.1:<local-api-port>'
export TARGET_SUPABASE_SERVICE_ROLE_KEY='<local disposable service-role key>'

.venv/bin/python backend/scripts/staging_recovery_checkpoint.py restore \
  '/path/on/encrypted-volume/naythit-staging-YYYYMMDDTHHMMSSZ' \
  --pg-service-file '/path/on/encrypted-volume/local_restore_pg_service.conf' \
  --pg-service naythit_restore
```

Restore uses one database transaction for roles/schema/data/history/customizations, then
uploads object bytes through the supported Storage API with upsert to materialize the
restored metadata. It downloads every restored object again and compares SHA-256, compares
all captured table counts, and verifies the migration head. Destroy the disposable local
stack after recording sanitized results.

For the prepared local PostgreSQL environment, prepend the versioned binaries before any
rehearsal and start/stop the server explicitly:

```sh
export PATH="/opt/homebrew/opt/postgresql@17/bin:$PATH"
pg_ctl -D "$HOME/.naythit-recovery/postgres17" \
  -l "$HOME/.naythit-recovery/postgres17.log" start

# Run only the separately authorized checkpoint restore into the disposable local stack.

pg_ctl -D "$HOME/.naythit-recovery/postgres17" stop
```

The owner-only service file is intentionally outside this repository. Do not copy it into
release artifacts or support tickets. The recovery operator must also start a current
local Supabase stack and provide its loopback API URL and local-only service key before the
Storage portion can be restored and verified.

## Secure custody

- Keep the checkpoint only on encrypted media or in a client-side encrypted vault.
- Maintain two encrypted copies in separate failure domains after a successful rehearsal.
- Limit decryption to the named recovery operator and one documented emergency delegate.
- Store decryption material separately from the snapshot; never commit either one.
- Record checkpoint timestamp, SHA-256 of `checkpoint.json`, custodian, expiry, restore-test
  result, and destruction date in a non-sensitive recovery register.
- Do not rely on `rm` as secure erasure on SSDs. Remove the encrypted volume/key or use the
  storage provider's cryptographic destruction procedure.
- Define a retention period before exporting; none is invented by this document.

## Remaining authorization and runtime gaps

- The authorized recovery operator has not been named. The release owner must designate
  the operator and emergency delegate before export.
- `ACCOUNT_DELETION_ENABLED` could not be rechecked: the existing staging operator access
  token returned HTTP 401, and no Railway credential is present. The public runtime still
  reports the account-deletion worker and all other persistent workers disabled, but that
  does not prove request admission is disabled.
- No snapshot exists, so no restore rehearsal has occurred.
- The Docker daemon/local Supabase stack is not running, so end-to-end Auth/Storage restore
  verification is not yet available even though the PostgreSQL 17 target is prepared.

## GO/NO-GO rule

Backup readiness becomes **GO** only after one authorized snapshot completes, offline
integrity verification passes, a fresh disposable PostgreSQL 17/Supabase restore passes,
both private buckets are byte-for-byte verified, the checkpoint is placed in approved
encrypted custody, and an authorized recovery operator accepts responsibility.

Until then, Stage 18 migration deployment remains **NO-GO**.
