# Stage 18 account-deletion migration recovery notes

This proposal remains review-only. Installing the SQL is transactional and performs no
account-data backfill. Runtime deletion requests are intentionally destructive and cannot
be reversed by rolling the schema back.

## Canonical rollout location and ordering

Stage 18E designates `backend/migrations` as the authoritative future rollout directory;
hosted versions are assigned by the authorized migration connector. Historical exceptions
and byte hashes are recorded in `../migrations/STAGING_MIGRATION_MANIFEST.json`. The
immutable artifact is
`../migrations/20261128113136_account_deletion_storage_hardening.sql`; it is byte-identical
to this proposal and requires hosted predecessor `20261125151816`. Do not deploy either
file without separate approval of SHA-256
`062c84f454fb21bdfc0c05c5838246b4f8c75f918d0700b5a2681167a91c6413`.

With all account-deletion and persistent workers disabled:

1. Export schema, function, policy, trigger, owner and grant metadata.
2. Verify every prerequisite named at the top of the SQL and run the disposable local
   PostgreSQL suite.
3. Follow `../migrations/STAGE18_STAGING_DEPLOYMENT_PLAN.md` and apply the immutable
   migration before deploying the new backend. Old code remains
   compatible because existing RPC signatures are preserved.
4. Deploy the backend and verify the API with workers still disabled.
5. Enable deletion processing only in a separate approved operation.

Deploying the new worker before the migration fails closed at the missing
`anonymize_deletion_billing_events` RPC. Deploying the migration first is compatible with
the old webhook because the trigger transparently anonymizes unsafe identifiers.

## Rollback and recovery

Keep workers disabled and roll the backend back first. In one reviewed transaction:

- restore the four prior `profile-images` policies from the profile migration;
- drop the four new restrictive `account_must_be_active` policies;
- drop the eight added `account_write_guard` triggers;
- drop `anonymize_inactive_billing_event` from `billing_events`, then its function;
- drop `deletion_profile_image_paths`, `anonymize_deletion_billing_events`, and
  `retry_exhausted_account_deletion`;
- restore `request_account_deletion`, `finish_account_deletion`, and
  `run_production_retention` from their named predecessor migrations;
- reapply the predecessor REVOKE/GRANT statements and verify owners/search paths.

Do not remove failed deletion markers as rollback. Queue deletions, Auth deletion, Storage
API removals, and billing UUID anonymization already performed at runtime are irreversible.
The exact operator recovery RPC requeues a 20-attempt terminal job while preserving its
marker. It requires the inspected user ID and `requested_at`, a failed state, exactly 20
attempts, and no lease. Recovery must still be followed by normal worker verification of
Auth, private Storage, application rows, and billing identifiers.

The migration owner must be the trusted database migration owner. All new
`SECURITY DEFINER` functions fix `search_path` to `pg_catalog, public`; executable worker
and recovery RPCs are service-role only, while the trigger function is not directly
executable by API roles.

## Disposable PostgreSQL verification

Use a fresh local PostgreSQL database only:

```sh
createdb -h 127.0.0.1 -p 55439 morning_brief_test_stage18c
DATABASE_TEST_URL=postgresql://127.0.0.1:55439/morning_brief_test_stage18c \
  .venv/bin/python backend/db_tests/account_deletion_stage18c_checks.py
```

The runner rejects remote hosts and database names outside `morning_brief_test*`. It also
accepts a PostgreSQL Unix socket only when its absolute path is under `/tmp`.
