# NayThit 1.0 release readiness

Last reviewed: 28 November 2026

## Decision

**Android production launch: NO-GO.** The application is locally testable and the
latest Android development build works on a physical device, but production
infrastructure and store controls are not yet ready. No production AAB was created,
uploaded, or submitted during this review.

The blockers are operational rather than a reason to bypass safety checks:

- the EAS `production` environment has no configured variables;
- the approved production API and separate production Supabase project have not been
  identified and verified;
- the Stage 18 migration is not installed on staging or production, and staging backup,
  PITR, and restore-operator readiness are unverified;
- the website compliance commit has not been deployed, so the public `/privacy` and
  `/app-ads.txt` routes still return 404;
- RevenueCat products, entitlement, Play Console linkage, webhook deployment, and live
  purchase behavior are unverified;
- production signing and Google Play Console eligibility/declarations are unverified.

See [RELEASE_BLOCKERS.md](RELEASE_BLOCKERS.md) for closure evidence and owner actions.

## Verified release baseline

- Expo SDK 57 / React Native 0.86, Android package
  `com.shwewinaung.morningbriefing.morning_briefing_app`, app version `1.0.0`.
- Display name is `NayThit`; production builds reject localhost/tunnels, the staging
  Supabase ref, missing public service configuration, and UMP test flags.
- Android no longer requests `RECORD_AUDIO`; image selection is photo-library only.
- Native WebCrypto loads before Supabase and Expo Router; PKCE S256 tests pass.
- AdMob has one config plugin, uses Google's test banner in development, initializes UMP
  once, and leaves live advertising disabled unless production explicitly opts in.
- Account deletion has immediate API fencing, durable/recoverable jobs, Storage API
  cleanup, billing-ID anonymization, and service-only recovery controls. The immutable
  migration is committed but not hosted.
- Staging API root, `/health`, and `/health/ready` returned healthy/ready. Runtime output
  reported scheduler, deletion worker, push delivery, RSS ingestion, generation worker,
  and retention worker disabled.
- Supabase reported staging `ACTIVE_HEALTHY` on PostgreSQL 17.11; its ledger still ends at
  `20261125151816`, proving the Stage 18 migration has not been applied. Health advisors
  are clear. The security advisor reports leaked-password protection disabled.
- Existing ready staging briefings for 23–25 November 2026 were preserved by the prior
  read-only database verification. This release review made no database writes.

## Validation evidence

| Gate | Result |
|---|---|
| Backend pytest | PASS — 436 tests |
| Mobile Node tests | PASS — 83 tests |
| TypeScript | PASS |
| ESLint | PASS |
| Expo dependency check | PASS |
| Expo Doctor | PASS — 21/21 |
| Android Metro export | PASS — 2,297 modules, 7.8 MB Hermes bundle |
| Focused RSS/source-depth tests | PASS — 52 tests |
| Website compliance/routing | PASS — 5 tests |
| npm production dependency audit | PASS — 0 vulnerabilities |
| Python dependency audit | PASS — no known vulnerabilities after `certifi` 2026.10.18 update |
| Secret scan of new commits | PASS — no findings |
| Full working-tree whitespace | BLOCKED by preserved unrelated whitespace in `backend/tests/test_rss_ingestion.py` |
| Scoped commit whitespace | PASS |
| Disposable PostgreSQL Stage 18 tests | PASS — PostgreSQL 17.12 Stage 18C race, fence, recovery and isolation checks |
| Full disposable database runner | BLOCKED — preserved uncommitted stale-request fixture references a missing user |

Warnings are limited to known dependency deprecations in Starlette/httpx, Supabase client
timeout/verify options, and Firebase `Message.token`.

## Local release commits not pushed

The branch includes the following NayThit 1.0 release commits after the current remote:

| Commit | Purpose |
|---|---|
| `8e57564` | AdMob SDK and app-level UMP consent |
| `3dffd1b` | AdMob banner and privacy choices UI |
| `39f3af7` | AdMob configuration tests |
| `a557ebf` | Development-only UMP EEA testing |
| `37613ba` | Native WebCrypto and PKCE S256 |
| `645ac50` | Account deletion and billing identity protection |
| `556927e` | Reviewed account deletion migration and workflow |
| `294d15d` | Account deletion regression tests |
| `91356d3` | Android production configuration hardening |
| `3ec2afe` | Richer approved RSS source context |
| `c06fa96` | NayThit 1.0 release gates and runbooks |
| `8a5e55d` | Remaining API abuse-control requirements |
| `f9c295d` | Verified staging security gates |
| `aa34e08` | Patched `certifi` security advisory |
| `3c0ee07` | Guarded staging recovery checkpoint tooling |

The website repository has local commit `02cb4dc` for privacy, support, terms,
account-deletion routing, and the verified `app-ads.txt` seller entry. Nothing was pushed
or deployed by this review.

## Database state

- Immutable migration:
  `backend/migrations/20261128113136_account_deletion_storage_hardening.sql`
- SHA-256: `062c84f454fb21bdfc0c05c5838246b4f8c75f918d0700b5a2681167a91c6413`
- Required hosted predecessor: `20261125151816`
- Staging project: `wwtntxknfjagdjdgiaxu`
- Migration and reviewed proposal are byte-identical.
- Staging apply: **not performed**.
- Production migration state: **unverified**; production credentials were not used.
- Backup/PITR/restore readiness: **unverified and blocking**.
- Local recovery prerequisites are partly ready: PostgreSQL 17.12, Supabase CLI 3.4.0,
  FileVault-protected owner-only checkpoint storage, and a loopback-only disposable restore
  database are prepared. No hosted data was exported and no full Supabase restore occurred;
  the Docker daemon/local Supabase stack is not running.
- Supabase security advisor: leaked-password protection is disabled. Nine service-only
  tables are informationally reported as RLS-with-no-policy; this is the intended
  deny-by-default pattern and must remain service-role-only.

Follow `backend/migrations/MIGRATION_WORKFLOW.md` and
`backend/migrations/STAGE18_STAGING_DEPLOYMENT_PLAN.md`; never use migration repair to
hide historical differences.

## End-to-end scenario matrix

`PASS` means actual execution evidence exists. Source inspection alone is not a pass.

| # | Scenario | Status | Evidence / blocker |
|---:|---|---|---|
| 1 | New user installs NayThit | PASS | Updated development APK installed on physical Android |
| 2 | Completes onboarding | BLOCKED | Needs recorded clean-device acceptance on release candidate |
| 3 | Signs in using Google | PASS | Physical Android verification after native crypto change |
| 4 | Chooses categories | BLOCKED | Source/tests exist; no recorded RC device run |
| 5 | Receives personalized news | BLOCKED | Staging data/pipeline tested; no production RC run |
| 6 | Opens original source | BLOCKED | UI implementation exists; device acceptance not recorded |
| 7 | Plays audio briefing | PASS | Physical/staging flow previously exercised |
| 8 | Downloads audio | BLOCKED | Automated storage tests pass; current RC device run required |
| 9 | Uses offline playback | BLOCKED | Automated ownership/manifest tests pass; physical offline run required |
| 10 | Updates profile | BLOCKED | Needs RC device and private image Storage acceptance |
| 11 | Changes preferences | BLOCKED | Needs RC device acceptance |
| 12 | Receives notification | BLOCKED | Push worker is intentionally disabled; FCM acceptance required |
| 13 | Purchases/restores entitlement | BLOCKED | Play/RevenueCat products and approved sandbox test missing |
| 14 | Sees test advertising | PASS | Physical Android test banner verified |
| 15 | Correct UMP behavior | BLOCKED | Base flow works; EEA reject/accept/privacy choices need hashed-device test |
| 16 | Restores session | BLOCKED | Automated tests pass; release-candidate restart run required |
| 17 | Recovers from network failure | BLOCKED | Automated retry tests pass; device network transition required |
| 18 | Requests deletion | BLOCKED | Migration/backend staging rollout and disposable account approval required |
| 19 | Immediate API/RLS fence | BLOCKED | Offline/PostgreSQL tests pass; hosted disposable verification required |
| 20 | Owned data removed | BLOCKED | Destructive disposable staging test requires separate approval |
| 21 | Stale session cannot access deleted data | BLOCKED | Offline tests pass; hosted disposable verification required |
| 22 | Cross-user isolation | BLOCKED | RLS/integration tests pass; final hosted control-account run required |
| 23 | No unnecessary permissions | PASS | Effective config has no `RECORD_AUDIO`; build/config tests pass |
| 24 | Provider/worker failure recovery | BLOCKED | Automated paths pass; controlled hosted failure drills not complete |

## Store listing draft

- **Title:** NayThit
- **Category:** News & Magazines (owner must confirm in Play Console)
- **Short description:** Burmese news and personal audio briefings from sources you choose.
- **Full description:** NayThit helps you follow current stories in Burmese with a
  personalized news feed and source-linked audio briefings. Choose the topics you care
  about, read concise AI-assisted summaries, open the original publisher, save articles,
  and continue listening with chapter controls. Briefings identify their sources and are
  designed for convenient listening, not as a substitute for the original report. Account
  controls include profile and preference management, notification choices, privacy
  choices for advertising, purchase restoration, and account deletion.
- **Assets required:** 512×512 app icon; 1024×500 feature graphic; at least two current
  phone screenshots with no test ads, debug UI, or unsupported claims.
- **Audience:** general-interest news, not child-directed; owner/legal confirmation needed.

Data Safety, ads, content rating, news-app declaration, account-deletion URL, app access,
and target-audience answers must be completed from actual production configuration. Do
not copy this draft into Play Console without owner review.

## External requirements

- New apps and updates submitted after 31 August 2026 must target Android 16 / API 36;
  Expo SDK 57 targets API 36.
- New personal Play developer accounts created after 13 November 2023 may need a closed
  test with at least 12 opted-in testers for 14 continuous days. Account eligibility is
  unknown and must be checked in Play Console.
- Google Play requires both an in-app deletion path and a web deletion resource for apps
  that let users create accounts.

Use [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md), [DEPLOYMENT_RUNBOOK.md](DEPLOYMENT_RUNBOOK.md),
and [ROLLBACK_RUNBOOK.md](ROLLBACK_RUNBOOK.md) for execution.
