# NayThit 1.0 release checklist

Unchecked gates are mandatory unless the release owner explicitly removes the associated
feature before release.

## Source and quality

- [x] Backend tests: 436 passed.
- [x] Mobile tests: 83 passed.
- [x] TypeScript, ESLint, Expo install check, Expo Doctor 21/21.
- [x] Android Metro export succeeds.
- [x] New commits pass scoped whitespace and secret scans.
- [x] Python dependency audit passes with no known vulnerabilities.
- [ ] Review and either commit or intentionally exclude every remaining working-tree file.
- [ ] Push reviewed commits and require CI for the exact release SHA.
- [ ] Create an immutable release tag only after deployment acceptance.

## Database and backend

- [x] Stage 18 migration hash is
  `062c84f454fb21bdfc0c05c5838246b4f8c75f918d0700b5a2681167a91c6413`.
- [x] Proposal and migration bytes match.
- [x] Required predecessor is documented as `20261125151816`.
- [ ] Verify a recent staging backup, PITR state, recovery point, and authorized restorer.
- [x] Prepare PostgreSQL 17.12, Supabase CLI 3.4.0, FileVault-protected checkpoint storage,
  and a loopback-only `naythit_restore_test_*` database.
- [ ] Start a disposable local Supabase stack, then create and restore-test the authorized
  staging checkpoint including private Storage bytes.
- [ ] Reverify staging ref and migration ledger immediately before apply.
- [ ] Obtain explicit approval for the exact staging migration.
- [ ] Apply migration first, deploy matching backend second.
- [ ] Run disposable deletion and control-account tests; retain sanitized evidence.
- [ ] Confirm Auth, profile images, briefing audio, linked rows, stale JWT, billing race,
  retry/recovery, and cross-user isolation.
- [ ] Keep persistent workers disabled until separate enablement approval.
- [ ] Repeat the controlled process for the verified production project under a separate
  production approval.

## Runtime configuration

- [x] Staging API health and readiness pass.
- [x] Runtime reports scheduler, deletion, push, RSS, generation, and retention workers off.
- [ ] Verify `ACCOUNT_DELETION_ENABLED` in hosted configuration before migration rollout.
- [ ] Verify `BRIEFING_GENERATION_ENABLED` and every provider/worker flag through authorized
  runtime configuration access, not repository defaults.
- [ ] Configure a stable HTTPS production API and verify it targets only production Supabase.
- [ ] Configure production service secrets privately and rotate anything ever exposed.
- [ ] Configure and load-test shared edge/runtime rate limits for auth-adjacent reads,
  operator routes, billing webhooks, and mutation endpoints.
- [ ] Enable and test Supabase Auth leaked-password protection in the verified projects.
- [ ] Configure alerting, structured-log retention, error reporting, and stuck-job response.

## Website and legal

- [x] Local privacy, terms, support, deletion, and app-ads tests pass.
- [x] Root seller line is exact and Vercel config serves it as `text/plain`.
- [ ] Push and deploy website commit `02cb4dc` after explicit approval.
- [ ] Verify public `/`, `/privacy`, `/terms`, `/support`, `/delete-account`, and
  `/app-ads.txt` return expected HTTP status/content type.
- [ ] Qualified review of privacy policy, terms, retention, international processing,
  children/audience, AI-provider disclosure, and contact process.
- [ ] Confirm production retention values and provider retention facts.

## Mobile production configuration

- [x] App name `NayThit`, package ID stable, API 36 SDK baseline.
- [x] Production config rejects staging, tunnels, missing values, and UMP debug flags.
- [x] `RECORD_AUDIO` is removed/blocked.
- [x] Development APK and Google sign-in work after native PKCE S256 change.
- [ ] Add required public variables and secret file to the EAS `production` environment.
- [ ] Verify production backend URL and production Supabase ref/key.
- [ ] Verify release OAuth client SHA-1/SHA-256 and Android package in Google Cloud/Firebase.
- [ ] Verify FCM/google-services release project and notification delivery.
- [ ] Verify Android production keystore custody and Play App Signing enrollment.
- [ ] Owner approves one production AAB build.
- [ ] Inspect AAB version code, manifest permissions, signing certificate, package, SDK,
  native libraries, and production endpoint configuration.

## Monetization and consent

- [x] Live ads default off; development uses official Google test units.
- [x] Shared UMP provider gates requests and Privacy Choices uses shared state.
- [ ] Run physical EEA simulation with the real hashed UMP test-device ID: accept, reject,
  privacy choices, manual reset, reload, and no duplicate initialization.
- [ ] Deploy and let AdMob crawl `app-ads.txt`; verify app approval and Play linking.
- [ ] Separately approve live-ad enablement only after policy readiness.
- [ ] Configure RevenueCat Android public SDK key and entitlement in production EAS.
- [ ] Verify Play subscription products/offerings, purchase, restore, cancel, expire,
  grace/hold, delayed/duplicate webhook, and account deletion in Play sandbox.

## Play Console

- [ ] Confirm developer-account closed-testing eligibility requirements.
- [ ] Complete title, descriptions, category, screenshots, and feature graphic.
- [ ] Complete Data Safety from actual SDK/config behavior.
- [ ] Complete ads declaration, content rating, target audience, news-app declaration,
  account deletion, app access, and privacy policy URL.
- [ ] Provide reviewer access instructions without putting credentials in Git.
- [ ] Upload approved AAB to Internal testing as draft; inspect automated checks.
- [ ] Run internal/closed testing and resolve pre-launch report findings.
- [ ] Obtain explicit approval for staged production rollout.
