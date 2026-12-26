alter table public.live_broadcast_sessions
  add column if not exists youtube_lifecycle_status varchar(40);