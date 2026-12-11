alter table public.programme_occurrences
  add column if not exists breaking_news_override boolean not null default false;
alter table public.programme_occurrences
  add column if not exists breaking_news_headline varchar(1000);
alter table public.programme_occurrences
  add column if not exists breaking_news_reason text;
alter table public.programme_occurrences
  add column if not exists breaking_news_by varchar(180);
alter table public.programme_occurrences
  add column if not exists breaking_news_at timestamptz;
