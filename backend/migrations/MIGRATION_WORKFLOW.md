# NayThit database migration workflow

## Authority

`backend/migrations` is the authoritative directory for future NayThit database
migrations. Staging has historically used the Supabase connector: a reviewed local SQL
artifact is submitted through one explicitly approved `apply_migration` operation, and
Supabase assigns the hosted version recorded in `STAGING_MIGRATION_MANIFEST.json`.

The choice is based on repository evidence: the documented rollout process and 17 of the
20 current hosted migrations originate in `backend/migrations`. The two files in
`backend/supabase/migrations` that contributed later hosted migrations remain immutable
legacy sources. Do not add new migrations there. `backend/schema_proposals` remains a
review area and is never deployed directly.

This is not currently a linked Supabase CLI migration project: there is no checked-in
`config.toml` or `config.jsonc`, local timestamps differ from connector-assigned hosted
versions, and the historical byte hashes are not fully synchronized. Do not run
`supabase db push`, `migration repair`, or SQL-editor schema changes against staging.
A future conversion to the standard CLI workflow requires its own reviewed reconciliation.

## Required lifecycle

1. Write and review a proposal under `backend/schema_proposals`.
2. Exercise it against a fresh disposable local PostgreSQL database.
3. Copy the reviewed bytes once into a timestamped file in `backend/migrations`.
4. Record its SHA-256 and required hosted predecessor in the manifest.
5. Treat that migration file as immutable. Any later correction is a new migration.
6. Before a hosted apply, verify project identity, the predecessor version, local hash,
   worker disablement, metadata snapshot, backup readiness and rollback plan.
7. Obtain explicit approval for the exact file and hash.
8. Apply exactly once through the connector. Never use a general SQL execution call for
   versioned DDL.
9. Record the connector-assigned version and deployed-statement SHA-256 in the manifest.
10. Verify owners, grants, policies, triggers, constraints, advisors and application
    compatibility before enabling any worker.

## Reconciliation status

The manifest records byte-exact hosted statement hashes without copying deployed SQL into
new executable files. `exact_match` means the current local file matches the single SQL
statement stored in the hosted ledger. `hash_mismatch` means the mapping is supported by
the migration name and deployment documentation, but the current local bytes are not the
deployed bytes. Do not rewrite either side to manufacture a match.

The profile-image migration is schema-equivalent but has no hosted history row. Its exact
deployed SQL is unverified. Stage 7C has an exact local proposal match but remains outside
the authoritative directory because moving an already-applied artifact would conceal the
historical process. Both exceptions stay explicit in the manifest.
