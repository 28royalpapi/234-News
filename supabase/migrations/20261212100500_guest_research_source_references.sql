-- Retain provenance links for AI-generated guest biographies and selection rationale.
alter table public.guest_research_profiles
  add column if not exists biography_source_ids jsonb not null default '[]'::jsonb;
alter table public.guest_research_profiles
  add column if not exists relevance_source_ids jsonb not null default '[]'::jsonb;
