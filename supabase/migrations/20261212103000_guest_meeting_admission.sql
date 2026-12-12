-- Add host admission metadata for the guest waiting-room gate.
alter table public.meeting_room_guest_access
  add column if not exists admitted_at timestamptz;
alter table public.meeting_room_guest_access
  add column if not exists admitted_by varchar(180);
