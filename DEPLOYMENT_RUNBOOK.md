# NayThit 1.0 deployment runbook

Every write, push, deployment, build, and store action below is a separate approval gate.
Never paste secrets or signed URLs into logs or release reports.

## 1. Freeze and identify

1. Record mobile and website release SHAs; require clean, reviewed scoped diffs.
2. Run backend, mobile, Expo, website, dependency, secret and whitespace gates.
3. Verify migration SHA-256 and required predecessor.
4. Confirm unrelated working-tree files are excluded from the release.
5. Push only after approval and require CI on the exact mobile SHA.

## 2. Stage 18 staging migration

Follow `backend/migrations/STAGE18_STAGING_DEPLOYMENT_PLAN.md` exactly.

1. Verify project ref is `wwtntxknfjagdjdgiaxu`; verify ledger head is
   `20261125151816` and the Stage 18 version is absent.
2. Complete the manual checkpoint and disposable restore rehearsal in
   `backend/migrations/STAGE18_BACKUP_READINESS.md`; verify encrypted custody and the named
   recovery operator. PostgreSQL 17.12, Supabase CLI 3.4.0, encrypted local custody, and a
   loopback-only database are prepared, but a prepared script/database without an
   authorized export and successful full Supabase/Auth/Storage restore is not sufficient.
3. Capture metadata-only snapshots of relevant tables, functions/owners/grants, triggers,
   policies, bucket privacy, and worker flags.
4. Confirm scheduler, deletion, retention, generation, RSS, and push workers are disabled;
   close new deletion request admission for mixed-version deployment.
5. Verify the exact migration hash. Obtain explicit approval for that file/hash/project.
6. Apply once through the connector-managed migration workflow. Do not use SQL editor or
   migration repair. Treat a timeout or unknown response as unknown state; inspect before
   any retry.
7. Verify ledger entry, functions, owner/grants, trigger, RLS, private buckets and advisors.
8. Deploy the matching backend SHA only after schema verification.
9. With separate destructive-test approval, run the disposable deletion/control-account
   plan. Verify final zero records, supported Storage API cleanup, stale JWT fence, billing
   anonymization, retry/recovery and control-user integrity.
10. Keep workers off. Enabling request admission or a persistent worker needs separate
    approval after observation.

## 3. Production infrastructure

1. Identify the separate production Supabase project by immutable ref and verify schema.
2. Provision/verify production API with `APP_ENV=production`, restrictive CORS, service
   secrets, provider timeouts and all workers off.
3. Repeat the migration backup/preflight/apply/backend/test sequence under a distinct
   production authorization. Never reuse staging service credentials.
4. Configure monitoring and incident ownership before opening user traffic.

## 4. Website

1. Review website commit `02cb4dc` and legal-owner sign-off.
2. Push and deploy only after approval.
3. Verify with independent requests:
   - `/` 200 HTML;
   - `/privacy`, `/terms`, `/support`, `/delete-account` 200 and correct content;
   - `/app-ads.txt` 200, `text/plain`, and exactly the approved seller line.
4. Verify responsive layout, links, contact email and no invented store download URL.

## 5. Android build

1. Populate EAS `production` environment with approved values. Keep live ads false.
2. Run the production config preflight; it must reject staging or missing configuration.
3. Verify Google Services package and release OAuth certificate fingerprints.
4. Verify EAS production keystore and Play App Signing custody.
5. Obtain explicit approval, then run one production AAB build from the exact release SHA.
6. Inspect artifact package, version/versionCode, target SDK, permissions, signing cert,
   embedded endpoints and absence of debug/test infrastructure. Do not distribute an
   artifact that points to staging.

## 6. Play Internal testing

1. Complete listing, privacy/deletion URL, Data Safety, ads, content rating, audience,
   news-app, app-access and testing declarations.
2. Configure RevenueCat/Play products and provider webhooks; keep live ads separately gated.
3. Upload only after explicit approval, as an Internal testing draft.
4. Run the complete scenario matrix and Play pre-launch report. Resolve failures before
   closed or production testing.
5. Confirm account eligibility and any required 12-testers/14-days closed test.

## 7. Production rollout

1. Confirm no critical/high blockers remain and rollback owner is available.
2. Start with the smallest Play staged rollout available to the account.
3. Monitor crash/ANR, sign-in, API 5xx, queue leases, provider cost/error rate, playback,
   purchases, ads/consent and deletion jobs.
4. Pause rollout on security/privacy, authentication, billing, data loss, deletion, crash,
   or wrong-environment signals. Follow [ROLLBACK_RUNBOOK.md](ROLLBACK_RUNBOOK.md).
