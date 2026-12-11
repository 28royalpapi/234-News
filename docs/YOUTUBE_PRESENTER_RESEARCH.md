# YouTube research for presenter delivery analysis

This is a research capability for a later presenter-production phase, not a substitute for newsroom reporting or a source of truth for news claims.

## Recommended open-source building blocks

- [yt-dlp](https://github.com/yt-dlp/yt-dlp): retrieve public video metadata and, where permitted, caption/subtitle files. Prefer metadata and captions; downloading audio/video must be limited to material the newsroom is authorised to download and process.
- [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api): retrieve available captions and timed transcript segments without a paid transcription API. It relies on an undocumented interface and can break or be rate-limited; its maintainers also document that YouTube blocks many cloud-provider IP ranges, so cloud retrieval must be treated as best-effort rather than guaranteed.
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper): local speech-to-text fallback when captions are unavailable and audio processing is authorised.
- [WhisperX](https://github.com/m-bain/whisperX): optional word-level alignment and speaker diarisation for authorised recordings. Speaker labels are technical estimates, not identity verification.
- [FFmpeg](https://github.com/FFmpeg/FFmpeg): sample frames and extract audio from authorised video for timing and production analysis.

## What the newsroom should learn from examples

The goal is to learn reusable presentation techniques, not imitate or reproduce an individual presenter.

For each authorised video, store the video URL, channel, title, publication date, duration, retrieval timestamp, caption provenance, language and processing method. Produce a structured analysis containing:

1. Opening format: how the presenter introduces the programme and headlines.
2. Segment structure: headline, context, evidence, explanation, transition and close.
3. Delivery metrics: estimated words per minute, sentence length, pause frequency and segment timing.
4. Broadcast craft: transitions, hand-offs, graphics cues, interview questions and returns from footage.
5. Editorial technique: how the presenter distinguishes confirmed facts, allegations, analysis and uncertainty.
6. Nigerian presentation patterns: pronunciation notes for Nigerian names and places, code-switching and language variants, only where the source supports the observation.
7. Production cues: shot changes, on-screen graphics and approximate cue timestamps, without treating sampled frames as evidence of the underlying news event.

Aggregate patterns across multiple presenters and programmes. Keep a human review step for any style guide generated from this research.

## Rights, privacy and safety controls

- Prefer channels and videos that the newsroom owns, has permission to analyse, or that are explicitly licensed for the intended processing.
- Public availability does not mean permission to download, republish, train on, or reuse the footage.
- Respect YouTube terms, copyright, privacy, access restrictions and channel-level permissions. Do not bypass membership, regional, age or bot restrictions. Do not add paid rotating proxies just to evade platform blocks; record the failure and use authorised source files or captions instead.
- Do not clone a presenter's face or voice, impersonate them, or train a model to reproduce their identifiable delivery. Learn general presentation patterns only.
- Keep transcripts and sampled frames linked to their source and licence/permission record. Never use a transcript as independent corroboration of the news claim made in the video.
- Distinguish human-uploaded captions from automatic captions and local ASR. Preserve confidence/quality warnings and timestamp references.

## Suggested integration order

1. Metadata and permitted-caption ingestion using yt-dlp or youtube-transcript-api.
2. Local faster-whisper fallback for authorised material with no captions.
3. Timestamped transcript storage and editorially reviewed programme/segment structure extraction.
4. Aggregate delivery analytics and a newsroom presentation-style guide.
5. Optional frame sampling and production-cue analysis after rights and retention controls are in place.

This integration should be implemented as a separate presenter research service in the later phase. It is intentionally not part of the current autonomous research worker, and it must not delay completion of the first newsroom milestone.