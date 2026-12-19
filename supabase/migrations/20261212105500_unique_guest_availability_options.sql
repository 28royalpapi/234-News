-- Avoid duplicate availability entries when an editor records the same guest time twice.
create unique index if not exists uq_interview_availability_guest_source_start
on public.interview_availability(interview_id,guest_id,source_response_id,starts_at)
where source_response_id is not null;
