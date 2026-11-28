# Stage 18 account-deletion hardening — controlled staging plan

This plan authorizes nothing. The migration is not applied until the user separately
approves the exact artifact and SHA-256.

## Immutable artifact

- Local version: `20261128113136`
- File: `20261128113136_account_deletion_storage_hardening.sql`
- SHA-256: `062c84f454fb21bdfc0c05c5838246b4f8c75f918d0700b5a2681167a91c6413`
- Required hosted predecessor: `20261125151816`
- Target only: `morning-brief-staging` / `wwtntxknfjagdjdgiaxu`
- PostgreSQL preflight baseline: `17.11.0.018`

The artifact is byte-identical to the reviewed proposal. It adds transaction-local
`lock_timeout=5s`, `statement_timeout=120s`, and
`idle_in_transaction_session_timeout=60s`; no account-deletion semantics changed.

## Preflight

1. Verify the connected project name, ref, API URL, health and PostgreSQL version.
2. List hosted migrations and require the last version to be exactly `20261125151816`.
3. Recompute the artifact SHA-256 and compare it with this plan and the manifest.
4. Confirm account deletion, account-deletion worker, retention, generation, billing
   processing, push, RSS ingestion and all persistent schedulers are disabled.
5. Confirm no active account-deletion lease or supervised deletion operation exists.
6. Export a schema-only metadata snapshot containing relevant columns, constraints,
   indexes, policies, triggers, function definitions, owners, `proconfig`, ACLs, table
   grants, both private bucket configurations and the migration ledger. Do not export
   application rows or Auth identities.
7. Confirm backup/PITR availability and an operator authorized to execute recovery. On the
   current Free-plan staging project, complete the manual checkpoint and isolated restore
   rehearsal in `STAGE18_BACKUP_READINESS.md`; preparation alone is not backup readiness.
8. Recheck that all prerequisites named in the migration exist and all proposed policy
   and trigger names remain collision-free.

Any mismatch aborts the rollout. Do not weaken predicates, alter history, or retry an
unknown partial operation.

## Deployment

1. Keep all workers and user-facing deletion requests disabled.
2. Submit the immutable SQL through one approved Supabase connector migration call.
3. The migration executes as one transaction. Its local timeouts make lock contention or
   a stalled operation fail and roll back instead of waiting indefinitely.
4. Record the returned hosted version, name and deployed-statement SHA-256. It must follow
   `20261125151816`; do not assume it will equal the local filename timestamp.

## Post-migration verification

Verify metadata only before deploying backend code:

- four profile-image policies include the active-account fence;
- four new restrictive account policies exist;
- eight new `account_write_guard` triggers exist without altering the six originals;
- the billing anonymization trigger exists;
- all new and replaced functions are owned by `postgres`, are `SECURITY DEFINER`, and
  fix `search_path` to `pg_catalog, public`;
- `anon` and `authenticated` cannot execute worker/recovery functions;
- `service_role` can execute only the intended RPCs;
- table grants, RLS state, constraints, indexes and bucket configuration are unchanged
  except for the reviewed objects;
- security and performance advisors introduce no unexpected warning.

Deploy the matching backend only after these checks. The database migration must precede
the new deletion worker because that worker requires `anonymize_deletion_billing_events`.
The old webhook remains compatible with the database trigger during the mixed-version
window. Keep workers disabled throughout.

## Disposable-account verification

This is a separate, explicitly approved staging write test. Use a newly created account
and a separate control account. Prepare profile data, categories, a bookmark, a device
token, owned briefing/audio, a private profile image, and synthetic billing events. Make
no RevenueCat, Gemini, Azure, FCM or RSS provider calls.

Verify request idempotency, immediate stale-JWT fencing, both Storage namespaces, a late
and duplicate billing event, one controlled worker invocation, complete account-linked
cleanup, billing-event UUID anonymization, control-account isolation, and signed Storage
denial after completion. Persistent workers remain disabled afterward.

## Rollback and incident recovery

Before any deletion runs, use a reviewed forward corrective migration to restore the four
captured Storage policies and three prior function definitions, remove only the new
policies/triggers/functions, and restore exact ACLs. Never delete or rewrite hosted
migration history.

After runtime deletion, Auth deletion, Storage removal, account-row deletion, queue
deletion and billing UUID anonymization are irreversible. A database restore can overwrite
unrelated staging changes and requires a separate incident decision. Exhausted deletion
jobs use only the exact operator recovery RPC; removing a deletion marker is not rollback.
