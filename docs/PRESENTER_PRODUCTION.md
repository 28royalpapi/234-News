# 234 News — Synthetic Presenter Production

## What this phase puts in place

This branch adds the data model, operator API, review gates and optional speech worker for three original synthetic presenter identities:

- **Amara** — female-presenting profile; provisional YarnGPT preset `idera`.
- **Zara** — female-presenting profile; provisional YarnGPT preset `zainab`.
- **Tunde** — male-presenting profile; provisional YarnGPT preset `jude`.

The live Supabase migration assigns these identities across all 91 active programme slots. Those assignments are scheduling placeholders, not proof that any voice or avatar has passed audition. Each profile starts with `voice_status=pending_audition` and `avatar_status=not_created`.

## Open-source component assessment

| Stage | Candidate | Licence / limitation | Current decision |
|---|---|---|---|
| Nigerian-accented English TTS | [YarnGPT2](https://huggingface.co/saheedniyi/YarnGPT2) by [Saheed Azeez Ayanniyi](https://github.com/saheedniyi02/yarngpt) | HF weights declare Apache-2.0. The GitHub README claims MIT, but the inspected repository root has no LICENSE file. Training-data and source-performer rights still need confirmation. | First English audition candidate; engine disabled pending rights and quality review. |
| Yoruba, Igbo, Hausa and English TTS | [Nigeria Multilanguage TTS / OmniVoice](https://huggingface.co/publica-ai/Nigeria-multilanguage-tts) | Model card declares Apache-2.0. The public evaluation is small and language quality is not broadcast acceptance evidence. | Alternative candidate; no production integration or approval yet. |
| Portrait-to-talking-head video | [SadTalker](https://github.com/OpenTalker/SadTalker) | Apache-2.0 code. Checkpoints and third-party components need separate review. | First avatar-renderer candidate; not deployed. |
| Lip synchronisation | [MuseTalk](https://github.com/TMElyralab/MuseTalk) | MIT code, but model weights, training dataset and third-party checkpoints need independent clearance. | Alternative lip-sync candidate; not deployed. |
| Portrait animation | [LivePortrait](https://github.com/KwaiVGI/LivePortrait) | MIT code, but InsightFace detector models are marked non-commercial unless replaced. | Not selected for default commercial pipeline. |

**Do not use YarnGPT-local for the commercial service.** Its published licence is CC-BY-NC-SA-4.0. The first worker therefore supports Nigerian-accented English only. Additional Nigerian languages require a separately cleared model, a native-speaker benchmark and a quality review. A tokenizer accepting a language label does not demonstrate that a given weight set produces that language correctly.

### Source research on the creator

The University of Lagos reported on Saheed Azeez Ayanniyi and YarnGPT in February 2025. His public material includes a [Cohere talk](https://www.youtube.com/watch?v=aY0RK1PtlbM) and a [Channels Television video](https://www.youtube.com/watch?v=Fj7HkN9Mpp0). These are useful background sources, not a substitute for listening to the model's raw outputs and checking the underlying dataset and performer rights.

## Local speech worker

The optional worker is in `presenter_engine/yarngpt`. It clones the YarnGPT repository at a pinned commit, loads YarnGPT2 and WavTokenizer, and serves private authenticated WAV output at `POST /v1/audio`. It is not part of the default application container.

Start the service on a compatible GPU host:

```bash
# Put a long random token in the private .env file first.
docker compose --profile presenter up -d --build yarngpt-tts
```

Set these server-side variables in the newsroom container:

```dotenv
PRESENTER_TTS_URL=http://yarngpt-tts:8110
PRESENTER_TTS_TOKEN=<same private token>
PRESENTER_MEDIA_DIR=/var/lib/234-newsroom/presenters
PRESENTER_FFMPEG_PATH=/usr/bin/ffmpeg
```

The service is internal to the Compose network; do not expose it directly to the public internet. First inference downloads the weights and WavTokenizer checkpoints into a persistent cache. Several GB of disk and a CUDA GPU are recommended. CPU fallback exists but may be too slow for production.

The TTS worker is English-only by design. Do not switch the worker to YarnGPT-local merely by changing the model ID; that is a separate non-commercial weight set.

## Video generation contract

The newsroom presenter API expects the optional avatar worker to expose:

- `GET /health`
- `POST /v1/render` with multipart WAV audio, the presenter slug, an original presenter image identifier and the required synthetic-disclosure label.
- A successful `POST /v1/render` returns an MP4 stream.

The avatar worker must use only original 234 News synthetic character artwork. Do not clone a real journalist, celebrity, public figure or other person's face/voice. A generated video must be branded with a persistent synthetic-presenter notice and 234 News graphics before editorial review.

## Approval gates

1. **Engine clearance:** named reviewer confirms code licence, model/checkpoint licence, training-data rights, voice/performer identity rights and successful model audition. Only an engine with every check recorded can be enabled.
2. **Individual voice audition:** each presenter separately passes a native-editor review for pronunciation, audio quality, identity/voice rights and consistency. Engine-level approval does not automatically approve all three voices.
3. **Script gate:** a production job can only be created from a segment whose containing rundown has a latest successful editorial approval and completed timing/script/evidence/visual/guest checklist.
4. **Media gate:** pronunciation, lip sync, presenter identity, graphics, synthetic disclosure and media rights must all be reviewed before a generated video can enter playout.
5. **Playout gate:** only approved video jobs can enter the queue. The 234 News preview channel is seeded as disabled and not connected. No ingest URL, stream key or broadcast distribution is invented or stored in this foundation.

## Remaining presenter work

- Complete legal review of YarnGPT code, weights, training data and speaker/performer permissions.
- Audition all three English presets and select final voices; record approved voice samples.
- Create original synthetic portraits/avatars and lock a consistent visual identity for each presenter.
- Deploy and test SadTalker or an alternative renderer; check full/half-body framing, eye blink, gesture, lip sync and long-form temporal stability.
- Build the language-specific TTS adapters and test Yoruba, Igbo, Hausa and Nigerian Pidgin with fluent/native reviewers.
- Create and approve a large name/place/pronunciation dictionary.
- Generate lower thirds, ticker, programme title plates, breaking-news straps, transitions and studio backgrounds.
- Add presenter handovers, multi-presenter exchanges, interview cueing and breaking-news interruption logic.
- Produce complete videos from editor-approved rundowns, then review and archive them.
- Deploy a continuous playout process with monitoring, reconnect, fallback slate, HLS/RTMP outputs and an authorised distribution endpoint.
- Carry out a full 24-hour playout rehearsal before describing 234 News as a live television channel.

## Current acceptance status

The Supabase presenter schema, three identity profiles, 91 slot assignments, candidate engine registry, API approval gates, local YarnGPT worker source and operator studio page are present in this branch. The migration is applied to the connected Supabase project. The voice/video models have **not** been run on a production GPU, no presenter artwork has been created or approved, and no live stream is connected. This is a substantial foundation, not a finished AI television channel.


## Pronunciation override behaviour

The newsroom sends only approved dictionary entries to a TTS worker. Overrides are applied to the spoken text payload and never mutate the stored editorial narration. The first YarnGPT worker accepts only English speaking text, so Yoruba/Igbo/Hausa phrases must not be inserted into it as though those languages are supported. Native-language overrides belong to a separately tested, language-specific engine. Use readable target spellings that were confirmed by a fluent reviewer; do not assume IPA text or generic romanisation is correctly pronounced by an English-only engine.


## Self-hosted avatar renderer

The optional `sadtalker-avatar` service is in the same `presenter` Docker Compose profile. Set `PRESENTER_AVATAR_TOKEN`, start the profile, and download the current checkpoints into its persistent volume:

```bash
docker compose --profile presenter up -d --build sadtalker-avatar
docker compose --profile presenter run --rm --entrypoint bash sadtalker-avatar -lc 'bash scripts/download_models.sh'
```

Configure `PRESENTER_AVATAR_URL=http://sadtalker-avatar:8120` in the newsroom service. The avatar worker uses the shared private presenter-media volume and has no public port mapping. A CUDA GPU is required; the readiness API reports whether the worker responds and whether the required checkpoints are present.
