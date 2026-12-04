# NayThit Stage 19G.3 — content retention and publisher licensing package

Date: 2026-12-03
Status: local review draft; not deployed; not legal advice

## Scope and evidence reviewed

This document describes repository behavior at local commit
`66b0c5902120ef45a6ee8fb5e7ec67408e4bb427`. It was prepared from the
database migrations, retention worker, generation pipeline, account-deletion
worker, private Storage integration, mobile offline cache, and the current
NayThit website legal pages. No hosted data or configuration was changed.

## Current retention behavior

| Data | Current behavior | Deletion paths |
|---|---|---|
| RSS title, description, URL, author, publication time, hashes and category in `news_items` | No age-based retention. Rows remain indefinitely unless an operator invokes the development-only relevance cleanup or deletes them manually. | Shared news is deliberately not removed during user account deletion. Deleting a row cascades to bookmarks, feedback and breaking-news references. |
| Licensing and attribution columns on `news_items` | Remain for the lifetime of the news row. Historical unverified rows have nullable fields and are ineligible for commercial generation. | Removed only with the news row. |
| Generated Burmese script, chapters and `source_metadata` in `briefings` | No age-based retention. One row is kept per account and briefing date. | Auth deletion cascades account-owned briefing rows. A future content-retention job does not currently remove them. |
| Private MP3 in the `briefings` bucket | No age-based retention. A regenerated briefing attempts to remove its superseded object; failure is logged for later operational cleanup but no general orphan sweeper exists. Signed URLs expire after one hour, but URL expiry does not delete the object. | Account deletion inventories and removes the user's objects through the supported Storage API before completion. |
| Mobile offline MP3 | Maximum five files by current UI policy. Cache entries expire after seven days and are removed when listed or opened. Logout/account deletion clears the account-scoped cache. Android may evict cache files earlier. | User removal, seven-day validation, logout/account deletion, or OS cache eviction. |
| Profile image | No age-based retention while the profile remains active. | User removal/replacement or account deletion through the Storage API. |
| Terminal briefing requests | Default 30 days, but only when `RETENTION_WORKER_ENABLED=true` and the worker actually runs. | `run_production_retention`. |
| Terminal notification deliveries | Default 30 days under the same worker condition. | `run_production_retention`. |
| Billing events | Default 90 days under the same worker condition. Account deletion removes the account UUID while allowing the operational event to remain for bounded retention. | Anonymization trigger/deletion worker, then retention RPC. |
| Failed account-deletion jobs | Default 30 days only after Auth is absent, both private Storage namespaces are empty, and no billing event retains the account UUID. | Guarded retention RPC. |

The retention worker is default-disabled and Stage 19 last verified it disabled.
Repository defaults do not prove that a periodic cleanup is operating in any
environment.

Account deletion has a real 15-minute safety interval. The accepted marker
immediately fences the account, while the worker later removes Auth, account
records, private briefing audio and private profile images. Shared news and
publisher permission records are not user-owned.

## Proposed content-retention policy

These are product proposals, not statutory retention claims. Publisher-specific
terms and applicable law override the defaults.

| Data | Proposed maximum | Reason and trade-off |
|---|---:|---|
| Full article text | Do not collect | NayThit should continue using only approved RSS metadata/excerpts. This minimizes licensing and security exposure. |
| Raw RSS description/content excerpt | 30 days from ingestion | Enough for deduplication, quality review, corrections and one briefing cycle while giving publishers a short, clear storage period. A shorter publisher limit wins. |
| Title, publisher, author, canonical URL, publication time and content hashes | 365 days | Supports bookmarks, source links, duplicate detection and correction investigations without retaining the substantive excerpt. The app must explain when an old saved item becomes link-only. |
| Per-article attribution and licence snapshot | 365 days with the article; then retain only an audit reference | Needed to prove why an item was eligible and to show attribution while the item is available. |
| Publisher approval evidence and immutable rights-audit records | Seven years after permission expiry/revocation or the last derivative made under it, whichever is later | Provides a defensible audit trail for commercial use. Counsel must confirm this period before it becomes policy. Contact details and signed documents must be private and service-role-only. |
| Generated Burmese script, chapters and briefing source metadata | 90 days from generation | Provides useful history and correction review while bounding user-content retention. Account deletion and explicit user deletion override immediately. |
| Server MP3 | 90 days from generation | Keeps the playable history aligned with its script. Audio is usually the largest cost. Superseded objects should still be removed immediately. |
| Mobile offline MP3 | Seven days | Matches current implementation, limits loss after device compromise and bounds offline publisher exposure. Users can redownload while the server artifact remains available. |
| Temporary provider input/output files | 24 hours maximum | Allows a failed job to be diagnosed without becoming a shadow archive. Provider-side retention remains subject to the Gemini and Azure agreements. |
| Rights revocation record | Seven-year audit record; no article text | Proves when ingestion stopped and which existing artifacts were handled. Counsel must confirm the duration. |

### Revocation rule

On suspension or revocation, NayThit should atomically stop new ingestion and
generation from that source. Queued but ungenerated items become ineligible.
Raw excerpts should be removed within the contractual period. Existing scripts
and audio are removed or allowed to expire according to the written permission;
the approval record, its hash, revocation time and resulting action remain as a
minimal private audit record.

## Required engineering changes

### Database migration

1. Add immutable, service-only `publisher_permission_records` with versioned
   permission scope, evidence hash, effective/expiry/revocation times,
   retention limits and attribution rules. Enable RLS, grant no client access,
   and expose only service-role operations.
2. Add `excerpt_expires_at`, `metadata_expires_at`, `excerpt_purged_at` and
   `permission_record_id` to `news_items`, plus indexes for bounded claims.
3. Add `content_expires_at`, `audio_expires_at`, `audio_cleanup_state`, retry
   metadata and a lease token to `briefings` or a dedicated cleanup queue.
4. Preserve foreign-key safety: first redact expired descriptions/content;
   delete the metadata row only after bookmarks, feedback and delivery behavior
   has a reviewed product rule.

### Backend

1. Resolve retention dates from the active publisher permission at ingestion;
   never accept client-supplied retention dates.
2. Revalidate permission status before selection and generation.
3. Implement two-phase audio cleanup: lease an expired briefing, delete the
   exact object through the Storage API, then transactionally mark/delete the
   database record. Never delete `storage.objects` directly.
4. Make cleanup idempotent, retryable and account-scoped. A Storage failure
   must not claim that the MP3 was deleted.
5. Add a redaction job that clears `description` and `content` after the
   excerpt deadline while preserving the permitted attribution/link record.
6. Add an orphan-audio reconciliation report; do not silently delete objects
   outside a reviewed account/date namespace.
7. Expose an `expired`/`audio_unavailable` state so mobile history does not
   repeatedly request missing signed URLs.

### Mobile

1. Keep the existing seven-day offline expiry and logout/account-deletion wipe.
2. Explain that downloads expire and may be removed earlier by Android.
3. Show link-only saved articles after their excerpt expires.
4. Offer explicit deletion of a briefing before the 90-day maximum.

### Tests

Add disposable PostgreSQL and mocked-Storage coverage for expiry boundaries,
redaction without attribution loss, Storage failure/retry, object/row ordering,
revoked permissions, bookmarked link-only rows, account deletion overriding
normal retention, cross-user isolation, and worker idempotency.

## Rights-audit record

Use append-only versions rather than overwriting prior approvals. A practical
record should contain:

```json
{
  "record_id": "uuid",
  "source_id": "publisher_registry_id",
  "publisher_legal_name": "verified legal entity",
  "feed_urls": ["https://publisher.example/feed/"],
  "status": "verified|suspended|revoked|expired",
  "effective_at": "RFC3339",
  "expires_at": null,
  "verified_at": "RFC3339",
  "verified_by": "internal operator identifier",
  "permission_basis": "direct_written_permission|published_licence",
  "evidence_reference": "private evidence object identifier or policy URL",
  "evidence_sha256": "sha256",
  "policy_version": "publisher-supplied version/date",
  "allowed_inputs": ["rss_title", "rss_description"],
  "commercial_ai_summary": true,
  "burmese_translation": true,
  "tts_audio": true,
  "advertising_supported_distribution": true,
  "paid_subscription_distribution": true,
  "third_party_text_allowed": false,
  "image_reuse_allowed": false,
  "raw_excerpt_retention_days": 30,
  "generated_artifact_retention_days": 90,
  "metadata_retention_days": 365,
  "attribution_template": "publisher, author, canonical URL, date, AI adaptation disclosure",
  "revocation_terms": "publisher-approved text",
  "notes": "non-secret review notes"
}
```

Store signed emails/documents in a dedicated private evidence bucket, not in
Git or a public URL. Store the document hash and stable object identifier in the
database. Do not store personal publisher contacts in `news_items` or expose
them through the Data API.

## Publisher outreach drafts

### DVB English

Subject: Permission request for DVB English RSS summaries in NayThit

Hello DVB English team,

I am Shwe Win Aung, the developer of NayThit, a Burmese-language mobile news
briefing application. We would like written permission to use publisher-owned
text supplied through `https://english.dvb.no/feed/` for NayThit's grounded news
briefings.

We request a non-exclusive permission to retrieve RSS titles and descriptions,
process that text with commercial AI services, create Burmese summaries and
translations, convert the Burmese summaries to generated speech, and distribute
the summaries and audio inside NayThit. NayThit may be supported by advertising
and may offer paid subscriptions.

Each story would identify DVB English, the original author when supplied, the
publication time and canonical DVB URL, and would state that the Burmese text
and audio are AI-generated adaptations. Users would be encouraged to read the
original. We would not reproduce full articles. Images, video, audio, wire copy,
syndicated reports and other third-party material would be excluded unless you
separately confirm those rights.

Our proposed retention is 30 days for the RSS description, 90 days for a
generated summary/audio briefing, and 365 days for link and attribution
metadata. A private permission audit record would be retained for seven years
after the permission or last authorized derivative ends, subject to your terms
and legal review.

Please confirm whether these uses are permitted, any required attribution
wording, territory or volume limits, retention requirements, revocation terms,
and whether any DVB feed items must be excluded as third-party content. We will
keep the source disabled until written permission is verified.

Thank you,
Shwe Win Aung

NayThit

### Myanmar Now English

Subject: Permission request for Myanmar Now English RSS summaries and Burmese audio

Hello Myanmar Now team,

I am Shwe Win Aung, the developer of NayThit, a Burmese-language mobile news
briefing application. We would like written permission to use publisher-owned
text supplied through `https://myanmar-now.org/en/feed/`.

We request a non-exclusive permission to retrieve RSS titles and descriptions,
process that text with commercial AI services, produce Burmese summaries and
translations, synthesize the summaries as Burmese audio, and distribute the
result in NayThit. NayThit may include advertising and paid subscription
features.

Every adaptation would credit Myanmar Now and the original author when
available, link to the canonical article, show its publication time, and carry
an AI-generated adaptation disclosure. We would not reproduce full articles.
Photos, video, audio, wire copy, syndicated reports and guest material would be
excluded unless Myanmar Now confirms that it can grant those rights.

Our proposed retention is 30 days for RSS descriptions, 90 days for generated
summaries/audio and 365 days for source-link and attribution metadata. A private
permission audit record would be retained for seven years after the permission
or last authorized derivative ends, subject to your terms and legal review.

Please confirm the permitted commercial uses, required attribution, any item or
category exclusions, retention limits, revocation process and whether existing
generated briefings may remain available after prospective revocation. The feed
will remain disabled until permission is verified.

Thank you,
Shwe Win Aung

NayThit

### CryptoSlate

Subject: Commercial permission request for CryptoSlate summaries in NayThit

Hello CryptoSlate team,

I am Shwe Win Aung, the developer of NayThit, a Burmese-language mobile news
briefing application. We would like written permission to use publisher-owned
text supplied through `https://cryptoslate.com/feed/` for a clearly attributed
crypto-news section.

We request a non-exclusive permission to retrieve RSS titles and substantive
descriptions, process them with commercial AI services, create Burmese summaries
and translations, convert the Burmese scripts to generated audio, and distribute
those summaries/audio in NayThit. NayThit may operate with advertising and paid
subscriptions. The output is informational and would not be presented as
financial advice.

Each item would credit CryptoSlate and its author when supplied, retain the
canonical link and publication time, and disclose that the Burmese summary and
audio are AI-generated adaptations. We would not reproduce full articles.
Images, charts, video, sponsored content, press-release copy, wire material and
third-party contributions would be excluded unless separately authorized.

Our proposed retention is 30 days for the RSS description, 90 days for generated
summary/audio artifacts and 365 days for source-link and attribution metadata. A
private permission audit record would be retained for seven years after the
permission or last authorized derivative ends, subject to your terms and legal
review.

Please confirm whether these commercial uses are permitted, the required
attribution, sponsored/third-party exclusions, any request or story limits,
retention conditions, revocation procedure and treatment of already generated
briefings. CryptoSlate will remain disabled until written permission is verified.

Thank you,
Shwe Win Aung

NayThit

## Public policy and terms changes

The current website privacy policy uses open-ended language such as “as long as
needed” and says terminal operational records are designed for bounded cleanup.
Before production activation it should disclose the implemented periods for raw
news excerpts, link/attribution metadata, briefing scripts, MP3s, mobile offline
copies, permission evidence and operational records. It should distinguish
shared publisher/news records from account-linked personal data and state that
provider logs/backups follow provider schedules.

The Terms should state that NayThit uses only licensed or directly permitted
source material for commercial AI generation, that summaries/audio are
adaptations rather than publisher endorsements, that access to historical
briefings expires, and that source permission can cause an item or audio artifact
to be withdrawn. Publisher terms and links continue to apply.

The older `deploy/public/privacy.html` and `deploy/public/terms.html` copies in
the mobile repository do not match the more complete website policy and should
either be updated from the reviewed canonical website or removed from the
deployment path after release ownership is confirmed. Do not maintain two
divergent public legal policies.

Policy text must not publish the proposed periods until the database migration,
Storage cleanup worker, monitoring and user-facing expiry states have passed
staging verification. Legal counsel should review the seven-year permission
audit proposal, international processing disclosures, publisher contract terms
and treatment of revocation before production use.

## Readiness decision

- GO for publisher outreach after owner/legal review of these drafts and the
  proposed periods.
- NO-GO for representing these periods as current behavior.
- NO-GO for enabling DVB English, Myanmar Now English or CryptoSlate until a
  signed or otherwise verifiable permission record is stored and revalidated.
- NO-GO for seven-minute generation: the licensed evidence pool remains below
  the 357-second minimum.
