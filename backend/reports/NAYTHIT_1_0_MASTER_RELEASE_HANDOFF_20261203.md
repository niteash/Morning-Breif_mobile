# NayThit 1.0 master release handoff

Date: 2026-12-03

Branch: `naythit-release-preparation`

Local HEAD: `66b0c5902120ef45a6ee8fb5e7ec67408e4bb427`

Latest verified deployed backend: `bfc5c1e3e688bb6039c2d5926200830783784c0e`

This is a local engineering report. No Git push, hosted migration, deployment,
RSS import, provider call, worker activation, store build, or production write
was performed.

## Release decision

**Android public launch: NO-GO.** The local application is test-clean and the
Android bundle exports successfully, but the core seven-minute briefing cannot
yet be supported by enough fresh, commercially eligible source evidence. The
Stage 19G4 migration and code are also local-only, and the latest rights-aware
pipeline has not completed an authorized paid staging generation. Store,
signing, billing-product, and production-service configuration remain
unverified.

**iOS public launch: NO-GO.** In addition to the shared blockers, the iOS bundle
identifier, real iOS AdMob application ID, RevenueCat iOS configuration, Apple
signing, App Store Connect products, and TestFlight validation are incomplete or
not verified.

## Status by area

### COMPLETE locally

- Stage 19G4 retention and publisher-rights implementation is fail-closed.
- Publisher permission records are service-only and append-only; client roles
  cannot read or mutate the evidence ledger or retention jobs.
- Revocation, expiration, and supersession fence selection, generation,
  script access, and new signed-audio access.
- Retention claims are leased, idempotent, retry-bounded, and recover expired
  leases. Account deletion has priority over ordinary retention.
- Private audio deletion requires a successful Supabase Storage API removal
  before database completion. Known orphan paths are bounded and validated.
- Raw descriptions, scripts, and audio have proposed expiry metadata while
  attribution/audit fields remain available. Existing historical briefing rows
  remain readable unless explicitly expired or rights-blocked.
- The generation pipeline enforces the 420-second target and 357-second minimum
  evidence threshold, source licensing, attribution, deterministic selection,
  entitlement checks, idempotent queueing, lease fencing, attempt limits,
  private Storage, MP3 validation, and provider failure handling.
- Mobile auth, recovery, onboarding, news filtering, playback, offline audio,
  account deletion, consent, and availability states have automated coverage.
- Ad surfaces now use the current AdMob environment names. Development uses
  Google test units; production remains off by default; premium users and users
  whose entitlement cannot be verified receive no ad request.
- The compliance website provides `/`, `/privacy`, `/terms`, `/support`,
  `/delete-account`, and root plain-text `/app-ads.txt`. Its legal text does not
  claim the proposed retention schedule is already active.

### BLOCKED BY PUBLISHER PERMISSION

- The last verified licensed source assessment supports about **142 seconds**,
  below the **357-second** minimum and **420-second** target.
- Global Voices and eligible FCDO/GOV.UK text are the only currently usable
  source classes in this release path. Third-party text and all unverified
  images remain excluded.
- DVB English, Myanmar Now English, and CryptoSlate remain disabled until
  written permission covers commercial AI summaries, Burmese translation,
  TTS/audio distribution, advertising-supported use, paid subscriptions,
  attribution, retention, third-party material, and revocation.

### BLOCKED BY EXTERNAL APPROVAL

- Apply `20261203132725_content_retention_and_publisher_rights.sql` to the
  verified staging project after a fresh recovery preflight.
- Push reviewed scoped commits and deploy the matching backend to the two
  staging-connected Railway services with all safety flags false.
- Run one bounded licensed RSS dry run/import only after enough eligible
  material exists.
- Run exactly one supervised paid Gemini/Azure staging generation, then verify
  duration, grounding, attribution, Burmese speech, private playback, and cost.
- Enable no persistent worker until a separate operational approval.

### BLOCKED BY CREDENTIALS/STORE ACCESS

- EAS Android signing ownership and production credentials are not verified.
- Google Play application entry, internal/closed testing track, Data Safety,
  content rating, privacy URL, account-deletion URL, subscription products, and
  tester coverage require owner access.
- RevenueCat production Android product/offering/webhook configuration requires
  dashboard verification. Apple products and credentials are not configured or
  verified.
- Production API, Supabase, Firebase, provider quotas, alerting, and kill-switch
  ownership need an operator acceptance check before public launch.

### NOT IMPLEMENTED or intentionally deferred

- A generalized application-wide API rate limiter is not established. Paid
  generation has database-backed quotas/claims, provider calls have bounded
  timeouts, and billing payloads are bounded, but public deployment should add
  edge/API abuse controls and monitoring.
- Existing signed URLs cannot be revoked instantly; a URL issued before a
  rights change may remain usable for up to its one-hour lifetime.
- Arbitrary unknown Storage orphans are not automatically deleted. Cleanup is
  intentionally restricted to validated known user/path namespaces.
- News metadata deletion at 365 days is not activated because correction,
  attribution, bookmark, and legal-audit requirements need an owner/legal
  decision.
- Publisher evidence retention of seven years remains a legal-policy proposal,
  not a live promise.

## Migration and rollback

- Migration and reviewed proposal SHA-256:
  `75534dbfe9f254a544372ebf9a4b913615f945b5f21b0a561521b49d6feb6fd7`.
- The migration is additive and local-only. Do not enable `RETENTION_WORKER_ENABLED`
  in the same operation that installs it.
- Deploy order: verified recovery checkpoint; staging identity and migration
  head check; migration; read-only schema/grant/RLS postflight; matching backend;
  mocked/safe acceptance; separate worker approval.
- Rollback is forward-only for data already redacted or Storage objects already
  removed. Code and worker flags can roll back, but deleted content requires a
  verified backup and a separately authorized recovery operation.

## Validation evidence

- Backend: **503 passed**, 15 dependency deprecation warnings.
- Mobile Node tests: **115 passed**.
- TypeScript: passed.
- ESLint: passed.
- Expo dependency check: passed.
- Expo Doctor: **21/21 passed**.
- Android Metro export: passed, 2,303 modules bundled.
- Python compilation: passed.
- Disposable PostgreSQL core suite: passed, including concurrency, lease,
  rollback, RLS, deletion, and stale-request checks.
- Disposable PostgreSQL retention suite: passed.
- Website compliance tests: **6 passed**.
- Git whitespace checks: passed.
- Git history secret scan: no leaks in 36 commits.
- Worktree secret scan: findings are confined to ignored local environment,
  Google Services, diagnostic log, and cache files. None are tracked. They must
  remain outside commits and shared archives; rotate only if custody is believed
  compromised.

## Local changes from this completion pass

- `src/components/ads/NayThitBannerAd.tsx`
- `src/components/ads/SponsoredBanner.tsx`
- `src/components/ads/SponsoredBannerNative.tsx`
- `tests/app-config.test.mjs`
- `backend/reports/NAYTHIT_1_0_MASTER_RELEASE_HANDOFF_20261203.md`

No local commit was created. These files overlap a dirty worktree containing
earlier mobile and release work; use reviewed hunk-level staging.

## Proposed commit boundaries

1. `feat: enforce publisher rights and content retention safeguards`
   - Stage 19G4 migration/proposal, permission and retention services,
     selection/generation/access fences, PostgreSQL/backend tests.
2. `fix: handle expired briefings and premium ad suppression`
   - Mobile availability/history/playback changes, current AdMob gates, and
     mobile regression tests.
3. `docs: add NayThit 1.0 release and retention handoff`
   - reviewed migration manifest, retention documentation, and this report;
     exclude operational RSS reports and all local credentials/logs.

## Owner-controlled Android checklist

1. Obtain publisher permissions or additional clearly licensed fresh sources
   until a dry run reaches at least 357 supported seconds without duplication.
2. Review and commit the local changes by logical scope.
3. Create a fresh staging recovery checkpoint and apply the retention migration.
4. Deploy the exact reviewed SHA to staging with every worker flag false.
5. Import one immutable approved licensed batch.
6. Approve and run one controlled paid generation; perform native-speaker audio
   review and physical Android playback/background/download testing.
7. Verify RevenueCat products/offerings/webhook, Google Play test purchases and
   restore/cancel/expiry paths.
8. Decide whether launch keeps live ads disabled. If enabling later, complete
   AdMob production/UMP review and use the real banner unit only in a production
   build.
9. Verify EAS signing, incremented version code, Play declarations, screenshots,
   support/privacy/deletion links, closed-track testing, ANR/crash monitoring,
   and rollback ownership.
10. Build and upload only after a separate approval.

## Physical-device checks still required

- Cold launch, upgrade, logout/login and password-recovery deep link.
- Google and email authentication across process death.
- Small/large Android safe areas, font scaling, Burmese/English switching, and
  onboarding category/time persistence.
- Background audio, lock screen/Bluetooth controls, seek, URL renewal, download,
  offline expiry, and revoked/expired briefing behavior.
- UMP accept/reject/privacy choices and premium ad suppression.
- Play Billing sandbox purchase, restore, cancellation, expiry, and offline UX.
- Push permission/delivery and account deletion with account-deletion workers
  enabled only in a separately authorized disposable staging test.

## Security findings

- **High release risk:** insufficient licensed fresh evidence makes the core
  seven-minute product unavailable without violating the fail-closed policy.
- **Medium:** broad edge/API abuse rate limiting and production alerting are not
  verified.
- **Medium:** already-issued signed audio URLs remain usable until their bounded
  one-hour expiry.
- **Medium operational:** ignored local files contain real development/staging
  credentials and logs. They are not in Git; keep them owner-only and out of
  cloud/shared archives.
- **Low:** FastAPI/TestClient, Supabase client, and Firebase SDK deprecation
  warnings should be scheduled before their upstream removal deadlines.

## Exact approval gates, in order

1. Publisher permission acceptance and evidence entry.
2. Scoped local commits and Git push.
3. Fresh staging recovery checkpoint.
4. Staging retention migration.
5. Railway staging deployment of the exact reviewed SHA.
6. Immutable licensed RSS batch write.
7. One paid Gemini/Azure generation and physical-device acceptance.
8. Production infrastructure and billing/advertising configuration.
9. EAS production AAB build and Play internal/closed-track upload.
10. Public Play release; iOS work follows only after its identifiers, products,
    signing, disclosures, and TestFlight acceptance are complete.
