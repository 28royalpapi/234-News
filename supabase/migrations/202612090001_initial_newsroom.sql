-- 234 Newsroom initial data model.
-- All timestamps are stored as timestamptz. Programme wall-clock times are
-- interpreted in Africa/Lagos by the application, never by the database host.

create table if not exists public.programmes (
  id varchar(36) primary key,
  slug varchar(100) not null unique,
  name varchar(180) not null,
  description text not null default '',
  default_duration_minutes integer not null check (default_duration_minutes > 0),
  theme_aware boolean not null default false,
  active boolean not null default true
);

create table if not exists public.programme_slots (
  id varchar(36) primary key,
  programme_id varchar(36) not null references public.programmes(id) on delete cascade,
  weekday smallint not null check (weekday between 0 and 6),
  start_time time not null,
  duration_minutes integer not null check (duration_minutes > 0),
  presenter varchar(120),
  format_notes text not null default '',
  active boolean not null default true,
  unique(programme_id, weekday, start_time)
);

create table if not exists public.editorial_themes (
  weekday smallint primary key check (weekday between 0 and 6),
  slug varchar(80) not null unique,
  name varchar(180) not null,
  description text not null,
  topics jsonb not null default '[]'::jsonb
);

create table if not exists public.research_desks (
  slug varchar(100) primary key,
  name varchar(180) not null,
  remit text not null,
  keywords jsonb not null default '[]'::jsonb,
  scope jsonb not null default '[]'::jsonb,
  active boolean not null default true
);

create table if not exists public.sources (
  id varchar(36) primary key,
  name varchar(180) not null,
  url varchar(1000) not null unique,
  source_type varchar(40) not null,
  category varchar(80) not null,
  authority_level varchar(40) not null,
  description text not null default '',
  active boolean not null default true,
  feed_url varchar(1000),
  crawl_interval_minutes integer not null default 60,
  last_checked_at timestamptz,
  last_success_at timestamptz,
  last_status varchar(30) not null default 'not_checked',
  last_error text
);

create table if not exists public.articles (
  id varchar(36) primary key,
  source_id varchar(36) not null references public.sources(id) on delete restrict,
  title text not null,
  canonical_url varchar(1500) not null unique,
  original_url varchar(1500) not null,
  author varchar(300),
  publisher varchar(300),
  published_at timestamptz,
  updated_at timestamptz,
  retrieved_at timestamptz not null,
  text text not null default '',
  feed_summary boolean not null default false,
  extraction_method varchar(40) not null default 'http_trafilatura',
  content_hash varchar(64) not null,
  title_signature varchar(64) not null,
  syndication_group varchar(64),
  original_publisher_url varchar(1500)
);

create table if not exists public.stories (
  id varchar(36) primary key,
  headline text not null,
  summary text not null default '',
  category varchar(100) not null,
  location varchar(180),
  event_at timestamptz,
  verification_status varchar(40) not null default 'unverified'
    check (verification_status in ('unverified','developing','corroborated','confirmed_by_primary_evidence','disputed','corrected')),
  editorial_status varchar(40) not null default 'needs_review',
  programme_id varchar(36) references public.programmes(id),
  recommended_duration_minutes integer,
  requires_editorial_review boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.evidence (
  id varchar(36) primary key,
  story_id varchar(36) not null references public.stories(id) on delete cascade,
  article_id varchar(36) references public.articles(id),
  claim_text text not null,
  evidence_excerpt text not null default '',
  source_url varchar(1500) not null,
  evidence_role varchar(40) not null default 'supporting',
  independent_source_key varchar(300) not null,
  created_at timestamptz not null default now()
);

create table if not exists public.programme_occurrences (
  id varchar(36) primary key,
  slot_id varchar(36) not null references public.programme_slots(id) on delete cascade,
  start_at timestamptz not null,
  end_at timestamptz not null,
  timezone_name varchar(80) not null default 'Africa/Lagos',
  status varchar(40) not null default 'scheduled',
  unique(slot_id, start_at)
);

create table if not exists public.research_tasks (
  id varchar(36) primary key,
  occurrence_id varchar(36) not null references public.programme_occurrences(id) on delete cascade,
  stage varchar(40) not null,
  scheduled_at timestamptz not null,
  status varchar(30) not null default 'queued',
  attempts integer not null default 0,
  started_at timestamptz,
  completed_at timestamptz,
  last_error text,
  unique(occurrence_id, stage)
);

create table if not exists public.visual_assets (
  id varchar(36) primary key,
  story_id varchar(36) references public.stories(id),
  media_type varchar(30) not null,
  source_url varchar(1500) not null,
  source_page_url varchar(1500),
  license_url varchar(1000),
  creator varchar(300),
  published_at timestamptz,
  uploaded_at timestamptz,
  location varchar(180),
  description text not null default '',
  relevance text not null default '',
  licence_status varchar(40) not null default 'unknown',
  attribution_requirements text not null default '',
  reuse_approved boolean not null default false,
  illustrative_only boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.rundowns (
  id varchar(36) primary key,
  occurrence_id varchar(36) not null unique references public.programme_occurrences(id) on delete cascade,
  target_duration_minutes integer not null,
  shortage_minutes integer not null default 0,
  status varchar(40) not null default 'draft',
  generated_at timestamptz not null default now()
);

create table if not exists public.rundown_segments (
  id varchar(36) primary key,
  rundown_id varchar(36) not null references public.rundowns(id) on delete cascade,
  position integer not null,
  title varchar(180) not null,
  duration_minutes integer not null,
  narration text not null default '',
  facts jsonb not null default '[]'::jsonb,
  evidence_refs jsonb not null default '[]'::jsonb,
  visual_cues jsonb not null default '[]'::jsonb,
  editorial_status varchar(40) not null default 'needs_research'
);

create table if not exists public.crawl_events (
  id varchar(36) primary key,
  source_id varchar(36) not null references public.sources(id) on delete restrict,
  started_at timestamptz not null default now(),
  completed_at timestamptz,
  status varchar(30) not null default 'running',
  entries_found integer not null default 0,
  articles_saved integer not null default 0,
  error text
);


create table if not exists public.source_observations (
  id varchar(36) primary key,
  source_id varchar(36) not null references public.sources(id) on delete restrict,
  metric_name varchar(240) not null,
  value_text text not null,
  unit varchar(80),
  reference_period varchar(180),
  source_url varchar(1500) not null,
  published_at timestamptz,
  retrieved_at timestamptz not null,
  verified_at timestamptz,
  freshness_window_minutes integer not null default 1440 check (freshness_window_minutes > 0),
  reported_delay_minutes integer not null default 0 check (reported_delay_minutes >= 0)
);

create table if not exists public.story_corrections (
  id varchar(36) primary key,
  story_id varchar(36) not null references public.stories(id) on delete cascade,
  previous_headline text not null,
  revised_headline text not null,
  previous_summary text not null default '',
  revised_summary text not null default '',
  reason text not null,
  corrected_by varchar(180) not null default 'editorial',
  created_at timestamptz not null default now()
);

create table if not exists public.research_assignments (
  id varchar(36) primary key,
  occurrence_id varchar(36) not null references public.programme_occurrences(id) on delete cascade,
  desk_slug varchar(100) not null references public.research_desks(slug) on delete restrict,
  priority varchar(20) not null default 'normal',
  instructions text not null default '',
  due_at timestamptz not null,
  status varchar(30) not null default 'assigned',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(occurrence_id, desk_slug)
);

create table if not exists public.research_findings (
  id varchar(36) primary key,
  assignment_id varchar(36) not null references public.research_assignments(id) on delete cascade,
  article_id varchar(36) not null references public.articles(id) on delete cascade,
  desk_slug varchar(100) not null references public.research_desks(slug) on delete restrict,
  relevance_score integer not null default 0 check (relevance_score between 0 and 100),
  matched_terms jsonb not null default '[]'::jsonb,
  disposition varchar(30) not null default 'candidate',
  created_at timestamptz not null default now(),
  unique(assignment_id, article_id)
);

create index if not exists ix_research_findings_article on public.research_findings(article_id);
create index if not exists ix_research_findings_desk on public.research_findings(desk_slug, relevance_score desc);

create index if not exists ix_source_observations_published_at on public.source_observations(published_at);
create index if not exists ix_research_assignments_due on public.research_assignments(status, due_at);
create index if not exists ix_story_corrections_story on public.story_corrections(story_id, created_at);

create index if not exists ix_programme_slots_weekday on public.programme_slots(weekday);
create index if not exists ix_articles_content_hash on public.articles(content_hash);
create index if not exists ix_articles_published_at on public.articles(published_at);
create index if not exists ix_articles_title_signature on public.articles(title_signature);
create index if not exists ix_occurrences_start_at on public.programme_occurrences(start_at);
create index if not exists ix_research_tasks_due on public.research_tasks(status, scheduled_at);

-- Internal trusted-server access only in this foundation milestone.
-- Do not create public read/write policies for newsroom drafts and evidence.
alter table public.programmes enable row level security;
alter table public.programme_slots enable row level security;
alter table public.editorial_themes enable row level security;
alter table public.research_desks enable row level security;
alter table public.sources enable row level security;
alter table public.articles enable row level security;
alter table public.stories enable row level security;
alter table public.evidence enable row level security;
alter table public.programme_occurrences enable row level security;
alter table public.research_tasks enable row level security;
alter table public.visual_assets enable row level security;
alter table public.rundowns enable row level security;
alter table public.rundown_segments enable row level security;
alter table public.crawl_events enable row level security;
alter table public.story_corrections enable row level security;
alter table public.research_assignments enable row level security;
alter table public.research_findings enable row level security;
alter table public.source_observations enable row level security;

revoke all on table public.programmes, public.programme_slots, public.editorial_themes,
  public.research_desks, public.sources, public.articles, public.stories, public.evidence,
  public.programme_occurrences, public.research_tasks, public.visual_assets, public.rundowns,
  public.rundown_segments, public.crawl_events, public.story_corrections,
  public.research_assignments, public.source_observations, public.research_findings from anon, authenticated;

grant all on table public.programmes, public.programme_slots, public.editorial_themes,
  public.research_desks, public.sources, public.articles, public.stories, public.evidence,
  public.programme_occurrences, public.research_tasks, public.visual_assets, public.rundowns,
  public.rundown_segments, public.crawl_events, public.story_corrections,
  public.research_assignments, public.source_observations, public.research_findings to service_role;
