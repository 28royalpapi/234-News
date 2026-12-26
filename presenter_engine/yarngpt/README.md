# 234 News — YarnGPT Nigerian-English TTS worker

This is an optional, self-hosted GPU service for producing Nigerian-accented English narration. It is **not part of the default newsroom container** and is not enabled for commercial production until the upstream code, training-data/performer rights, model behaviour and three chosen voice presets are reviewed.

## Why YarnGPT

The worker pins Saheed Azeez Ayanniyi's public YarnGPT source to commit
`8bb0eb27d307f4b5903149e24ecc1bd3caa4af2d`. The `YarnGPT2` Hugging Face weights are identified as Apache-2.0 and the upstream README describes Nigerian-accented English, 24 kHz output and multiple presets. The GitHub README claims MIT for the code, but the inspected repository root did not contain a LICENSE file. That discrepancy remains a legal clearance gate.

This first worker supports **English only**. It does not use `saheedniyi/YarnGPT-local`, whose published licence is CC-BY-NC-SA-4.0 and is therefore unsuitable for the planned commercial newsroom without separate permission.

## Build and run

From the repository root:

```bash
docker compose --profile presenter up -d --build yarngpt-tts
```

Set a long random `PRESENTER_TTS_TOKEN` in the private environment before starting the worker. The service is attached to the internal Compose network and does not publish its port to the public internet.

The application calls:

- `GET /health`
- `POST /v1/audio` with a bearer token and JSON containing `text`, `language: "en"`, `speaker`, and `presenter_slug`.
- Successful synthesis returns a WAV stream at 24 kHz.

The first request downloads the YarnGPT model and WavTokenizer checkpoints into the persistent Hugging Face cache; first boot therefore requires internet access and several gigabytes of storage. A CUDA-capable host is strongly recommended. CPU fallback is technically available but may be too slow for a broadcast workflow.

## Preset mapping in the 234 News seed

- Amara → `idera`
- Zara → `zainab`
- Tunde → `jude`

These are provisional voice preset assignments. They are **not voice approvals**, and preset names do not prove gender, identity rights or consistent quality. The system must complete voice auditions, rights checks and native-editor acceptance before the engine can be enabled.

## Current boundary

This service creates speech audio only. It does not create an avatar, synchronise lips, add studio backgrounds or graphics, produce a broadcast master, or stream a channel. The FastAPI presenter API deliberately requires an enabled/cleared TTS engine before calling the worker. Avatar rendering, FFmpeg branding, media review and authorised playout remain separate stages.


## Approved pronunciation overrides

The service accepts an optional `pronunciations` array in each synthesis request. The newsroom API sends only entries whose review status is `approved` for that language. Each entry contains the authoritative term and the editor-approved readable speaking form. Longer phrases are substituted before shorter terms and whole-word matching avoids changing substrings. The editorial script snapshot remains unchanged; only the spoken TTS text is adjusted.

Use a readable speech spelling that the English TTS tokenizer can pronounce. Do not paste IPA or untested romanisations into the dictionary. A reviewer must listen to the generated audio and confirm the result before the pronunciation entry is approved.
