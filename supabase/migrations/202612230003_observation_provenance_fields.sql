-- Capture how structured observations were timestamped and ingested.
ALTER TABLE public.source_observations
    ADD COLUMN IF NOT EXISTS publication_timestamp_precision varchar(16) NOT NULL DEFAULT 'timestamp',
    ADD COLUMN IF NOT EXISTS ingestion_method varchar(32) NOT NULL DEFAULT 'unknown';
