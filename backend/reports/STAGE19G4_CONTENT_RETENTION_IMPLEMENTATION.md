# NayThit Stage 19G.4 — local content-retention implementation

Date: 2026-12-03
Status: local implementation only; not deployed; retention periods are not live

## Scope

This change implements the Stage 19G.3 proposal without applying SQL or changing
Supabase/Railway. The migration is additive: historical `news_items` and
`briefings` receive nullable expiry fields and are not backfilled, rewritten, or
deleted during installation.

## Migration and deployment order

1. Preserve a fresh, restore-tested staging checkpoint.
2. Verify the hosted predecessor is the applied Stage 19 licensing migration
   (`20261202175641_news_item_licensing_metadata`).
3. Keep `RETENTION_WORKER_ENABLED=false`, ingestion/generation disabled, and
   account deletion disabled during migration.
4. Apply exactly
   `backend/migrations/20261203132725_content_retention_and_publisher_rights.sql`
   through the canonical connector-managed workflow after separate approval.
5. Verify tables, columns, indexes, functions, owners, grants, RLS and the
   migration ledger before deploying matching backend code.
6. Insert reviewed publisher permission records through an operator-only
   workflow. Do not backfill or infer approval from RSS registry entries.
7. Deploy the matching backend with the retention worker still disabled.
8. Run read-only API checks, one disposable permission/revocation test and a
   mocked/isolated Storage deletion test.
9. Enable the retention worker only under a separate approval and monitor one
   bounded run before scheduling it.

The old backend tolerates the additive schema. The new backend requires this
migration because its selects and RPCs reference the new columns/functions.

## Data behavior

- New approved imports require a current service-only permission record. The
  write path revalidates it after immutable-batch validation and derives expiry
  timestamps server-side.
- A newer suspended, revoked or expired permission record fences older approval
  versions. Selection and the generation pipeline independently revalidate the
  exact record before paid work.
- Raw RSS `description` and `content` fields are cleared after the stricter of
  the publisher limit and 30 days. Title, publisher, author, canonical URL,
  timestamps, hashes and attribution remain until the metadata policy is
  implemented after bookmark/product review.
- New scripts, source metadata and MP3s expire after the stricter publisher
  limit, capped at 90 days. Existing rows with null expiry remain compatible.
- API responses stop signing expired or newly revoked audio before asynchronous
  cleanup runs.
- A signed URL issued before revocation can remain usable until its existing
  one-hour expiry. Immediate invalidation requires object removal or a shorter
  signed-URL policy and remains an owner/legal availability trade-off.
- Mobile offline files retain their existing seven-day maximum.
- Provider generation uses a `TemporaryDirectory` and deletes files at the end
  of each attempt; the retention worker additionally removes only abandoned
  `morning-brief-*` directories older than 24 hours.

## Worker safety and monitoring

Configuration:

- `RETENTION_WORKER_ENABLED=false` by default; it is the only startup switch.
- `CONTENT_RETENTION_MAX_JOBS=100` by default; accepted range is 1–500.
- Existing operational-record retention variables remain unchanged.

The database claims at most 25 jobs per lease using `FOR UPDATE SKIP LOCKED`.
Leases last five minutes. Failures retry with bounded backoff and stop after 12
attempts. Logs contain job type and exception type only—not paths, user IDs,
evidence references, signed URLs or provider payloads.

Monitor:

- claimed/completed/deferred/temporary-file counts;
- pending, retry and terminal-failed job counts and oldest due age;
- Storage deletion failure rate;
- jobs deferred for account-deletion priority;
- expired briefings still carrying `audio_url`;
- permission revocation fences and generation rejection counts.

Account deletion has priority. Database claims exclude owners with any deletion
marker, the worker checks account availability again before Storage deletion,
and retention jobs cascade when Auth is deleted.

## Storage and orphan handling

MP3 deletion uses `storage.from_("briefings").remove(...)`; SQL never deletes
`storage.objects`. The row is redacted only after Storage deletion returns and
the same lease completes. A missing/failed Storage call is retryable.

Known superseded or rejected generation paths are queued as `orphan_audio`
jobs. Arbitrary bucket objects are deliberately not auto-deleted: an operator
must first reconcile an object to the approved account/date namespace. This
avoids deleting an unrelated private object based only on a bucket listing.

## Rollback and recovery

Application rollback:

1. Set/keep `RETENTION_WORKER_ENABLED=false`.
2. Wait for active five-minute leases to expire.
3. Roll back the backend to the last compatible build. Keep the additive schema
   installed; null expiry columns do not affect the old build.

Migration rollback is intentionally not an automated `DROP` script. Dropping
the rights ledger would destroy audit evidence and removing expiry fields could
erase cleanup state. If a schema rollback is required, restore the verified
checkpoint into an isolated environment first, then prepare a separately
reviewed forward migration. Completed Storage deletions cannot be restored by a
database rollback; recovery requires the protected Storage checkpoint.

## Decisions still requiring owner or legal approval

1. Confirm the proposed seven-year rights-evidence period and lawful basis for
   publisher contact/evidence data.
2. Define whether revocation removes existing generated artifacts immediately
   or only prospectively for each publisher contract.
3. Decide the product rule for metadata after 365 days when bookmarks or
   correction records still reference an article. This implementation does not
   delete those rows.
4. Approve the private evidence bucket, access group, recovery coverage and
   evidence-document deletion procedure.
5. Confirm whether advertising and paid-subscription rights must both be true
   for every environment. The implementation currently requires both.
6. Update Privacy Policy and Terms only after the deployed behavior and
   publisher contracts are verified.

## Known backward-compatibility boundary

Historical briefings have no `permission_record_id` snapshot and remain readable
unless their existing fields are removed through account deletion. New imports
and generated artifacts require the rights ledger. Any historical backfill or
retrospective revocation action is a separate legal/operational decision and is
not performed by this migration.
