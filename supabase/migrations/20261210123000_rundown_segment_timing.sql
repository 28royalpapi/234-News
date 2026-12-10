alter table public.rundown_segments
  add column if not exists target_narration_words integer not null default 0,
  add column if not exists speaking_rate_wpm integer not null default 135,
  add column if not exists transition_instructions text not null default '';
