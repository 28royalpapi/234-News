alter table public.guest_invitations
  drop constraint if exists guest_invitations_status_check;
alter table public.guest_invitations
  add constraint guest_invitations_status_check
  check (status in (
    'draft','awaiting_editorial_approval','approved_for_sending','queued','sending',
    'send_uncertain','sent','delivered','bounced','awaiting_response','interested',
    'declined','requested_information','reschedule_requested','cancelled','suppressed'
  ));
