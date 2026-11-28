# NayThit 1.0 rollback and recovery runbook

Rollback cannot be treated as “run the old binary.” Database migrations, Auth deletion,
Storage deletion, purchases, provider events and Play distribution have different recovery
properties. The incident commander must preserve evidence and avoid repeated writes.

## Immediate containment

1. Stop/hold Play rollout and disable new release distribution.
2. Disable request admission for the affected feature. Keep all persistent workers off
   unless an approved recovery procedure specifically needs one.
3. Record exact mobile/backend/website/deployment SHAs, migration ledger, UTC timestamps,
   error categories and request IDs. Never record tokens, credentials or signed URLs.
4. Determine whether the incident is mobile-only, backend, database, Storage, billing,
   advertising/consent, authentication or website/legal.

## Mobile release

- Play does not provide an instant binary rollback to all installed devices. Prepare a
  corrected higher versionCode and use staged rollout controls.
- For a server-compatible UI defect, hold rollout and keep the prior backend compatible.
- For wrong production endpoints or credentials, disable affected API access and build a
  corrected artifact; never redirect production clients to staging.

## Backend

- Roll back to the last known compatible SHA only if its schema contract still matches.
- Do not deploy pre-Stage-18 code after enabling the Stage-18 deletion flow without the
  mixed-version checks in the migration plan.
- Keep background workers disabled during rollback. Verify readiness and a small set of
  read-only authenticated operations before reopening traffic.

## Database migration

- The Stage 18 migration is additive/hardening but has no promise of lossless automated
  down-migration. Do not drop policies/functions/triggers during an incident without a
  separately reviewed recovery SQL artifact.
- A failed/unknown connector response requires ledger and object inspection before retry.
- If data integrity is affected, use the verified staging/production backup and restore
  process. Local PostgreSQL 17/Supabase CLI tooling and encrypted checkpoint custody are
  prepared, but no authorized checkpoint or full restore test exists; migration therefore
  remains blocked.
- Database restore does not necessarily restore deleted Supabase Storage objects. Private
  profile images and briefing audio require a separately verified Storage recovery policy.
- Supabase Auth deletion may be irreversible without user re-registration. Never promise
  restoration of a deleted identity.

## Billing and entitlements

- Preserve RevenueCat/Play event IDs and idempotency. Do not replay arbitrary webhooks.
- Disable purchase presentation if entitlement synchronization is unreliable; do not grant
  premium from client claims.
- Reconcile through provider dashboards and signed webhook records with least-privilege
  operator access.

## Advertising and consent

- Set live-ad gating false in the next approved configuration/deployment if consent or ad
  behavior is unsafe. Do not substitute test IDs in a production artifact as a hot fix.
- Keep core news/audio usable when ads are disabled.

## Website

- Vercel can redeploy the last known good website commit, but never remove the privacy or
  deletion resource while the app is distributed.
- If only `app-ads.txt` is wrong, deploy a reviewed exact seller line and verify HTTP status,
  content type and body after propagation.

## Recovery verification

Before resuming rollout, rerun the affected automated suites and physical scenario, verify
production identity, confirm worker states, and document root cause, data impact, provider
impact and corrective SHA. Security, deletion, billing and data-loss incidents require
owner approval before traffic resumes.
