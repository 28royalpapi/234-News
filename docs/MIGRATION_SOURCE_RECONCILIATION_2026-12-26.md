# Supabase migration source reconciliation — 26 December 2026

## Scope and method

This reconciliation compares the connected production schema and migration ledger for Supabase project `wracxqavqktpqwidwuih` with the repository's `supabase/migrations` directory.

This file records source-control drift. It does **not** apply, reapply, reset or roll back migrations in the production project.

The five AES migration files restored by this branch were reconstructed from the live PostgreSQL catalog: table definitions, constraints, indexes, function definitions, execute grants, schema grants and RLS flags. They are intended to make the applied AES feature reproducible from source. They are not claimed to be byte-for-byte copies of the original migration files.

## AES control-plane source files restored

| Applied migration version | Live migration name | Restored source |
|---|---|---|
| `20261211160536` | `create_aes_control_plane` | `20261211160536_create_aes_control_plane.sql` |
| `20261211160714` | `add_aes_task_intake_functions` | `20261211160714_add_aes_task_intake_functions.sql` |
| `20261211163029` | `add_aes_atomic_task_claim` | `20261211163029_add_aes_atomic_task_claim.sql` |
| `20261212095253` | `fix_aes_worker_claim_and_add_worker_rpcs` | `20261212095253_fix_aes_worker_claim_and_add_worker_rpcs.sql` |
| `20261212095608` | `add_aes_chat_intake_and_retry_backoff` | `20261212095608_add_aes_chat_intake_and_retry_backoff.sql` |

The reconstructed AES source includes:
- `aes_control` schema and five tables: `project_registry`, `tasks`, `execution_runs`, `task_events`, `task_artifacts`.
- The observed primary, unique, check and foreign-key constraints and indexes.
- Lease-based atomic task claiming, expired-lease recovery, execution runs, idempotent task intake, checkpoint heartbeat, completion/failure and exponential retry.
- Public wrappers: `aes_chat_enqueue`, `aes_chat_status`, `aes_worker_claim`, `aes_worker_complete`, `aes_worker_fail`, `aes_worker_heartbeat`, `aes_worker_status`.
- RLS enabled on all five AES tables.
- `service_role` schema, table, sequence and function access. `anon` and `authenticated` do not receive schema usage or AES RPC execution.

The live catalog contained four project registry rows (`234_news`, `aes`, `aster`, `next3d`), one AES task, two task events and no execution runs or artifacts at the time of inspection. The migration seeds the four project registry entries idempotently.

## Repository migrations not recorded as applied in the inspected production ledger

The repository currently has the following migration sources whose schema effects were absent from the inspected production catalog:

| Repository migration | Production evidence | Treatment |
|---|---|---|
| `20261219160000_rundown_editorial_reviews.sql` | `to_regclass('public.rundown_editorial_reviews')` returned NULL | Keep as unapplied development change until intentionally scheduled and reviewed. |
| `20261219171000_guest_invitation_send_uncertain.sql` | The live `guest_invitations` table did not contain the migration's uncertain-send column | Keep as unapplied development change until intentionally scheduled and reviewed. |

Do not mark these as applied or execute them against production merely to make the ledger look consistent. Their intended operational effect should be reviewed and tested on a development database first.

## Ledger anomalies requiring separate follow-up

The live migration ledger contains duplicate migration names:
- `research_briefs` appears at versions `20261210103959` and `20261210104126`.
- `rundown_segment_timing` appears at versions `20261210191839` and `20261210191936`.
- `presenter_voice_auditions` appears at versions `20261226060448` and `20261226075607`.

Several repository migration prefixes are not the same as the corresponding live ledger version strings. Those version/name differences need a full content-level mapping before a clean database rebuild can be called fully reproducible. Do not manually delete or rename rows in `supabase_migrations.schema_migrations`; that table is production migration history.

## Deployment acceptance criteria

1. Create a fresh Supabase development branch/database (not production) and apply the repository migration set from an empty state.
2. Compare resulting tables, columns, constraints, indexes, RLS settings, policies, functions and grants with the production catalog.
3. Review every duplicate ledger name and the two repository-only migrations against their original commit history.
4. Confirm the AES wrappers are executable by `service_role` only and that `anon`/`authenticated` have no direct table access.
5. Only after the fresh-database comparison passes, prepare a separate reviewed production migration plan. Do not merge source restoration and production schema execution into one unreviewed step.
