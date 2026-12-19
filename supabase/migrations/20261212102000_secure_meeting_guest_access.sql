-- Store only hashes of high-entropy guest meeting access codes.
create table if not exists public.meeting_room_guest_access (
  id varchar(36) primary key,
  meeting_room_id varchar(36) not null references public.meeting_rooms(id) on delete cascade,
  guest_id varchar(36) not null references public.guests(id) on delete cascade,
  token_hash char(64) not null unique,
  expires_at timestamptz not null,
  revoked_at timestamptz,
  created_at timestamptz not null default now(),
  last_used_at timestamptz,
  use_count integer not null default 0 check(use_count>=0)
);
create index if not exists ix_meeting_guest_access_room on public.meeting_room_guest_access(meeting_room_id);
create index if not exists ix_meeting_guest_access_guest on public.meeting_room_guest_access(guest_id);
create index if not exists ix_meeting_guest_access_expiry on public.meeting_room_guest_access(expires_at) where revoked_at is null;
alter table public.meeting_room_guest_access enable row level security;
revoke all on table public.meeting_room_guest_access from anon, authenticated;
grant all on table public.meeting_room_guest_access to service_role;
