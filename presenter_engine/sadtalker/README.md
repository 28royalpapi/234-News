# 234 News — SadTalker avatar-render worker

This is an optional self-hosted GPU service. It uses the upstream SadTalker CLI to turn one approved original presenter portrait plus WAV narration into an MP4 talking-head segment.

## Build and run

The Docker image pins the upstream SadTalker source revision and follows its Python 3.11 setup script. Model weights are stored in a persistent Docker volume, separate from the application image.

```bash
docker compose --profile presenter up -d --build sadtalker-avatar
```

Download the current 512px portrait checkpoint and mapping network into the persistent volume:

```bash
docker compose --profile presenter run --rm --entrypoint bash sadtalker-avatar -lc 'bash scripts/download_models.sh'
```

Set a long random `PRESENTER_AVATAR_TOKEN` in the private newsroom environment, and configure the FastAPI app with:

```dotenv
PRESENTER_AVATAR_URL=http://sadtalker-avatar:8120
PRESENTER_AVATAR_TOKEN=<same private token>
PRESENTER_MEDIA_DIR=/var/lib/234-newsroom/presenters
```

The renderer has no public port mapping. It accepts only a private 234 News avatar asset URI and WAV narration, and it rejects requests unless CUDA and the required model checkpoints are available. The original artwork must already have passed the 234 News originality and rights review.

## Render behaviour

- `GET /health` reports CUDA and checkpoint status.
- `POST /v1/render` accepts multipart `audio`, `presenter_slug`, `presenter_display_name`, `synthetic_disclosure` and `original_avatar_asset_uri`.
- A successful render returns MP4 video. The newsroom then applies its own 234 News graphics and the visible AI-presenter disclosure using FFmpeg.

## Licensing and quality

SadTalker source is Apache-2.0, but its own license excludes third-party components and requires separate review of their terms. The worker deliberately uses the current safetensors checkpoint path and does not enable the GFPGAN enhancer by default. Checkpoint provenance and any third-party models must be recorded and approved before commercial broadcast.

The renderer has not been built or run on 234 News GPU hardware yet. This directory provides a reproducible integration target; it is not evidence of successful presenter video generation. Test framing, blink realism, motion stability, lip timing, audio drift and long-form behaviour before production acceptance.
